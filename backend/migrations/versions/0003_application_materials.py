"""Persist human-approved application answers and recruiter messages.

Revision ID: 0003_application_materials
Revises: 0002_candidate_resume_sections
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_application_materials"
down_revision: str | None = "0002_candidate_resume_sections"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "application_materials",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("material_type", sa.String(length=40), nullable=False),
        sa.Column("content", sa.JSON(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["application_id"], ["applications.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_application_materials_application_created",
        "application_materials",
        ["application_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_application_materials_application_created", table_name="application_materials")
    op.drop_table("application_materials")
