"""Add saved discovery sources and public recruiter contacts.

Revision ID: 0005_source_registry_recruiter_contacts
Revises: 0004_job_verification
"""
import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_source_registry_recruiter_contacts"
down_revision: str | None = "0004_job_verification"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "discovery_sources",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("company_name", sa.String(length=240), nullable=False),
        sa.Column("board_id", sa.String(length=180), nullable=False),
        sa.Column("country", sa.String(length=120), nullable=True),
        sa.Column("company_website_url", sa.String(length=2048), nullable=True),
        sa.Column("careers_url", sa.String(length=2048), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_sync_error", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider", "board_id", name="uq_discovery_provider_board"),
    )
    op.create_table(
        "recruiter_contacts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("contact_name", sa.String(length=160), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("contact_type", sa.String(length=60), nullable=False),
        sa.Column("confidence", sa.String(length=20), nullable=False),
        sa.Column("source_url", sa.String(length=2048), nullable=False),
        sa.Column("evidence_excerpt", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["job_postings.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id", "email", name="uq_recruiter_contact_job_email"),
    )
    op.create_index("ix_recruiter_contacts_email", "recruiter_contacts", ["email"])


def downgrade() -> None:
    op.drop_index("ix_recruiter_contacts_email", table_name="recruiter_contacts")
    op.drop_table("recruiter_contacts")
    op.drop_table("discovery_sources")
