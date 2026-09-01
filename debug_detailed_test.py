"""
Detailed debug of the test flow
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

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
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

    # Test: create a user directly
    session = TestingSessionLocal()
    try:
        user = User(
            email="refreshuser@test.com",
            password_hash=hash_password("password123"),
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        print(f"Created user with id: {user.id}")
    finally:
        session.close()

    return TestingSessionLocal, db_path, engine


def run_test():
    TestingSessionLocal, db_path, engine = test_db()

    # Patch SessionLocal in all modules that import it
    import app.modules.auth.service as auth_service
    import app.core.dependencies as deps

    print(f"Before patch - auth_service.SessionLocal: {auth_service.SessionLocal}")
    print(f"Before patch - deps.SessionLocal: {deps.SessionLocal}")

    # Save original
    orig_auth_session = auth_service.SessionLocal
    orig_deps_session = deps.SessionLocal

    # Apply patches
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

    from fastapi.testclient import TestClient

    with TestClient(app) as test_client:
        print("\n--- Testing login ---")
        login_resp = test_client.post("/api/v1/auth/login", json={
            "email": "refreshuser@test.com",
            "password": "password123",
        })
        print(f"Login status: {login_resp.status_code}")
        if login_resp.status_code != 200:
            print(f"Login failed: {login_resp.text}")
        else:
            print("Login succeeded!")
            print(f"Login cookies: {login_resp.cookies}")

            print("\n--- Testing refresh ---")
            refresh_resp = test_client.post("/api/v1/auth/refresh")
            print(f"Refresh status: {refresh_resp.status_code}")
            if refresh_resp.status_code != 200:
                print(f"Refresh failed: {refresh_resp.text}")
            else:
                print("Refresh succeeded!")
                data = refresh_resp.json()
                print(f"Response data: {data}")

    app.dependency_overrides.clear()
    engine.dispose()
    try:
        os.unlink(db_path)
    except PermissionError:
        pass


if __name__ == "__main__":
    run_test()