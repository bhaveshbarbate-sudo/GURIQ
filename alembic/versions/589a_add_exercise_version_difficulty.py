"""Add difficulty column to ExerciseVersion

Revision ID: 589a_add_exercise_version_difficulty
Revises: 588a4d1677d5
Create Date: 2026-10-11

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

# revision identifiers, used by Alembic.
revision = "589a_add_exercise_version_difficulty"
down_revision = "588a4d1677d5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add difficulty column to exercise_version table
    # Use batch mode for SQLite compatibility (supports CHECK constraints)
    with op.batch_alter_table("exercise_version") as batch_op:
        batch_op.add_column(
            sa.Column(
                "difficulty",
                sa.String(32),
                nullable=False,
                server_default="beginner",
            )
        )
        # CHECK constraint for valid difficulty values
        batch_op.create_check_constraint(
            "ck_exercise_version_difficulty",
            "difficulty IN ('beginner', 'intermediate', 'advanced')",
        )

    # Add index for query performance (outside batch for index)
    op.create_index(
        "ix_exercise_version_difficulty",
        "exercise_version",
        ["difficulty"],
    )


def downgrade() -> None:
    # Drop index
    op.drop_index("ix_exercise_version_difficulty", table_name="exercise_version")

    # Use batch mode for dropping CHECK constraint and column
    with op.batch_alter_table("exercise_version") as batch_op:
        batch_op.drop_constraint("ck_exercise_version_difficulty", type_="check")
        batch_op.drop_column("difficulty")