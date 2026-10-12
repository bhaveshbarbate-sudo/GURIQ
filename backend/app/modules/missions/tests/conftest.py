"""Conftest for missions module tests.

Provides test fixtures and patches the database to use SQLite in-memory.
Mirrors the pattern used by content module tests.
"""

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

# Test environment — must be set BEFORE any app imports
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["AUTH_COOKIE_SECURE"] = "false"
os.environ["AUTH_COOKIE_SAMESITE"] = "lax"
os.environ["SECRET_KEY"] = "test-secret-key-for-testing-purposes-only"

# Ensure the backend/ directory is on sys.path so `from app...` works
backend_path = str(Path(__file__).parent.parent.parent.parent.parent)
if backend_path not in sys.path:
    sys.path.insert(0, backend_path)

# Use PostgreSQL if POSTGRES_TEST_URL is set, otherwise SQLite in-memory
_postgres_url = os.environ.get("POSTGRES_TEST_URL")
if _postgres_url:
    _test_engine = create_engine(_postgres_url)
else:
    from sqlalchemy.pool import StaticPool
    _test_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

# Patch the connection engine BEFORE importing any app modules
from app.database import connection
connection.engine = _test_engine

# Patch the SessionLocal factory on the session module
from app.database import session as _db_session
_db_session.SessionLocal = sessionmaker(
    autocommit=False, autoflush=False, bind=_test_engine,
    expire_on_commit=False,
)
TestingSessionLocal = _db_session.SessionLocal


# Import all model modules so Base.metadata is complete
from app.database.base import Base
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
    "app.modules.content.models",
]:
    importlib.import_module(_mod)

# Create all tables in the in-memory database (skip tables with unsupported CHECK constraints)
inspector = inspect(_test_engine)
existing_tables = set(inspector.get_table_names())

for table in Base.metadata.sorted_tables:
    if table.name not in existing_tables:
        try:
            table.create(bind=_test_engine, checkfirst=True)
        except Exception:
            pass  # Skip tables with unsupported constraints (e.g., CHECK with subqueries)

# Manually create content tables for SQLite compatibility
# (PostgreSQL CHECK constraints with subqueries and JSONB columns are not supported in SQLite)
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
            difficulty TEXT NOT NULL DEFAULT 'beginner',
            difficulty_explicitly_set INTEGER NOT NULL DEFAULT 0,
            difficulty_set_at DATETIME,
            created_at DATETIME NOT NULL
        )""",
    ]

    # Publication tables
    publication_table_defs = [
        """CREATE TABLE IF NOT EXISTS skill_publication (
            id TEXT PRIMARY KEY,
            skill_identity_id TEXT NOT NULL,
            skill_version_id TEXT NOT NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
            activated_at DATETIME NOT NULL,
            retired_at DATETIME,
            FOREIGN KEY(skill_identity_id) REFERENCES skill_identity(id) ON DELETE CASCADE,
            FOREIGN KEY(skill_version_id) REFERENCES skill_version(id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS lesson_publication (
            id TEXT PRIMARY KEY,
            lesson_identity_id TEXT NOT NULL,
            lesson_version_id TEXT NOT NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
            activated_at DATETIME NOT NULL,
            retired_at DATETIME,
            FOREIGN KEY(lesson_identity_id) REFERENCES lesson_identity(id) ON DELETE CASCADE,
            FOREIGN KEY(lesson_version_id) REFERENCES lesson_version(id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS exercise_publication (
            id TEXT PRIMARY KEY,
            exercise_identity_id TEXT NOT NULL,
            exercise_version_id TEXT NOT NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
            activated_at DATETIME NOT NULL,
            retired_at DATETIME,
            FOREIGN KEY(exercise_identity_id) REFERENCES exercise_identity(id) ON DELETE CASCADE,
            FOREIGN KEY(exercise_version_id) REFERENCES exercise_version(id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS evidence (
            id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            exercise_identity_id TEXT NOT NULL,
            exercise_version_id TEXT NOT NULL,
            submission_data TEXT NOT NULL,
            evaluation_result TEXT NOT NULL,
            created_at DATETIME NOT NULL,
            anonymized_at DATETIME,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY(exercise_identity_id) REFERENCES exercise_identity(id) ON DELETE CASCADE,
            FOREIGN KEY(exercise_version_id) REFERENCES exercise_version(id) ON DELETE CASCADE
        )""",
    ]

    all_table_defs = version_table_defs + publication_table_defs
    for sql in all_table_defs:
        try:
            conn.execute(text(sql))
        except Exception:
            pass
    conn.commit()

# Now load the app — this also imports every service module
from app.main import app  # noqa: E402


def _truncate_all_tables(session: Session) -> None:
    for table in reversed(Base.metadata.sorted_tables):
        try:
            session.execute(text(f"DELETE FROM {table.name}"))
        except Exception:
            pass  # Ignore missing tables
    session.commit()


@pytest.fixture(scope="function")
def db_session() -> Session:
    """Clean per-test in-memory database session."""
    session = TestingSessionLocal()
    try:
        _truncate_all_tables(session)
        yield session
    finally:
        _truncate_all_tables(session)
        session.close()


@pytest.fixture(scope="function")
def client(db_session: Session) -> TestClient:
    """FastAPI TestClient wired to the in-memory engine via get_db override."""
    from app.core.dependencies import get_db

    # Hard-reset cross-test contamination
    import app.core.rate_limiter as rl
    import app.config as config_mod
    import app.database.connection as conn_mod
    import app.database.session as sess_mod

    rl._rate_limiter = None
    rl.refresh_settings()
    config_mod._settings_instance = None

    settings = rl.get_settings()
    try:
        settings.RATE_LIMIT_ENABLED = False
    except Exception:
        pass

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


@pytest.fixture(scope="function")
def system_user(db_session: Session):
    """Create a system user for seeding operations (idempotent)."""
    from app.modules.users.models import User
    from app.core.security import get_password_hash

    # Check if user already exists to handle SharedPool test isolation
    existing = db_session.query(User).filter(User.email == "system@seed.test").first()
    if existing:
        return existing

    user = User(
        email="system@seed.test",
        password_hash=get_password_hash("test"),
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture(scope="function")
def seeded_db(db_session: Session, system_user):
    """Seed the database with canonical content and return the seed summary."""
    from app.modules.content.seed.structure import seed_structure

    summary = seed_structure(db_session)
    return summary
