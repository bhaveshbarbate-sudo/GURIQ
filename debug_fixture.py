#!/usr/bin/env python3
"""Debug fixture behavior"""

import os
import sys
from pathlib import Path

# Set test environment BEFORE importing anything
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["AUTH_COOKIE_SECURE"] = "true"
os.environ["AUTH_COOKIE_SAMESITE"] = "lax"
os.environ["SECRET_KEY"] = "test-secret-key-for-testing-purposes-only"
os.environ["DATABASE_URL"] = "sqlite:///./debug_fixture.db"

sys.path.insert(0, str(Path(__file__).parent / "backend"))

from fastapi.testclient import TestClient
from app.main import app
from app.database.base import Base
from app.database.connection import engine
from app.database.session import SessionLocal
from app.core.dependencies import get_db
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.modules.users.models import User
from app.core.security import hash_password

def override_get_db():
    """Override dependency for testing"""
    connection = engine
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=connection,
        poolclass=StaticPool,
    )
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()

def test_with_manual_override():
    """Test with manual dependency override"""
    # Create tables
    Base.metadata.create_all(bind=engine)

    # Apply override
    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    try:
        # 1. Signup
        print("=== SIGNUP ===")
        signup_response = client.post(
            "/api/v1/auth/signup",
            json={
                "email": "fixture@example.com",
                "password": "password123",
                "full_name": "Fixture User"
            }
        )
        print(f"Signup status: {signup_response.status_code}")
        print(f"Signup response: {signup_response.json()}")

        if signup_response.status_code != 201:
            print("Signup failed!")
            return

        # 2. Login with same credentials
        print("\n=== LOGIN ===")
        login_response = client.post(
            "/api/v1/auth/login",
            json={
                "email": "fixture@example.com",
                "password": "password123"
            }
        )
        print(f"Login status: {login_response.status_code}")
        print(f"Login response: {login_response.json()}")

    finally:
        # Clear override
        app.dependency_overrides.clear()

if __name__ == "__main__":
    test_with_manual_override()