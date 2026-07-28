import asyncio
from collections.abc import Sequence
from io import BytesIO
from types import SimpleNamespace
from typing import Any
from uuid import uuid4
from zipfile import ZipFile

import pytest

from db.models import DownloadJobStatus
from services.archive import ValidatedFile
from services.downloader import (
    REQUEST_SPACING_SECONDS,
    DownloadService,
    DownloadTaskManager,
)
from services.remote_api import RetryableRemoteApiError


def archive_with_file(name: str) -> bytes:
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr(name, b"7" * 500)
    return buffer.getvalue()


class FakeApiClient:
    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.name_responses = [["one.txt"], []]

    async def get_names(self) -> list[str]:
        return self.name_responses.pop(0)

    async def download(self, names: Sequence[str]) -> bytes:
        self.events.append("download")
        return archive_with_file(names[0])

    async def acknowledge(self, _names: Sequence[str]) -> None:
        self.events.append("acknowledge")


class InMemoryDownloadService(DownloadService):
    def __init__(
        self,
        api_client: Any,
        events: list[str],
        *,
        sleep: Any = None,
    ) -> None:
        self.events = events
        super().__init__(
            None,  # type: ignore[arg-type]
            api_client,
            sleep=sleep or self._no_sleep,
            jitter=lambda: 0,
        )

    async def _no_sleep(self, _delay: float) -> None:
        return None

    async def _resume_wait_if_needed(self, _job_id: Any) -> None:
        return None

    async def _set_job_running(self, _job_id: Any) -> None:
        return None

    async def _set_job_waiting(
        self,
        _job_id: Any,
        delay: float,
        _user_message: str | None,
    ) -> None:
        self.events.append(f"wait:{delay}")

    async def _increment_names(self, _job_id: Any, _count: int) -> None:
        return None

    async def _increment_downloaded(self, _job_id: Any, _count: int) -> None:
        return None

    async def _existing_names(self, _names: Sequence[str]) -> list[str]:
        return []

    async def _store_files(
        self,
        _job_id: Any,
        _files: list[ValidatedFile],
    ) -> None:
        self.events.append("store")

    async def _mark_acknowledged(self, _names: Sequence[str]) -> None:
        self.events.append("mark-acknowledged")

    async def _complete_job(self, _job_id: Any) -> None:
        self.events.append("complete")


@pytest.mark.asyncio
async def test_commits_file_before_remote_acknowledgement() -> None:
    events: list[str] = []
    service = InMemoryDownloadService(FakeApiClient(events), events)

    await service.run(uuid4())

    assert events == [
        "download",
        "store",
        "acknowledge",
        "mark-acknowledged",
        "complete",
    ]


@pytest.mark.asyncio
async def test_retries_temporary_remote_error() -> None:
    events: list[str] = []
    delays: list[float] = []

    async def record_sleep(delay: float) -> None:
        delays.append(delay)

    service = InMemoryDownloadService(
        FakeApiClient(events),
        events,
        sleep=record_sleep,
    )
    attempts = 0

    async def operation() -> str:
        nonlocal attempts
        attempts += 1
        if attempts <= 2:
            raise RetryableRemoteApiError("rate limit", retry_after=2)
        return "ok"

    result = await service._with_retry(uuid4(), operation)

    assert result == "ok"
    assert attempts == 3
    assert events == ["wait:2.0", "wait:2.0"]
    assert delays == [2.0, 2.0, REQUEST_SPACING_SECONDS]


@pytest.mark.asyncio
async def test_spaces_successful_remote_requests() -> None:
    events: list[str] = []
    delays: list[float] = []

    async def record_sleep(delay: float) -> None:
        delays.append(delay)

    service = InMemoryDownloadService(
        FakeApiClient(events),
        events,
        sleep=record_sleep,
    )

    result = await service._with_retry(uuid4(), _successful_operation)

    assert result == "ok"
    assert delays == [REQUEST_SPACING_SECONDS]


async def _successful_operation() -> str:
    return "ok"


@pytest.mark.asyncio
async def test_cancels_running_background_task() -> None:
    job_id = uuid4()
    started = asyncio.Event()
    task_was_cancelled = asyncio.Event()

    class BlockingService:
        async def run(self, _job_id: Any) -> None:
            started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                task_was_cancelled.set()
                raise

        async def cancel(self, cancelled_job_id: Any) -> Any:
            assert cancelled_job_id == job_id
            return SimpleNamespace(
                id=cancelled_job_id,
                status=DownloadJobStatus.CANCELLED,
            )

        async def fail(self, _job_id: Any, _error: BaseException) -> None:
            raise AssertionError("Отмена не должна переводить задачу в failed")

    manager = DownloadTaskManager(
        None,  # type: ignore[arg-type]
        BlockingService(),  # type: ignore[arg-type]
    )
    manager._ensure_running(job_id)
    await started.wait()

    job = await manager.cancel(job_id)

    assert job is not None
    assert job.status == DownloadJobStatus.CANCELLED
    assert task_was_cancelled.is_set()
