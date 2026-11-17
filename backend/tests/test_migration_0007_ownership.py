"""Real PostgreSQL integration tests for migration 0007 ownership.

These tests MUST run against a PostgreSQL instance where the test user
has CREATEROLE but NOT SUPERUSER (matching Render/Supabase bootstrap identity).

Set TEST_DATABASE_URL to a connection string for such a user.
Example: postgresql://bootstrap_user:pass@localhost:5432/test_db
"""

import os
import pytest
from alembic.config import Config
from alembic import command
from sqlalchemy import create_engine, text, inspect

# Requires a PostgreSQL user with CREATEROLE but NOT SUPERUSER
# This matches Render's postgres.tuayiqyqxvsiysivexmk role
TEST_DB_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not TEST_DB_URL,
    reason="TEST_DATABASE_URL not set. Set to a CREATEROLE (non-superuser) connection."
)


# Module-level fixture: run migrations up to 0005 once per test module
@pytest.fixture(scope="module")
def db_with_schema():
    """Create database with schema and migrations up to 0005."""
    engine = create_engine(TEST_DB_URL)
    with engine.begin() as conn:
        # Clean public schema
        conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
        # Ensure bootstrap_user owns the public schema for ownership transfer
        conn.execute(text("ALTER SCHEMA public OWNER TO bootstrap_user"))
        # Also ensure bootstrap_user has all privileges on public schema
        conn.execute(text("GRANT ALL ON SCHEMA public TO bootstrap_user"))

    # Run migrations up to 0005
    os.environ["ALEMBIC_BOOTSTRAP"] = "1"
    os.environ["DATABASE_URL"] = TEST_DB_URL
    os.environ["GURIQ_APP_PASSWORD"] = "test_app_pass"
    os.environ["GURIQ_MIGRATION_PASSWORD"] = "test_mig_pass"

    cfg = Config("alembic.ini")
    cfg.set_main_option("script_location", "alembic")
    cfg.set_main_option("sqlalchemy.url", TEST_DB_URL.replace("%", "%%"))
    command.upgrade(cfg, "0005_fix_evidence_rls_cast")

    # Transfer all table and sequence ownership to bootstrap_user
    with engine.begin() as conn:
        # Transfer table ownership
        tables = conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")).fetchall()
        for (table,) in tables:
            conn.execute(text(f'ALTER TABLE "{table}" OWNER TO bootstrap_user'))
        # Transfer sequence ownership
        sequences = conn.execute(text("SELECT sequencename FROM pg_sequences WHERE schemaname = 'public'")).fetchall()
        for (seq,) in sequences:
            conn.execute(text(f'ALTER SEQUENCE "{seq}" OWNER TO bootstrap_user'))

    yield engine
    engine.dispose()


@pytest.fixture(scope="function")
def clean_db(db_with_schema):
    """Create a clean database state for each test by dropping roles and guriq_security schema.

    Does NOT drop public schema or alembic_version - those are set up once in db_with_schema.
    Resets alembic_version to 0005 so 0006 and 0007 can run.
    """
    engine = db_with_schema
    with engine.begin() as conn:
        # Reset alembic_version to 0005 so 0006 and 0007 can run
        conn.execute(text("UPDATE alembic_version SET version_num = '0005_fix_evidence_rls_cast'"))

        # Drop guriq_security schema if exists
        conn.execute(text("DROP SCHEMA IF EXISTS guriq_security CASCADE"))

        # First transfer ownership of all tables/sequences back to bootstrap_user
        tables = conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")).fetchall()
        for (table,) in tables:
            try:
                conn.execute(text(f'ALTER TABLE "{table}" OWNER TO bootstrap_user'))
            except:
                pass
        sequences = conn.execute(text("SELECT sequencename FROM pg_sequences WHERE schemaname = 'public'")).fetchall()
        for (seq,) in sequences:
            try:
                conn.execute(text(f'ALTER SEQUENCE "{seq}" OWNER TO bootstrap_user'))
            except:
                pass

        # Revoke all privileges and drop guriq roles if they exist
        # Check if roles exist before revoking
        for role in ('guriq_app', 'guriq_migration'):
            role_exists = conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": role}).scalar()
            if role_exists:
                conn.execute(text(f"REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM {role}"))
                conn.execute(text(f"REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM {role}"))
                conn.execute(text(f"REVOKE ALL PRIVILEGES ON ALL FUNCTIONS IN SCHEMA public FROM {role}"))
                conn.execute(text(f"REVOKE ALL ON SCHEMA public FROM {role}"))
                conn.execute(text(f"REVOKE ALL ON DATABASE test_db FROM {role}"))
                conn.execute(text(f"DROP ROLE IF EXISTS {role}"))
    yield engine


def run_migration_0006_and_0007(engine, bootstrap=True):
    """Run migration 0006 then 0007 against test database."""
    os.environ["DATABASE_URL"] = TEST_DB_URL
    os.environ["GURIQ_APP_PASSWORD"] = "test_app_pass"
    os.environ["GURIQ_MIGRATION_PASSWORD"] = "test_mig_pass"

    cfg = Config("alembic.ini")
    cfg.set_main_option("script_location", "alembic")
    cfg.set_main_option("sqlalchemy.url", TEST_DB_URL.replace("%", "%%"))

    # Run 0006 first (bootstrap) - it creates roles with ADMIN OPTION
    os.environ["ALEMBIC_BOOTSTRAP"] = "1" if bootstrap else "0"
    if bootstrap:
        command.upgrade(cfg, "0006_role_arch_nobypassrls")
    # Then run 0007 - use bootstrap mode when bootstrap=True, normal mode otherwise
    os.environ["ALEMBIC_BOOTSTRAP"] = "1" if bootstrap else "0"
    command.upgrade(cfg, "0007_remediate_svc_bypass")


class TestMigration0007Ownership:
    """Test migration 0007 ownership behavior."""

    def test_migration_0007_reaches_revision_0007(self, clean_db):
        """Migration 0007 should reach revision 0007."""
        run_migration_0006_and_0007(clean_db, bootstrap=True)

        with clean_db.connect() as conn:
            revision = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            assert revision == '0007_remediate_svc_bypass', f"Expected 0007, got {revision}"

    def test_function_exists_and_owned_by_guriq_migration(self, clean_db):
        """Verify function exists and is owned by guriq_migration."""
        run_migration_0006_and_0007(clean_db, bootstrap=True)

        with clean_db.connect() as conn:
            # Verify function exists
            exists = conn.execute(text("""
                SELECT 1 FROM pg_proc p
                JOIN pg_namespace n ON p.pronamespace = n.oid
                WHERE n.nspname = 'guriq_security' AND p.proname = 'can_service_bypass'
            """)).scalar()
            assert exists == 1, "Function guriq_security.can_service_bypass does not exist"

            # Verify owner is guriq_migration
            owner = conn.execute(text("""
                SELECT p.proowner::regrole
                FROM pg_proc p
                JOIN pg_namespace n ON p.pronamespace = n.oid
                WHERE n.nspname = 'guriq_security' AND p.proname = 'can_service_bypass'
            """)).scalar()
            assert owner == 'guriq_migration', f"Function owner: expected guriq_migration, got {owner}"

    def test_function_secdef_false_security_invoker(self, clean_db):
        """Verify prosecdef = false (SECURITY INVOKER)."""
        run_migration_0006_and_0007(clean_db, bootstrap=True)

        with clean_db.connect() as conn:
            row = conn.execute(text("""
                SELECT prosecdef FROM pg_proc p
                JOIN pg_namespace n ON p.pronamespace = n.oid
                WHERE n.nspname = 'guriq_security' AND p.proname = 'can_service_bypass'
            """)).fetchone()
            assert row is not None, "Function not found"
            assert row[0] is False, f"prosecdef must be False (SECURITY INVOKER), got {row[0]}"

    def test_public_no_execute_privilege(self, clean_db):
        """Verify PUBLIC has no EXECUTE on function using pg_proc.proacl."""
        run_migration_0006_and_0007(clean_db, bootstrap=True)

        with clean_db.connect() as conn:
            # Check proacl for PUBLIC EXECUTE
            proacl = conn.execute(text("""
                SELECT proacl FROM pg_proc p
                JOIN pg_namespace n ON p.pronamespace = n.oid
                WHERE n.nspname = 'guriq_security' AND p.proname = 'can_service_bypass'
            """)).scalar()

            # If proacl is None, default privileges apply (no PUBLIC EXECUTE for functions)
            # If proacl exists, check for PUBLIC 'X' (execute) privilege
            if proacl is not None:
                for acl in proacl:
                    # Format: role=privileges/grantor
                    # e.g., "postgres=X/postgres"
                    # PUBLIC is represented as '=X/postgres'
                    if acl.startswith('=') or acl.startswith('PUBLIC='):
                        # Check for execute privilege (X)
                        assert 'X' not in acl, f"PUBLIC has EXECUTE privilege: {acl}"

    def test_guriq_app_schema_usage(self, clean_db):
        """Verify guriq_app has USAGE on guriq_security schema."""
        run_migration_0006_and_0007(clean_db, bootstrap=True)

        with clean_db.connect() as conn:
            usage = conn.execute(text("""
                SELECT has_schema_privilege('guriq_app', 'guriq_security', 'USAGE')
            """)).scalar()
            assert usage is True, "guriq_app missing USAGE on guriq_security schema"

    def test_guriq_migration_function_execute(self, clean_db):
        """Verify guriq_migration has EXECUTE on function."""
        run_migration_0006_and_0007(clean_db, bootstrap=True)

        with clean_db.connect() as conn:
            exec_priv = conn.execute(text("""
                SELECT has_function_privilege('guriq_migration',
                    'guriq_security.can_service_bypass()', 'EXECUTE')
            """)).scalar()
            assert exec_priv is True, "guriq_migration missing EXECUTE on function"

    def test_guriq_app_function_execute(self, clean_db):
        """Verify guriq_app has EXECUTE on function."""
        run_migration_0006_and_0007(clean_db, bootstrap=True)

        with clean_db.connect() as conn:
            exec_priv = conn.execute(text("""
                SELECT has_function_privilege('guriq_app',
                    'guriq_security.can_service_bypass()', 'EXECUTE')
            """)).scalar()
            assert exec_priv is True, "guriq_app missing EXECUTE on function"

    def test_no_public_execute_via_has_function_privilege(self, clean_db):
        """Verify PUBLIC has no EXECUTE on function."""
        run_migration_0006_and_0007(clean_db, bootstrap=True)

        with clean_db.connect() as conn:
            public_exec = conn.execute(text("""
                SELECT has_function_privilege('public',
                    'guriq_security.can_service_bypass()', 'EXECUTE')
            """)).scalar()
            assert public_exec is False, "PUBLIC must not have EXECUTE on function"

    def test_both_roles_retain_nobypassrls(self, clean_db):
        """Verify both roles retain NOBYPASSRLS."""
        run_migration_0006_and_0007(clean_db, bootstrap=True)

        with clean_db.connect() as conn:
            for role_name in ('guriq_migration', 'guriq_app'):
                row = conn.execute(text("""
                    SELECT rolbypassrls FROM pg_roles WHERE rolname = :role
                """), {"role": role_name}).fetchone()
                assert row is not None, f"Role {role_name} not found"
                assert row[0] is False, f"{role_name} must have NOBYPASSRLS (rolbypassrls=False)"

    def test_function_returns_correct_values(self, clean_db):
        """Verify function logic works correctly."""
        run_migration_0006_and_0007(clean_db, bootstrap=True)

        with clean_db.connect() as conn:
            # As guriq_migration (simulate with SET ROLE)
            conn.execute(text("SET ROLE guriq_migration"))
            result = conn.execute(text("SELECT guriq_security.can_service_bypass()")).scalar()
            assert result is True, "Function must return TRUE for guriq_migration"
            conn.execute(text("RESET ROLE"))

            # As guriq_app (simulate with SET ROLE)
            conn.execute(text("SET ROLE guriq_app"))
            result = conn.execute(text("SELECT guriq_security.can_service_bypass()")).scalar()
            assert result is False, "Function must return FALSE for guriq_app"
            conn.execute(text("RESET ROLE"))

    def test_existing_policies_updated(self, clean_db):
        """Verify existing service-bypass policies are updated."""
        run_migration_0006_and_0007(clean_db, bootstrap=True)

        with clean_db.connect() as conn:
            # Check that policies reference guriq_security.can_service_bypass
            policies = conn.execute(text("""
                SELECT polname, polcmd, pg_get_expr(polqual, polrelid) as qual
                FROM pg_policy
                WHERE polname LIKE '%service_bypass%'
            """)).fetchall()

            for pol in policies:
                qual = pol[2] if pol[2] else ''
                assert 'guriq_security.can_service_bypass' in qual, \
                    f"Policy {pol[0]} does not reference guriq_security.can_service_bypass: {qual}"

    def test_no_new_public_execute_in_proacl(self, clean_db):
        """Verify no PUBLIC EXECUTE in pg_proc.proacl."""
        run_migration_0006_and_0007(clean_db, bootstrap=True)

        with clean_db.connect() as conn:
            proacl = conn.execute(text("""
                SELECT proacl FROM pg_proc p
                JOIN pg_namespace n ON p.pronamespace = n.oid
                WHERE n.nspname = 'guriq_security' AND p.proname = 'can_service_bypass'
            """)).scalar()

            if proacl:
                for acl in proacl:
                    # Check for PUBLIC with execute
                    if '=' in acl and 'X' in acl.split('=')[1].split('/')[0]:
                        assert False, f"PUBLIC has EXECUTE in proacl: {acl}"


class TestMigration0007WithPreexistingSchema:
    """Test migration 0007 with pre-existing postgres-owned schema."""

    @pytest.fixture(scope="function")
    def db_with_postgres_schema(self, clean_db):
        """Create database with guriq_security schema owned by postgres."""
        # First ensure roles exist
        os.environ["ALEMBIC_BOOTSTRAP"] = "1"
        os.environ["DATABASE_URL"] = TEST_DB_URL
        os.environ["GURIQ_APP_PASSWORD"] = "test_app_pass"
        os.environ["GURIQ_MIGRATION_PASSWORD"] = "test_mig_pass"

        cfg = Config("alembic.ini")
        cfg.set_main_option("script_location", "alembic")
        cfg.set_main_option("sqlalchemy.url", TEST_DB_URL.replace("%", "%%"))

        # Run 0006 to create roles
        command.upgrade(cfg, "0006_role_arch_nobypassrls")

        # Now create the postgres-owned schema
        with clean_db.begin() as conn:
            # Simulate bootstrap creating schema as postgres
            conn.execute(text("CREATE SCHEMA guriq_security AUTHORIZATION postgres"))
            # Grant minimal USAGE to guriq_migration
            conn.execute(text("GRANT USAGE ON SCHEMA guriq_security TO guriq_migration"))
        yield clean_db

    def test_migration_succeeds_with_postgres_owned_schema(self, db_with_postgres_schema):
        """Migration 0007 should succeed even if guriq_security owned by postgres."""
        run_migration_0006_and_0007(db_with_postgres_schema, bootstrap=True)

        with db_with_postgres_schema.connect() as conn:
            # Verify function exists and is owned by guriq_migration
            owner = conn.execute(text("""
                SELECT p.proowner::regrole
                FROM pg_proc p
                JOIN pg_namespace n ON p.pronamespace = n.oid
                WHERE n.nspname = 'guriq_security' AND p.proname = 'can_service_bypass'
            """)).scalar()
            assert owner == 'guriq_migration', f"Function owner: expected guriq_migration, got {owner}"

    def test_function_security_invoker_preserved_with_postgres_schema(self, db_with_postgres_schema):
        """Verify SECURITY INVOKER property preserved with pre-existing schema."""
        run_migration_0006_and_0007(db_with_postgres_schema, bootstrap=True)

        with db_with_postgres_schema.connect() as conn:
            row = conn.execute(text("""
                SELECT prosecdef FROM pg_proc p
                JOIN pg_namespace n ON p.pronamespace = n.oid
                WHERE n.nspname = 'guriq_security' AND p.proname = 'can_service_bypass'
            """)).fetchone()
            assert row is not None, "Function not found"
            assert row[0] is False, f"prosecdef must be False (SECURITY INVOKER), got {row[0]}"

    def test_function_returns_correct_values_with_postgres_schema(self, db_with_postgres_schema):
        """Verify function logic works correctly with pre-existing schema."""
        run_migration_0006_and_0007(db_with_postgres_schema, bootstrap=True)

        with db_with_postgres_schema.connect() as conn:
            # As guriq_migration
            conn.execute(text("SET ROLE guriq_migration"))
            result = conn.execute(text("SELECT guriq_security.can_service_bypass()")).scalar()
            assert result is True, "Function must return TRUE for guriq_migration"
            conn.execute(text("RESET ROLE"))

            # As guriq_app
            conn.execute(text("SET ROLE guriq_app"))
            result = conn.execute(text("SELECT guriq_security.can_service_bypass()")).scalar()
            assert result is False, "Function must return FALSE for guriq_app"
            conn.execute(text("RESET ROLE"))


class TestMigration0007WithoutSchema:
    """Test migration 0007 with no pre-existing schema."""

    @pytest.fixture(scope="function")
    def clean_db_no_schema(self, clean_db):
        """Ensure no guriq_security schema exists."""
        with clean_db.begin() as conn:
            conn.execute(text("DROP SCHEMA IF EXISTS guriq_security CASCADE"))
        yield clean_db

    def test_migration_succeeds_without_schema(self, clean_db_no_schema):
        """Migration 0007 should succeed when schema doesn't exist."""
        run_migration_0006_and_0007(clean_db_no_schema, bootstrap=True)

        with clean_db_no_schema.connect() as conn:
            # Verify schema was created
            schema_exists = conn.execute(text("""
                SELECT 1 FROM pg_namespace WHERE nspname = 'guriq_security'
            """)).scalar()
            assert schema_exists == 1, "Schema guriq_security not created"

            # Verify function exists and is owned by guriq_migration
            owner = conn.execute(text("""
                SELECT p.proowner::regrole
                FROM pg_proc p
                JOIN pg_namespace n ON p.pronamespace = n.oid
                WHERE n.nspname = 'guriq_security' AND p.proname = 'can_service_bypass'
            """)).scalar()
            assert owner == 'guriq_migration', f"Function owner: {owner}"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--no-cov"])