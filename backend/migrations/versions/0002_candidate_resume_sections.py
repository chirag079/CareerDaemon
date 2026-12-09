"""Add structured resume sections to candidate profiles.

Revision ID: 0002_candidate_resume_sections
Revises: 0001_initial_schema
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_candidate_resume_sections"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "candidate_profiles",
        sa.Column("experience", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )
    op.add_column(
        "candidate_profiles",
        sa.Column("education", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )
    op.add_column(
        "candidate_profiles",
        sa.Column("projects", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )


def downgrade() -> None:
    op.drop_column("candidate_profiles", "projects")
    op.drop_column("candidate_profiles", "education")
    op.drop_column("candidate_profiles", "experience")
