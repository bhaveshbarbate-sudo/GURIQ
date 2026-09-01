#!/usr/bin/env python3
"""Test conftest.py client fixture"""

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
os.environ["DATABASE_URL"] = "sqlite:///./test_conftest.db"

sys.path.insert(0, str(Path(__file__).parent / "backend"))

from fastapi.testclient import TestClient
from app.main import app
from app.database.base import Base
from app.database.connection import engine
from app.database.session import SessionLocal
from app.core.dependencies import get_db
from app.core.security import hash_password, verify_password
from sqlalchemy.orm import sessionmaker
from app.modules.users.models import User

def override_get_db(db_session):
    """Override dependency for testing"""
    try:
        yield db_session
    finally:
        pass

def test_conftest_client_fixture():
    """Test that the conftest.py client fixture works"""
    # Create tables
    Base.metadata.create_all(bind=engine)

    # Create a db session like the fixture would
    connection = engine
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=connection,
    )
    db_session = TestingSessionLocal()

    try:
        # Apply override like the fixture does
        app.dependency_overrides[get_db] = override_get_db(db_session)
        client = TestClient(app)

        try:
            # 1. Signup
            print("=== SIGNUP ===")
            signup_response = client.post(
                "/api/v1/auth/signup",
                json={
                    "email": "conftest@example.com",
                    "password": "password123",
                    "full_name": "Conftest User"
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
                    "email": "conftest@example.com",
                    "password": "password123"
                }
            )
            print(f"Login status: {login_response.status_code}")
            print(f"Login response: {login_response.json()}")

            if login_response.status_code != 200:
                print("Login failed!")
                # Debug: check what's in the database
                user = db_session.query(User).filter(User.email == "conftest@example.com").first()
                if user:
                    print(f"User found in DB: {user.email}")
                    print(f"Password hash: {user.password_hash}")
                    test_hash = hash_password("password123")
                    print(f"Hash of 'password123': {test_hash}")
                    print(f"Passwords match: {verify_password('password123', user.password_hash)}")
                else:
                    print("User NOT found in DB!")
                return

            print("SUCCESS: Both signup and login worked!")

        finally:
            # Clear override like the fixture does
            app.dependency_overrides.clear()

    finally:
        db_session.close()

if __name__ == "__main__":
    test_conftest_client_fixture()