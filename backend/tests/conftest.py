"""
Backend tests conftest — mirrors the root conftest so the
backend/tests/* files can be discovered and run in isolation
(e.g. `pytest backend/tests/test_security_fixes.py`).

The root-level tests/conftest.py is auto-loaded only when
pytest is invoked on `tests/` or the full tree; when pytest is
pointed at backend/tests/ directly, this file is the conftest
that runs.
"""

import os
import sys
from pathlib import Path

# Test environment — must be set BEFORE any app imports
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["AUTH_COOKIE_SECURE"] = "false"  # TestClient is HTTP
os.environ["AUTH_COOKIE_SAMESITE"] = "lax"
os.environ["SECRET_KEY"] = "test-secret-key-for-testing-purposes-only"

# Ensure the backend/ directory is on sys.path so `from app...` works
backend_path = str(Path(__file__).parent.parent)
if backend_path not in sys.path:
    sys.path.insert(0, backend_path)

# In-memory SQLite test engine (StaticPool so connections share state)
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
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
]:
    importlib.import_module(_mod)

# Now load the app — this also imports every service module
from app.main import app  # noqa: E402

# Re-bind SessionLocal on every service module that captured a reference at
# import time. Without this, `auth.service.create_user` etc. would silently
# write to the real database (sqlite:///./guriq.db) and the tests would
# observe "email already registered" errors from leftover rows.
def _patch_sessionlocal_into_all_modules() -> None:
    candidates = [
        "app.modules.auth.service",
        "app.modules.missions.persistence",
        "app.modules.missions.service",
        "app.modules.roadmap.persistence",
        "app.modules.roadmap.service",
        "app.modules.ai.persistence",
        "app.modules.ai.service",
        "app.modules.memory.service",
        "app.modules.users.service",
        "app.modules.onboarding.service",
        "app.modules.evaluations.service",
        "app.modules.introduction.service",
        "app.modules.progress",
        "app.services.growth",
    ]
    for name in candidates:
        mod = sys.modules.get(name)
        if mod is not None and hasattr(mod, "SessionLocal"):
            setattr(mod, "SessionLocal", TestingSessionLocal)


_patch_sessionlocal_into_all_modules()

# Create the schema in the in-memory engine
Base.metadata.create_all(_test_engine)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session
from typing import Generator


def _truncate_all_tables(session: Session) -> None:
    for table in reversed(Base.metadata.sorted_tables):
        session.execute(text(f"DELETE FROM {table.name}"))
    session.commit()


@pytest.fixture(scope="function")
def db_session() -> Generator[Session, None, None]:
    """Clean per-test in-memory database session."""
    session = TestingSessionLocal()
    try:
        _truncate_all_tables(session)
        yield session
    finally:
        _truncate_all_tables(session)
        session.close()


@pytest.fixture(scope="function")
def client(db_session) -> Generator[TestClient, None, None]:
    """FastAPI TestClient wired to the in-memory engine via get_db override."""
    from app.core.dependencies import get_db

    # Hard-reset cross-test contamination before each test:
    # - Rate limiter (tests/test_rate_limiting.py flips RATE_LIMIT_ENABLED=true
    #   and accumulates per-identity counters; we don't want that leaking).
    # - Settings singleton (tests/test_rate_limiting.py monkeypatches
    #   SECRET_KEY to a different value; if its Settings instance was
    #   instantiated first, JWT tokens signed with our secret will fail
    #   verification against the cached secret).
    # - connection.engine (test_rate_limiting uses sqlite:///./test_ratelimit_tmp.db
    #   and may have swapped the module-level engine pointer).
    import app.core.rate_limiter as rl
    import app.config as config_mod
    import app.database.connection as conn_mod
    import app.database.session as sess_mod

    rl._rate_limiter = None
    rl.refresh_settings()
    config_mod._settings_instance = None  # force Settings() re-read

    # Force-disable rate limiting for non-rate-limit tests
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
