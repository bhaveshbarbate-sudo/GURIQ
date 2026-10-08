"""merge_heads

Revision ID: 1690057ef9c5
Revises: 0002_content_foundation, 0003_missions_exercise_version
Create Date: 2026-10-08 09:23:52.109714

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1690057ef9c5'
down_revision: Union[str, Sequence[str], None] = ('0002_content_foundation', '0003_missions_exercise_version')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
