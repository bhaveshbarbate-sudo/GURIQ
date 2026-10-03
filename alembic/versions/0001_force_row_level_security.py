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
    """Apply FORCE ROW LEVEL SECURITY and ensure complete policy coverage."""

    user_tables = [
        'users',
        'profiles',
        'memory_nodes',
        'memory_edges',
        'memory_overlays',
        'refresh_tokens',
        'missions',
        'mission_attempts',
        'reflections',
        'conversations',
        'messages',
        'ai_evaluations',
        'roadmaps',
        'roadmap_phases',
        'user_stats',
        'user_progress',
        'user_achievements',
        'weekly_reviews',
        'onboarding_states',
        'token_usage',
    ]

    join_based_tables = {
        'messages': ('conversations', 'conversation_id', 'user_id'),
        'roadmap_phases': ('roadmaps', 'roadmap_id', 'user_id'),
    }

    if not _is_postgresql():
        return

    # 1. Apply FORCE ROW LEVEL SECURITY to all user-scoped tables
    for table in [
        'users', 'profiles', 'memory_nodes', 'memory_edges', 'memory_overlays',
        'refresh_tokens', 'missions', 'mission_attempts', 'reflections',
        'conversations', 'messages', 'ai_evaluations', 'roadmaps',
        'roadmap_phases', 'user_stats', 'user_progress', 'user_achievements',
        'weekly_reviews', 'onboarding_states', 'token_usage'
    ]:
        op.execute(f'ALTER TABLE {table} FORCE ROW LEVEL SECURITY')

    # 2. Drop existing policies first
    for table in [
        'users', 'profiles', 'memory_nodes', 'memory_edges', 'memory_overlays',
        'refresh_tokens', 'missions', 'mission_attempts', 'reflections',
        'conversations', 'messages', 'ai_evaluations', 'roadmaps',
        'roadmap_phases', 'user_stats', 'user_progress', 'user_achievements',
        'weekly_reviews', 'onboarding_states', 'token_usage'
    ]:
        op.execute(f'DROP POLICY IF EXISTS rls_{table}_user_isolation ON {table}')
        op.execute(f'DROP POLICY IF EXISTS rls_{table}_service_bypass ON {table}')

    # 3. Create user isolation policies for standard tables
    for table in [
        'profiles', 'memory_nodes', 'memory_edges', 'memory_overlays',
        'refresh_tokens', 'missions', 'mission_attempts', 'reflections',
        'conversations', 'ai_evaluations', 'roadmaps',
        'user_stats', 'user_progress', 'user_achievements',
        'weekly_reviews', 'onboarding_states', 'token_usage'
    ]:
        op.execute(f'''
            CREATE POLICY rls_{table}_user_isolation ON {table}
            FOR ALL
            USING (user_id::int = current_setting('app.current_user_id', true)::int)
            WITH CHECK (user_id::int = current_setting('app.current_user_id', true)::int)
        ''')

    # users table - self-referential
    op.execute('''
        CREATE POLICY rls_users_user_isolation ON users
        FOR ALL
        USING (id::int = current_setting('app.current_user_id', true)::int)
        WITH CHECK (id::int = current_setting('app.current_user_id', true)::int)
    ''')

    # Join-based isolation policies
    op.execute('''
        CREATE POLICY rls_messages_user_isolation ON messages
        FOR ALL
        USING (
            EXISTS (
                SELECT 1 FROM conversations
                WHERE conversations.id = messages.conversation_id
                  AND conversations.user_id::int = current_setting('app.current_user_id', true)::int
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1 FROM conversations
                WHERE conversations.id = messages.conversation_id
                  AND conversations.user_id::int = current_setting('app.current_user_id', true)::int
            )
        )
    ''')

    op.execute('''
        CREATE POLICY rls_roadmap_phases_user_isolation ON roadmap_phases
        FOR ALL
        USING (
            EXISTS (
                SELECT 1 FROM roadmaps
                WHERE roadmaps.id = roadmap_phases.roadmap_id
                  AND roadmaps.user_id::int = current_setting('app.current_user_id', true)::int
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1 FROM roadmaps
                WHERE roadmaps.id = roadmap_phases.roadmap_id
                  AND roadmaps.user_id::int = current_setting('app.current_user_id', true)::int
            )
        )
    ''')

    # Service bypass policies
    for table in [
        'users', 'profiles', 'memory_nodes', 'memory_edges', 'memory_overlays',
        'refresh_tokens', 'missions', 'mission_attempts', 'reflections',
        'conversations', 'messages', 'ai_evaluations', 'roadmaps',
        'roadmap_phases', 'user_stats', 'user_progress', 'user_achievements',
        'weekly_reviews', 'onboarding_states', 'token_usage'
    ]:
        op.execute(f'''
            CREATE POLICY rls_{table}_service_bypass ON {table}
            FOR ALL
            USING (current_setting('app.current_user_id', true) = '')
            WITH CHECK (current_setting('app.current_user_id', true) = '')
        ''')

    # Apply FORCE ROW LEVEL SECURITY to all tables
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
    user_tables = [
        'users', 'profiles', 'memory_nodes', 'memory_edges', 'memory_overlays',
        'refresh_tokens', 'missions', 'mission_attempts', 'reflections',
        'conversations', 'messages', 'ai_evaluations', 'roadmaps',
        'roadmap_phases', 'user_stats', 'user_progress', 'user_achievements',
        'weekly_reviews', 'onboarding_states', 'token_usage'
    ]

    context = op.get_context()
    if context.dialect.name != 'postgresql':
        return

    for table in [
        'users', 'profiles', 'memory_nodes', 'memory_edges', 'memory_overlays',
        'refresh_tokens', 'missions', 'mission_attempts', 'reflections',
        'conversations', 'messages', 'ai_evaluations', 'roadmaps',
        'roadmap_phases', 'user_stats', 'user_progress', 'user_achievements',
        'weekly_reviews', 'onboarding_states', 'token_usage'
    ]:
        op.execute(f'DROP POLICY IF EXISTS rls_{table}_user_isolation ON {table}')
        op.execute(f'DROP POLICY IF EXISTS rls_{table}_service_bypass ON {table}')

    for table in [
        'users', 'profiles', 'memory_nodes', 'memory_edges', 'memory_overlays',
        'refresh_tokens', 'missions', 'mission_attempts', 'reflections',
        'conversations', 'messages', 'ai_evaluations', 'roadmaps',
        'roadmap_phases', 'user_stats', 'user_progress', 'user_achievements',
        'weekly_reviews', 'onboarding_states', 'token_usage'
    ]:
        op.execute(f'ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE {table} DISABLE ROW LEVEL SECURITY')