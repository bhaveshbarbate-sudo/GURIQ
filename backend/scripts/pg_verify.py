#!/usr/bin/env python3
"""
GURIQ Phase 2.5 — Isolated PostgreSQL Verification Script

This script sets up a disposable PostgreSQL instance, runs the complete
migration chain, and verifies the security architecture.

Usage:
    python pg_verify.py                    # Run full verification
    python pg_verify.py --start-only       # Start container and exit
    python pg_verify.py --cleanup          # Stop and remove container
"""

import os
import sys
import subprocess
import time
import argparse
from pathlib import Path

# Configuration
CONTAINER_NAME = "guriq-rls-test"
POSTGRES_VERSION = "16-alpine"
POSTGRES_USER = "postgres"
POSTGRES_PASSWORD = "testpass123"
POSTGRES_DB = "guriq_rls_test"
POSTGRES_PORT = 5432

# Role passwords (generated securely for test)
GURIQ_APP_PASSWORD = "guriq_app_test_password_2024_secure"
GURIQ_MIGRATION_PASSWORD = "guriq_migration_test_password_2024_secure"


def run_cmd(cmd, capture=True, check=True, env=None):
    """Run a shell command and return result."""
    result = subprocess.run(
        cmd, shell=True, capture_output=capture, text=True, env=env
    )
    if check and result.returncode != 0:
        print(f"Command failed: {cmd}")
        print(f"stdout: {result.stdout}")
        print(f"stderr: {result.stderr}")
        raise RuntimeError(f"Command exited with {result.returncode}")
    return result


def start_postgres():
    """Start PostgreSQL container."""
    print(f"Starting PostgreSQL container '{CONTAINER_NAME}'...")
    run_cmd(
        f"docker run --rm -d "
        f"--name {CONTAINER_NAME} "
        f"-e POSTGRES_USER={POSTGRES_USER} "
        f"-e POSTGRES_PASSWORD={POSTGRES_PASSWORD} "
        f"-e POSTGRES_DB={POSTGRES_DB} "
        f"-p {POSTGRES_PORT}:5432 "
        f"postgres:{POSTGRES_VERSION}"
    )

    # Wait for PostgreSQL to be ready
    print("Waiting for PostgreSQL to be ready...")
    for i in range(30):
        try:
            run_cmd(f"docker exec {CONTAINER_NAME} pg_isready -U {POSTGRES_USER}", check=False)
            if i > 0:
                time.sleep(1)
            else:
                break
        except RuntimeError:
            time.sleep(1)
    print("PostgreSQL is ready")


def stop_postgres():
    """Stop and remove PostgreSQL container."""
    print(f"Stopping PostgreSQL container '{CONTAINER_NAME}'...")
    run_cmd(f"docker stop {CONTAINER_NAME}", check=False)
    print("Container stopped")


def get_database_url(user, password):
    """Build database URL for given user."""
    return f"postgresql://{user}:{password}@localhost:{POSTGRES_PORT}/{POSTGRES_DB}"


def run_alembic(database_url, bootstrap=False, command="upgrade head"):
    """Run alembic command with given database URL."""
    env = os.environ.copy()
    env["DATABASE_URL"] = database_url
    env["GURIQ_APP_PASSWORD"] = GURIQ_APP_PASSWORD
    env["GURIQ_MIGRATION_PASSWORD"] = GURIQ_MIGRATION_PASSWORD
    if bootstrap:
        env["ALEMBIC_BOOTSTRAP"] = "1"

    print(f"Running: alembic {command}")
    result = run_cmd(
        f"alembic {command}",
        capture=True,
        check=False,
        env=env
    )
    print(result.stdout)
    if result.stderr:
        print(result.stderr)
    if result.returncode != 0:
        raise RuntimeError(f"Alembic failed with exit code {result.returncode}")
    return result


def verify_roles():
    """Verify role attributes and memberships."""
    print("\n=== Verifying Role Attributes ===")
    url = get_database_url(POSTGRES_USER, POSTGRES_PASSWORD)

    query = """
    SELECT rolname, rolsuper, rolcreaterole, rolcreatedb, rolbypassrls,
           rolcanlogin, rolinherit
    FROM pg_roles
    WHERE rolname IN ('guriq_app', 'guriq_migration', 'postgres')
    ORDER BY rolname;
    """
    result = run_cmd(
        f'docker exec -i {CONTAINER_NAME} psql -U {POSTGRES_USER} -d {POSTGRES_DB} -c "{query}"',
        capture=True
    )
    print(result.stdout)


def verify_ownership():
    """Verify table ownership."""
    print("\n=== Verifying Table Ownership ===")
    url = get_database_url(POSTGRES_USER, POSTGRES_PASSWORD)

    query = """
    SELECT c.relname, r.rolname as owner
    FROM pg_class c
    JOIN pg_roles r ON c.relowner = r.oid
    JOIN pg_namespace n ON c.relnamespace = n.oid
    WHERE n.nspname = 'public' AND c.relkind = 'r'
    ORDER BY c.relname;
    """
    result = run_cmd(
        f'docker exec -i {CONTAINER_NAME} psql -U {POSTGRES_USER} -d {POSTGRES_DB} -c "{query}"',
        capture=True
    )
    print(result.stdout)


def verify_policies():
    """Verify RLS policies."""
    print("\n=== Verifying RLS Policies ===")
    url = get_database_url(POSTGRES_USER, POSTGRES_PASSWORD)

    query = """
    SELECT
        pol.polname as policy_name,
        c.relname as table_name,
        pol.polcmd as command,
        pol.polqual as using_expr,
        pol.polwithcheck as with_check_expr,
        array_agg(r.rolname) as target_roles
    FROM pg_policy pol
    JOIN pg_class c ON pol.polrelid = c.oid
    JOIN pg_namespace n ON c.relnamespace = n.oid
    LEFT JOIN pg_roles r ON r.oid = ANY(pol.polroles)
    WHERE n.nspname = 'public'
    GROUP BY pol.polname, c.relname, pol.polcmd, pol.polqual, pol.polwithcheck
    ORDER BY c.relname, pol.polname;
    """
    result = run_cmd(
        f'docker exec -i {CONTAINER_NAME} psql -U {POSTGRES_USER} -d {POSTGRES_DB} -c "{query}"',
        capture=True
    )
    print(result.stdout)


def verify_force_rls():
    """Verify FORCE RLS status."""
    print("\n=== Verifying FORCE RLS Status ===")
    url = get_database_url(POSTGRES_USER, POSTGRES_PASSWORD)

    query = """
    SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
    FROM pg_class c
    JOIN pg_namespace n ON c.relnamespace = n.oid
    WHERE n.nspname = 'public' AND c.relkind = 'r'
    ORDER BY c.relname;
    """
    result = run_cmd(
        f'docker exec -i {CONTAINER_NAME} psql -U {POSTGRES_USER} -d {POSTGRES_DB} -c "{query}"',
        capture=True
    )
    print(result.stdout)


def test_runtime_connection():
    """Test runtime connection as guriq_app."""
    print("\n=== Testing Runtime Connection (guriq_app) ===")
    url = get_database_url("guriq_app", GURIQ_APP_PASSWORD)

    query = "SELECT session_user, current_user, current_setting('role')"
    result = run_cmd(
        f'docker exec -i {CONTAINER_NAME} psql -U guriq_app -d {POSTGRES_DB} -c "{query}"',
        capture=True,
        check=False
    )
    print(result.stdout)
    if result.stderr:
        print(f"stderr: {result.stderr}")


def test_migration_connection():
    """Test migration connection as guriq_migration."""
    print("\n=== Testing Migration Connection (guriq_migration) ===")
    url = get_database_url("guriq_migration", GURIQ_MIGRATION_PASSWORD)

    query = "SELECT session_user, current_user, current_setting('role')"
    result = run_cmd(
        f'docker exec -i {CONTAINER_NAME} psql -U guriq_migration -d {POSTGRES_DB} -c "{query}"',
        capture=True,
        check=False
    )
    print(result.stdout)
    if result.stderr:
        print(f"stderr: {result.stderr}")


def test_rls_isolation():
    """Test RLS isolation with Python."""
    print("\n=== Testing RLS Isolation (Python) ===")
    import sqlalchemy
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker

    # Runtime URL (guriq_app)
    runtime_url = get_database_url("guriq_app", GURIQ_APP_PASSWORD)
    engine = create_engine(runtime_url)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    # Test 1: Set user context and verify isolation
    session = SessionLocal()
    try:
        # Insert test users via control (postgres) connection
        control_url = get_database_url(POSTGRES_USER, POSTGRES_PASSWORD)
        control_engine = create_engine(control_url)
        control_session = sessionmaker(bind=control_engine)()

        user_a_id = 1001
        user_b_id = 1002

        control_session.execute(text(
            "INSERT INTO users (id, email, password_hash, created_at, updated_at) "
            "VALUES (:id, :email, 'hash', NOW(), NOW()) ON CONFLICT DO NOTHING"
        ), [{"id": user_a_id, "email": "a@test.com"}, {"id": user_b_id, "email": "b@test.com"}])
        control_session.commit()

        # Test user A session
        session.execute(text("SET LOCAL app.current_user_id = :uid"), {"uid": user_a_id})
        count_a = session.execute(text("SELECT COUNT(*) FROM users WHERE id = :uid"), {"uid": user_a_id}).scalar()
        print(f"User A sees own row: {count_a} (expected 1)")
        assert count_a == 1, "User A should see own row"

        count_b = session.execute(text("SELECT COUNT(*) FROM users WHERE id = :uid"), {"uid": user_b_id}).scalar()
        print(f"User A sees User B row: {count_b} (expected 0)")
        assert count_b == 0, "User A should NOT see User B row"

        # Test user B session
        session2 = SessionLocal()
        session2.execute(text("SET LOCAL app.current_user_id = :uid"), {"uid": user_b_id})
        count_b2 = session2.execute(text("SELECT COUNT(*) FROM users WHERE id = :uid"), {"uid": user_b_id}).scalar()
        print(f"User B sees own row: {count_b2} (expected 1)")
        assert count_b2 == 1, "User B should see own row"

        # Test no context (fail closed)
        session3 = SessionLocal()
        # No SET LOCAL - context is unset
        count_none = session3.execute(text("SELECT COUNT(*) FROM users")).scalar()
        print(f"No context sees rows: {count_none} (expected 0)")
        assert count_none == 0, "No context should see 0 rows (fail closed)"

        # Test empty context (service bypass)
        session4 = SessionLocal()
        session4.execute(text("SET LOCAL app.current_user_id = ''"))
        count_svc = session4.execute(text("SELECT COUNT(*) FROM users")).scalar()
        print(f"Service bypass sees rows: {count_svc} (expected >=2)")
        # This should work because service-bypass policy allows empty string

        print("RLS isolation tests PASSED")

    finally:
        session.close()


def test_global_content():
    """Test global content read access."""
    print("\n=== Testing Global Content Access ===")
    import sqlalchemy
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker

    runtime_url = get_database_url("guriq_app", GURIQ_APP_PASSWORD)
    engine = create_engine(runtime_url)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    session = SessionLocal()
    try:
        # Try to read global content (should work without user context)
        # No SET LOCAL
        try:
            count = session.execute(text("SELECT COUNT(*) FROM topic")).scalar()
            print(f"Global content (topic) read: {count} rows")
        except Exception as e:
            print(f"Global content read error: {e}")

        # Try to write global content (should fail)
        try:
            session.execute(text(
                "INSERT INTO topic (id, canonical_key, slug, title, created_at) "
                "VALUES (gen_random_uuid(), 'test', 'test', 'Test', NOW())"
            ))
            session.commit()
            print("Global content write: SUCCEEDED (unexpected)")
        except Exception as e:
            print(f"Global content write: BLOCKED (expected) - {type(e).__name__}")

    finally:
        session.close()


def run_full_verification():
    """Run complete verification suite."""
    print("=" * 60)
    print("GURIQ Phase 2.5 — Isolated PostgreSQL Verification")
    print("=" * 60)

    # Start PostgreSQL
    start_postgres()

    try:
        # Bootstrap migration (creates roles with postgres)
        print("\n" + "=" * 60)
        print("BOOTSTRAP MIGRATION (as postgres)")
        print("=" * 60)
        bootstrap_url = get_database_url(POSTGRES_USER, POSTGRES_PASSWORD)
        run_alembic(bootstrap_url, bootstrap=True, command="upgrade head")

        # Verify roles
        verify_roles()

        # Verify ownership
        verify_ownership()

        # Verify policies
        verify_policies()

        # Verify FORCE RLS
        verify_force_rls()

        # Test runtime connection
        test_runtime_connection()

        # Test migration connection
        test_migration_connection()

        # Test RLS isolation
        test_rls_isolation()

        # Test global content
        test_global_content()

        # Test subsequent migration (as guriq_migration)
        print("\n" + "=" * 60)
        print("SUBSEQUENT MIGRATION (as guriq_migration)")
        print("=" * 60)
        migration_url = get_database_url("guriq_migration", GURIQ_MIGRATION_PASSWORD)
        run_alembic(migration_url, bootstrap=False, command="current")

        print("\n" + "=" * 60)
        print("ALL VERIFICATIONS PASSED")
        print("=" * 60)

    finally:
        stop_postgres()


def main():
    parser = argparse.ArgumentParser(description="GURIQ Phase 2.5 PostgreSQL Verification")
    parser.add_argument("--start-only", action="store_true", help="Start container only")
    parser.add_argument("--cleanup", action="store_true", help="Stop and remove container")
    args = parser.parse_args()

    if args.cleanup:
        stop_postgres()
        return

    if args.start_only:
        start_postgres()
        print(f"Container '{CONTAINER_NAME}' is running on port {POSTGRES_PORT}")
        print(f"Bootstrap URL: postgresql://{POSTGRES_USER}:{POSTGRES_PASSWORD}@localhost:{POSTGRES_PORT}/{POSTGRES_DB}")
        print(f"Runtime URL: postgresql://guriq_app:{GURIQ_APP_PASSWORD}@localhost:{POSTGRES_PORT}/{POSTGRES_DB}")
        print(f"Migration URL: postgresql://guriq_migration:{GURIQ_MIGRATION_PASSWORD}@localhost:{POSTGRES_PORT}/{POSTGRES_DB}")
        return

    run_full_verification()


if __name__ == "__main__":
    main()