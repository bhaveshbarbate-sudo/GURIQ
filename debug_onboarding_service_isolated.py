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

from app.database.base import Base
from app.database.session import SessionLocal
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Import all ORM model modules so that relationships are set up correctly.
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

# Create the same in-memory engine as used in the tests
test_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=__import__('sqlalchemy.pool').StaticPool,
)
# Create all tables
Base.metadata.create_all(test_engine)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

# Now import the app modules
from app.modules.onboarding.service import complete_onboarding, get_state_for_user
from app.modules.users.models import User
import uuid

# Override the get_db dependency in the service to use our test engine
# But note: the service uses SessionLocal from app.database.session
# We have to replace that too.
from app.database import session
session.SessionLocal = TestingSessionLocal

print("=== CREATE USER ===")
test_email = f"debug_{uuid.uuid4().hex[:8]}@test.com"
# We'll create a user directly in the database
session = TestingSessionLocal()
try:
    user = User(
        email=test_email,
        password_hash="hashed_password",  # In reality, this would be hashed
        full_name="Debug Test User",
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    print(f"Created user: id={user.id}, email={user.email}")
finally:
    session.close()

print("\n=== GET USER FROM DB ===")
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
    if 'session' in locals():
        session.close()