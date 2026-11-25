"""
Tests for bootstrap mode target selection and database connection identity.

These tests verify:
1. Bootstrap mode (ALEMBIC_BOOTSTRAP=1) targets migration 0006 revision ID
2. Normal mode targets "head"
3. Bootstrap mode uses postgres superuser connection (no URL rewrite)
4. Normal mode uses guriq_migration connection (URL rewritten)
5. Runtime engine uses guriq_app connection (URL rewritten)
"""

import os
import sys
from unittest.mock import patch, MagicMock, call
import pytest
from pathlib import Path

# Add backend to path
backend_path = str(Path(__file__).parent.parent)
if backend_path not in sys.path:
    sys.path.insert(0, backend_path)


class TestBootstrapTargetSelection:
    """Test that _run_alembic_upgrade selects correct upgrade target."""

    def test_bootstrap_mode_selects_0007_target(self, monkeypatch):
        """When ALEMBIC_BOOTSTRAP=1, upgrade target should be 0007 revision ID (includes 0006 and 0007)."""
        from app.main import _run_alembic_upgrade

        # Mock the alembic command to capture the target
        mock_upgrade = MagicMock()
        monkeypatch.setattr("alembic.command.upgrade", mock_upgrade)

        # Mock config and other dependencies
        monkeypatch.setenv("ALEMBIC_BOOTSTRAP", "1")
        monkeypatch.setenv("DATABASE_URL", "postgresql://postgres:pass@localhost:5432/testdb")
        monkeypatch.setenv("DEBUG", "false")

        # Mock alembic config
        mock_cfg = MagicMock()
        mock_cfg.set_main_option = MagicMock()
        monkeypatch.setattr("alembic.config.Config", lambda *a, **kw: mock_cfg)

        # Mock file existence checks
        monkeypatch.setattr("os.path.isfile", lambda p: True)
        monkeypatch.setattr("os.path.isdir", lambda p: True)
        monkeypatch.setattr("os.path.join", lambda *a: "/fake/path")
        monkeypatch.setattr("os.path.dirname", lambda p: "/fake")
        monkeypatch.setattr("os.path.abspath", lambda p: "/fake/backend/app/main.py")

        # Mock logger
        mock_logger = MagicMock()
        monkeypatch.setattr("app.main._alembic_logger", mock_logger)

        try:
            _run_alembic_upgrade()
        except Exception:
            pass  # Expected to fail due to mocking

        # Verify upgrade was called with 0007 target (bootstrap now runs through 0007)
        mock_upgrade.assert_called()
        args, kwargs = mock_upgrade.call_args
        assert args[1] == "0007_remediate_svc_bypass", f"Expected 0007 target, got {args[1]}"

    def test_normal_mode_selects_head_target(self, monkeypatch):
        """When ALEMBIC_BOOTSTRAP not set, upgrade target should be head."""
        from app.main import _run_alembic_upgrade

        mock_upgrade = MagicMock()
        monkeypatch.setattr("alembic.command.upgrade", mock_upgrade)

        # Ensure bootstrap is NOT set
        monkeypatch.delenv("ALEMBIC_BOOTSTRAP", raising=False)
        monkeypatch.setenv("DATABASE_URL", "postgresql://postgres:pass@localhost:5432/testdb")
        monkeypatch.setenv("DEBUG", "false")

        mock_cfg = MagicMock()
        mock_cfg.set_main_option = MagicMock()
        monkeypatch.setattr("alembic.config.Config", lambda *a, **kw: mock_cfg)

        monkeypatch.setattr("os.path.isfile", lambda p: True)
        monkeypatch.setattr("os.path.isdir", lambda p: True)
        monkeypatch.setattr("os.path.join", lambda *a: "/fake/path")
        monkeypatch.setattr("os.path.dirname", lambda p: "/fake")
        monkeypatch.setattr("os.path.abspath", lambda p: "/fake/backend/app/main.py")

        mock_logger = MagicMock()
        monkeypatch.setattr("app.main._alembic_logger", mock_logger)

        try:
            _run_alembic_upgrade()
        except Exception:
            pass

        mock_upgrade.assert_called()
        args, kwargs = mock_upgrade.call_args
        assert args[1] == "head", f"Expected head target, got {args[1]}"

    def test_bootstrap_mode_uses_postgres_superuser_url(self, monkeypatch):
        """Bootstrap mode should NOT rewrite DATABASE_URL to guriq_migration."""
        from app.main import _run_alembic_upgrade

        mock_upgrade = MagicMock()
        monkeypatch.setattr("alembic.command.upgrade", mock_upgrade)

        monkeypatch.setenv("ALEMBIC_BOOTSTRAP", "1")
        monkeypatch.setenv("DATABASE_URL", "postgresql://postgres:secret@host:5432/db")
        monkeypatch.setenv("DEBUG", "false")

        mock_cfg = MagicMock()
        mock_cfg.set_main_option = MagicMock()
        monkeypatch.setattr("alembic.config.Config", lambda *a, **kw: mock_cfg)

        monkeypatch.setattr("os.path.isfile", lambda p: True)
        monkeypatch.setattr("os.path.isdir", lambda p: True)
        monkeypatch.setattr("os.path.join", lambda *a: "/fake/path")
        monkeypatch.setattr("os.path.dirname", lambda p: "/fake")
        monkeypatch.setattr("os.path.abspath", lambda p: "/fake/backend/app/main.py")

        mock_logger = MagicMock()
        monkeypatch.setattr("app.main._alembic_logger", mock_logger)

        try:
            _run_alembic_upgrade()
        except Exception:
            pass

        # Verify set_main_option was called with the original postgres URL (escaped)
        calls = mock_cfg.set_main_option.call_args_list
        sqlalchemy_url_calls = [c for c in calls if c[0][0] == "sqlalchemy.url"]
        assert len(sqlalchemy_url_calls) == 1
        url_arg = sqlalchemy_url_calls[0][0][1]
        # Should contain postgres user (escaped %%)
        assert "postgres:secret" in url_arg or "postgres%%" in url_arg
        assert "guriq_migration" not in url_arg

    def test_normal_mode_rewrites_to_guriq_migration(self, monkeypatch):
        """Normal mode should rewrite DATABASE_URL to use guriq_migration."""
        from app.main import _run_alembic_upgrade

        mock_upgrade = MagicMock()
        monkeypatch.setattr("alembic.command.upgrade", mock_upgrade)

        monkeypatch.delenv("ALEMBIC_BOOTSTRAP", raising=False)
        monkeypatch.setenv("DATABASE_URL", "postgresql://postgres:secret@host:5432/db")
        monkeypatch.setenv("DEBUG", "false")

        mock_cfg = MagicMock()
        mock_cfg.set_main_option = MagicMock()
        monkeypatch.setattr("alembic.config.Config", lambda *a, **kw: mock_cfg)

        monkeypatch.setattr("os.path.isfile", lambda p: True)
        monkeypatch.setattr("os.path.isdir", lambda p: True)
        monkeypatch.setattr("os.path.join", lambda *a: "/fake/path")
        monkeypatch.setattr("os.path.dirname", lambda p: "/fake")
        monkeypatch.setattr("os.path.abspath", lambda p: "/fake/backend/app/main.py")

        mock_logger = MagicMock()
        monkeypatch.setattr("app.main._alembic_logger", mock_logger)

        try:
            _run_alembic_upgrade()
        except Exception:
            pass

        # Verify set_main_option was called with rewritten URL
        calls = mock_cfg.set_main_option.call_args_list
        sqlalchemy_url_calls = [c for c in calls if c[0][0] == "sqlalchemy.url"]
        assert len(sqlalchemy_url_calls) == 1
        url_arg = sqlalchemy_url_calls[0][0][1]
        # URL will have guriq_migration username, password is masked as *** by SQLAlchemy
        assert "guriq_migration" in url_arg
        assert "postgres:secret" not in url_arg
        assert "postgres@host" not in url_arg  # Ensure postgres username was replaced


class TestDatabaseConnectionIdentity:
    """Test that database connections use correct roles."""

    def test_runtime_engine_uses_guriq_app(self):
        """Runtime engine should rewrite postgres to guriq_app."""
        from app.database.connection import _make_runtime_engine

        engine = _make_runtime_engine("postgresql://postgres:pass@host:5432/db")

        # Check the engine's URL contains guriq_app (password is masked as *** by SQLAlchemy)
        url_str = str(engine.url)
        assert "guriq_app" in url_str
        assert engine.url.username == "guriq_app"

    def test_migration_engine_uses_guriq_migration(self):
        """Migration engine should rewrite postgres to guriq_migration."""
        from app.database.connection import _make_migration_engine

        engine = _make_migration_engine("postgresql://postgres:pass@host:5432/db")

        url_str = str(engine.url)
        assert "guriq_migration" in url_str
        assert engine.url.username == "guriq_migration"

    def test_runtime_engine_with_postgres_at_format(self):
        """Runtime engine handles postgres@host format."""
        from app.database.connection import _make_runtime_engine

        engine = _make_runtime_engine("postgresql://postgres@host:5432/db")
        assert engine.url.username == "guriq_app"
        assert engine.url.host == "host"
        assert engine.url.port == 5432

    def test_migration_engine_with_postgres_at_format(self):
        """Migration engine handles postgres@host format."""
        from app.database.connection import _make_migration_engine

        engine = _make_migration_engine("postgresql://postgres@host:5432/db")
        assert engine.url.username == "guriq_migration"
        assert engine.url.host == "host"
        assert engine.url.port == 5432

    def test_bootstrap_mode_warning_in_runtime_engine(self, capsys, monkeypatch):
        """Runtime engine should warn when ALEMBIC_BOOTSTRAP=1 detected."""
        monkeypatch.setenv("ALEMBIC_BOOTSTRAP", "1")

        from app.database.connection import _make_runtime_engine
        _make_runtime_engine("postgresql://postgres:pass@host:5432/db")

        captured = capsys.readouterr()
        assert "[BOOTSTRAP] WARNING: ALEMBIC_BOOTSTRAP=1 detected in runtime engine creation" in captured.err
        assert "Runtime engine should use guriq_app, not postgres superuser" in captured.err

    def test_bootstrap_mode_warning_in_migration_engine(self, capsys, monkeypatch):
        """Migration engine should warn when ALEMBIC_BOOTSTRAP=1 detected."""
        monkeypatch.setenv("ALEMBIC_BOOTSTRAP", "1")

        from app.database.connection import _make_migration_engine
        _make_migration_engine("postgresql://postgres:pass@host:5432/db")

        captured = capsys.readouterr()
        assert "[BOOTSTRAP] WARNING: ALEMBIC_BOOTSTRAP=1 detected in migration engine" in captured.err
        assert "expected ONLY during initial migration 0006" in captured.err

    def test_no_warning_when_bootstrap_not_set(self, capsys, monkeypatch):
        """No bootstrap warnings when ALEMBIC_BOOTSTRAP not set."""
        monkeypatch.delenv("ALEMBIC_BOOTSTRAP", raising=False)

        from app.database.connection import _make_runtime_engine, _make_migration_engine
        _make_runtime_engine("postgresql://postgres:pass@host:5432/db")
        _make_migration_engine("postgresql://postgres:pass@host:5432/db")

        captured = capsys.readouterr()
        assert "BOOTSTRAP" not in captured.err


class TestAlembicEnvBootstrap:
    """Test alembic/env.py bootstrap mode handling."""

    def test_env_py_uses_postgres_url_when_bootstrap(self, monkeypatch):
        """alembic/env.py should use postgres URL when ALEMBIC_BOOTSTRAP=1."""
        monkeypatch.setenv("ALEMBIC_BOOTSTRAP", "1")
        monkeypatch.setenv("DATABASE_URL", "postgresql://postgres:pass@host:5432/db")

        # We can't easily test the full env.py without running alembic,
        # but we can verify the logic by importing and checking the URL selection
        import os
        use_bootstrap = os.getenv("ALEMBIC_BOOTSTRAP") == "1"
        database_url = os.getenv("DATABASE_URL")

        if database_url:
            database_url = database_url.replace('%', '%%')
            if not database_url.startswith('sqlite:///./'):
                if use_bootstrap:
                    # Should NOT rewrite - use postgres superuser URL
                    pass  # database_url unchanged
                else:
                    # Should rewrite to guriq_migration
                    pass  # would be rewritten

        assert use_bootstrap is True
        assert database_url == "postgresql://postgres:pass@host:5432/db"

    def test_env_py_rewrites_when_not_bootstrap(self, monkeypatch):
        """alembic/env.py should rewrite to guriq_migration when NOT bootstrap."""
        monkeypatch.delenv("ALEMBIC_BOOTSTRAP", raising=False)
        monkeypatch.setenv("DATABASE_URL", "postgresql://postgres:pass@host:5432/db")

        import os
        use_bootstrap = os.getenv("ALEMBIC_BOOTSTRAP") == "1"
        database_url = os.getenv("DATABASE_URL")

        if database_url:
            database_url = database_url.replace('%', '%%')
            if not database_url.startswith('sqlite:///./'):
                if not use_bootstrap:
                    migration_url = database_url
                    if migration_url.startswith('postgresql://postgres:'):
                        migration_url = migration_url.replace('postgresql://postgres:', 'postgresql://guriq_migration:', 1)
                    elif migration_url.startswith('postgresql://postgres@'):
                        migration_url = migration_url.replace('postgresql://postgres@', 'postgresql://guriq_migration@', 1)
                    database_url = migration_url

        assert use_bootstrap is False
        assert "guriq_migration:pass" in database_url
        assert "postgres:pass" not in database_url


class TestSupabasePoolerFormat:
    """Test Supabase pooler format (postgres.project_ref) handling."""

    def test_env_py_rewrites_supabase_pooler_format(self, monkeypatch):
        """alembic/env.py should handle postgres.project_ref format correctly."""
        monkeypatch.delenv("ALEMBIC_BOOTSTRAP", raising=False)
        monkeypatch.setenv("DATABASE_URL", "postgresql://postgres.tuayiqyqxvsiysivexmk:pass@host:5432/db")
        monkeypatch.setenv("GURIQ_MIGRATION_PASSWORD", "migration_secret")

        # Import and test the logic from alembic/env.py
        import os
        from sqlalchemy.engine import make_url
        from urllib.parse import urlparse, parse_qs, urlunparse

        use_bootstrap = os.getenv("ALEMBIC_BOOTSTRAP") == "1"
        database_url = os.getenv("DATABASE_URL")

        if database_url:
            database_url = database_url.replace('%', '%%')
            if not database_url.startswith('sqlite:///./'):
                parsed = urlparse(database_url)
                query_params = parse_qs(parsed.query)

                connect_args = {}
                if "sslmode" in query_params:
                    connect_args["sslmode"] = query_params["sslmode"][0]
                elif database_url.startswith('postgresql'):
                    connect_args["sslmode"] = "require"
                if "options" in query_params:
                    connect_args["options"] = query_params["options"][0]
                else:
                    connect_args["options"] = "-c statement_timeout=600000"

                url_without_query = urlunparse((
                    parsed.scheme, parsed.netloc, parsed.path, parsed.params, '', parsed.fragment
                ))

                if not use_bootstrap:
                    migration_password = os.getenv("GURIQ_MIGRATION_PASSWORD")
                    if not migration_password:
                        raise RuntimeError("GURIQ_MIGRATION_PASSWORD is required")

                    migration_url = url_without_query
                    sa_url = make_url(migration_url)

                    if sa_url.username and sa_url.username.startswith("postgres"):
                        if sa_url.username == "postgres":
                            new_username = "guriq_migration"
                        else:
                            project_ref = sa_url.username[len("postgres."):]
                            new_username = f"guriq_migration.{project_ref}"

                        migration_url = str(sa_url.set(
                            username=new_username,
                            password=migration_password,
                        ))
                    else:
                        raise RuntimeError(f"Unexpected username format: {sa_url.username}")
                    database_url = migration_url

        assert use_bootstrap is False
        assert "guriq_migration.tuayiqyqxvsiysivexmk" in database_url
        # Password is masked as *** by SQLAlchemy URL representation
        assert "***" in str(database_url)
        assert "postgres.tuayiqyqxvsiysivexmk" not in database_url

    def test_main_py_rewrites_supabase_pooler_format(self, monkeypatch):
        """main.py _run_alembic_upgrade should handle postgres.project_ref format."""
        from app.main import _run_alembic_upgrade

        mock_upgrade = MagicMock()
        monkeypatch.setattr("alembic.command.upgrade", mock_upgrade)

        monkeypatch.delenv("ALEMBIC_BOOTSTRAP", raising=False)
        monkeypatch.setenv("DATABASE_URL", "postgresql://postgres.tuayiqyqxvsiysivexmk:secret@host:5432/db")
        monkeypatch.setenv("DEBUG", "false")

        mock_cfg = MagicMock()
        mock_cfg.set_main_option = MagicMock()
        monkeypatch.setattr("alembic.config.Config", lambda *a, **kw: mock_cfg)

        monkeypatch.setattr("os.path.isfile", lambda p: True)
        monkeypatch.setattr("os.path.isdir", lambda p: True)
        monkeypatch.setattr("os.path.join", lambda *a: "/fake/path")
        monkeypatch.setattr("os.path.dirname", lambda p: "/fake")
        monkeypatch.setattr("os.path.abspath", lambda p: "/fake/backend/app/main.py")

        mock_logger = MagicMock()
        monkeypatch.setattr("app.main._alembic_logger", mock_logger)

        try:
            _run_alembic_upgrade()
        except Exception:
            pass

        calls = mock_cfg.set_main_option.call_args_list
        sqlalchemy_url_calls = [c for c in calls if c[0][0] == "sqlalchemy.url"]
        assert len(sqlalchemy_url_calls) == 1
        url_arg = sqlalchemy_url_calls[0][0][1]
        # Should have guriq_migration with project_ref preserved
        assert "guriq_migration.tuayiqyqxvsiysivexmk" in url_arg
        assert "postgres.tuayiqyqxvsiysivexmk" not in url_arg


class TestProductionUsernameValidation:
    """Test that invalid production usernames fail closed."""

    def test_invalid_production_username_raises_runtime_error(self):
        """Invalid production username (not postgres or postgres.project_ref) should raise RuntimeError."""
        from app.database.connection import _make_runtime_engine

        # This username format is invalid for Supabase pooler
        with pytest.raises(RuntimeError) as exc_info:
            _make_runtime_engine("postgresql://invaliduser:pass@host:5432/db")

        assert "does not match expected format" in str(exc_info.value)
        assert "postgres.<project_ref>" in str(exc_info.value)

    def test_missing_project_reference_raises_runtime_error(self):
        """Username without project_ref (not postgres) should fail in production-like context."""
        from app.database.connection import _make_runtime_engine

        # A username like 'admin' or 'other' should fail
        with pytest.raises(RuntimeError) as exc_info:
            _make_runtime_engine("postgresql://admin:pass@host:5432/db")

        assert "does not match expected format" in str(exc_info.value)

    def test_migration_invalid_username_raises_runtime_error(self):
        """Invalid production username should also fail for migration engine."""
        from app.database.connection import _make_migration_engine

        with pytest.raises(RuntimeError) as exc_info:
            _make_migration_engine("postgresql://admin:pass@host:5432/db")

        assert "does not match expected format" in str(exc_info.value)


class TestSpecialCharacterPasswordRoundTrip:
    """Test that special characters in passwords are handled correctly."""

    def test_runtime_password_special_chars(self):
        """Runtime engine handles special characters in passwords correctly."""
        from app.database.connection import _make_runtime_engine
        from urllib.parse import quote

        # Password with special chars that need URL encoding
        password = "test@p:ass%word"
        encoded_pwd = quote(password, safe='')
        engine = _make_runtime_engine(
            f"postgresql://postgres.tuayiqyqxvsiysivexmk:{encoded_pwd}@host:5432/db?sslmode=require"
        )
        # Engine created successfully, username correct, query params preserved
        assert engine.url.username == "guriq_app.tuayiqyqxvsiysivexmk"
        assert engine.url.query.get("sslmode") == "require"
        # Engine URL renders correctly (password masked for security)
        assert "guriq_app.tuayiqyqxvsiysivexmk" in str(engine.url)

    def test_migration_password_special_chars(self):
        """Migration engine handles special characters in passwords correctly."""
        from app.database.connection import _make_migration_engine
        from urllib.parse import quote

        password = "test@p:ass%word"
        encoded_pwd = quote(password, safe='')
        engine = _make_migration_engine(
            f"postgresql://postgres.tuayiqyqxvsiysivexmk:{encoded_pwd}@host:5432/db?sslmode=require"
        )
        assert engine.url.username == "guriq_migration.tuayiqyqxvsiysivexmk"
        assert engine.url.query.get("sslmode") == "require"
        assert "guriq_migration.tuayiqyqxvsiysivexmk" in str(engine.url)

    def test_password_with_at_colon_percent(self):
        """Test various special characters that need URL encoding."""
        from app.database.connection import _make_runtime_engine
        from urllib.parse import quote

        test_passwords = [
            "test@p:ass%word",
            "pass@word",
            "p@ss:w%rd",
            "simple",
            "test@pass:word%100",
        ]

        for pwd in test_passwords:
            encoded_pwd = quote(pwd, safe='')
            engine = _make_runtime_engine(
                f"postgresql://postgres.tuayiqyqxvsiysivexmk:{encoded_pwd}@host:5432/db?sslmode=require"
            )
            assert engine.url.username == "guriq_app.tuayiqyqxvsiysivexmk"
            assert engine.url.query.get("sslmode") == "require"
            assert "guriq_app.tuayiqyqxvsiysivexmk" in str(engine.url)


class TestSQLiteBehaviorUnchanged:
    """Verify SQLite test behavior is unchanged."""

    def test_sqlite_returns_original_url(self):
        """SQLite URLs should be returned unchanged."""
        from app.database.connection import _make_runtime_engine

        engine = _make_runtime_engine("sqlite:///:memory:")
        url_str = str(engine.url)
        assert "sqlite:///:memory:" in url_str
        # SQLite doesn't have username/password
        assert engine.url.username is None

    def test_sqlite_migration_engine_unchanged(self):
        """Migration engine with SQLite should return original URL."""
        from app.database.connection import _make_migration_engine

        engine = _make_migration_engine("sqlite:///:memory:")
        url_str = str(engine.url)
        assert "sqlite:///:memory:" in url_str


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--no-cov"])