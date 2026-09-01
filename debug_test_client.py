#!/usr/bin/env python3
"""Debug test client dependency override"""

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
os.environ["DATABASE_URL"] = "sqlite:///./debug_test.db"

sys.path.insert(0, str(Path(__file__).parent / "backend"))

from fastapi.testclient import TestClient
from app.main import app
from app.database.base import Base
from app.database.connection import engine
from app.database.session import SessionLocal
from app.core.dependencies import get_db
from sqlalchemy.orm import sessionmaker
from app.modules.users.models import User
from app.core.security import hash_password

def test_dependency_override():
    """Test that dependency override works correctly"""
    # Create tables
    Base.metadata.create_all(bind=engine)

    # Create a session for direct DB access
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=engine,
    )
    db_session = TestingSessionLocal()

    try:
        # Create a user directly in the DB
        db_user = User(
            email="direct@example.com",
            password_hash=hash_password("password123"),
        )
        db_session.add(db_user)
        db_session.commit()
        db_session.refresh(db_user)
        print(f"Created user directly in DB: {db_user.email} with ID {db_user.id}")

        # Now test with TestClient and dependency override
        def override_get_db():
            try:
                yield db_session
            finally:
                pass

        app.dependency_overrides[get_db] = override_get_db
        client = TestClient(app)

        # Try to login with the directly created user
        login_response = client.post(
            "/api/v1/auth/login",
            json={
                "email": "direct@example.com",
                "password": "password123"
            }
        )
        print(f"Login response status: {login_response.status_code}")
        print(f"Login response body: {login_response.json()}")

        app.dependency_overrides.clear()

    finally:
        db_session.close()

def test_full_flow_with_override():
    """Test full signup/login flow with dependency override"""
    # Create tables
    Base.metadata.create_all(bind=engine)

    # Create a session for the test
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=engine,
    )
    db_session = TestingSessionLocal()

    try:
        # Set up dependency override
        def override_get_db():
            try:
                yield db_session
            finally:
                pass

        app.dependency_overrides[get_db] = override_get_db
        client = TestClient(app)

        # 1. Signup
        print("=== SIGNUP ===")
        signup_response = client.post(
            "/api/v1/auth/signup",
            json={
                "email": "signup@example.com",
                "password": "password123",
                "full_name": "Signup User"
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
                "email": "signup@example.com",
                "password": "password123"
            }
        )
        print(f"Login status: {login_response.status_code}")
        print(f"Login response: {login_response.json()}")

        app.dependency_overrides.clear()

    finally:
        db_session.close()

if __name__ == "__main__":
    print("Testing dependency override with direct DB user:")
    test_dependency_override()
    print("\n" + "="*50 + "\n")
    print("Testing full flow with override:")
    test_full_flow_with_override()