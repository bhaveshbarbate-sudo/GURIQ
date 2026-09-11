"""
Test utilities for creating and managing test data.
"""

import os
import sys
import jwt
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.config import Settings
from app.core.security import hash_password, create_access_token
from app.modules.users.models import User
from app.database.session import SessionLocal as OriginalSessionLocal


def create_test_user(
    session: sessionmaker,
    email: str = "test@example.com",
    password: str = "Password123!",
    full_name: str = "Test User",
    is_active: bool = True,
) -> User:
    """Create a test user directly in the database."""
    from app.modules.users.models import User
    from app.core.security import hash_password

    user = User(
        email=email,
        password_hash=hash_password(password),
        full_name=full_name,
        is_active=is_active,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def make_auth_header(user_id: int) -> dict:
    """Create an Authorization header with a valid JWT."""
    token = create_access_token(str(user_id))
    return {"Authorization": f"Bearer {token}"}


def force_mock_provider(monkeypatch):
    """Ensure AI provider is mocked for all tests."""
    monkeypatch.setenv("AI_PROVIDER", "mock")
    # Also patch any services that might have cached the provider
    import app.modules.ai.providers as providers
    monkeypatch.setattr(providers, "provider", None)


def isolated_test_client() -> TestClient:
    """Create a completely isolated test client."""
    # Set up test environment
    os.environ["DEBUG"] = "true"
    os.environ["AI_PROVIDER"] = "mock"
    os.environ["RATE_LIMIT_ENABLED"] = "false"
    os.environ["AUTH_COOKIE_SECURE"] = "true"
    os.environ["AUTH_COOKIE_SAMESITE"] = "lax"
    os.environ["SECRET_KEY"] = "test-secret-key-for-testing-purposes-only"
    os.environ["DATABASE_URL"] = "sqlite:///./test_isolated.db"

    # Create test database
    engine = create_engine(
        "sqlite:///./test_isolated.db",
        connect_args={"check_same_thread": False},
        poolclass=sessionmaker(autocommit=False, autoflush=False).pool.__class__,
    )

    from app.database.base import Base
    Base.metadata.create_all(engine)

    # Create session
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionLocal()

    # Create test user
    user = User(
        email="test@isolated.com",
        password_hash=hash_password("Password123!"),
    )
    session.add(user)
    session.commit()
    session.refresh(user)

    # Create app instance with test DB
    def override_get_db():
        session = SessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    # Cleanup
    app.dependency_overrides.clear()
    session.close()
    engine.dispose()


def get_db():
    """Get a test database session."""
    from app.database.session import SessionLocal
    from app.core.dependencies import get_db as get_db_original

    # This is a simplified version for utility functions
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


# Ensure we can import app
from app import main


# Ensure the app is properly initialized
main.app