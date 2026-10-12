"""Add difficulty provenance columns to ExerciseVersion

Revision ID: 589b_add_exercise_difficulty_provenance
Revises: 589a_add_exercise_version_difficulty
Create Date: 2026-10-11

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

# revision identifiers, used by Alembic.
revision = "589b_add_exercise_difficulty_provenance"
down_revision = "589a_add_exercise_version_difficulty"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add difficulty_explicitly_set column (Boolean, NOT NULL, DEFAULT FALSE)
    # Add difficulty_set_at column (nullable timestamp)
    with op.batch_alter_table("exercise_version") as batch_op:
        batch_op.add_column(
            sa.Column(
                "difficulty_explicitly_set",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch_op.add_column(
            sa.Column(
                "difficulty_set_at",
                sa.DateTime(),
                nullable=True,
            )
        )


def downgrade() -> None:
    # Use batch mode for dropping columns
    with op.batch_alter_table("exercise_version") as batch_op:
        batch_op.drop_column("difficulty_set_at")
        batch_op.drop_column("difficulty_explicitly_set")
