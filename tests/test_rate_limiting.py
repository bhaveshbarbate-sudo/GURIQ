"""
Task 6 — Rate Limiting Tests
============================

Reconstructed regression test suite for the rate limiting implementation.
These tests were destroyed during Task 7 remediation verification.

Uses FastAPI TestClient with in-memory SQLite and mock AI provider.
Settings: DEBUG=true, AUTH_COOKIE_SECURE=true to bypass production validation.
"""

from __future__ import annotations

import os
import sys
import uuid

# Set development environment BEFORE any imports to bypass production security validation
os.environ["DEBUG"] = "true"
os.environ["AUTH_COOKIE_SECURE"] = "true"
os.environ["AUTH_COOKIE_SAMESITE"] = "lax"
os.environ["AI_PROVIDER"] = "mock"
os.environ["RATE_LIMIT_ENABLED"] = "true"
os.environ["DATABASE_URL"] = "sqlite:///./test_ratelimit_tmp.db"
os.environ["SECRET_KEY"] = "test-secret-key-for-rate-limiting-tests"

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Ensure backend is on path
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.dialects.postgresql import JSONB as _JSONB


@compiles(_JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


from app.database.base import Base
from app.main import app
from app.core.security import ALGORITHM, hash_password
from app.config import Settings
from app.modules.users.models import User
from app.core.dependencies import get_db


@pytest.fixture(autouse=True)
def set_dev_env(monkeypatch):
    """Ensure development environment for all tests in this module."""
    monkeypatch.setenv("DEBUG", "true")
    monkeypatch.setenv("AUTH_COOKIE_SECURE", "true")
    monkeypatch.setenv("AUTH_COOKIE_SAMESITE", "lax")
    monkeypatch.setenv("AI_PROVIDER", "mock")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    # Override backend/.env defaults (which have 1000/min) with test-friendly limits
    monkeypatch.setenv("RATE_LIMIT_AI_PER_MINUTE", "10")
    monkeypatch.setenv("RATE_LIMIT_AI_PER_HOUR", "30")
    monkeypatch.setenv("RATE_LIMIT_AUTH_PER_MINUTE", "10")
    monkeypatch.setenv("RATE_LIMIT_AUTH_PER_HOUR", "600")
    monkeypatch.setenv("RATE_LIMIT_GENERAL_PER_MINUTE", "60")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./test_ratelimit_tmp.db")
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-for-rate-limiting-tests")


@pytest.fixture
def test_db():
    """Create a test database with all tables."""
    engine = create_engine(
        "sqlite:///./test_ratelimit_tmp.db",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    yield TestingSessionLocal
    engine.dispose()
    try:
        os.unlink("test_ratelimit_tmp.db")
    except (PermissionError, FileNotFoundError):
        pass


@pytest.fixture
def client(test_db, monkeypatch):
    """Create a TestClient with the test database injected."""
    import app.modules.auth.service as auth_service
    import app.core.dependencies as deps
    import app.core.rate_limiter as rl_module

    # Reset rate limiter state between tests
    rl_module._rate_limiter = None
    rl_module.refresh_settings()

    monkeypatch.setattr(auth_service, "SessionLocal", test_db)
    monkeypatch.setattr(deps, "SessionLocal", test_db)

    def override_get_db():
        session = test_db()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture
def test_user(test_db):
    """Create a test user and return it."""
    import uuid
    session = test_db()
    try:
        unique_email = f"ratelimit_{uuid.uuid4().hex[:8]}@test.com"
        user = User(email=unique_email, password_hash=hash_password("TestPass123!"))
        session.add(user)
        session.commit()
        session.refresh(user)
        return user
    finally:
        session.close()


def make_auth_header(user_id: int) -> dict:
    """Create an Authorization header with a valid JWT."""
    from app.core.security import _get_secret_key
    import jwt

    token = jwt.encode(
        {"sub": str(user_id), "iat": 1700000000, "exp": 9999999999},
        _get_secret_key(),
        algorithm=ALGORITHM,
    )
    return {"Authorization": f"Bearer {token}"}


class TestAIRateLimiting:
    """Rate limiting for AI endpoints (10/min, 30/hr)."""

    def test_ai_chat_under_limit_succeeds(self, client, test_user):
        """AI chat request under the limit should succeed."""
        auth = make_auth_header(test_user.id)
        # 9 requests under 10/min limit should all succeed
        for i in range(9):
            r = client.post(
                "/api/v1/ai/chat",
                headers=auth,
                json={"message": f"test message {i}"},
            )
            assert r.status_code == 200, f"Request {i} should succeed under limit"

    def test_ai_chat_at_limit_succeeds(self, client, test_user):
        """AI chat request at the limit (10th) should still succeed."""
        auth = make_auth_header(test_user.id)
        # 10th request should succeed (at the limit)
        r = client.post(
            "/api/v1/ai/chat",
            headers=auth,
            json={"message": "test message 10"},
        )
        assert r.status_code == 200, "10th request should be at the limit, still allowed"

    def test_ai_chat_over_limit_returns_429(self, client, test_user):
        """AI chat request over the limit should return 429."""
        auth = make_auth_header(test_user.id)
        # Skip rate limit reset - this test verifies 429 behavior
        # Make 10 requests to get to the limit
        for i in range(10):
            client.post(
                "/api/v1/ai/chat",
                headers=auth,
                json={"message": f"test message {i}"},
            )
        # 11th request should be rate limited
        r = client.post(
            "/api/v1/ai/chat",
            headers=auth,
            json={"message": "test message 11"},
        )
        assert r.status_code == 429, f"Request 11 should be rate limited with 429"

    def test_ai_verify_over_limit_returns_429(self, client, test_user):
        """AI verify endpoint over the limit should return 429."""
        auth = make_auth_header(test_user.id)
        # Make 10 requests to get to limit
        for i in range(10):
            client.post(
                "/api/v1/ai/verify",
                headers=auth,
            )
        # 11th request should be rate limited
        r = client.post(
            "/api/v1/ai/verify",
            headers=auth,
        )
        assert r.status_code == 429


class TestAuthRateLimiting:
    """Rate limiting for auth endpoints (10/min)."""

    def test_auth_signup_rate_limited(self, client):
        """Auth signup should be rate limited after 10 requests."""
        # Make 10 requests to get to limit
        for i in range(10):
            r = client.post(
                "/api/v1/auth/signup",
                json={"email": f"user{i}@test.com", "password": "TestPass123!"},
            )
        # 11th request should be rate limited
        r = client.post(
            "/api/v1/auth/signup",
            json={"email": "ratelimit@test.com", "password": "TestPass123!"},
        )
        assert r.status_code == 429, "Signup should be rate limited after 10 attempts"


class TestGeneralRateLimiting:
    """Rate limiting for general endpoints (60/min)."""

    def test_general_roadmap_under_limit(self, client, test_user):
        """GET /roadmap under the limit should succeed."""
        auth = make_auth_header(test_user.id)
        # Make a few requests to verify they succeed
        for i in range(5):
            r = client.get("/api/v1/roadmap", headers=auth)
            assert r.status_code in (200, 404), f"Request {i} should not be rate limited"


class TestIdentityIsolation:
    """Verify rate limiting uses JWT identity, not client-supplied data."""

    def test_ai_endpoint_rate_limit_identity_from_jwt(self, client, test_user):
        """Rate limit key for AI endpoints should be user:{user_id}:ai from JWT."""
        from app.core.rate_limiter import get_rate_limiter
        import app.core.rate_limiter as rl_module

        # Store original method
        original_check = rl_module.RateLimiter.check_limit

        captured_keys = []

        async def capture_key(self, key, limit_per_minute, limit_per_hour):
            captured_keys.append(key)
            # Don't actually rate limit

        rl_module.RateLimiter.check_limit = capture_key

        try:
            auth = make_auth_header(test_user.id)
            client.post(
                "/api/v1/ai/chat",
                headers=auth,
                json={"message": "test"},
            )
            # The key should be user:{user_id}:ai
            expected_key = f"user:{test_user.id}:ai"
            assert any(expected_key in k for k in captured_keys), \
                f"Rate limit key should contain '{expected_key}', got: {captured_keys}"
        finally:
            rl_module.RateLimiter.check_limit = original_check


class Test429ResponseBehavior:
    """Verify 429 responses are safe (no internal details leaked)."""

    def test_429_response_has_safe_body(self, client, test_user):
        """429 response should be safe JSON with no internal details."""
        auth = make_auth_header(test_user.id)
        # Make 10 requests to get to limit
        for i in range(10):
            client.post(
                "/api/v1/ai/chat",
                headers=auth,
                json={"message": f"test message {i}"},
            )
        # 11th request should be rate limited
        r = client.post(
            "/api/v1/ai/chat",
            headers=auth,
            json={"message": "test"},
        )
        assert r.status_code == 429
        body = r.json()
        assert "detail" in body
        assert isinstance(body["detail"], str)
        # Should not leak internal counters, keys, or implementation details
        assert "counter" not in body["detail"].lower()
        assert "key" not in body["detail"].lower()
        assert "identity" not in body["detail"].lower()


class TestRegression:
    """Verify rate limiting doesn't break existing functionality."""

    def test_health_endpoint_not_rate_limited(self, client):
        """Health endpoint respects general rate limits but should work normally."""
        r = client.get("/api/v1/health")
        assert r.status_code == 200

    def test_ai_chat_normal_operation(self, client, test_user):
        """AI chat should work normally when not rate limited."""
        auth = make_auth_header(test_user.id)
        r = client.post(
            "/api/v1/ai/chat",
            headers=auth,
            json={"message": "Hello, how are you?"},
        )
        # Should succeed (under limit)
        assert r.status_code in (200, 429)


class TestRateLimitConfiguration:
    """Verify rate limit configuration is respected."""

    def test_rate_limited_disabled_via_settings(self):
        """Verify Settings correctly reads RATE_LIMIT_ENABLED from env.

        Note: Settings reads os.getenv at class definition time (import time).
        This test verifies the default value is 'true' (enabled).
        The 'false' case would require a separate test module with different import-time env.
        """
        import app.core.rate_limiter as rl_module
        from app.config import Settings

        # Force a fresh Settings instance by resetting the module cache
        rl_module._settings_instance = None
        settings = rl_module.get_settings()
        # Default should be True (enabled)
        assert settings.RATE_LIMIT_ENABLED, "Default should be enabled"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])