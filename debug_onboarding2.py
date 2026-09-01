#!/usr/bin/env python
import os
import sys
from pathlib import Path

print("="*50)
print("Debugging import issue")
print("="*50)

print(f"Current working directory: {os.getcwd()}")
print(f"__file__: {__file__}")
print(f"Path(__file__): {Path(__file__)}")
print(f"Path(__file__).parent: {Path(__file__).parent}")
print(f"Path(__file__).parent.parent: {Path(__file__).parent.parent}")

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
print(f"Backend path: {backend_path}")
print(f"Backend path exists: {backend_path.exists()}")

if str(backend_path) not in sys.path:
    sys.path.insert(0, str(backend_path))
    print(f"Added {backend_path} to sys.path at position 0")
else:
    print(f"{backend_path} already in sys.path")

print(f"sys.path[0]: {sys.path[0]}")
print(f"Contents of sys.path[0]: {os.listdir(sys.path[0])}")

# Check if there's an app directory in sys.path[0]
app_dir = Path(sys.path[0]) / "app"
print(f"App directory: {app_dir}")
print(f"App directory exists: {app_dir.exists()}")
if app_dir.exists():
    print(f"Contents of app directory: {os.listdir(app_dir)}")
    app_database_dir = app_dir / "database"
    print(f"App database directory: {app_database_dir}")
    print(f"App database directory exists: {app_database_dir.exists()}")
    if app_database_dir.exists():
        print(f"Contents of app/database: {os.listdir(app_database_dir)}")

# Now try to import
try:
    from app.database.base import Base
    print("SUCCESS: imported app.database.base")
except Exception as e:
    print(f"FAILED: import app.database.base: {e}")
    import traceback
    traceback.print_exc()
    # Let's also check if we can import the app module directly
    try:
        import app
        print("SUCCESS: imported app")
    except Exception as e2:
        print(f"FAILED: import app: {e2}")
        traceback.print_exc()
    sys.exit(1)

# Import all ORM model modules
print("\nImporting model modules...")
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
        print(f"SUCCESS: imported {_mod}")
    except Exception as e:
        print(f"FAILED: import {_mod}: {e}")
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
    print("\nSUCCESS: onboarding_states table exists")
else:
    print("\nFAILED: onboarding_states table MISSING")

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
    print("SUCCESS: Session created successfully")

    # Test querying
    from app.modules.onboarding.models import OnboardingState
    result = session.query(OnboardingState).first()
    if result:
        print(f"SUCCESS: Query successful, found onboarding state with id {result.id}")
    else:
        print("SUCCESS: Query successful, found no onboarding states (expected for fresh DB)")

    session.close()
except Exception as e:
    print(f"FAILED: Session error: {e}")
    import traceback
    traceback.print_exc()