"""Persist an employer/ATS destination on job postings.

Revision ID: 0008_job_application_destination
Revises: 0007_board_discovery_candidates
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_job_application_destination"
down_revision: str | None = "0007_board_discovery_candidates"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "job_postings",
        sa.Column("application_url", sa.String(length=2048), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("job_postings", "application_url")
