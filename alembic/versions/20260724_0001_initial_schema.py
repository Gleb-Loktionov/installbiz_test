"""initial schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-07-24 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "download_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("candidate_id", sa.String(length=128), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "running",
                "waiting",
                "completed",
                "failed",
                name="download_job_status",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "names_received_count",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "files_downloaded_count",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "files_downloaded_count >= 0",
            name=op.f("ck_download_jobs_files_downloaded_count_non_negative"),
        ),
        sa.CheckConstraint(
            "names_received_count >= 0",
            name=op.f("ck_download_jobs_names_received_count_non_negative"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_download_jobs")),
    )
    op.create_index(
        "ix_download_jobs_status_started_at",
        "download_jobs",
        ["status", "started_at"],
        unique=False,
    )
    op.create_table(
        "downloaded_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("content", sa.String(length=500), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "downloaded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "remote_acknowledged_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column("download_job_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint(
            "content !~ '[^0-9]'",
            name=op.f("ck_downloaded_files_content_contains_only_digits"),
        ),
        sa.CheckConstraint(
            "length(content) = 500",
            name=op.f("ck_downloaded_files_content_length_500"),
        ),
        sa.ForeignKeyConstraint(
            ["download_job_id"],
            ["download_jobs.id"],
            name=op.f("fk_downloaded_files_download_job_id_download_jobs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_downloaded_files")),
        sa.UniqueConstraint("name", name=op.f("uq_downloaded_files_name")),
    )
    op.create_index(
        "ix_downloaded_files_downloaded_at_id",
        "downloaded_files",
        ["downloaded_at", "id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_downloaded_files_downloaded_at_id",
        table_name="downloaded_files",
    )
    op.drop_table("downloaded_files")
    op.drop_index("ix_download_jobs_status_started_at", table_name="download_jobs")
    op.drop_table("download_jobs")
