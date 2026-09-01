#!/usr/bin/env python
import os
import sys
from pathlib import Path

# Set test environment BEFORE any app imports
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["AUTH_COOKIE_SECURE"] = "false"  # Note: the conftest sets this to false for TestClient
os.environ["AUTH_COOKIE_SAMESITE"] = "lax"
os.environ["SECRET_KEY"] = "test-secret-key-for-testing-purposes-only"
os.environ["DATABASE_URL"] = "sqlite:///./test_isolated.db"

# Ensure backend is on path BEFORE any app imports
backend_path = str(Path(__file__).parent.parent / "backend")
if backend_path not in sys.path:
    sys.path.insert(0, backend_path)

# Import app modules AFTER setting environment variables
from app.database.base import Base
# Import all ORM model modules so that Base.metadata includes the full schema.
import importlib
for _mod in [
    "app.models.user_progress",
    "app.modules.users.models",
    "app.modules.auth.models",
    "app.modules.ai.models",
    "app.modules.missions.models",
    "app.modules.memory.models",
    "app.modules.evaluations.models",
]:
    importlib.import_module(_mod)

from app.main import app
from app.config import Settings

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool
from typing import Generator, Callable

# ---------------------------------------------------------------------------
# In-memory SQLite engine — shared across the test session.
# StaticPool ensures the same connection is reused, so in-memory DB is visible
# to all sessions created from it.
# ---------------------------------------------------------------------------
_test_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

# Create all tables once at session start
Base.metadata.create_all(_test_engine)

TestingSessionLocal = sessionmaker(
    autocommit=False, autoflush=False, bind=_test_engine,
    expire_on_commit=False,
)


def _truncate_all_tables(session: Session):
    """Delete all rows from all mapped tables to provide clean isolation."""
    # Reverse-ordered to respect FK constraints
    for table in reversed(Base.metadata.sorted_tables):
        session.execute(text(f"DELETE FROM {table.name}"))
    session.commit()


# Override the get_db dependency
from app.core.dependencies import get_db

def override_get_db():
    try:
        yield TestingSessionLocal()
    finally:
        pass

app.dependency_overrides[get_db] = override_get_db

# Now create the TestClient
client = TestClient(app)

import uuid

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

print("\n=== SET PROFILE ===")
profile_resp = client.put(
    "/api/v1/users/me/profile",
    json={"future_goal": "Learn Python programming fundamentals"},
    headers=headers,
)
print(f'Profile set status: {profile_resp.status_code}')
if profile_resp.status_code != 200:
    print(f'Profile set failed: {profile_resp.json()}')
    exit(1)

print("\n=== COMPLETE ONBOARDING ===")
response = client.post("/api/v1/onboarding/complete", headers=headers)
print(f'Onboarding complete status: {response.status_code}')
if response.status_code != 200:
    print(f'Onboarding complete failed: {response.json()}')
    exit(1)
else:
    print('Onboarding complete succeeded!')
    print(f'Response: {response.json()}')

print("\n=== GET ROADMAP ===")
response = client.get("/api/v1/roadmap", headers=headers)
print(f'Roadmap status: {response.status_code}')
if response.status_code != 200:
    print(f'Roadmap failed: {response.json()}')
    exit(1)
else:
    print('Roadmap succeeded!')
    roadmap = response.json()
    print(f'Roadmap has phases: {"phases" in roadmap}')
    if "phases" in roadmap:
        print(f'Number of phases: {len(roadmap["phases"])}')

# Clear the override
app.dependency_overrides.clear()