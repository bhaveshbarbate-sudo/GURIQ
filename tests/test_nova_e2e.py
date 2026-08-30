"""
Nova AI E2E Tests
=================
Tests covering the Nova AI integration and evaluation system (Phase 2.9c):
- GET  /ai/health          -> AI module health check (no auth)
- POST /ai/chat            -> Send message to Nova (auth required)
- POST /ai/verify          -> Verify real provider connectivity (auth required)
- GET  /evaluations/attempts/{attempt_id} -> List evaluations for attempt
- GET  /evaluations/attempts/{attempt_id}/{evaluation_type} -> Get specific evaluation

Uses FastAPI TestClient with in-memory SQLite database and the mock AI provider.
Test flow:
1. Signup a new user
2. Test AI health endpoint (no auth)
3. Test AI chat with mock provider
4. Test AI verify (should return not_configured in mock mode)
5. Full mission lifecycle to generate evaluations
6. Retrieve evaluations for completed attempt
7. Verify evaluation response structure and safety (no raw AI output leaked)
"""

from __future__ import annotations

import os
import sys
import tempfile
import uuid
from pathlib import Path

# Set test environment BEFORE importing app — tests use development configuration.
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["DATABASE_URL"] = "sqlite:///./test_nova_e2e_tmp.db"
os.environ["RATE_LIMIT_ENABLED"] = "false"

sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.dialects.postgresql import JSONB as _JSONB


@compiles(_JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


from app.database.base import Base
from app.main import app
from app.core.security import hash_password
from app.modules.users.models import User, Profile
from app.modules.roadmap.models import Roadmap
from app.modules.missions.models import Mission, MissionAttempt, Reflection
from app.modules.evaluations.models import AIEvaluation
from app.core.dependencies import get_db


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #


@pytest.fixture(autouse=True)
def force_mock_provider(monkeypatch):
    """Force mock provider for all tests in this module."""
    monkeypatch.setenv("AI_PROVIDER", "mock")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./test_nova_e2e_tmp.db")


@pytest.fixture
def test_db():
    """Create a fresh test database with all tables."""
    db_fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(db_fd)

    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )

    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    yield TestingSessionLocal

    engine.dispose()
    try:
        os.unlink(db_path)
    except PermissionError:
        pass


@pytest.fixture
def client(test_db, monkeypatch):
    """Create a TestClient with the test database injected."""
    import app.modules.auth.service as auth_service
    import app.modules.missions.persistence as mission_persistence
    import app.modules.roadmap.persistence as roadmap_persistence
    import app.modules.users.service as user_service
    import app.modules.evaluations.persistence as eval_persistence
    import app.core.dependencies as core_dependencies

    monkeypatch.setattr(auth_service, "SessionLocal", test_db)
    monkeypatch.setattr(mission_persistence, "SessionLocal", test_db)
    monkeypatch.setattr(roadmap_persistence, "SessionLocal", test_db)
    monkeypatch.setattr(user_service, "SessionLocal", test_db)
    monkeypatch.setattr(eval_persistence, "SessionLocal", test_db)
    monkeypatch.setattr(core_dependencies, "SessionLocal", test_db)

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
    session = test_db()
    try:
        unique_email = f"nova_{uuid.uuid4().hex[:8]}@test.com"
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
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


# --------------------------------------------------------------------------- #
# Test Cases
# --------------------------------------------------------------------------- #


class TestAIHealthEndpoint:
    """Test AI health endpoint (no auth required)."""

    def test_ai_health_returns_ok_in_mock_mode(self, client):
        """AI health should return ok with mock mode."""
        r = client.get("/api/v1/ai/health")
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "ok"
        assert data["mode"] == "mock"
        assert "provider" in data
        assert "model" in data
        assert "credentials_configured" in data
        assert "nova_ready" in data
        # In mock mode, credentials_configured is False
        assert data["credentials_configured"] is False


class TestAIChatEndpoint:
    """Test AI chat endpoint with mock provider."""

    def test_ai_chat_requires_auth(self, client):
        """AI chat should require authentication."""
        r = client.post(
            "/api/v1/ai/chat",
            json={"message": "Hello"},
        )
        assert r.status_code == 401

    def test_ai_chat_works_with_mock_provider(self, client, test_user):
        """AI chat should work with mock provider."""
        auth = make_auth_header(test_user.id)
        r = client.post(
            "/api/v1/ai/chat",
            headers=auth,
            json={"message": "Hello Nova, how are you?"},
        )
        assert r.status_code == 200
        data = r.json()
        assert "conversation_id" in data
        assert "reply" in data
        assert "provider" in data
        assert "model" in data
        # Mock provider returns deterministic response
        assert isinstance(data["reply"], str)
        assert len(data["reply"]) > 0
        assert data["provider"] == "mock"

    def test_ai_chat_conversation_persistence(self, client, test_user):
        """AI chat should persist conversation across messages."""
        auth = make_auth_header(test_user.id)
        # First message
        r1 = client.post(
            "/api/v1/ai/chat",
            headers=auth,
            json={"message": "First message"},
        )
        assert r1.status_code == 200
        conv_id = r1.json()["conversation_id"]

        # Second message with same conversation_id
        r2 = client.post(
            "/api/v1/ai/chat",
            headers=auth,
            json={"message": "Second message", "conversation_id": conv_id},
        )
        assert r2.status_code == 200
        assert r2.json()["conversation_id"] == conv_id

    def test_ai_chat_rejects_empty_message(self, client, test_user):
        """AI chat should reject empty message."""
        auth = make_auth_header(test_user.id)
        r = client.post(
            "/api/v1/ai/chat",
            headers=auth,
            json={"message": ""},
        )
        assert r.status_code == 422  # Validation error


class TestAIVerifyEndpoint:
    """Test AI verify endpoint (real provider probe)."""

    def test_ai_verify_requires_auth(self, client):
        """AI verify should require authentication."""
        r = client.post("/api/v1/ai/verify")
        assert r.status_code == 401

    def test_ai_verify_returns_not_configured_in_mock_mode(self, client, test_user):
        """AI verify should return not_configured when using mock provider."""
        auth = make_auth_header(test_user.id)
        r = client.post("/api/v1/ai/verify", headers=auth)
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "error"
        assert data["error"] == "not_configured"
        assert data["mode"] == "mock"


class TestEvaluationRetrieval:
    """Test evaluation retrieval after mission lifecycle."""

    def _setup_full_lifecycle(self, client, auth):
        """Helper: run full profile -> roadmap -> missions -> complete -> reflect."""
        # 1. Update profile
        profile_data = {
            "future_goal": "Learn AI evaluation systems",
            "current_skills": ["Python", "Testing"],
            "learning_style": "practical",
            "available_hours_per_week": 8,
            "preferred_difficulty": "intermediate",
        }
        r = client.put(
            "/api/v1/users/me/profile",
            headers=auth,
            json=profile_data,
        )
        assert r.status_code == 200, f"Profile failed: {r.json()}"

        # 2. Generate roadmap
        roadmap_data = {
            "goal": "Learn AI evaluation systems",
            "duration_days": 5,
            "summary": "Understanding AI evaluation",
        }
        r = client.post(
            "/api/v1/roadmap",
            headers=auth,
            json=roadmap_data,
        )
        assert r.status_code in (200, 201), f"Roadmap failed: {r.json()}"

        # 3. Generate missions
        r = client.post(
            "/api/v1/missions",
            headers=auth,
        )
        assert r.status_code == 201, f"Missions failed: {r.json()}"
        missions = r.json()["missions"]
        assert len(missions) >= 1
        mission_id = missions[0]["id"]

        # 4. Complete mission
        r = client.post(
            f"/api/v1/missions/{mission_id}/complete",
            headers=auth,
        )
        assert r.status_code == 200, f"Completion failed: {r.json()}"
        attempt_id = r.json()["attempt"]["id"]

        # 5. Submit reflection
        reflection_data = {
            "content": "This mission was very insightful. I learned how AI evaluation systems work and how they can be integrated into learning platforms. The concept of failure isolation is particularly important."
        }
        r = client.post(
            f"/api/v1/missions/{mission_id}/reflection",
            headers=auth,
            json=reflection_data,
        )
        assert r.status_code == 201, f"Reflection failed: {r.json()}"

        return mission_id, attempt_id

    def test_get_evaluations_for_attempt_requires_auth(self, client):
        """Evaluations endpoint should require auth."""
        r = client.get("/api/v1/evaluations/attempts/1")
        assert r.status_code == 401

    def test_get_evaluations_for_nonexistent_attempt(self, client, test_user):
        """Get evaluations for nonexistent attempt should return 404."""
        auth = make_auth_header(test_user.id)
        r = client.get("/api/v1/evaluations/attempts/99999", headers=auth)
        assert r.status_code == 404

    def test_get_evaluations_after_full_lifecycle(self, client, test_user):
        """Evaluations should be retrievable after completing a mission and reflecting."""
        auth = make_auth_header(test_user.id)
        mission_id, attempt_id = self._setup_full_lifecycle(client, auth)

        # Wait a moment for async evaluation triggers to potentially complete
        import time
        time.sleep(0.5)

        # Get all evaluations for the attempt
        r = client.get(
            f"/api/v1/evaluations/attempts/{attempt_id}",
            headers=auth,
        )
        assert r.status_code == 200
        data = r.json()
        assert "items" in data
        assert "count" in data
        assert isinstance(data["items"], list)
        assert data["count"] == len(data["items"])

        # In mock mode, evaluations may or may not be completed depending on timing
        # Just verify structure is correct
        for eval_item in data["items"]:
            assert "id" in eval_item
            assert "user_id" in eval_item
            assert "mission_attempt_id" in eval_item
            assert "evaluation_type" in eval_item
            assert "status" in eval_item
            assert "model_version" in eval_item
            assert "prompt_version" in eval_item
            assert "created_at" in eval_item
            assert "updated_at" in eval_item
            # CRITICAL: Never expose raw_ai_output or error_message
            assert "raw_ai_output" not in eval_item
            assert "error_message" not in eval_item

    def test_get_evaluation_by_type_requires_auth(self, client):
        """Get evaluation by type should require auth."""
        r = client.get("/api/v1/evaluations/attempts/1/ATTEMPT_QUALITY")
        assert r.status_code == 401

    def test_get_evaluation_by_type_invalid_type(self, client, test_user):
        """Get evaluation with invalid type should return 422."""
        auth = make_auth_header(test_user.id)
        r = client.get("/api/v1/evaluations/attempts/1/INVALID_TYPE", headers=auth)
        assert r.status_code == 422
        assert "evaluation_type must be one of" in r.json()["detail"]

    def test_get_evaluation_by_type_after_lifecycle(self, client, test_user):
        """Get specific evaluation type should work after lifecycle."""
        auth = make_auth_header(test_user.id)
        mission_id, attempt_id = self._setup_full_lifecycle(client, auth)

        import time
        time.sleep(0.5)

        # Try to get attempt quality evaluation
        r = client.get(
            f"/api/v1/evaluations/attempts/{attempt_id}/ATTEMPT_QUALITY",
            headers=auth,
        )
        # May be 200 (evaluation exists) or 404 (not yet completed or no evaluation)
        assert r.status_code in (200, 404)

        if r.status_code == 200:
            data = r.json()
            assert "evaluation_type" in data
            assert data["evaluation_type"] == "ATTEMPT_QUALITY"
            assert "raw_ai_output" not in data
            assert "error_message" not in data

        # Try to get reflection quality evaluation
        r = client.get(
            f"/api/v1/evaluations/attempts/{attempt_id}/REFLECTION_QUALITY",
            headers=auth,
        )
        assert r.status_code in (200, 404)

    def test_evaluations_are_user_scoped(self, client, test_db):
        """Evaluations for one user should not be accessible by another user."""
        # Create two users
        session = test_db()
        try:
            user1 = User(email=f"eval_user1_{uuid.uuid4().hex[:8]}@test.com", password_hash=hash_password("TestPass123!"))
            user2 = User(email=f"eval_user2_{uuid.uuid4().hex[:8]}@test.com", password_hash=hash_password("TestPass123!"))
            session.add_all([user1, user2])
            session.commit()
            session.refresh(user1)
            session.refresh(user2)
        finally:
            session.close()

        auth1 = make_auth_header(user1.id)
        auth2 = make_auth_header(user2.id)

        # User 1 runs full lifecycle
        mission_id, attempt_id = self._setup_full_lifecycle(client, auth1)

        import time
        time.sleep(0.5)

        # User 2 tries to access User 1's attempt evaluations
        r = client.get(
            f"/api/v1/evaluations/attempts/{attempt_id}",
            headers=auth2,
        )
        # Should get 404 (ownership-or-existence pattern)
        assert r.status_code == 404


class TestEvaluationSafety:
    """Verify evaluation responses never leak sensitive data."""

    def test_evaluation_response_excludes_raw_ai_output(self, client, test_user):
        """Evaluation response must never include raw_ai_output."""
        auth = make_auth_header(test_user.id)
        mission_id, attempt_id = _setup_full_lifecycle(client, auth)

        import time
        time.sleep(0.5)

        r = client.get(
            f"/api/v1/evaluations/attempts/{attempt_id}",
            headers=auth,
        )
        if r.status_code == 200 and r.json()["count"] > 0:
            for item in r.json()["items"]:
                assert "raw_ai_output" not in item
                assert "error_message" not in item

    def test_evaluation_response_excludes_internal_db_fields(self, client, test_user):
        """Evaluation response must not include internal fields beyond safe set."""
        auth = make_auth_header(test_user.id)
        mission_id, attempt_id = _setup_full_lifecycle(client, auth)

        import time
        time.sleep(0.5)

        r = client.get(
            f"/api/v1/evaluations/attempts/{attempt_id}",
            headers=auth,
        )
        if r.status_code == 200 and r.json()["count"] > 0:
            for item in r.json()["items"]:
                # Only these safe fields should be present
                safe_keys = {
                    "id", "user_id", "mission_attempt_id", "evaluation_type",
                    "status", "score", "validated_output", "model_version",
                    "prompt_version", "created_at", "updated_at"
                }
                assert set(item.keys()) == safe_keys, f"Unexpected keys: {set(item.keys()) - safe_keys}"


# Helper for setup in other test classes
def _setup_full_lifecycle(client, auth):
    """Helper: run full profile -> roadmap -> missions -> complete -> reflect."""
    # 1. Update profile
    profile_data = {
        "future_goal": "Learn AI evaluation systems",
        "current_skills": ["Python", "Testing"],
        "learning_style": "practical",
        "available_hours_per_week": 8,
        "preferred_difficulty": "intermediate",
    }
    r = client.put(
        "/api/v1/users/me/profile",
        headers=auth,
        json=profile_data,
    )
    assert r.status_code == 200

    # 2. Generate roadmap
    roadmap_data = {
        "goal": "Learn AI evaluation systems",
        "duration_days": 5,
        "summary": "Understanding AI evaluation",
    }
    r = client.post(
        "/api/v1/roadmap",
        headers=auth,
        json=roadmap_data,
    )
    assert r.status_code in (200, 201)

    # 3. Generate missions
    r = client.post(
        "/api/v1/missions",
        headers=auth,
    )
    assert r.status_code == 201
    missions = r.json()["missions"]
    mission_id = missions[0]["id"]

    # 4. Complete mission
    r = client.post(
        f"/api/v1/missions/{mission_id}/complete",
        headers=auth,
    )
    assert r.status_code == 200
    attempt_id = r.json()["attempt"]["id"]

    # 5. Submit reflection
    reflection_data = {
        "content": "This mission was very insightful. I learned how AI evaluation systems work."
    }
    r = client.post(
        f"/api/v1/missions/{mission_id}/reflection",
        headers=auth,
        json=reflection_data,
    )
    assert r.status_code == 201

    return mission_id, attempt_id


if __name__ == "__main__":
    pytest.main([__file__, "-v"])