"""Phase 2.9d-C: Add Row Level Security (RLS) for user data isolation

Revision ID: 9d8c7f1a2b3e
Revises: 8a7c1d5e001
Create Date: 2026-08-26 04:00:00.000000

Note: down_revision was corrected from f56a9d347469 to 8a7c1d5e001 (the
actual alembic head at the time RLS was added) so that ``alembic upgrade
head`` reaches the RLS migration in a single linear chain.

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '9d8c7f1a2b3e'
down_revision: Union[str, Sequence[str], None] = '8a7c1d5e001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _is_postgresql() -> bool:
    """Check if we're running against PostgreSQL."""
    from alembic import context
    return context.get_context().dialect.name == 'postgresql'


def _enable_rls_on_table(table_name: str) -> None:
    """Enable Row Level Security on a table."""
    if _is_postgresql():
        op.execute(f'ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY')


def _create_user_isolation_policy(table_name: str, user_id_column: str = 'user_id') -> None:
    """Create a user isolation policy for a table."""
    if _is_postgresql():
        policy_name = f'rls_{table_name}_user_isolation'
        op.execute(f'''
            CREATE POLICY {policy_name} ON {table_name}
            FOR ALL
            USING (current_setting('app.current_user_id', true)::int = {user_id_column})
            WITH CHECK (current_setting('app.current_user_id', true)::int = {user_id_column})
        ''')


def _create_join_based_isolation_policy(
    table_name: str,
    join_table: str,
    join_column: str,
    target_column: str,
) -> None:
    """Create a user isolation policy for tables that don't have a direct
    ``user_id`` column but are linked to a parent table that does (e.g.
    ``messages`` -> ``conversations.user_id`` via ``conversation_id``,
    ``roadmap_phases`` -> ``roadmaps.user_id`` via ``roadmap_id``).
    """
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
    """Create a policy to allow service operations (when no user context is set)."""
    if _is_postgresql():
        policy_name = f'rls_{table_name}_service_bypass'
        # This allows operations when app.current_user_id is not set (empty string)
        # Service operations should set appropriate bypass contexts or run with elevated privileges
        op.execute(f'''
            CREATE POLICY {policy_name} ON {table_name}
            FOR ALL
            USING (current_setting('app.current_user_id', true) = '')
            WITH CHECK (current_setting('app.current_user_id', true) = '')
        ''')


def upgrade() -> None:
    """Enable RLS and create user isolation policies."""
    # List of all tables that need RLS protection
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
        'weekly_reviews'
    ]

    # Enable RLS on all user-specific tables
    for table in user_tables:
        _enable_rls_on_table(table)

    # Tables that don't have a direct user_id column. Their RLS policy
    # must JOIN through a parent table that does.
    #   messages      -> conversations.user_id (via messages.conversation_id)
    #   roadmap_phases -> roadmaps.user_id    (via roadmap_phases.roadmap_id)
    join_based_tables = {
        'messages': ('conversations', 'conversation_id', 'user_id'),
        'roadmap_phases': ('roadmaps', 'roadmap_id', 'user_id'),
    }

    # Create user isolation policies for all tables
    # Special handling for users table (self-referential) and the two
    # join-based tables (no direct user_id column).
    for table in user_tables:
        if table == 'users':
            # For users table, users can only see their own record
            _create_user_isolation_policy(table, 'id')
        elif table in join_based_tables:
            join_table, join_column, target_column = join_based_tables[table]
            _create_join_based_isolation_policy(
                table, join_table, join_column, target_column
            )
        else:
            # For all other tables, use the user_id foreign key
            _create_user_isolation_policy(table, 'user_id')


def downgrade() -> None:
    """Disable RLS and remove policies."""
    # List of all tables that had RLS applied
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
        'weekly_reviews'
    ]

    # Drop all policies first
    for table in user_tables:
        if _is_postgresql():
            # Drop user isolation policy
            if table == 'users':
                op.execute(f'DROP POLICY IF EXISTS rls_{table}_user_isolation ON {table}')
            else:
                op.execute(f'DROP POLICY IF EXISTS rls_{table}_user_isolation ON {table}')
            # Drop service bypass policy
            op.execute(f'DROP POLICY IF EXISTS rls_{table}_service_bypass ON {table}')

    # Disable RLS on all tables
    for table in user_tables:
        if _is_postgresql():
            op.execute(f'ALTER TABLE {table} DISABLE ROW LEVEL SECURITY')