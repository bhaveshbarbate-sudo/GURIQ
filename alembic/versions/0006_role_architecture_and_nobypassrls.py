"""Migration 0006: Establish secure role architecture with NOBYPASSRLS

Executed as a temporary superuser (bootstrap)
"""

revision = '0006_role_arch_nobypassrls'
down_revision = '0005_fix_evidence_rls_cast'

import sqlalchemy as sa
from alembic import op
import os

def upgrade():
    # Use the existing connection (as superuser for initial migration)
    conn = op.get_bind()

    # 1. Create guriq_app role (runtime, NOBYPASSRLS)
    # Only create if it doesn't exist - don't try to alter (requires CREATEROLE/ADMIN OPTION)
    app_password = os.getenv('GURIQ_APP_PASSWORD')
    op.execute(sa.text("""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'guriq_app') THEN
                CREATE ROLE guriq_app LOGIN PASSWORD :app_password NOBYPASSRLS NOINHERIT;
            END IF;
        END;
        $$;
    """).bindparams(app_password=app_password))

    # 2. Create guriq_migration role (migrations, NOBYPASSRLS)
    migration_password = os.getenv('GURIQ_MIGRATION_PASSWORD')
    op.execute(sa.text("""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'guriq_migration') THEN
                CREATE ROLE guriq_migration LOGIN PASSWORD :migration_password NOBYPASSRLS NOINHERIT;
            END IF;
        END;
        $$;
    """).bindparams(migration_password=migration_password))

    # 3. Grant schema usage to both roles
    op.execute("GRANT USAGE ON SCHEMA public TO guriq_app;")
    op.execute("GRANT USAGE ON SCHEMA public TO guriq_migration;")

    # 4. Transfer ownership of all existing objects to guriq_migration
    # (Executed as superuser; no SET ROLE needed)
    tables = conn.execute(sa.text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")).fetchall()
    for table in tables:
        op.execute(f"ALTER TABLE {table[0]} OWNER TO guriq_migration;")

    sequences = conn.execute(sa.text("SELECT sequencename FROM pg_sequences WHERE schemaname = 'public'")).fetchall()
    for seq in sequences:
        op.execute(f"ALTER SEQUENCE {seq[0]} OWNER TO guriq_migration;")

    # Only transfer ownership of user-defined functions (not system functions)
    # Filter out functions owned by postgres or system schemas
    functions = conn.execute(sa.text("""
        SELECT p.proname, pg_get_function_identity_arguments(p.oid) as args
        FROM pg_proc p
        JOIN pg_namespace n ON p.pronamespace = n.oid
        WHERE n.nspname = 'public'
          AND p.prokind = 'f'
          AND p.proowner != (SELECT oid FROM pg_roles WHERE rolname = 'postgres')
    """)).fetchall()
    for func in functions:
        func_name = func[0]
        func_args = func[1] if func[1] else ''
        op.execute(f"ALTER FUNCTION {func_name}({func_args}) OWNER TO guriq_migration;")

    # 5. Grant DDL privileges to guriq_migration
    op.execute("GRANT CREATE ON SCHEMA public TO guriq_migration;")
    op.execute("GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO guriq_migration;")
    # Grant ALL SEQUENCES instead of USAGE - USAGE doesn't allow guriq_app to use nextval()
    op.execute("GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO guriq_migration;")
    op.execute("GRANT ALL PRIVILEGES ON ALL FUNCTIONS IN SCHEMA public TO guriq_migration;")
    # Also grant USAGE on sequences to guriq_app
    op.execute("GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO guriq_app;")

    # 6. Grant CRUD to guriq_app on USER-SCOPED tables only
    user_scoped_tables = [
        'users', 'profiles', 'memory_nodes', 'memory_edges', 'memory_overlays',
        'refresh_tokens', 'missions', 'mission_attempts', 'reflections',
        'conversations', 'messages', 'ai_evaluations', 'roadmaps',
        'roadmap_phases', 'user_stats', 'user_progress', 'user_achievements',
        'weekly_reviews', 'onboarding_states', 'token_usage', 'evidence'
    ]
    for table in user_scoped_tables:
        if conn.execute(sa.text(f"SELECT EXISTS (SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = '{table}');")).scalar():
            op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO guriq_app;")

    # 7. Grant SELECT on GLOBAL CONTENT tables
    global_content_tables = [
        'skill_identity', 'lesson_identity', 'exercise_identity',
        'skill_version', 'lesson_version', 'exercise_version',
        'skill_publication', 'lesson_publication', 'exercise_publication',
        'topic', 'concept',
        'skill_prerequisite', 'lesson_skill', 'lesson_concept', 'exercise_skill'
    ]
    for table in global_content_tables:
        if conn.execute(sa.text(f"SELECT EXISTS (SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = '{table}');")).scalar():
            op.execute(f"GRANT SELECT ON {table} TO guriq_app;")

    # 8. Apply FORCE RLS to USER-SCOPED tables ONLY
    for table in user_scoped_tables:
        if conn.execute(sa.text(f"SELECT EXISTS (SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = '{table}');")).scalar():
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")

def downgrade():
    # Downgrade is destructive; implement with caution
    conn = op.get_bind()
    # Remove FORCE RLS
    for table in user_scoped_tables:
        if conn.execute(sa.text(f"SELECT EXISTS (SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = '{table}');")).scalar():
            op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;")
    # Revoke privileges and drop roles (as superuser)
    op.execute("REVOKE ALL PRIVILEGES ON SCHEMA public FROM guriq_app;")
    op.execute("REVOKE ALL PRIVILEGES ON SCHEMA public FROM guriq_migration;")
    op.execute("DROP ROLE IF EXISTS guriq_app;")
    op.execute("DROP ROLE IF EXISTS guriq_migration;")