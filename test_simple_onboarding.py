#!/usr/bin/env python3
"""
Simple test for onboarding completion service
"""

import os
import sys
from pathlib import Path

# Set test environment BEFORE any imports
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["AUTH_COOKIE_SECURE"] = "false"
os.environ["AUTH_COOKIE_SAMESITE"] = "lax"
os.environ["SECRET_KEY"] = "test-secret-key-for-testing-purposes-only"

# Add the backend directory to the path
backend_path = str(Path(__file__).parent.parent / "backend")
if backend_path not in sys.path:
    sys.path.insert(0, backend_path)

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

# Now import the app modules
from app.database.base import Base
from app.modules.users.models import User
from app.modules.onboarding.service import complete_onboarding, get_state_for_user

# Create all tables
Base.metadata.create_all(test_engine)

from sqlalchemy.orm import Session

def _truncate_all_tables(session: Session):
    """Delete all rows from all mapped tables to provide clean isolation."""
    # Reverse-ordered to respect FK constraints
    for table in reversed(Base.metadata.sorted_tables):
        session.execute(text(f"DELETE FROM {table.name}"))
    session.commit()

# Override the get_db dependency in the service to use our test engine
# But note: the service uses SessionLocal from app.database.session
# We have to replace that too.
session.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

print("=== CREATE USER ===")
test_email = f"debug_{uuid.uuid4().hex[:8]}@test.com"
# We'll create a user directly in the database
session_local = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)()
try:
    user = User(
        email=test_email,
        password_hash="$2b$12$EixZaYVK1fsbw1ZfbX3OXePaWxn96p36WQoeG6Lruj3vjPGga31lW",  # hashed "secret"
        full_name="Debug Test User",
    )
    session_local.add(user)
    session_local.commit()
    session_local.refresh(user)
    print(f"Created user: id={user.id}, email={user.email}")
except Exception as e:
    print(f"Error creating user: {e}")
    import traceback
    traceback.print_exc()
finally:
    session_local.close()

print("\n=== GET USER FROM DB ===")
session_local = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)()
try:
    user = session_local.query(User).filter(User.email == test_email).first()
    if user is None:
        print("ERROR: User not found in database")
        sys.exit(1)
    print(f"Found user: id={user.id}, email={user.email}")
finally:
    session_local.close()

print("\n=== TEST ONBOARDING COMPLETION SERVICE ===")
try:
    # Test get_state_for_user first
    state = get_state_for_user(user)
    print(f"Initial onboarding state: status={state.status}, current_stage={state.current_stage}")

    # Now test complete_onboarding
    print("Calling complete_onboarding...")
    completed_state = complete_onboarding(user)
    print(f"After completion: status={completed_state.status}, current_stage={completed_state.current_stage}")
    print(f"Completed at: {completed_state.completed_at}")
    print("SUCCESS: Onboarding completed without error")
except Exception as e:
    print(f"Error during onboarding completion: {e}")
    import traceback
    traceback.print_exc()
finally:
    if 'session_local' in locals():
        session_local.close()