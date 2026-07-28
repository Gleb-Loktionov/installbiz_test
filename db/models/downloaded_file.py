from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, func
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db.base import Base

if TYPE_CHECKING:
    from db.models.download_job import DownloadJob


class DownloadedFile(Base):
    """A validated file stored locally before or after remote acknowledgement."""

    __tablename__ = "downloaded_files"
    __table_args__ = (
        CheckConstraint("length(content) = 500", name="content_length_500"),
        CheckConstraint("content !~ '[^0-9]'", name="content_contains_only_digits"),
        Index(
            "ix_downloaded_files_downloaded_at_id",
            "downloaded_at",
            "id",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        unique=True,
    )
    content: Mapped[str] = mapped_column(String(500), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    downloaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    remote_acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    download_job_id: Mapped[UUID | None] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("download_jobs.id", ondelete="SET NULL"),
        nullable=True,
    )
    download_job: Mapped[DownloadJob | None] = relationship(
        "DownloadJob",
        back_populates="files",
    )
