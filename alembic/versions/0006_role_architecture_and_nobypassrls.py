"""Create NOBYPASSRLS application and migration roles with secure provisioning.

This migration establishes the role architecture for Phase 2.5 security remediation:

1. guriq_app - Runtime application role (LOGIN, NOBYPASSRLS)
   - Has SELECT/INSERT/UPDATE/DELETE on user-scoped tables
   - Has SELECT on content tables (public read)
   - Cannot bypass RLS or access superuser-only objects

2. guriq_migration - Migration role (LOGIN, NOBYPASSRLS)
   - Has ALL PRIVILEGES on all tables/sequences/functions
   - Has CREATEDB/ALTER on schema public for DDL
   - Is set as OWNER of existing objects for DDL operations
   - Not used for runtime operations

3. FORCE RLS enabled on user-scoped tables ONLY (not global content)

Revision ID: 0006_role_arch_nobypassrls
Revises: 0005_fix_evidence_rls_cast
Create Date: 2026-10-31
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '0006_role_arch_nobypassrls'
down_revision: Union[str, Sequence[str], None] = '0005_fix_evidence_rls_cast'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _is_postgresql() -> bool:
    """Check if we're running against PostgreSQL."""
    context = op.get_context()
    return context.dialect.name == 'postgresql'


def upgrade() -> None:
    """Create NOBYPASSRLS roles, set ownership, and apply FORCE RLS to user tables only."""
    if not _is_postgresql():
        return

    import os

    # =========================================================================
    # PASSWORD PROVISIONING
    # =========================================================================
    # Passwords are NOT generated here. They must be provided via environment
    # variables at migration time. This prevents credentials from appearing in
    # migration output, logs, or version control.
    #
    # Required environment variables:
    #   GURIQ_APP_PASSWORD - password for guriq_app role
    #   GURIQ_MIGRATION_PASSWORD - password for guriq_migration role
    #
    # These should be injected by the deployment system (Render, CI/CD) and
    # never hardcoded. If not provided, migration will fail with clear error.
    # =========================================================================

    # Check for required passwords
    app_password = os.getenv("GURIQ_APP_PASSWORD")
    migration_password = os.getenv("GURIQ_MIGRATION_PASSWORD")

    if not app_password or not migration_password:
        raise RuntimeError(
            "GURIQ_APP_PASSWORD and GURIQ_MIGRATION_PASSWORD environment variables "
            "must be set before running this migration. These are injected by the "
            "deployment system and must not be hardcoded."
        )

    conn = op.get_bind()

    # =========================================================================
    # 1. Create guriq_app role (runtime, NOBYPASSRLS)
    # =========================================================================
    # Use format() with %I for identifiers and %L for password literals
    # to safely handle special characters in passwords (quotes, backslashes, etc.)
    conn.execute(sa.text("""
        DO $$
        DECLARE
            v_role_name text := 'guriq_app';
            v_password text := :password;
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = v_role_name) THEN
                EXECUTE format('ALTER ROLE %I WITH PASSWORD %L', v_role_name, v_password);
            ELSE
                EXECUTE format('CREATE ROLE %I LOGIN PASSWORD %L NOBYPASSRLS NOINHERIT', v_role_name, v_password);
            END IF;
        END;
        $$;
    """), {"password": app_password})

    # =========================================================================
    # 2. Create guriq_migration role (migrations, NOBYPASSRLS)
    # =========================================================================
    conn.execute(sa.text("""
        DO $$
        DECLARE
            v_role_name text := 'guriq_migration';
            v_password text := :password;
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = v_role_name) THEN
                EXECUTE format('ALTER ROLE %I WITH PASSWORD %L', v_role_name, v_password);
            ELSE
                EXECUTE format('CREATE ROLE %I LOGIN PASSWORD %L NOBYPASSRLS NOINHERIT', v_role_name, v_password);
            END IF;
        END;
        $$;
    """), {"password": migration_password})

    # =========================================================================
    # 3. Grant schema usage
    # =========================================================================
    conn.execute(sa.text("GRANT USAGE ON SCHEMA public TO guriq_app"))
    conn.execute(sa.text("GRANT USAGE ON SCHEMA public TO guriq_migration"))

    # =========================================================================
    # 4. Transfer ownership of all existing objects to guriq_migration
    #    This is REQUIRED for DDL operations (ALTER TABLE, CREATE INDEX, etc.)
    #    PostgreSQL requires object ownership for most DDL operations.
    # =========================================================================

    # Transfer table ownership
    tables_result = conn.execute(sa.text("""
        SELECT tablename FROM pg_tables
        WHERE schemaname = 'public'
    """))
    for row in tables_result:
        table = row[0]
        conn.execute(sa.text(f'ALTER TABLE "{table}" OWNER TO guriq_migration'))

    # Transfer sequence ownership
    seq_result = conn.execute(sa.text("""
        SELECT sequencename FROM pg_sequences
        WHERE schemaname = 'public'
    """))
    for row in seq_result:
        seq = row[0]
        conn.execute(sa.text(f'ALTER SEQUENCE "{seq}" OWNER TO guriq_migration'))

    # Transfer function ownership
    func_result = conn.execute(sa.text("""
        SELECT p.proname, oidvectortypes(p.proargtypes) as args
        FROM pg_proc p
        JOIN pg_namespace n ON p.pronamespace = n.oid
        WHERE n.nspname = 'public' AND p.prokind = 'f'
    """))
    for row in func_result:
        func_name = row[0]
        func_args = row[1] if row[1] else ''
        conn.execute(sa.text(f'ALTER FUNCTION "{func_name}"({func_args}) OWNER TO guriq_migration'))

    # =========================================================================
    # 5. Grant DDL privileges to guriq_migration
    # =========================================================================
    conn.execute(sa.text("GRANT CREATE ON SCHEMA public TO guriq_migration"))
    conn.execute(sa.text("GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO guriq_migration"))
    conn.execute(sa.text("GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO guriq_migration"))
    conn.execute(sa.text("GRANT ALL PRIVILEGES ON ALL FUNCTIONS IN SCHEMA public TO guriq_migration"))

    # Ensure future objects are accessible
    conn.execute(sa.text("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO guriq_migration"))
    conn.execute(sa.text("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO guriq_migration"))
    conn.execute(sa.text("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON FUNCTIONS TO guriq_migration"))

    # =========================================================================
    # 6. Grant CRUD to guriq_app on USER-SCOPED tables only
    # =========================================================================
    user_scoped_tables = [
        'users', 'profiles', 'memory_nodes', 'memory_edges', 'memory_overlays',
        'refresh_tokens', 'missions', 'mission_attempts', 'reflections',
        'conversations', 'messages', 'ai_evaluations', 'roadmaps',
        'roadmap_phases', 'user_stats', 'user_progress', 'user_achievements',
        'weekly_reviews', 'onboarding_states', 'token_usage', 'evidence',
    ]

    for table in user_scoped_tables:
        # Check table exists before granting
        exists = conn.execute(sa.text(f"""
            SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = '{table}'
        """)).scalar()
        if exists:
            conn.execute(sa.text(f'GRANT SELECT, INSERT, UPDATE, DELETE ON "{table}" TO guriq_app'))

    # =========================================================================
    # 7. Grant SELECT on GLOBAL CONTENT tables (read-only for runtime)
    # =========================================================================
    global_content_tables = [
        'skill_identity', 'lesson_identity', 'exercise_identity',
        'skill_version', 'lesson_version', 'exercise_version',
        'skill_publication', 'lesson_publication', 'exercise_publication',
        'topic', 'concept',
        'skill_prerequisite', 'lesson_skill', 'lesson_concept', 'exercise_skill',
    ]

    for table in global_content_tables:
        exists = conn.execute(sa.text(f"""
            SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = '{table}'
        """)).scalar()
        if exists:
            conn.execute(sa.text(f'GRANT SELECT ON "{table}" TO guriq_app'))

    # Grant USAGE on sequences for user-scoped tables (needed for INSERT)
    user_seq_result = conn.execute(sa.text("""
        SELECT sequencename FROM pg_sequences
        WHERE schemaname = 'public'
    """))
    for row in user_seq_result:
        seq = row[0]
        conn.execute(sa.text(f'GRANT USAGE ON SEQUENCE "{seq}" TO guriq_app'))

    # =========================================================================
    # 8. Apply FORCE RLS to USER-SCOPED tables ONLY
    #    Global content tables do NOT have FORCE RLS - they use service-bypass
    #    policies for write control and are publicly readable.
    # =========================================================================
    for table in user_scoped_tables:
        exists = conn.execute(sa.text(f"""
            SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = '{table}'
        """)).scalar()
        if exists:
            conn.execute(sa.text(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY'))

    print("Migration 0006 completed: roles created, ownership transferred, FORCE RLS on user tables only")


def downgrade() -> None:
    """Remove roles and revoke FORCE RLS. Safe rollback that preserves data."""
    if not _is_postgresql():
        return

    conn = op.get_bind()

    # 1. Remove FORCE RLS from user-scoped tables
    user_scoped_tables = [
        'users', 'profiles', 'memory_nodes', 'memory_edges', 'memory_overlays',
        'refresh_tokens', 'missions', 'mission_attempts', 'reflections',
        'conversations', 'messages', 'ai_evaluations', 'roadmaps',
        'roadmap_phases', 'user_stats', 'user_progress', 'user_achievements',
        'weekly_reviews', 'onboarding_states', 'token_usage', 'evidence',
    ]

    for table in user_scoped_tables:
        try:
            conn.execute(sa.text(f'ALTER TABLE "{table}" NO FORCE ROW LEVEL SECURITY'))
        except Exception:
            pass  # Ignore errors if table doesn't exist

    # 2. Revoke privileges from roles before dropping
    conn.execute(sa.text("REVOKE ALL PRIVILEGES ON SCHEMA public FROM guriq_app"))
    conn.execute(sa.text("REVOKE ALL PRIVILEGES ON SCHEMA public FROM guriq_migration"))
    conn.execute(sa.text("REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM guriq_app"))
    conn.execute(sa.text("REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM guriq_migration"))
    conn.execute(sa.text("REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM guriq_app"))
    conn.execute(sa.text("REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM guriq_migration"))
    conn.execute(sa.text("REVOKE ALL PRIVILEGES ON ALL FUNCTIONS IN SCHEMA public FROM guriq_app"))
    conn.execute(sa.text("REVOKE ALL PRIVILEGES ON ALL FUNCTIONS IN SCHEMA public FROM guriq_migration"))
    conn.execute(sa.text("REVOKE CREATE ON SCHEMA public FROM guriq_migration"))

    # 3. Transfer ownership back to current_user
    tables_result = conn.execute(sa.text("""
        SELECT tablename FROM pg_tables WHERE schemaname = 'public'
    """))
    for row in tables_result:
        table = row[0]
        try:
            conn.execute(sa.text(f'ALTER TABLE "{table}" OWNER TO CURRENT_USER'))
        except Exception:
            pass

    # 4. Drop roles (may fail if other roles depend on them)
    conn.execute(sa.text("DROP ROLE IF EXISTS guriq_app"))
    conn.execute(sa.text("DROP ROLE IF EXISTS guriq_migration"))

    print("Migration 0006 downgraded: roles dropped, ownership restored")