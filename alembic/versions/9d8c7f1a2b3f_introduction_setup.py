"""Introduction setup fields

Adds two columns to onboarding_states for the initial "introduction" flow:
- intro_completed: whether the user has finished the 5-question setup
- intro_data: JSON blob storing the raw answers (name, focus_area, goal,
  challenge, daily_time). This is the authoritative source for Nova's
  personalization before any onboarding conversation starts.

Revision ID: 9d8c7f1a2b3f
Revises: 9d8c7f1a2b3e
Create Date: 2026-09-02
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers
revision: str = "9d8c7f1a2b3f"
down_revision: Union[str, Sequence[str], None] = "9d8c7f1a2b3e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "onboarding_states",
        sa.Column(
            "intro_completed",
            sa.Boolean(),
            nullable=False,
            server_default="false",
        ),
    )
    op.add_column(
        "onboarding_states",
        sa.Column("intro_data", postgresql.JSONB(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("onboarding_states", "intro_data")
    op.drop_column("onboarding_states", "intro_completed")
