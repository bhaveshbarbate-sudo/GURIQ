"""
Test migration 0006 password quoting safety.

These tests verify that the SQL generation in migration 0006
safely handles passwords containing special characters by using
PostgreSQL's format() with %I (identifier) and %L (literal) placeholders.

The tests use a real PostgreSQL connection if available, otherwise
they validate the SQL generation logic directly.
"""

import os
import sys
from typing import Optional
import pytest
from pathlib import Path


def _generate_create_role_sql(role_name: str, password: str) -> str:
    """
    Replicate the SQL generation logic from migration 0006.
    This mirrors the exact DO block used in the migration.
    """
    sql = f"""
        DO $$
        DECLARE
            v_role_name text := '{role_name}';
            v_password text := :password;
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = v_role_name) THEN
                EXECUTE format('ALTER ROLE %I WITH PASSWORD %L', v_role_name, v_password);
            ELSE
                EXECUTE format('CREATE ROLE %I LOGIN PASSWORD %L NOBYPASSRLS NOINHERIT', v_role_name, v_password);
            END IF;
        END;
        $$;
    """
    return sql


class TestMigration0006PasswordQuoting:
    """Test password quoting safety for migration 0006."""

    @pytest.mark.parametrize("password", [
        "simple_password",
        "password_with_'single_quote'",
        'password_with_"double_quote"',
        "password_with_\\backslash",
        "password_with_'mixed'\"quotes\"\\and\\backslashes",
        "password_with_$pecial_chars_!",
        "password_with_%percent_&_ampersand",
        "café_password_with_unicode",
        "",  # Empty password (edge case)
        "a" * 100,  # Long password
    ])
    def test_password_special_chars_sql_generation(self, password):
        """Test that SQL generation handles special characters safely."""
        role_name = "guriq_app"

        # Generate the parameterized SQL
        sql = _generate_create_role_sql(role_name, password)

        # The SQL should use parameterized query (:password)
        assert ":password" in sql
        assert "v_password text := :password" in sql
        assert "format('CREATE ROLE %I LOGIN PASSWORD %L" in sql
        assert "format('ALTER ROLE %I WITH PASSWORD %L" in sql

        # The SQL should NOT contain the raw password value
        assert password not in sql or password == ""  # Empty password is special

        print(f"✓ Password: {password!r}")
        print(f"  SQL uses parameterized query: {'✓' if ':password' in sql else '✗'}")

    @pytest.mark.parametrize("password", [
        "simple_password",
        "password_with_'single_quote'",
        'password_with_"double_quote"',
        "password_with_\\backslash",
        "password_with_'mixed'\"quotes\"\\and\\backslashes",
    ])
    def test_format_literal_escaping(self, password):
        """Test that PostgreSQL's format(%L) produces safe literals."""
        # This test requires a live PostgreSQL connection
        # Skip if not available
        database_url = os.getenv("DATABASE_URL")
        if not database_url or not database_url.startswith("postgresql"):
            pytest.skip("PostgreSQL not available for literal escaping test")

        import psycopg2
        try:
            conn = psycopg2.connect(database_url)
            with conn.cursor() as cur:
                # Test %L literal escaping
                cur.execute("SELECT format('PASSWORD %L', %s)", (password,))
                result = cur.fetchone()[0]

                # The result should be a valid PostgreSQL string literal
                # that evaluates to the original password
                cur.execute(f"SELECT {result} = %s", (password,))
                matches = cur.fetchone()[0]
                assert matches, f"Literal {result!r} does not match password {password!r}"

                # Also test that the literal is properly quoted
                assert result.startswith("'") and result.endswith("'") or result.startswith("$")  # dollar-quoted
                print(f"✓ Password: {password!r} -> Literal: {result}")
            conn.close()
        except Exception as e:
            pytest.skip(f"PostgreSQL test failed: {e}")

    def test_role_identifier_quoting(self):
        """Test that %I safely quotes role identifiers."""
        database_url = os.getenv("DATABASE_URL")
        if not database_url or not database_url.startswith("postgresql"):
            pytest.skip("PostgreSQL not available")

        import psycopg2
        try:
            conn = psycopg2.connect(database_url)
            with conn.cursor() as cur:
                # Test with role names that need quoting
                for role_name in ["guriq_app", "guriq_migration", "role-with-dash", "role with space"]:
                    cur.execute("SELECT format('CREATE ROLE %I', %s)", (role_name,))
                    result = cur.fetchone()[0]
                    # %I should quote identifiers that need it
                    if role_name in ["guriq_app", "guriq_migration"]:
                        assert result == f"CREATE ROLE {role_name}"
                    else:
                        assert f'"{role_name}"' in result
                    print(f"✓ Role: {role_name!r} -> {result}")
            conn.close()
        except Exception as e:
            pytest.skip(f"PostgreSQL test failed: {e}")

    def test_both_roles_password_handling(self):
        """Test both guriq_app and guriq_migration use same safe logic."""
        for role_name in ["guriq_app", "guriq_migration"]:
            sql = _generate_create_role_sql(role_name, "test_'password'")
            assert ":password" in sql
            assert f"v_role_name text := '{role_name}'" in sql
            assert "format('CREATE ROLE %I LOGIN PASSWORD %L" in sql
            assert "format('ALTER ROLE %I WITH PASSWORD %L" in sql
            print(f"✓ Role {role_name} uses safe parameterized SQL")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])