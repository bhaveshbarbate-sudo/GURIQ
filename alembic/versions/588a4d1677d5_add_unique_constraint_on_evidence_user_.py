"""Add unique constraint on Evidence(user_id, exercise_version_id)

Revision ID: 588a4d1677d5
Revises: 1690057ef9c5
Create Date: 2026-10-08 23:40:38.105033

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '588a4d1677d5'
down_revision: Union[str, Sequence[str], None] = '1690057ef9c5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Add unique constraint on Evidence(user_id, exercise_version_id)
    op.create_unique_constraint('uq_evidence_user_version', 'evidence', ['user_id', 'exercise_version_id'])


def downgrade() -> None:
    """Downgrade schema."""
    # Remove unique constraint on Evidence(user_id, exercise_version_id)
    op.drop_constraint('uq_evidence_user_version', 'evidence', type_='unique')
