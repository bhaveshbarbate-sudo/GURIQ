#!/usr/bin/env python
import os
import sys
from pathlib import Path

# Set test environment BEFORE any app imports
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["AUTH_COOKIE_SECURE"] = "false"
os.environ["AUTH_COOKIE_SAMESITE"] = "lax"
os.environ["SECRET_KEY"] = "test-secret-key-for-testing-purposes-only"
os.environ["DATABASE_URL"] = "sqlite:///./test_isolated.db"

# Add the backend directory to the path
backend_path = Path(__file__).parent / "backend"
if str(backend_path) not in sys.path:
    sys.path.insert(0, str(backend_path))

from fastapi.testclient import TestClient
from app.main import app
from app.modules.onboarding.service import complete_onboarding, get_state_for_user
from app.modules.users.models import User
import uuid
from sqlalchemy.orm import sessionmaker
from app.database.base import Base
from sqlalchemy import create_engine

# Create the same in-memory engine as used in the tests
_test_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=__import__('sqlalchemy.pool').StaticPool,
)
# Create all tables
Base.metadata.create_all(_test_engine)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=_test_engine)

# Override the get_db dependency to use our test engine
from app.core.dependencies import get_db

def override_get_db():
    try:
        yield TestingSessionLocal()
    finally:
        pass

app.dependency_overrides[get_db] = override_get_db

client = TestClient(app)

print("=== SIGNUP ===")
test_email = f"debug_{uuid.uuid4().hex[:8]}@test.com"
signup_resp = client.post(
    "/api/v1/auth/signup",
    json={"email": test_email,
          "password": "password123",
          "full_name": "Debug Test User"},
)
print(f'Signup status: {signup_resp.status_code}')
if signup_resp.status_code != 201:
    print(f'Signup failed: {signup_resp.json()}')
    exit(1)

signup_data = signup_resp.json()
token = signup_data["access_token"]
headers = {"Authorization": f"Bearer {token}"}
print(f'Got token: {token[:20]}...')

print("\n=== GET USER FROM DB ===")
# Now we can use the same session as the TestClient
session = TestingSessionLocal()
try:
    user = session.query(User).filter(User.email == test_email).first()
    if user is None:
        print("ERROR: User not found in database")
        exit(1)
    print(f"Found user: id={user.id}, email={user.email}")
finally:
    session.close()

print("\n=== TEST ONBOARDING COMPLETION SERVICE ===")
try:
    # Test get_state_for_user first
    state = get_state_for_user(user)
    print(f"Initial onboarding state: status={state.status}, current_stage={state.current_stage}")

    # Now test complete_onboarding
    completed_state = complete_onboarding(user)
    print(f"After completion: status={completed_state.status}, current_stage={completed_state.current_stage}")
    print(f"Completed at: {completed_state.completed_at}")
except Exception as e:
    print(f"Error during onboarding completion: {e}")
    import traceback
    traceback.print_exc()
finally:
    # Clear the dependency override
    app.dependency_overrides.clear()
    if 'session' in locals():
        session.close()