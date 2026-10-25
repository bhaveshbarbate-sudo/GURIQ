"""Enable RLS on evidence table

Revision ID: 0004_enable_rls_on_evidence
Revises: 0003_missions_exercise_version
Create Date: 2026-10-23

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '0004_enable_rls_on_evidence'
down_revision = '589b_difficulty_provenance'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Enable RLS on evidence table if not already enabled
    op.execute("ALTER TABLE evidence ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    # Note: Disabling RLS may weaken security; only use if you intend to
    # revert the feature and accept the risk.
    op.execute("ALTER TABLE evidence DISABLE ROW LEVEL SECURITY")