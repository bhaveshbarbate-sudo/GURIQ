#!/usr/bin/env python
import os
import sys
from pathlib import Path

# Set test environment BEFORE any app imports
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["AUTH_COOKIE_SECURE"] = "true"
os.environ["AUTH_COOKIE_SAMESITE"] = "lax"
os.environ["SECRET_KEY"] = "test-secret-key-for-testing-purposes-only"
os.environ["DATABASE_URL"] = "sqlite:///./test_isolated.db"

# Add the backend directory to the path
backend_path = Path(__file__).parent / "backend"
if str(backend_path) not in sys.path:
    sys.path.insert(0, str(backend_path))

# Import app modules
try:
    from app.database.base import Base
    print("✓ Successfully imported app.database.base")
except Exception as e:
    print(f"✗ Failed to import app.database.base: {e}")
    sys.exit(1)

# Import all ORM model modules
import importlib
for _mod in [
    "app.models.user_progress",
    "app.modules.users.models",
    "app.modules.auth.models",
    "app.modules.ai.models",
    "app.modules.missions.models",
    "app.modules.memory.models",
    "app.modules.evaluations.models",
    "app.modules.onboarding.models",
]:
    try:
        importlib.import_module(_mod)
        print(f"✓ Imported {_mod}")
    except Exception as e:
        print(f"✗ Failed to import {_mod}: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

from app.main import app
from app.database.session import SessionLocal
from sqlalchemy import create_engine, inspect

# Create engine and check tables
engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=__import__('sqlalchemy.pool').StaticPool,
)

# Create all tables
Base.metadata.create_all(engine)

# Inspect tables
inspector = inspect(engine)
tables = inspector.get_table_names()
print("\nTables in database:")
for table in sorted(tables):
    print(f"  - {table}")

# Check specifically for onboarding_state table
if 'onboarding_states' in tables:
    print("\n✓ onboarding_states table exists")
else:
    print("\n✗ onboarding_states table MISSING")

# Check columns if table exists
if 'onboarding_states' in tables:
    columns = inspector.get_columns('onboarding_states')
    print("\nonboarding_states columns:")
    for col in columns:
        print(f"  - {col['name']}: {col['type']}")

# Test session creation
print("\nTesting session creation...")
try:
    session = SessionLocal(bind=engine)
    print("✓ Session created successfully")

    # Test querying
    from app.modules.onboarding.models import OnboardingState
    result = session.query(OnboardingState).first()
    print(f"✓ Query successful, found {result if result else 'no'} onboarding states")

    session.close()
except Exception as e:
    print(f"✗ Session error: {e}")
    import traceback
    traceback.print_exc()