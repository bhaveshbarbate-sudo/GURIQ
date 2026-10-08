"""
Centralized test configuration for GURIQ backend.
Provides deterministic test isolation, shared fixtures, and test utilities.
"""

import os
import sys
from pathlib import Path

# Set test environment BEFORE any app imports
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["AUTH_COOKIE_SECURE"] = "false"  # Changed to false for TestClient (HTTP)
os.environ["AUTH_COOKIE_SAMESITE"] = "lax"
os.environ["SECRET_KEY"] = "test-secret-key-for-testing-purposes-only"

# Ensure backend is on path BEFORE any app imports
backend_path = str(Path(__file__).parent.parent / "backend")
if backend_path not in sys.path:
    sys.path.insert(0, backend_path)

# Set up test database engine BEFORE importing any app modules
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

_test_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

# Override the engine in the connection module BEFORE importing app modules
from app.database import connection
connection.engine = _test_engine

# Override the SessionLocal in the session module BEFORE importing app modules
from app.database import session
session.SessionLocal = sessionmaker(
    autocommit=False, autoflush=False, bind=_test_engine,
    expire_on_commit=False,
)

# Import app modules AFTER setting environment variables and overriding engine/session
from app.database.base import Base
# Import all ORM model modules so that Base.metadata includes the full schema.
# This is required for test fixtures that call Base.metadata.create_all().
import importlib
for _mod in [
    "app.models.user_progress",
    "app.modules.users.models",
    "app.modules.auth.models",
    "app.modules.ai.models",
    "app.modules.missions.models",
    "app.modules.memory.models",
    "app.modules.evaluations.models",
    "app.modules.onboarding.models",
    "app.modules.content.models",  # Phase 1 content foundation
]:
    importlib.import_module(_mod)

# Note: content.models imports tables with PostgreSQL-specific CHECK constraints
# that cannot be created in SQLite. We'll create these tables manually below.
# Do NOT import app.modules.content.models here.

from app.main import app
from app.config import Settings

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, Session
from typing import Generator, Callable

# Create all tables once at session start
# Note: Some tables may have PostgreSQL-only constraints (CHECK with subqueries, JSONB columns)
# For SQLite compatibility, we attempt Base.metadata.create_all() first,
# then manually create any tables that failed due to PostgreSQL-specific features.
try:
    Base.metadata.create_all(_test_engine)
except Exception as e:
    print(f"Warning: Some tables could not be created via metadata: {e}")

# Get the list of tables that were actually created
from sqlalchemy import inspect as sqlalchemy_inspect
created_tables = set(sqlalchemy_inspect(_test_engine).get_table_names())

# Manually create content tables for SQLite compatibility
# These tables have PostgreSQL-specific features (JSONB columns, CHECK with subqueries)
# that SQLite doesn't support natively.
with _test_engine.connect() as conn:
    # Version tables (use TEXT for JSON instead of JSONB)
    version_table_defs = [
        """CREATE TABLE IF NOT EXISTS skill_version (
            id TEXT PRIMARY KEY,
            skill_identity_id TEXT NOT NULL,
            version_number INTEGER NOT NULL,
            canonical_hash TEXT NOT NULL,
            content_json TEXT NOT NULL,
            dependency_hashes TEXT NOT NULL DEFAULT '{}',
            created_at DATETIME NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS lesson_version (
            id TEXT PRIMARY KEY,
            lesson_identity_id TEXT NOT NULL,
            version_number INTEGER NOT NULL,
            canonical_hash TEXT NOT NULL,
            content_json TEXT NOT NULL,
            skill_version_refs TEXT NOT NULL DEFAULT '[]',
            concept_refs TEXT NOT NULL DEFAULT '[]',
            dependency_hashes TEXT NOT NULL DEFAULT '{}',
            created_at DATETIME NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS exercise_version (
            id TEXT PRIMARY KEY,
            exercise_identity_id TEXT NOT NULL,
            version_number INTEGER NOT NULL,
            canonical_hash TEXT NOT NULL,
            content_json TEXT NOT NULL,
            solution_data TEXT NOT NULL,
            skill_version_refs TEXT NOT NULL DEFAULT '[]',
            lesson_version_ref TEXT,
            dependency_hashes TEXT NOT NULL DEFAULT '{}',
            created_at DATETIME NOT NULL
        )""",
    ]

    # Publication tables (no CHECK constraints with subqueries for SQLite)
    publication_table_defs = [
        """CREATE TABLE IF NOT EXISTS skill_publication (
            id TEXT PRIMARY KEY,
            skill_identity_id TEXT NOT NULL,
            skill_version_id TEXT NOT NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
            activated_at DATETIME NOT NULL,
            retired_at DATETIME
        )""",
        """CREATE TABLE IF NOT EXISTS lesson_publication (
            id TEXT PRIMARY KEY,
            lesson_identity_id TEXT NOT NULL,
            lesson_version_id TEXT NOT NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
            activated_at DATETIME NOT NULL,
            retired_at DATETIME
        )""",
        """CREATE TABLE IF NOT EXISTS exercise_publication (
            id TEXT PRIMARY KEY,
            exercise_identity_id TEXT NOT NULL,
            exercise_version_id TEXT NOT NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
            activated_at DATETIME NOT NULL,
            retired_at DATETIME
        )""",
    ]

    # Evidence table
    evidence_table_def = """CREATE TABLE IF NOT EXISTS evidence (
            id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            exercise_identity_id TEXT NOT NULL,
            exercise_version_id TEXT NOT NULL,
            submission_data TEXT NOT NULL,
            evaluation_result TEXT NOT NULL,
            created_at DATETIME NOT NULL,
            anonymized_at DATETIME
        )"""

    all_table_defs = version_table_defs + publication_table_defs + [evidence_table_def]

    for sql in all_table_defs:
        try:
            conn.execute(text(sql))
        except Exception as e:
            print(f"Warning: Could not create table: {e}")
    conn.commit()

TestingSessionLocal = session.SessionLocal


def _patch_sessionlocal_into_all_modules() -> None:
    """Re-bind `SessionLocal` in every module that imported it at module-load
    time so they all use the in-memory test engine.

    Many service modules do `from app.database.session import SessionLocal`
    at the top of the file, which captures a reference to the original
    sessionmaker (bound to the real connection.engine). When the conftest
    swaps `app.database.session.SessionLocal` for a test sessionmaker,
    those modules keep using the original. Without this helper,
    `create_user`, mission persistence, and other service-layer code would
    silently write to the real database during tests.
    """
    import sys

    candidates = [
        "app.modules.auth.service",
        "app.modules.missions.persistence",
        "app.modules.missions.service",
        "app.modules.roadmap.persistence",
        "app.modules.roadmap.service",
        "app.modules.ai.persistence",
        "app.modules.ai.providers",
        "app.modules.ai.service",
        "app.modules.memory.service",
        "app.modules.users.service",
        "app.modules.onboarding.service",
        "app.modules.evaluations.service",
        "app.modules.introduction.service",
        "app.modules.progress",
        "app.services.growth",
        "app.modules.content.persistence",  # Phase 2: content persistence
    ]
    for name in candidates:
        mod = sys.modules.get(name)
        if mod is not None and hasattr(mod, "SessionLocal"):
            setattr(mod, "SessionLocal", TestingSessionLocal)


_patch_sessionlocal_into_all_modules()


def _truncate_all_tables(session: Session):
    """Delete all rows from all mapped tables to provide clean isolation."""
    # Reverse-ordered to respect FK constraints
    from sqlalchemy import inspect as sqlalchemy_inspect
    existing_tables = sqlalchemy_inspect(session.get_bind()).get_table_names()
    for table in reversed(Base.metadata.sorted_tables):
        if table.name in existing_tables:
            try:
                session.execute(text(f"DELETE FROM {table.name}"))
            except Exception:
                pass  # Skip tables that can't be deleted

    # Manually truncate content tables (not in Base.metadata due to SQLite incompatibility)
    content_tables = ['skill_publication', 'lesson_publication', 'exercise_publication', 'evidence']
    for table_name in content_tables:
        if table_name in existing_tables:
            try:
                session.execute(text(f"DELETE FROM {table_name}"))
            except Exception:
                pass

    session.commit()


@pytest.fixture(scope="function")
def db_session() -> Generator[Session, None, None]:
    """Provides a database session for a test with clean state per test.

    Uses a savepoint (nested transaction) for isolation — SQLite
    cannot roll back DELETEs from a different transaction, so we
    rely on savepoints instead of truncation for clean isolation.
    """
    session = TestingSessionLocal()
    session.begin_nested()  # savepoint for this test
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@pytest.fixture(scope="function")
def client(db_session) -> Generator[TestClient, None, None]:
    """Creates a new TestClient instance that uses the override database."""
    from app.core.dependencies import get_db

    # Hard-reset cross-test contamination:
    # - Rate limiter (other tests may flip RATE_LIMIT_ENABLED=true)
    # - Settings singleton (other tests may monkeypatch SECRET_KEY; if
    #   their Settings instance was instantiated first, JWT tokens signed
    #   with our secret will fail verification against the cached secret).
    # - connection.engine (other tests may swap it to file-based)
    # - SessionLocal (must remain bound to our in-memory engine)
    import app.core.rate_limiter as rl
    import app.config as config_mod
    import app.database.connection as conn_mod
    import app.database.session as sess_mod
    import app.core.security as sec_mod

    rl._rate_limiter = None
    rl.refresh_settings()
    config_mod._settings_instance = None  # force Settings() re-read
    sec_mod.refresh_settings()  # force security module to re-read settings
    settings = rl.get_settings()
    try:
        settings.RATE_LIMIT_ENABLED = False
    except Exception:
        pass

    # Restore in-memory engine
    conn_mod.engine = _test_engine
    sess_mod.SessionLocal = TestingSessionLocal

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
