"""Persist job link verification outcomes.

Revision ID: 0004_job_verification
Revises: 0003_application_materials
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_job_verification"
down_revision: str | None = "0003_application_materials"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("job_postings", sa.Column(
        "verification_status", sa.String(length=20), nullable=False, server_default="pending"
    ))
    op.add_column("job_postings", sa.Column(
        "verification_http_status", sa.Integer(), nullable=True
    ))
    op.add_column("job_postings", sa.Column(
        "verification_note", sa.Text(), nullable=True
    ))
    op.add_column("job_postings", sa.Column(
        "verification_checked_at", sa.DateTime(timezone=True), nullable=True
    ))


def downgrade() -> None:
    op.drop_column("job_postings", "verification_checked_at")
    op.drop_column("job_postings", "verification_note")
    op.drop_column("job_postings", "verification_http_status")
    op.drop_column("job_postings", "verification_status")
