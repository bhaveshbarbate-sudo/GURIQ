#!/usr/bin/env python3
"""Debug authentication flow"""

import os
import sys
from pathlib import Path

# Set test environment
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["AUTH_COOKIE_SECURE"] = "true"
os.environ["AUTH_COOKIE_SAMESITE"] = "lax"
os.environ["SECRET_KEY"] = "test-secret-key-for-testing-purposes-only"
os.environ["DATABASE_URL"] = "sqlite:///./debug_auth.db"

sys.path.insert(0, str(Path(__file__).parent / "backend"))

from fastapi.testclient import TestClient
from app.main import app
from app.database.base import Base
from app.database.connection import engine
from app.database.session import SessionLocal
from app.modules.users.models import User
from app.core.security import hash_password, verify_password

def test_auth_flow():
    """Test the complete auth flow"""
    # Create tables
    Base.metadata.create_all(bind=engine)

    client = TestClient(app)

    # 1. Signup
    print("=== SIGNUP ===")
    signup_response = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "debug@example.com",
            "password": "password123",
            "full_name": "Debug User"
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
            "email": "debug@example.com",
            "password": "password123"
        }
    )
    print(f"Login status: {login_response.status_code}")
    print(f"Login response: {login_response.json()}")

    if login_response.status_code != 200:
        print("Login failed!")
        # Let's check what's in the database
        db = SessionLocal()
        try:
            user = db.query(User).filter(User.email == "debug@example.com").first()
            if user:
                print(f"User found in DB: {user.email}")
                print(f"Password hash: {user.password_hash}")
                # Verify password
                test_hash = hash_password("password123")
                print(f"Hash of 'password123': {test_hash}")
                print(f"Passwords match: {verify_password('password123', user.password_hash)}")
            else:
                print("User NOT found in DB!")
        finally:
            db.close()
        return

    print("SUCCESS: Login worked!")

if __name__ == "__main__":
    test_auth_flow()