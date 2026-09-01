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

from app.database.base import Base
from app.database import connection, session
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
    "app.modules.onboarding.models",
]:
    importlib.import_module(_mod)

# Create the same in-memory engine as used in the tests
test_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=__import__('sqlalchemy.pool').StaticPool,
)
# Replace the engine in the connection module
connection.engine = test_engine
# Replace the SessionLocal in the session module
session.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

# Create all tables
print("DEBUG: Tables in metadata before create_all:", list(Base.metadata.tables.keys()))
Base.metadata.create_all(test_engine)
print("DEBUG: Tables created in test_engine:", list(Base.metadata.tables.keys()))

# Check if onboarding_states is in the list
if 'onboarding_states' in Base.metadata.tables:
    print("SUCCESS: onboarding_states table is in metadata")
else:
    print("ERROR: onboarding_states table is NOT in metadata")
    # Let's see what tables we have
    for table in Base.metadata.tables.keys():
        print(f"  - {table}")