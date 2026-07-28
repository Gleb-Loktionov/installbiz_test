from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, Index, Integer, Text, func
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db.base import Base

if TYPE_CHECKING:
    from db.models.downloaded_file import DownloadedFile


class DownloadJobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    WAITING = "waiting"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class DownloadJob(Base):
    """One complete attempt to download the remote catalogue."""

    __tablename__ = "download_jobs"
    __table_args__ = (
        CheckConstraint(
            "names_received_count >= 0",
            name="names_received_count_non_negative",
        ),
        CheckConstraint(
            "files_downloaded_count >= 0",
            name="files_downloaded_count_non_negative",
        ),
        Index("ix_download_jobs_status_started_at", "status", "started_at"),
    )

    id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    status: Mapped[DownloadJobStatus] = mapped_column(
        SqlEnum(
            DownloadJobStatus,
            name="download_job_status",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        nullable=False,
        default=DownloadJobStatus.PENDING,
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    names_received_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    files_downloaded_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    next_retry_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    files: Mapped[list[DownloadedFile]] = relationship(
        "DownloadedFile",
        back_populates="download_job",
        passive_deletes=True,
    )
