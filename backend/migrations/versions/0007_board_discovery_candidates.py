"""Persist discovered ATS board candidates for explicit user review.

Revision ID: 0007_board_discovery_candidates
Revises: 0006_application_status_history
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_board_discovery_candidates"
down_revision: str | None = "0006_application_status_history"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "board_discovery_candidates",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_name", sa.String(length=240), nullable=False),
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("board_id", sa.String(length=180), nullable=False),
        sa.Column("board_url", sa.String(length=2048), nullable=False),
        sa.Column("careers_url", sa.String(length=2048), nullable=False),
        sa.Column("company_website_url", sa.String(length=2048), nullable=True),
        sa.Column("country", sa.String(length=120), nullable=True),
        sa.Column("evidence_excerpt", sa.Text(), nullable=False),
        sa.Column("verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("verification_http_status", sa.Integer(), nullable=True),
        sa.Column("discovered_job_count", sa.Integer(), nullable=True),
        sa.Column("verification_note", sa.String(length=240), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider", "board_id", name="uq_board_candidate_provider_id"),
    )


def downgrade() -> None:
    op.drop_table("board_discovery_candidates")
