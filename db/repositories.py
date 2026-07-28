from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import DownloadedFile, DownloadJob, DownloadJobStatus

ACTIVE_JOB_STATUSES = (
    DownloadJobStatus.PENDING,
    DownloadJobStatus.RUNNING,
    DownloadJobStatus.WAITING,
)


@dataclass(frozen=True, slots=True)
class FilePage:
    items: list[DownloadedFile]
    total: int
    page: int
    page_size: int

    @property
    def pages(self) -> int:
        if self.total == 0:
            return 1
        return (self.total + self.page_size - 1) // self.page_size


async def get_active_job(session: AsyncSession) -> DownloadJob | None:
    result = await session.scalars(
        select(DownloadJob)
        .where(DownloadJob.status.in_(ACTIVE_JOB_STATUSES))
        .order_by(DownloadJob.started_at.desc())
        .limit(1),
    )
    return result.first()


async def get_latest_job(session: AsyncSession) -> DownloadJob | None:
    result = await session.scalars(
        select(DownloadJob).order_by(DownloadJob.started_at.desc()).limit(1),
    )
    return result.first()


async def list_files(
    session: AsyncSession,
    *,
    page: int,
    page_size: int,
) -> FilePage:
    total = await session.scalar(select(func.count()).select_from(DownloadedFile))
    items = list(
        await session.scalars(
            select(DownloadedFile)
            .order_by(
                DownloadedFile.downloaded_at.desc(),
                DownloadedFile.id.desc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size),
        ),
    )
    return FilePage(
        items=items,
        total=total or 0,
        page=page,
        page_size=page_size,
    )


async def selected_files(
    session: AsyncSession,
    *,
    select_all: bool,
    file_ids: list[UUID],
    excluded_file_ids: list[UUID],
) -> list[DownloadedFile]:
    statement = select(DownloadedFile)
    if select_all:
        if excluded_file_ids:
            statement = statement.where(DownloadedFile.id.not_in(excluded_file_ids))
    else:
        statement = statement.where(DownloadedFile.id.in_(file_ids))

    statement = statement.order_by(DownloadedFile.name.asc())
    return list(await session.scalars(statement))
