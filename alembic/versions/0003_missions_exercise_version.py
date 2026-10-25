"""Add exercise_version_id to missions table

Revision ID: 0003_missions_exercise_version
Revises: 9d8c7f1a2b3e
Create Date: 2026-10-07

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

# revision identifiers, used by Alembic.
revision = "0003_missions_exercise_version"
down_revision = "9d8c7f1a2b3e"
branch_labels = None
depends_on = "0002_content_foundation"


def upgrade() -> None:
    # Add exercise_version_id column to missions table
    op.add_column(
        "missions",
        sa.Column(
            "exercise_version_id",
            UUID(as_uuid=True),
            sa.ForeignKey("exercise_version.id", ondelete="SET NULL"),
            nullable=True,
            index=True,
        ),
    )


def downgrade() -> None:
    # Remove exercise_version_id column from missions table
    op.drop_column("missions", "exercise_version_id")