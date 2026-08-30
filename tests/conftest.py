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
]:
    importlib.import_module(_mod)

from app.main import app
from app.config import Settings

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, Session
from typing import Generator, Callable

# Create all tables once at session start
Base.metadata.create_all(_test_engine)

TestingSessionLocal = session.SessionLocal


def _truncate_all_tables(session: Session):
    """Delete all rows from all mapped tables to provide clean isolation."""
    # Reverse-ordered to respect FK constraints
    for table in reversed(Base.metadata.sorted_tables):
        session.execute(text(f"DELETE FROM {table.name}"))
    session.commit()


@pytest.fixture(scope="function")
def db_session() -> Generator[Session, None, None]:
    """Provides a database session for a test with clean state per test."""
    session = TestingSessionLocal()
    try:
        # Ensure clean state
        _truncate_all_tables(session)
        yield session
    finally:
        _truncate_all_tables(session)
        session.close()


@pytest.fixture(scope="function")
def client(db_session) -> Generator[TestClient, None, None]:
    """Creates a new TestClient instance that uses the override database."""
    from app.core.dependencies import get_db

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()