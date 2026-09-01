"""
Debug script that uses the test fixtures from test_auth_refresh.py
"""
import os
import sys
import tempfile
from pathlib import Path
from datetime import datetime, timedelta, timezone

# Set test environment BEFORE importing app — tests use development configuration.
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["DATABASE_URL"] = "sqlite:///./test_auth_tmp.db"
os.environ["RATE_LIMIT_ENABLED"] = "false"

# Ensure backend is on path
backend_path = str(Path(__file__).parent / "backend")
if backend_path not in sys.path:
    sys.path.insert(0, backend_path)

import pytest
from fastapi.testclient import TestClient
from jose import jwt

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.dialects.postgresql import JSONB as _JSONB


@compiles(_JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


from app.database.base import Base

# Import all ORM model modules so that Base.metadata includes the full schema.
import importlib
for _mod in [
    "app.modules.users.models",
    "app.modules.auth.models",
    "app.modules.ai.models",
    "app.modules.missions.models",
    "app.modules.roadmap.models",
    "app.modules.memory.models",
    "app.modules.evaluations.models",
    "app.models.user_progress",
]:
    importlib.import_module(_mod)

from app.main import app
from app.core.security import (
    _get_secret_key,
    ALGORITHM,
    hash_password,
    hash_refresh_token,
    generate_refresh_token,
)
from app.config import Settings
from app.modules.users.models import User
from app.modules.auth.models import RefreshToken
from app.core.dependencies import get_db
from app.database.session import SessionLocal as OriginalSessionLocal


# This replicates the exact test fixtures from test_auth_refresh.py

def test_db():
    """Create a test database with all tables including refresh_tokens."""
    db_fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(db_fd)

    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )

    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    yield TestingSessionLocal

    engine.dispose()
    try:
        os.unlink(db_path)
    except PermissionError:
        pass


def client(test_db, monkeypatch):
    """Create a TestClient with the test database injected."""
    # Patch SessionLocal in all modules that import it
    import app.modules.auth.service as auth_service
    import app.core.dependencies as deps

    monkeypatch.setattr(auth_service, "SessionLocal", test_db)
    monkeypatch.setattr(deps, "SessionLocal", test_db)

    # Also override the get_db dependency for protected endpoints
    def override_get_db():
        session = test_db()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def test_user_factory(test_db):
    """Factory to create test users using the test database."""
    def _create(email: str = "test@example.com", password: str = "password123", full_name: str = None):
        session = test_db()
        try:
            user = User(
                email=email,
                password_hash=hash_password(password),
            )
            session.add(user)
            session.commit()
            session.refresh(user)
            return user
        finally:
            session.close()

    return _create


def test_valid_refresh_token_creates_new_access_token():
    """Replicate the exact test"""

    # Create test database
    db_fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(db_fd)

    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )

    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    # Patch SessionLocal in all modules that import it - DIRECT patching
    import app.modules.auth.service as auth_service
    import app.core.dependencies as deps

    print(f"Before patch - auth_service.SessionLocal: {auth_service.SessionLocal}")
    print(f"Before patch - deps.SessionLocal: {deps.SessionLocal}")

    auth_service.SessionLocal = TestingSessionLocal
    deps.SessionLocal = TestingSessionLocal

    print(f"After patch - auth_service.SessionLocal: {auth_service.SessionLocal}")
    print(f"After patch - deps.SessionLocal: {deps.SessionLocal}")

    # Also override the get_db dependency for protected endpoints
    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        # Create user using test_user_factory
        def _create(email: str = "test@example.com", password: str = "password123", full_name: str = None):
            session = TestingSessionLocal()
            try:
                user = User(
                    email=email,
                    password_hash=hash_password(password),
                )
                session.add(user)
                session.commit()
                session.refresh(user)
                return user
            finally:
                session.close()

        test_user_factory = _create
        test_user_factory("refreshuser@test.com", "password123")
        login_resp = test_client.post("/api/v1/auth/login", json={
            "email": "refreshuser@test.com",
            "password": "password123",
        })
        print(f"Login status: {login_resp.status_code}")
        if login_resp.status_code != 200:
            print(f"Login failed: {login_resp.text}")
            return

        print(f"Login cookies: {login_resp.cookies}")

        refresh_resp = test_client.post("/api/v1/auth/refresh")
        print(f"Refresh status: {refresh_resp.status_code}")
        if refresh_resp.status_code != 200:
            print(f"Refresh failed: {refresh_resp.text}")
            # Let's debug what's in the database
            db = TestingSessionLocal()
            try:
                # See if there's a refresh token for this user
                refresh_cookie = login_resp.cookies.get("refresh_token")
                if refresh_cookie:
                    token_hash = hash_refresh_token(refresh_cookie)
                    rt = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()
                    if rt:
                        print(f"Found token in DB: id={rt.id}, hash={rt.token_hash[:10]}, revoked_at={rt.revoked_at}")
                    else:
                        print("No token found in DB for hash")
                        # Let's see what's in the DB
                        all_tokens = db.query(RefreshToken).all()
                        token_info = []
                        for t in all_tokens:
                            token_info.append((t.id, t.token_hash[:10] if t.token_hash else None, t.revoked_at))
                        print(f'All tokens in DB: {token_info}')
                else:
                    print("No refresh cookie")
            finally:
                db.close()
        else:
            print("Refresh succeeded")
            data = refresh_resp.json()
            print(f"Response data: {data}")

    app.dependency_overrides.clear()
    engine.dispose()
    try:
        os.unlink(db_path)
    except PermissionError:
        pass


if __name__ == "__main__":
    test_valid_refresh_token_creates_new_access_token()