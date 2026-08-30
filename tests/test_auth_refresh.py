"""
Authentication Tests — Refresh Token, Rotation, Reuse Detection, Logout
========================================================================

Tests cover the full authentication lifecycle:
1. Signup, login, access token
2. Refresh token rotation
3. Reuse detection / token family revocation
4. Logout / revocation
5. Cookie security (HttpOnly, SameSite, Secure)
6. Isolation between users

Uses FastAPI TestClient with in-memory SQLite database.
"""

import os
import sys

# Set test environment BEFORE importing app — tests use development configuration.
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["DATABASE_URL"] = "sqlite:///./test_auth_tmp.db"
os.environ["RATE_LIMIT_ENABLED"] = "false"

import tempfile
from pathlib import Path
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from jose import jwt

# Ensure backend is on path
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.dialects.postgresql import JSONB as _JSONB


@compiles(_JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


from app.database.base import Base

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

from app.main import app
from app.config import Settings
from app.core.security import (
    _get_secret_key,
    ALGORITHM,
    hash_password,
    hash_refresh_token,
    generate_refresh_token,
)
from app.modules.users.models import User
from app.modules.auth.models import RefreshToken
from app.core.dependencies import get_db
from app.database.session import SessionLocal as OriginalSessionLocal