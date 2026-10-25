"""Fix RLS policy empty-string cast error for all user-isolated tables

Revision ID: 0005_fix_evidence_rls_cast
Revises: 0004_enable_rls_on_evidence
Create Date: 2026-10-24

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '0005_fix_evidence_rls_cast'
down_revision = '0004_enable_rls_on_evidence'
branch_labels = None
depends_on = None


def _is_postgresql() -> bool:
    """Check if we're running against PostgreSQL."""
    context = op.get_context()
    return context.dialect.name == 'postgresql'


def upgrade() -> None:
    """Replace user isolation policies with NULLIF-safe cast and ensure service-bypass policies exist."""
    if not _is_postgresql():
        return

    # Tables with direct user_id column using user isolation policy.
    # The column name is the column used in the USING/WITH CHECK clause.
    # 'messages' and 'roadmap_phases' use subquery policies and are skipped.
    user_tables = [
        ('users', 'id'),
        ('profiles', 'user_id'),
        ('memory_nodes', 'user_id'),
        ('memory_edges', 'user_id'),
        ('memory_overlays', 'user_id'),
        ('refresh_tokens', 'user_id'),
        ('evidence', 'user_id'),
        ('missions', 'user_id'),
        ('mission_attempts', 'user_id'),
        ('reflections', 'user_id'),
        ('conversations', 'user_id'),
        ('ai_evaluations', 'user_id'),
        ('roadmaps', 'user_id'),
        ('user_stats', 'user_id'),
        ('user_progress', 'user_id'),
        ('user_achievements', 'user_id'),
        ('weekly_reviews', 'user_id'),
        ('onboarding_states', 'user_id'),
        ('token_usage', 'user_id'),
    ]

    for table, user_col in user_tables:
        # Drop and recreate user isolation policy with NULLIF-safe cast
        op.execute(f"DROP POLICY IF EXISTS rls_{table}_user_isolation ON {table}")
        op.execute(f"""
            CREATE POLICY rls_{table}_user_isolation ON {table}
            FOR ALL
            USING ({user_col} = NULLIF(current_setting('app.current_user_id', true), '')::int)
            WITH CHECK ({user_col} = NULLIF(current_setting('app.current_user_id', true), '')::int)
        """)

        # Ensure service-bypass policy exists (allows operations when context is empty string)
        op.execute(f"DROP POLICY IF EXISTS rls_{table}_service_bypass ON {table}")
        op.execute(f"""
            CREATE POLICY rls_{table}_service_bypass ON {table}
            FOR ALL
            USING (current_setting('app.current_user_id', true) = '')
            WITH CHECK (current_setting('app.current_user_id', true) = '')
        """)


def downgrade() -> None:
    """Revert to original policies with direct cast (may error on empty string)."""
    if not _is_postgresql():
        return

    user_tables = [
        ('users', 'id'),
        ('profiles', 'user_id'),
        ('memory_nodes', 'user_id'),
        ('memory_edges', 'user_id'),
        ('memory_overlays', 'user_id'),
        ('refresh_tokens', 'user_id'),
        ('evidence', 'user_id'),
        ('missions', 'user_id'),
        ('mission_attempts', 'user_id'),
        ('reflections', 'user_id'),
        ('conversations', 'user_id'),
        ('ai_evaluations', 'user_id'),
        ('roadmaps', 'user_id'),
        ('user_stats', 'user_id'),
        ('user_progress', 'user_id'),
        ('user_achievements', 'user_id'),
        ('weekly_reviews', 'user_id'),
        ('onboarding_states', 'user_id'),
        ('token_usage', 'user_id'),
    ]

    for table, user_col in user_tables:
        op.execute(f"DROP POLICY IF EXISTS rls_{table}_user_isolation ON {table}")
        op.execute(f"""
            CREATE POLICY rls_{table}_user_isolation ON {table}
            FOR ALL
            USING ({user_col} = (current_setting('app.current_user_id', true))::int)
            WITH CHECK ({user_col} = (current_setting('app.current_user_id', true))::int)
        """)

        op.execute(f"DROP POLICY IF EXISTS rls_{table}_service_bypass ON {table}")
        op.execute(f"""
            CREATE POLICY rls_{table}_service_bypass ON {table}
            FOR ALL
            USING (current_setting('app.current_user_id', true) = '')
            WITH CHECK (current_setting('app.current_user_id', true) = '')
        """)