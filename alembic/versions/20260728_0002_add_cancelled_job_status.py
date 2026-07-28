"""add cancelled download job status

Revision ID: 0002_add_cancelled_job_status
Revises: 0001_initial_schema
Create Date: 2026-07-28 00:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002_add_cancelled_job_status"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CONSTRAINT_NAME = "ck_download_jobs_download_job_status"
OLD_STATUSES = ("pending", "running", "waiting", "completed", "failed")
NEW_STATUSES = (*OLD_STATUSES, "cancelled")


def _status_check(statuses: tuple[str, ...]) -> str:
    values = ", ".join(f"'{status}'" for status in statuses)
    return f"status IN ({values})"


def upgrade() -> None:
    constraint_name = op.f(CONSTRAINT_NAME)
    op.drop_constraint(constraint_name, "download_jobs", type_="check")
    op.create_check_constraint(
        constraint_name,
        "download_jobs",
        _status_check(NEW_STATUSES),
    )


def downgrade() -> None:
    constraint_name = op.f(CONSTRAINT_NAME)
    op.execute(
        "UPDATE download_jobs SET status = 'failed' WHERE status = 'cancelled'",
    )
    op.drop_constraint(constraint_name, "download_jobs", type_="check")
    op.create_check_constraint(
        constraint_name,
        "download_jobs",
        _status_check(OLD_STATUSES),
    )
