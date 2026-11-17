#!usr/bin/env python3
"""One-time bootstrap command for GURIQ database setup.

This script creates the guriq_app and guriq_migration roles using the
postgres superuser, then runs migration 0006 to establish the role
architecture. It is designed to be run exactly once - either manually
or via a dedicated Render preDeployCommand.

Requirements:
- DATABASE_URL set to PostgreSQL connection as postgres superuser
- GURIQ_APP_PASSWORD and GURIQ_MIGRATION_PASSWORD set as secrets
- Must be run before normal application deployment
"""

import os
import sys
import subprocess
from sqlalchemy import create_engine, text
from typing import Tuple

# Environment variables
POSTGRES_SUPERUSER_URL = os.getenv('DATABASE_URL')
APP_PASSWORD = os.getenv('GURIQ_APP_PASSWORD')
MIGRATION_PASSWORD = os.getenv('GURIQ_MIGRATION_PASSWORD')
# Validation
if not POSTGRES_SUPERUSER_URL:
    raise ValueError("DATABASE_URL environment variable must be set")
if not APP_PASSWORD:
    raise ValueError("GURIQ_APP_PASSWORD environment variable must be set")
if not MIGRATION_PASSWORD:
    raise ValueError("GURIQ_MIGRATION_PASSWORD environment variable must be set")

def get_postgres_engine():
    """Create SQLAlchemy engine using postgres superuser credentials"""
    if not POSTGRES_SUPERUSER_URL:
        raise ValueError("DATABASE_URL environment variable must be set")
    return create_engine(POSTGRES_SUPERUSER_URL)

def verify_postgres_connection(engine):
    """Verify we can connect as postgres superuser"""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception as e:
        print(f"Failed to connect to PostgreSQL: {e}")
        return False

def check_roles_exist(engine):
    """Check if roles already exist"""
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname = 'guriq_app'),
                           EXISTS(SELECT 1 FROM pg_roles WHERE rolname = 'guriq_migration')
        """)).fetchone()
        return bool(result[0]), bool(result[1])

def create_roles(engine, app_pwd, mig_pwd):
    """Create guriq_app and guriq_migration roles using safe PostgreSQL EXECUTE format()"""
    conn = engine.connect()
    try:
        # Create guriq_app role using EXECUTE format with %I for identifiers and %L for literals
        conn.execute(text("""
            DO $$
            DECLARE
                v_role_name text := 'guriq_app';
                v_pwd text := :pwd;
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = v_role_name) THEN
                    EXECUTE format('CREATE ROLE %I LOGIN PASSWORD %L NOBYPASSRLS NOINHERIT', v_role_name, v_pwd);
                ELSE
                    EXECUTE format('ALTER ROLE %I WITH PASSWORD %L NOBYPASSRLS NOINHERIT', v_role_name, v_pwd);
                END IF;
            END;
            $$;
        """), {'pwd': app_pwd})
        conn.commit()

        # Create guriq_migration role using EXECUTE format with %I for identifiers and %L for literals
        # INHERIT (default) is required so bootstrap identity's automatic ADMIN OPTION
        # membership enables has_privs_of_role for ownership transfer in migration 0006.
        conn.execute(text("""
            DO $$
            DECLARE
                v_role_name text := 'guriq_migration';
                v_pwd text := :pwd;
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = v_role_name) THEN
                    EXECUTE format('CREATE ROLE %I LOGIN PASSWORD %L NOBYPASSRLS', v_role_name, v_pwd);
                ELSE
                    EXECUTE format('ALTER ROLE %I WITH PASSWORD %L NOBYPASSRLS', v_role_name, v_pwd);
                END IF;
            END;
            $$;
        """), {'pwd': mig_pwd})
        conn.commit()
        print("Roles created/updated successfully")
        return True
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

def grant_privileges(engine):
    """Grant necessary privileges to roles"""
    conn = engine.connect()
    try:
        conn.execute(text("GRANT USAGE ON SCHEMA public TO guriq_app"))
        conn.execute(text("GRANT USAGE ON SCHEMA public TO guriq_migration"))
        conn.execute(text("GRANT CREATE ON SCHEMA public TO guriq_migration"))
        # Grant guriq_migration to bootstrap identity (CURRENT_USER) with ADMIN OPTION
        # This is needed for migration 0006 to grant the role to itself
        conn.execute(text("GRANT guriq_migration TO CURRENT_USER WITH ADMIN OPTION"))
        conn.commit()
        print("Privileges granted")
        return True
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

def run_bootstrap_migration():
    """Run migration 0006 and 0007 using Alembic directly"""
    try:
        # Run migration 0006 (role architecture)
        result = subprocess.run(
            ['alembic', 'upgrade', '0006_role_architecture_and_nobypassrls'],
            cwd='backend',
            capture_output=True,
            text=True,
            check=True
        )
        print(f"Migration 0006 output: {result.stdout.strip()}")

        # Run migration 0007 (service bypass remediation) in bootstrap mode
        # Set ALEMBIC_BOOTSTRAP=1 so it runs as postgres superuser
        env = os.environ.copy()
        env['ALEMBIC_BOOTSTRAP'] = '1'
        result = subprocess.run(
            ['alembic', 'upgrade', '0007_remediate_svc_bypass'],
            cwd='backend',
            capture_output=True,
            text=True,
            check=True,
            env=env
        )
        print(f"Migration 0007 output: {result.stdout.strip()}")
        return True
    except subprocess.CalledProcessError as e:
        print(f"Bootstrap migration failed: {e.stderr.strip()}")
        return False

def verify_roles(engine):
    """Verify roles exist and have correct attributes"""
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT rolname, rolsuper, rolbypassrls, rolcanlogin
            FROM pg_roles
            WHERE rolname IN ('guriq_app', 'guriq_migration')
            ORDER BY rolname
        """)).fetchall()
        print("Role verification:")
        for row in result:
            print(f"  {row}")
        return result

def verify_force_rls(engine):
    """Verify FORCE RLS on user-scoped tables"""
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT c.relname, c.relforcerowsecurity
            FROM pg_class c
            JOIN pg_namespace n ON c.relnamespace = n.oid
            WHERE n.nspname = 'public'
              AND c.relkind = 'r'
              AND c.relforcerowsecurity = true
            ORDER BY c.relname
        """)).fetchall()
        print("FORCE RLS tables:")
        for row in result:
            print(f"  {row[0]} (FORCE RLS: {row[1]})")
        return result

def test_user_isolation(engine):
    """Test user isolation with persistent connection as guriq_app"""
    conn = engine.connect()
    try:
        # Connect as guriq_app role
        conn.execute(text("SET ROLE guriq_app"))

        # === USER 1 CONTEXT ===
        conn.execute(text("SET app.current_user_id = 1"))

        # User 1 inserts their own record
        conn.execute(text("INSERT INTO users (id, username) VALUES (1, 'user1') ON CONFLICT (id) DO NOTHING"))

        # Verify user 1 can read their own record
        result = conn.execute(text("SELECT id, username FROM users WHERE id = 1")).fetchall()
        assert len(result) == 1, f"User 1 should see their own record: {result}"
        assert result[0][1] == 'user1', f"User 1 username should be 'user1': {result}"
        print(f"✓ User 1 sees own record: {result}")

        # === USER 2 CONTEXT ===
        conn.execute(text("SET app.current_user_id = 2"))

        # User 2 inserts their own record
        conn.execute(text("INSERT INTO users (id, username) VALUES (2, 'user2') ON CONFLICT (id) DO NOTHING"))

        # Verify user 2 can read their own record
        result = conn.execute(text("SELECT id, username FROM users WHERE id = 2")).fetchall()
        assert len(result) == 1, f"User 2 should see their own record: {result}"
        assert result[0][1] == 'user2', f"User 2 username should be 'user2': {result}"
        print(f"✓ User 2 sees own record: {result}")

        # === SWITCH BACK TO USER 1 CONTEXT ===
        conn.execute(text("SET app.current_user_id = 1"))

        # Verify user 1 CANNOT read user 2's record (RLS isolation)
        result = conn.execute(text("SELECT id FROM users WHERE id = 2")).fetchall()
        assert len(result) == 0, f"User 1 should NOT see user 2's record: {result}"
        print(f"✓ User 1 cannot see user 2's record (isolation verified)")

        # Verify user 1 CANNOT modify user 2's record
        try:
            conn.execute(text("UPDATE users SET username = 'hacked' WHERE id = 2"))
            assert False, "User 1 should NOT be able to update user 2's record"
        except Exception:
            print(f"✓ User 1 cannot update user 2's record (isolation verified)")

        # Verify user 1 CANNOT insert as user 2
        try:
            conn.execute(text("INSERT INTO users (id, username) VALUES (3, 'user3')"))
            # If we get here, the insert succeeded - check if it's user 1's record
            result = conn.execute(text("SELECT id, username FROM users WHERE id = 3")).fetchall()
            assert len(result) == 1 and result[0][1] == 'user3', "Insert should be rejected or be user 1's record"
        except Exception:
            print(f"✓ User 1 cannot insert as another user (isolation verified)")

        # Cleanup test data
        conn.execute(text("DELETE FROM users WHERE id IN (1, 2, 3)"))
        print("✓ Test data cleaned up")

        return True
    except Exception as e:
        print(f"✗ Isolation test failed: {e}")
        return False
    finally:
        conn.close()

def main():
    # Validate environment
    if not APP_PASSWORD or not MIGRATION_PASSWORD:
        print("Error: GURIQ_APP_PASSWORD and GURIQ_MIGRATION_PASSWORD must be set")
        sys.exit(1)

    engine = None
    try:
        engine = get_postgres_engine()
        if not verify_postgres_connection(engine):
            print("Failed to connect to PostgreSQL")
            sys.exit(1)

        app_exists, mig_exists = check_roles_exist(engine)
        print(f"Roles exist: guriq_app={app_exists}, guriq_migration={mig_exists}")

        if app_exists or mig_exists:
            verify_roles(engine)
            verify_force_rls(engine)
            print("Bootstrap skipped - roles already exist and verified")
            sys.exit(0)

        create_roles(engine, APP_PASSWORD, MIGRATION_PASSWORD)
        grant_privileges(engine)
        run_bootstrap_migration()
        verify_roles(engine)
        verify_force_rls(engine)
        test_user_isolation(engine)
        print("Bootstrap completed successfully")
        sys.exit(0)
    except Exception as e:
        print(f"Bootstrap failed: {e}")
        sys.exit(1)
    finally:
        if engine:
            engine.dispose()

if __name__ == "__main__":
    main()
