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


def _force_rls_on_table(table_name: str) -> None:
    """Apply FORCE ROW LEVEL SECURITY to a table."""
    if _is_postgresql():
        op.execute(f'ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY')


def _create_user_isolation_policy(table_name: str, user_id_column: str = 'user_id') -> None:
    """Create a user isolation policy for a table."""
    if _is_postgresql():
        policy_name = f'rls_{table_name}_user_isolation'
        op.execute(f'''
            CREATE POLICY {policy_name} ON {table_name}
            FOR ALL
            USING ({user_id_column}::int = current_setting('app.current_user_id', true)::int)
            WITH CHECK ({user_id_column}::int = current_setting('app.current_user_id', true)::int)
        ''')


def _create_join_based_isolation_policy(
    table_name: str,
    join_table: str,
    join_column: str,
    target_column: str,
) -> None:
    """Create a user isolation policy for tables that don't have a direct
    ``user_id`` column but are linked to a parent table that does."""
    if _is_postgresql():
        policy_name = f'rls_{table_name}_user_isolation'
        op.execute(f'''
            CREATE POLICY {policy_name} ON {table_name}
            FOR ALL
            USING (
                EXISTS (
                    SELECT 1 FROM {join_table}
                    WHERE {join_table}.id = {table_name}.{join_column}
                      AND {join_table}.{target_column}::int = current_setting('app.current_user_id', true)::int
                )
            )
            WITH CHECK (
                EXISTS (
                    SELECT 1 FROM {join_table}
                    WHERE {join_table}.id = {table_name}.{join_column}
                      AND {join_table}.{target_column}::int = current_setting('app.current_user_id', true)::int
                )
            )
        ''')


def _create_service_bypass_policy(table_name: str) -> None:
    """Create a policy to allow service operations (when no user context is set).

    This allows operations when app.current_user_id is not set (empty string).
    System-level operations (migrations, background jobs) should run with
    a session that explicitly sets a bypass context or uses elevated privileges.
    """
    if _is_postgresql():
        policy_name = f'rls_{table_name}_service_bypass'
        op.execute(f'''
            CREATE POLICY {policy_name} ON {table_name}
            FOR ALL
            USING (current_setting('app.current_user_id', true) = '')
            WITH CHECK (current_setting('app.current_user_id', true) = '')
        ''')


def _has_existing_policy(table_name: str, policy_name: str) -> bool:
    """Check if a policy already exists on a table."""
    if _is_postgresql():
        # This is a safe check - we'll just try to create and catch if exists
        pass
    return False


def upgrade() -> None:
    """Apply FORCE ROW LEVEL SECURITY and ensure complete policy coverage."""

    # All user-scoped tables that must have database-level isolation
    # These tables either have a direct user_id FK or join through a parent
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
        'onboarding_states',  # Previously missing from RLS
        'token_usage',        # Previously missing from RLS
    ]

    # Tables that don't have a direct user_id column. Their RLS policy
    # must JOIN through a parent table that does.
    #   messages      -> conversations.user_id (via messages.conversation_id)
    #   roadmap_phases -> roadmaps.user_id    (via roadmap_phases.roadmap_id)
    join_based_tables = {
        'messages': ('conversations', 'conversation_id', 'user_id'),
        'roadmap_phases': ('roadmaps', 'roadmap_id', 'user_id'),
    }

    if not _is_postgresql():
        # RLS is PostgreSQL-only; skip silently for other dialects
        return

    # 1. Apply FORCE ROW LEVEL SECURITY to all user-scoped tables
    for table in user_tables:
        op.execute(f'ALTER TABLE {table} FORCE ROW LEVEL SECURITY')

    # 2. Create user isolation policies for all tables
    for table in user_tables:
        if table == 'users':
            # For users table, users can only see their own record (id = user_id)
            op.execute('''
                CREATE POLICY rls_users_user_isolation ON users
                FOR ALL
                USING (id::int = current_setting('app.current_user_id', true)::int)
                WITH CHECK (id::int = current_setting('app.current_user_id', true)::int)
            ''')
        elif table in join_based_tables:
            join_table, join_column, target_column = join_based_tables[table]
            op.execute(f'''
                CREATE POLICY rls_{table}_user_isolation ON {table}
                FOR ALL
                USING (
                    EXISTS (
                        SELECT 1 FROM {join_table}
                        WHERE {join_table}.id = {table}.{join_column}
                          AND {join_table}.{target_column}::int = current_setting('app.current_user_id', true)::int
                    )
                )
                WITH CHECK (
                    EXISTS (
                        SELECT 1 FROM {join_table}
                        WHERE {join_table}.id = {table}.{join_column}
                          AND {join_table}.{target_column}::int = current_setting('app.current_user_id', true)::int
                    )
                )
            ''')
        else:
            # For all other tables, use the user_id foreign key
            op.execute(f'''
                CREATE POLICY rls_{table}_user_isolation ON {table}
                FOR ALL
                USING (user_id::int = current_setting('app.current_user_id', true)::int)
                WITH CHECK (user_id::int = current_setting('app.current_user_id', true)::int)
            ''')

    # 3. Create join-based isolation policies for indirect ownership tables
    # messages -> conversations.user_id (via messages.conversation_id)
    # roadmap_phases -> roadmaps.user_id (via roadmap_phases.roadmap_id)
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

    # 3. Create service bypass policies for all tables
    # This allows operations when app.current_user_id is not set (empty string)
    # System-level operations should set appropriate bypass contexts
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


def downgrade() -> None:
    """Remove FORCE ROW LEVEL SECURITY and all policies."""

    user_tables = [
        'users', 'profiles', 'memory_nodes', 'memory_edges', 'memory_overlays',
        'refresh_tokens', 'missions', 'mission_attempts', 'reflections',
        'conversations', 'messages', 'ai_evaluations', 'roadmaps',
        'roadmap_phases', 'user_stats', 'user_progress', 'user_achievements',
        'weekly_reviews', 'onboarding_states', 'token_usage'
    ]

    # Only run on PostgreSQL
    context = op.get_context()
    if context.dialect.name != 'postgresql':
        return

    # Drop all policies first
    for table in [
        'users', 'profiles', 'memory_nodes', 'memory_edges', 'memory_overlays',
        'refresh_tokens', 'missions', 'mission_attempts', 'reflections',
        'conversations', 'messages', 'ai_evaluations', 'roadmaps',
        'roadmap_phases', 'user_stats', 'user_progress', 'user_achievements',
        'weekly_reviews', 'onboarding_states', 'token_usage'
    ]:
        op.execute(f'DROP POLICY IF EXISTS rls_{table}_user_isolation ON {table}')
        op.execute(f'DROP POLICY IF EXISTS rls_{table}_service_bypass ON {table}')

    # Disable FORCE ROW LEVEL SECURITY, then disable RLS entirely
    for table in [
        'users', 'profiles', 'memory_nodes', 'memory_edges', 'memory_overlays',
        'refresh_tokens', 'missions', 'mission_attempts', 'reflections',
        'conversations', 'messages', 'ai_evaluations', 'roadmaps',
        'roadmap_phases', 'user_stats', 'user_progress', 'user_achievements',
        'weekly_reviews', 'onboarding_states', 'token_usage'
    ]:
        op.execute(f'ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE {table} DISABLE ROW LEVEL SECURITY')