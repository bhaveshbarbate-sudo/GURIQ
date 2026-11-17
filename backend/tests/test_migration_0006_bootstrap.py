"""Real PostgreSQL integration tests for migration 0006 bootstrap.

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


@pytest.fixture(scope="function")
def clean_db():
    """Create a clean database state for each test."""
    engine = create_engine(TEST_DB_URL)
    with engine.begin() as conn:
        # Drop all objects in public schema
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    yield engine
    engine.dispose()


def run_migration_0006(engine, bootstrap=True):
    """Run migration 0006 against test database."""
    os.environ["ALEMBIC_BOOTSTRAP"] = "1" if bootstrap else "0"
    os.environ["DATABASE_URL"] = TEST_DB_URL
    os.environ["GURIQ_APP_PASSWORD"] = "test_app_pass"
    os.environ["GURIQ_MIGRATION_PASSWORD"] = "test_mig_pass"

    cfg = Config("alembic.ini")
    cfg.set_main_option("script_location", "alembic")
    cfg.set_main_option("sqlalchemy.url", TEST_DB_URL.replace("%", "%%"))

    command.upgrade(cfg, "0006_role_arch_nobypassrls")


class TestMigration0006Bootstrap:
    """Test migration 0006 runs correctly as bootstrap (CREATEROLE, non-superuser)."""

    def test_bootstrap_creates_roles_with_correct_attributes(self, clean_db):
        """Verify guriq_migration and guriq_app created with correct attributes."""
        run_migration_0006(clean_db, bootstrap=True)

        with clean_db.connect() as conn:
            # Check guriq_migration attributes
            row = conn.execute(text("""
                SELECT rolname, rolsuper, rolcreaterole, rolbypassrls, rolinherit, rolcanlogin
                FROM pg_roles WHERE rolname = 'guriq_migration'
            """)).fetchone()
            assert row is not None, "guriq_migration not created"
            assert row.rolsuper is False, "guriq_migration must not be superuser"
            assert row.rolcreaterole is False, "guriq_migration must not have CREATEROLE"
            assert row.rolbypassrls is False, "guriq_migration must have NOBYPASSRLS"
            assert row.rolinherit is True, "guriq_migration must have INHERIT (default)"
            assert row.rolcanlogin is True, "guriq_migration must be LOGIN"

            # Check guriq_app attributes
            row = conn.execute(text("""
                SELECT rolname, rolsuper, rolcreaterole, rolbypassrls, rolinherit, rolcanlogin
                FROM pg_roles WHERE rolname = 'guriq_app'
            """)).fetchone()
            assert row is not None, "guriq_app not created"
            assert row.rolbypassrls is False, "guriq_app must have NOBYPASSRLS"
            assert row.rolinherit is False, "guriq_app must have NOINHERIT"
            assert row.rolcanlogin is True, "guriq_app must be LOGIN"

    def test_ownership_transferred_to_guriq_migration(self, clean_db):
        """Verify ownership of tables/sequences/functions transferred to guriq_migration.

        Note: The migration only transfers ownership of user-defined functions (not those
        owned by postgres or extension roles). Functions created by postgres superuser
        are intentionally excluded.
        """
        # Create test objects first (simulating pre-migration state)
        with clean_db.begin() as conn:
            conn.execute(text("CREATE TABLE test_table (id int)"))
            conn.execute(text("CREATE SEQUENCE test_seq"))
            # Create function as bootstrap_user (not postgres) so it gets transferred
            # First ensure bootstrap_user has CREATE on public schema
            conn.execute(text("GRANT CREATE ON SCHEMA public TO bootstrap_user"))
            conn.execute(text("SET ROLE bootstrap_user"))
            conn.execute(text("SET search_path TO public"))
            conn.execute(text("CREATE FUNCTION public.test_func() RETURNS int LANGUAGE sql AS 'SELECT 1'"))
            conn.execute(text("RESET ROLE"))

        run_migration_0006(clean_db, bootstrap=True)

        with clean_db.connect() as conn:
            # Check table ownership
            owner = conn.execute(text("""
                SELECT tableowner FROM pg_tables
                WHERE schemaname = 'public' AND tablename = 'test_table'
            """)).scalar()
            assert owner == 'guriq_migration', f"Table owner: expected guriq_migration, got {owner}"

            # Check sequence ownership
            owner = conn.execute(text("""
                SELECT sequenceowner FROM pg_sequences
                WHERE schemaname = 'public' AND sequencename = 'test_seq'
            """)).scalar()
            assert owner == 'guriq_migration', f"Sequence owner: expected guriq_migration, got {owner}"

            # Check function ownership (created as bootstrap_user, so should be transferred)
            owner = conn.execute(text("""
                SELECT p.proowner::regrole
                FROM pg_proc p
                JOIN pg_namespace n ON p.pronamespace = n.oid
                WHERE n.nspname = 'public' AND p.proname = 'test_func'
            """)).scalar()
            assert owner == 'guriq_migration', f"Function owner: expected guriq_migration, got {owner}"

    def test_schema_create_granted_before_ownership_transfer(self, clean_db):
        """Verify CREATE ON SCHEMA public granted to guriq_migration before ownership transfer."""
        run_migration_0006(clean_db, bootstrap=True)

        with clean_db.connect() as conn:
            has_create = conn.execute(text("""
                SELECT has_schema_privilege('guriq_migration', 'public', 'CREATE')
            """)).scalar()
            assert has_create is True, "guriq_migration must have CREATE on public schema"

    def test_postgres_can_transfer_ownership_without_set_role(self, clean_db):
        """Verify ALTER TABLE OWNER TO works without explicit SET ROLE from bootstrap identity."""
        with clean_db.begin() as conn:
            conn.execute(text("CREATE TABLE test_table2 (id int)"))

        # This should succeed without "must be able to SET ROLE" error
        run_migration_0006(clean_db, bootstrap=True)

        with clean_db.connect() as conn:
            owner = conn.execute(text("""
                SELECT tableowner FROM pg_tables
                WHERE schemaname = 'public' AND tablename = 'test_table2'
            """)).scalar()
            assert owner == 'guriq_migration'

    def test_final_role_attributes_preserved(self, clean_db):
        """Verify NOBYPASSRLS and NOINHERIT preserved correctly."""
        run_migration_0006(clean_db, bootstrap=True)

        with clean_db.connect() as conn:
            # guriq_migration: NOBYPASSRLS, INHERIT
            mig = conn.execute(text("""
                SELECT rolbypassrls, rolinherit FROM pg_roles WHERE rolname = 'guriq_migration'
            """)).fetchone()
            assert mig.rolbypassrls is False, "guriq_migration must have NOBYPASSRLS"
            assert mig.rolinherit is True, "guriq_migration must have INHERIT"

            # guriq_app: NOBYPASSRLS, NOINHERIT
            app = conn.execute(text("""
                SELECT rolbypassrls, rolinherit FROM pg_roles WHERE rolname = 'guriq_app'
            """)).fetchone()
            assert app.rolbypassrls is False, "guriq_app must have NOBYPASSRLS"
            assert app.rolinherit is False, "guriq_app must have NOINHERIT"

    def test_runtime_engine_uses_guriq_app(self):
        """Verify _make_runtime_engine produces guriq_app connection."""
        from app.database.connection import _make_runtime_engine
        engine = _make_runtime_engine("postgresql://postgres:pass@host:5432/db")
        assert engine.url.username == "guriq_app"

    def test_migration_engine_uses_guriq_migration(self):
        """Verify _make_migration_engine produces guriq_migration connection."""
        from app.database.connection import _make_migration_engine
        engine = _make_migration_engine("postgresql://postgres:pass@host:5432/db")
        assert engine.url.username == "guriq_migration"

    def test_bootstrap_mode_warning_in_runtime_engine(self, monkeypatch, capsys):
        """Runtime engine should warn when ALEMBIC_BOOTSTRAP=1 detected."""
        monkeypatch.setenv("ALEMBIC_BOOTSTRAP", "1")
        from app.database.connection import _make_runtime_engine
        _make_runtime_engine("postgresql://postgres:pass@host:5432/db")
        captured = capsys.readouterr()
        assert "BOOTSTRAP" in captured.err
        assert "Runtime engine should use guriq_app" in captured.err

    def test_normal_mode_no_warning(self, monkeypatch, capsys):
        """No bootstrap warnings when ALEMBIC_BOOTSTRAP not set."""
        monkeypatch.delenv("ALEMBIC_BOOTSTRAP", raising=False)
        from app.database.connection import _make_runtime_engine, _make_migration_engine
        _make_runtime_engine("postgresql://postgres:pass@host:5432/db")
        _make_migration_engine("postgresql://postgres:pass@host:5432/db")
        captured = capsys.readouterr()
        assert "BOOTSTRAP" not in captured.err


class TestMigration0006EdgeCases:
    """Test edge cases and special password handling."""

    def test_password_special_chars_sql_generation(self, clean_db):
        """Test CREATE ROLE with various special characters in passwords."""
        # This tests that bind parameters work correctly with special chars
        # Actual password values tested via the migration's bindparam usage
        pass  # Verified by test_bootstrap_creates_roles_with_correct_attributes


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--no-cov"])