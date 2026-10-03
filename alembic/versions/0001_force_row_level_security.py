"""Phase 0: Apply FORCE ROW LEVEL SECURITY for database-level user isolation

This migration upgrades the existing RLS setup (from 9d8c7f1a2b3e) from
ENABLE ROW LEVEL SECURITY to FORCE ROW LEVEL SECURITY, and adds RLS
protection for tables that were previously missing (onboarding_states, token_usage).

FORCE ROW LEVEL SECURITY ensures that even table owners (the app's DB role)
are subject to RLS policies, providing true database-level isolation.

Revision ID: 0001_force_rls
Revises: a1b2c3d4e5f6
Create Date: 2026-10-03

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0001_force_rls'
down_revision: Union[str, Sequence[str], None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _is_postgresql() -> bool:
    """Check if we're running against PostgreSQL."""
    context = op.get_context()
    return context.dialect.name == 'postgresql'


def upgrade() -> None:
    """Apply FORCE ROW LEVEL SECURITY to all user-scoped tables.

    This migration is designed to be idempotent and safe to run against
    an already-populated database that already has RLS policies from
    migration 9d8c7f1a2b3e. It only adds policies for NEW tables
    (onboarding_states, token_usage) that were not covered by the
    original RLS migration, and applies FORCE ROW LEVEL SECURITY
    (which is idempotent) to all tables.
    """
    context = op.get_context()
    if context.dialect.name != 'postgresql':
        return

    # 1. Apply FORCE ROW LEVEL SECURITY to all user-scoped tables
    # This is idempotent - running FORCE RLS on already-forced tables is a no-op
    for table in [
        'users', 'profiles', 'memory_nodes', 'memory_edges', 'memory_overlays',
        'refresh_tokens', 'missions', 'mission_attempts', 'reflections',
        'conversations', 'messages', 'ai_evaluations', 'roadmaps',
        'roadmap_phases', 'user_stats', 'user_progress', 'user_achievements',
        'weekly_reviews', 'onboarding_states', 'token_usage'
    ]:
        op.execute(f'ALTER TABLE {table} FORCE ROW LEVEL SECURITY')

    # 2. Only add policies for NEW tables that were NOT covered by the
    # original RLS migration (9d8c7f1a2b3e). The original migration covered:
    # users, profiles, memory_nodes, memory_edges, memory_overlays,
    # refresh_tokens, missions, mission_attempts, reflections,
    # conversations, messages, ai_evaluations, roadmaps, roadmap_phases,
    # user_stats, user_progress, user_achievements, weekly_reviews
    #
    # Tables MISSING from original RLS: onboarding_states, token_usage
    for table in ['onboarding_states', 'token_usage']:
        op.execute(f'DROP POLICY IF EXISTS rls_{table}_user_isolation ON {table}')
        op.execute(f'DROP POLICY IF EXISTS rls_{table}_service_bypass ON {table}')

        op.execute(f'''
            CREATE POLICY rls_{table}_user_isolation ON {table}
            FOR ALL
            USING (user_id::int = current_setting('app.current_user_id', true)::int)
            WITH CHECK (user_id::int = current_setting('app.current_user_id', true)::int)
        ''')

        op.execute(f'''
            CREATE POLICY rls_{table}_service_bypass ON {table}
            FOR ALL
            USING (current_setting('app.current_user_id', true) = '')
            WITH CHECK (current_setting('app.current_user_id', true) = '')
        ''')

    # 3. Apply FORCE ROW LEVEL SECURITY to all tables (idempotent)
    for table in [
        'users', 'profiles', 'memory_nodes', 'memory_edges', 'memory_overlays',
        'refresh_tokens', 'missions', 'mission_attempts', 'reflections',
        'conversations', 'messages', 'ai_evaluations', 'roadmaps',
        'roadmap_phases', 'user_stats', 'user_progress', 'user_achievements',
        'weekly_reviews', 'onboarding_states', 'token_usage'
    ]:
        op.execute(f'ALTER TABLE {table} FORCE ROW LEVEL SECURITY')


def _is_postgresql() -> bool:
    context = op.get_context()
    return context.dialect.name == 'postgresql'


def downgrade() -> None:
    """Remove FORCE ROW LEVEL SECURITY and policies for new tables only."""
    context = op.get_context()
    if context.dialect.name != 'postgresql':
        return

    # Only remove policies for the tables this migration added
    for table in ['onboarding_states', 'token_usage']:
        op.execute(f'DROP POLICY IF EXISTS rls_{table}_user_isolation ON {table}')
        op.execute(f'DROP POLICY IF EXISTS rls_{table}_service_bypass ON {table}')
        op.execute(f'ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE {table} DISABLE ROW LEVEL SECURITY')