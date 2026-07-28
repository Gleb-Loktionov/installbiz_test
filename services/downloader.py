from __future__ import annotations

import asyncio
import logging
import random
from collections.abc import Awaitable, Callable, Sequence
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from typing import TypeVar
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from db.models import DownloadedFile, DownloadJob, DownloadJobStatus
from db.repositories import get_active_job
from services.archive import (
    ArchiveValidationError,
    ValidatedFile,
    parse_download_archive,
)
from services.remote_api import CatalogueApiClient, RetryableRemoteApiError
from services.statistics import batches

logger = logging.getLogger(__name__)
ResultT = TypeVar("ResultT")
MAX_RETRIES = 5
MAX_UNCOMPRESSED_BYTES = 5_000_000
REQUEST_SPACING_SECONDS = 0.5


class DownloadService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        api_client: CatalogueApiClient,
        *,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        jitter: Callable[[], float] = random.random,
    ) -> None:
        self._session_factory = session_factory
        self._api_client = api_client
        self._sleep = sleep
        self._jitter = jitter

    async def run(self, job_id: UUID) -> None:
        await self._resume_wait_if_needed(job_id)
        await self._set_job_running(job_id)

        while True:
            names = await self._with_retry(job_id, self._api_client.get_names)
            if not names:
                await self._complete_job(job_id)
                return

            await self._increment_names(job_id, len(names))
            existing_names = await self._existing_names(names)
            if existing_names:
                await self._with_retry(
                    job_id,
                    lambda names=existing_names: self._api_client.acknowledge(names),
                )
                await self._mark_acknowledged(existing_names)
                await self._increment_downloaded(job_id, len(existing_names))

            missing_names = [name for name in names if name not in existing_names]
            for name_batch in batches(missing_names):
                archive = await self._with_retry(
                    job_id,
                    lambda batch=name_batch: self._api_client.download(batch),
                )
                files = parse_download_archive(
                    archive,
                    name_batch,
                    max_uncompressed_bytes=MAX_UNCOMPRESSED_BYTES,
                )

                await self._store_files(job_id, files)
                await self._increment_downloaded(job_id, len(files))
                await self._with_retry(
                    job_id,
                    lambda batch=name_batch: self._api_client.acknowledge(batch),
                )
                await self._mark_acknowledged(name_batch)

    async def fail(self, job_id: UUID, error: BaseException) -> None:
        async with self._session_factory() as session:
            job = await session.get(DownloadJob, job_id)
            if job is None:
                return
            job.status = DownloadJobStatus.FAILED
            job.finished_at = datetime.now(UTC)
            job.next_retry_at = None
            job.last_error = str(error)[:2000]
            await session.commit()

    async def cancel(self, job_id: UUID) -> DownloadJob | None:
        async with self._session_factory() as session:
            job = await session.get(DownloadJob, job_id)
            if job is None:
                return None
            if job.status not in {
                DownloadJobStatus.PENDING,
                DownloadJobStatus.RUNNING,
                DownloadJobStatus.WAITING,
            }:
                return job

            job.status = DownloadJobStatus.CANCELLED
            job.finished_at = datetime.now(UTC)
            job.next_retry_at = None
            job.last_error = None
            await session.commit()
            return job

    async def _with_retry(
        self,
        job_id: UUID,
        operation: Callable[[], Awaitable[ResultT]],
    ) -> ResultT:
        failed_attempts = 0
        while True:
            try:
                result = await operation()
            except RetryableRemoteApiError as error:
                failed_attempts += 1
                if error.retry_after is None and failed_attempts > MAX_RETRIES:
                    raise

                server_delay = error.retry_after
                delay = (
                    server_delay
                    if server_delay is not None
                    else min(2 ** (failed_attempts - 1), 30)
                )
                delay += self._jitter() * 0.25
                await self._set_job_waiting(job_id, delay, error.user_message)
                await self._sleep(delay)
                await self._set_job_running(job_id)
            else:
                await self._sleep(REQUEST_SPACING_SECONDS)
                return result

    async def _resume_wait_if_needed(self, job_id: UUID) -> None:
        async with self._session_factory() as session:
            job = await session.get(DownloadJob, job_id)
            if job is None or job.next_retry_at is None:
                return
            remaining = (job.next_retry_at - datetime.now(UTC)).total_seconds()
        if remaining > 0:
            await self._sleep(remaining)

    async def _set_job_running(self, job_id: UUID) -> None:
        async with self._session_factory() as session:
            job = await session.get(DownloadJob, job_id)
            if job is None:
                raise RuntimeError("Задача скачивания не найдена")
            job.status = DownloadJobStatus.RUNNING
            job.next_retry_at = None
            job.last_error = None
            await session.commit()

    async def _set_job_waiting(
        self,
        job_id: UUID,
        delay: float,
        user_message: str | None,
    ) -> None:
        async with self._session_factory() as session:
            job = await session.get(DownloadJob, job_id)
            if job is None:
                raise RuntimeError("Задача скачивания не найдена")
            job.status = DownloadJobStatus.WAITING
            job.next_retry_at = datetime.now(UTC) + timedelta(seconds=delay)
            job.last_error = user_message
            await session.commit()

    async def _increment_names(self, job_id: UUID, count: int) -> None:
        async with self._session_factory() as session:
            job = await session.get(DownloadJob, job_id)
            if job is None:
                raise RuntimeError("Задача скачивания не найдена")
            job.names_received_count += count
            await session.commit()

    async def _increment_downloaded(self, job_id: UUID, count: int) -> None:
        async with self._session_factory() as session:
            job = await session.get(DownloadJob, job_id)
            if job is None:
                raise RuntimeError("Задача скачивания не найдена")
            job.files_downloaded_count += count
            await session.commit()

    async def _existing_names(self, names: Sequence[str]) -> list[str]:
        async with self._session_factory() as session:
            return list(
                await session.scalars(
                    select(DownloadedFile.name).where(DownloadedFile.name.in_(names)),
                ),
            )

    async def _store_files(
        self,
        job_id: UUID,
        files: list[ValidatedFile],
    ) -> None:
        names = [file.name for file in files]
        async with self._session_factory() as session, session.begin():
            existing = {
                file.name: file
                for file in await session.scalars(
                    select(DownloadedFile).where(DownloadedFile.name.in_(names)),
                )
            }
            for file in files:
                stored = existing.get(file.name)
                if stored is not None:
                    if stored.sha256 != file.sha256:
                        raise ArchiveValidationError(
                            f"Содержимое файла {file.name!r} изменилось",
                        )
                    continue
                session.add(
                    DownloadedFile(
                        name=file.name,
                        content=file.content,
                        sha256=file.sha256,
                        download_job_id=job_id,
                    ),
                )

    async def _mark_acknowledged(self, names: Sequence[str]) -> None:
        async with self._session_factory() as session:
            await session.execute(
                update(DownloadedFile)
                .where(DownloadedFile.name.in_(names))
                .values(remote_acknowledged_at=datetime.now(UTC)),
            )
            await session.commit()

    async def _complete_job(self, job_id: UUID) -> None:
        async with self._session_factory() as session:
            job = await session.get(DownloadJob, job_id)
            if job is None:
                raise RuntimeError("Задача скачивания не найдена")
            job.status = DownloadJobStatus.COMPLETED
            job.finished_at = datetime.now(UTC)
            job.next_retry_at = None
            job.last_error = None
            await session.commit()


class DownloadTaskManager:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        service: DownloadService,
    ) -> None:
        self._session_factory = session_factory
        self._service = service
        self._start_lock = asyncio.Lock()
        self._task: asyncio.Task[None] | None = None
        self._task_job_id: UUID | None = None

    async def start(self) -> DownloadJob:
        async with self._start_lock:
            async with self._session_factory() as session:
                job = await get_active_job(session)
                if job is None:
                    job = DownloadJob()
                    session.add(job)
                    await session.commit()
                    await session.refresh(job)

            self._ensure_running(job.id)
            return job

    async def cancel(self, job_id: UUID) -> DownloadJob | None:
        async with self._start_lock:
            task = self._task
            if task is not None and self._task_job_id == job_id and not task.done():
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task

            return await self._service.cancel(job_id)

    async def close(self) -> None:
        task = self._task
        if task is None or task.done():
            return
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    def _ensure_running(self, job_id: UUID) -> None:
        if self._task is not None and not self._task.done():
            return
        self._task_job_id = job_id
        self._task = asyncio.create_task(
            self._execute(job_id),
            name=f"catalogue-download-{job_id}",
        )

    async def _execute(self, job_id: UUID) -> None:
        try:
            await self._service.run(job_id)
        except asyncio.CancelledError:
            raise
        except Exception as error:
            logger.exception("Download job %s failed", job_id)
            await self._service.fail(job_id, error)
        finally:
            if self._task is asyncio.current_task():
                self._task = None
                self._task_job_id = None
