"""Migration 0006: Establish secure role architecture with NOBYPASSRLS

Executed as a temporary bootstrap identity with CREATEROLE (not superuser).
"""

revision = '0006_role_arch_nobypassrls'
down_revision = '0005_fix_evidence_rls_cast'

import sqlalchemy as sa
from alembic import op
import os

def upgrade():
    # Use the existing connection (as bootstrap identity with CREATEROLE)
    conn = op.get_bind()

    # 1. Create guriq_app role (runtime, NOBYPASSRLS NOINHERIT)
    app_password = os.getenv('GURIQ_APP_PASSWORD')
    if not conn.execute(sa.text("SELECT 1 FROM pg_roles WHERE rolname = 'guriq_app'")).scalar():
        op.execute(sa.text(
            "CREATE ROLE guriq_app LOGIN PASSWORD :pwd NOBYPASSRLS NOINHERIT"
        ).bindparams(pwd=app_password))

    # 2. Create guriq_migration role (migrations, NOBYPASSRLS, INHERIT)
    # INHERIT (default) is required so bootstrap identity's automatic ADMIN OPTION
    # membership enables has_privs_of_role for ownership transfer.
    # NOINHERIT on guriq_app is the security boundary.
    migration_password = os.getenv('GURIQ_MIGRATION_PASSWORD')
    if not conn.execute(sa.text("SELECT 1 FROM pg_roles WHERE rolname = 'guriq_migration'")).scalar():
        op.execute(sa.text(
            "CREATE ROLE guriq_migration LOGIN PASSWORD :pwd NOBYPASSRLS"
        ).bindparams(pwd=migration_password))

    # 3. Grant CREATE on schema to guriq_migration BEFORE ownership transfer
    # Required: new owner must have CREATE on schema for ALTER TABLE OWNER TO
    op.execute("GRANT CREATE ON SCHEMA public TO guriq_migration;")

    # 4. Explicitly grant guriq_migration to bootstrap identity
    # Supabase pooled connections don't get automatic ADMIN OPTION membership
    # from CREATE ROLE the same way direct postgres connections do.
    # This makes has_privs_of_role(bootstrap_user, guriq_migration) return true.
    op.execute(sa.text("GRANT guriq_migration TO CURRENT_USER"))

    # 5. Transfer ownership of all existing objects to guriq_migration
    # Bootstrap identity now has membership in guriq_migration with INHERIT
    # on guriq_migration, so has_privs_of_role returns true.
    tables = conn.execute(sa.text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")).fetchall()
    for table in tables:
        # Safe identifier quoting
        op.execute(sa.text('ALTER TABLE "{}" OWNER TO guriq_migration'.format(table[0])))

    sequences = conn.execute(sa.text("SELECT sequencename FROM pg_sequences WHERE schemaname = 'public'")).fetchall()
    for seq in sequences:
        op.execute(sa.text('ALTER SEQUENCE "{}" OWNER TO guriq_migration'.format(seq[0])))

    # Only transfer ownership of user-defined functions (not system/extension functions)
    # Filter out functions owned by postgres, pgvector, or other extension roles
    functions = conn.execute(sa.text("""
        SELECT p.proname, pg_get_function_identity_arguments(p.oid) as args
        FROM pg_proc p
        JOIN pg_namespace n ON p.pronamespace = n.oid
        WHERE n.nspname = 'public'
          AND p.prokind = 'f'
          AND p.proowner != (SELECT oid FROM pg_roles WHERE rolname = 'postgres')
          -- Exclude functions owned by extension roles (e.g., pgvector, pg_catalog)
          AND NOT EXISTS (
              SELECT 1 FROM pg_depend d
              JOIN pg_extension e ON d.refobjid = e.oid
              WHERE d.classid = 'pg_proc'::regclass
                AND d.objid = p.oid
                AND d.deptype = 'e'
          )
    """)).fetchall()
    for func in functions:
        func_name = func[0]
        func_args = func[1] if func[1] else ''
        op.execute(sa.text('ALTER FUNCTION "{}"({}) OWNER TO guriq_migration'.format(func_name, func_args)))

    # 5. Grant DDL privileges to guriq_migration (now owner)
    op.execute("GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO guriq_migration;")
    op.execute("GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO guriq_migration;")
    op.execute("GRANT ALL PRIVILEGES ON ALL FUNCTIONS IN SCHEMA public TO guriq_migration;")

    # 6. Grant USAGE on schema to both roles
    op.execute("GRANT USAGE ON SCHEMA public TO guriq_app;")
    op.execute("GRANT USAGE ON SCHEMA public TO guriq_migration;")

    # 7. Grant USAGE on sequences to guriq_app (for nextval)
    op.execute("GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO guriq_app;")

    # 8. Grant CRUD to guriq_app on USER-SCOPED tables only
    user_scoped_tables = [
        'users', 'profiles', 'memory_nodes', 'memory_edges', 'memory_overlays',
        'refresh_tokens', 'missions', 'mission_attempts', 'reflections',
        'conversations', 'messages', 'ai_evaluations', 'roadmaps',
        'roadmap_phases', 'user_stats', 'user_progress', 'user_achievements',
        'weekly_reviews', 'onboarding_states', 'token_usage', 'evidence'
    ]
    for table in user_scoped_tables:
        if conn.execute(sa.text("SELECT EXISTS (SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = :t)"), {"t": table}).scalar():
            op.execute(sa.text('GRANT SELECT, INSERT, UPDATE, DELETE ON "{}" TO guriq_app'.format(table)))

    # 9. Grant SELECT on GLOBAL CONTENT tables
    global_content_tables = [
        'skill_identity', 'lesson_identity', 'exercise_identity',
        'skill_version', 'lesson_version', 'exercise_version',
        'skill_publication', 'lesson_publication', 'exercise_publication',
        'topic', 'concept',
        'skill_prerequisite', 'lesson_skill', 'lesson_concept', 'exercise_skill'
    ]
    for table in global_content_tables:
        if conn.execute(sa.text("SELECT EXISTS (SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = :t)"), {"t": table}).scalar():
            op.execute(sa.text('GRANT SELECT ON "{}" TO guriq_app'.format(table)))

    # 10. Apply FORCE RLS to USER-SCOPED tables ONLY
    for table in user_scoped_tables:
        if conn.execute(sa.text("SELECT EXISTS (SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = :t)"), {"t": table}).scalar():
            op.execute(sa.text('ALTER TABLE "{}" FORCE ROW LEVEL SECURITY'.format(table)))

def downgrade():
    conn = op.get_bind()
    # Remove FORCE RLS
    user_scoped_tables = [
        'users', 'profiles', 'memory_nodes', 'memory_edges', 'memory_overlays',
        'refresh_tokens', 'missions', 'mission_attempts', 'reflections',
        'conversations', 'messages', 'ai_evaluations', 'roadmaps',
        'roadmap_phases', 'user_stats', 'user_progress', 'user_achievements',
        'weekly_reviews', 'onboarding_states', 'token_usage', 'evidence'
    ]
    for table in user_scoped_tables:
        if conn.execute(sa.text("SELECT EXISTS (SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = :t)"), {"t": table}).scalar():
            op.execute(sa.text('ALTER TABLE "{}" NO FORCE ROW LEVEL SECURITY'.format(table)))

    # Revoke privileges and drop roles
    op.execute("REVOKE ALL PRIVILEGES ON SCHEMA public FROM guriq_app;")
    op.execute("REVOKE ALL PRIVILEGES ON SCHEMA public FROM guriq_migration;")
    op.execute("DROP ROLE IF EXISTS guriq_app;")
    op.execute("DROP ROLE IF EXISTS guriq_migration;")