"""remove candidate id from download jobs

Revision ID: 0003_remove_candidate_id
Revises: 0002_add_cancelled_job_status
Create Date: 2026-07-28 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003_remove_candidate_id"
down_revision: str | None = "0002_add_cancelled_job_status"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("download_jobs", "candidate_id")


def downgrade() -> None:
    op.add_column(
        "download_jobs",
        sa.Column(
            "candidate_id",
            sa.String(length=128),
            nullable=False,
            server_default="",
        ),
    )
    op.alter_column(
        "download_jobs",
        "candidate_id",
        server_default=None,
    )
