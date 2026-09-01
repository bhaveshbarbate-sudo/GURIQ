"""
Clean debug of the exact test that's failing
"""
import os
import sys
import tempfile
from pathlib import Path
from datetime import datetime, timedelta, timezone

# Set test environment BEFORE importing app — tests use development configuration.
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["DATABASE_URL"] = "sqlite:///./test_auth_tmp.db"
os.environ["RATE_LIMIT_ENABLED"] = "false"

# Ensure backend is on path
backend_path = str(Path(__file__).parent / "backend")
if backend_path not in sys.path:
    sys.path.insert(0, backend_path)

import pytest
from fastapi.testclient import TestClient
import jose.jwt as jwt

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool = StaticPool
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.dialects.postgresql import JSONB as _JSONB


@compiles(_JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


from app.database.base = Base
# Import all ORM model modules so that Base.metadata includes the full schema.
import importlib
for _mod in [
    "app.modules.users.models",
    "app.modules.auth.models",
    "app.modules.ai.models",
    "app.modules.missions.models",
    "app.modules.memory.models",
    "app.modules.evaluations.models",
    "app.models.user_progress",
]:
    importlib.import_module(_mod)

from app.main = app
from app.config = Settings
from app.core.security = (
    _get_secret_key,
    ALGORITHM,
    hash_password,
    hash_refresh_token,
    generate_refresh_token,
)
from app.modules.users.models = User
from app.modules.auth.models = RefreshToken
from app.core.dependencies = get_db
from app.database.session = SessionLocal as OriginalSessionLocal