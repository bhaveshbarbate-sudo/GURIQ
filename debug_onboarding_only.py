#!/usr/bin/env python3
"""
Test just the onboarding completion without roadmap generation
"""

import os
import sys
from pathlib import Path

# Set test environment BEFORE any imports
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["AUTH_COOKIE_SECURE"] = "false"  # Set to false for TestClient (HTTP)
os.environ["AUTH_COOKIE_SAMESITE"] = "lax"
os.environ["SECRET_KEY"] = "test-secret-key-for-testing-purposes-only"

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

# Create test engine and override the database engine and session
from app.database import connection, session
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

test_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=__import__('sqlalchemy.pool').StaticPool,
)
# Replace the engine in the connection module
connection.engine = test_engine
# Replace the SessionLocal in the session module
session.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

# Now import the app modules
from app.database.base import Base
from app.main import app
from app.core.security import hash_password, create_access_token
from app.core.dependencies import get_db
from app.modules.users.models import User
from app.modules.onboarding.service import complete_onboarding

# Create all tables
Base.metadata.create_all(test_engine)

from fastapi.testclient import TestClient

def _truncate_all_tables(session: Session):
    """Delete all rows from all mapped tables to provide clean isolation."""
    # Reverse-ordered to respect FK constraints
    for table in reversed(Base.metadata.sorted_tables):
        session.execute(text(f"DELETE FROM {table.name}"))
    session.commit()


# Override the get_db dependency to use our test database
app.dependency_overrides[get_db] = lambda: session.SessionLocal()

client = TestClient(app)

print("=== SIGNUP ===")
test_email = f"debug_{uuid.uuid4().hex[:8]}@test.com"
signup_resp = client.post(
    "/api/v1/auth/signup",
    json={"email": test_email,
          "password": "password123",
          "full_name": "Onboard Test User"},
)
print(f'Signup status: {signup_resp.status_code}')
if signup_resp.status_code != 201:
    print(f'Signup failed: {signup_resp.json()}')
    exit(1)

signup_data = signup_resp.json()
token = signup_data["access_token"]
headers = {"Authorization": f"Bearer {token}"}
print(f'Got token: {token[:20]}...')

print("\n=== SET PROFILE ===")
profile_resp = client.put(
    "/api/v1/users/me/profile",
    json={"future_goal": "Learn Python programming fundamentals"},
    headers=headers,
)
print(f'Profile set status: {profile_resp.status_code}')
if profile_resp.status_code != 200:
    print(f'Profile set failed: {profile_resp.json()}')
    # Continue anyway to test onboarding completion

print("\n=== COMPLETE ONBOARDING (WITHOUT ROADMAP GENERATION) ===")
# Let's try to call the onboarding completion endpoint directly
# But we'll modify it to not generate roadmap for testing
response = client.post("/api/v1/onboarding/complete", headers=headers)
print(f'Onboarding complete status: {response.status_code}')
if response.status_code != 200:
    print(f'Onboarding complete failed: {response.json()}')
    # Let's also try to call the service directly to see if it's a router issue
    from app.modules.onboarding.service import complete_onboarding
    from app.modules.users.models import User
    from app.database.base import Base
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    # Create a fresh session for direct service call
    test_engine2 = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=__import__('sqlalchemy.pool').StaticPool,
    )
    Base.metadata.create_all(test_engine2)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine2)
    session = TestingSessionLocal()
    try:
        user_obj = session.query(User).filter(User.email == test_email).first()
        if user_obj:
            print(f"Found user: {user_obj.id}")
            try:
                completed_state = complete_onboarding(user_obj)
                print(f"Direct service call succeeded: status={completed_state.status}")
            except Exception as e:
                print(f"Direct service call failed: {e}")
                import traceback
                traceback.print_exc()
        else:
            print("User not found in direct service call")
    finally:
        session.close()
else:
    print('Onboarding complete succeeded!')
    print(f'Response: {response.json()}')

# Clear the override
app.dependency_overrides.clear()