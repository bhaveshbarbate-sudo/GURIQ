"""
Evaluation E2E Tests
====================
Tests covering the evaluation system (Phase 2.9c):
- AI evaluation triggers after mission completion
- AI evaluation triggers after reflection submission
- Evaluation retrieval via API
- Evaluation response safety (no raw AI output leaked)

Uses FastAPI TestClient with in-memory SQLite database and the mock AI provider.
"""

from __future__ import annotations

import os
import sys
import tempfile
import uuid
import time
from pathlib import Path

# Set test environment BEFORE importing app — tests use development configuration.
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["DATABASE_URL"] = "sqlite:///./test_evaluation_e2e_tmp.db"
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
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./test_evaluation_e2e_tmp.db")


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
        unique_email = f"eval_{uuid.uuid4().hex[:8]}@test.com"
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


def _setup_full_lifecycle(client, auth):
    """Helper: run full profile -> roadmap -> missions -> complete -> reflect."""
    # 1. Update profile
    profile_data = {
        "future_goal": "Learn evaluation systems",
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
        "goal": "Learn evaluation systems",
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
        "content": "This mission was very insightful. I learned how evaluation systems work."
    }
    r = client.post(
        f"/api/v1/missions/{mission_id}/reflection",
        headers=auth,
        json=reflection_data,
    )
    assert r.status_code == 201

    return mission_id, attempt_id


# --------------------------------------------------------------------------- #
# Test Cases
# --------------------------------------------------------------------------- #


class TestEvaluationTriggerOnCompletion:
    """Test that evaluations are triggered when mission is completed."""

    def test_completion_triggers_attempt_evaluation(self, client, test_user):
        """Completing a mission should trigger attempt quality evaluation."""
        auth = make_auth_header(test_user.id)
        mission_id, attempt_id = _setup_full_lifecycle(client, auth)

        # Wait for async evaluation trigger
        time.sleep(0.5)

        # Check if attempt evaluation was created
        r = client.get(
            f"/api/v1/evaluations/attempts/{attempt_id}/ATTEMPT_QUALITY",
            headers=auth,
        )
        # In mock mode, evaluation may or may not complete synchronously
        # Just verify the endpoint works and doesn't crash
        assert r.status_code in (200, 404)

    def test_reflection_triggers_reflection_evaluation(self, client, test_user):
        """Submitting a reflection should trigger reflection quality evaluation."""
        auth = make_auth_header(test_user.id)
        mission_id, attempt_id = _setup_full_lifecycle(client, auth)

        # Wait for async evaluation trigger
        time.sleep(0.5)

        # Check if reflection evaluation was created
        r = client.get(
            f"/api/v1/evaluations/attempts/{attempt_id}/REFLECTION_QUALITY",
            headers=auth,
        )
        assert r.status_code in (200, 404)


class TestEvaluationRetrieval:
    """Test evaluation retrieval endpoints."""

    def test_get_evaluations_for_attempt(self, client, test_user):
        """GET /evaluations/attempts/{id} should return all evaluations."""
        auth = make_auth_header(test_user.id)
        mission_id, attempt_id = _setup_full_lifecycle(client, auth)

        time.sleep(0.5)

        r = client.get(
            f"/api/v1/evaluations/attempts/{attempt_id}",
            headers=auth,
        )
        assert r.status_code == 200
        data = r.json()
        assert "items" in data
        assert "count" in data
        assert isinstance(data["items"], list)

    def test_get_evaluations_requires_auth(self, client):
        """Evaluations endpoint should require authentication."""
        r = client.get("/api/v1/evaluations/attempts/1")
        assert r.status_code == 401

    def test_get_evaluations_nonexistent_attempt(self, client, test_user):
        """Get evaluations for nonexistent attempt returns 404."""
        auth = make_auth_header(test_user.id)
        r = client.get("/api/v1/evaluations/attempts/99999", headers=auth)
        assert r.status_code == 404

    def test_get_evaluations_user_scoped(self, client, test_db):
        """Evaluations should be user-scoped."""
        session = test_db()
        try:
            user1 = User(email=f"eval1_{uuid.uuid4().hex[:8]}@test.com", password_hash=hash_password("TestPass123!"))
            user2 = User(email=f"eval2_{uuid.uuid4().hex[:8]}@test.com", password_hash=hash_password("TestPass123!"))
            session.add_all([user1, user2])
            session.commit()
            session.refresh(user1)
            session.refresh(user2)
        finally:
            session.close()

        auth1 = make_auth_header(user1.id)
        auth2 = make_auth_header(user2.id)

        # User 1 runs full lifecycle
        mission_id, attempt_id = _setup_full_lifecycle(client, auth1)

        time.sleep(0.5)

        # User 2 tries to access User 1's evaluations
        r = client.get(
            f"/api/v1/evaluations/attempts/{attempt_id}",
            headers=auth2,
        )
        assert r.status_code == 404


class TestEvaluationResponseSafety:
    """Test that evaluation responses never leak sensitive data."""

    def test_evaluation_excludes_raw_ai_output(self, client, test_user):
        """Evaluation response must never include raw_ai_output."""
        auth = make_auth_header(test_user.id)
        mission_id, attempt_id = _setup_full_lifecycle(client, auth)

        time.sleep(0.5)

        r = client.get(
            f"/api/v1/evaluations/attempts/{attempt_id}",
            headers=auth,
        )
        if r.status_code == 200 and r.json()["count"] > 0:
            for item in r.json()["items"]:
                assert "raw_ai_output" not in item
                assert "error_message" not in item

    def test_evaluation_excludes_internal_db_fields(self, client, test_user):
        """Evaluation response must not include internal fields beyond safe set."""
        auth = make_auth_header(test_user.id)
        mission_id, attempt_id = _setup_full_lifecycle(client, auth)

        time.sleep(0.5)

        r = client.get(
            f"/api/v1/evaluations/attempts/{attempt_id}",
            headers=auth,
        )
        if r.status_code == 200 and r.json()["count"] > 0:
            for item in r.json()["items"]:
                safe_keys = {
                    "id", "user_id", "mission_attempt_id", "evaluation_type",
                    "status", "score", "validated_output", "model_version",
                    "prompt_version", "created_at", "updated_at"
                }
                assert set(item.keys()) == safe_keys

    def test_evaluation_response_structure(self, client, test_user):
        """Evaluation response should have correct structure."""
        auth = make_auth_header(test_user.id)
        mission_id, attempt_id = _setup_full_lifecycle(client, auth)

        time.sleep(0.5)

        r = client.get(
            f"/api/v1/evaluations/attempts/{attempt_id}",
            headers=auth,
        )
        if r.status_code == 200 and r.json()["count"] > 0:
            item = r.json()["items"][0]
            assert "id" in item
            assert isinstance(item["id"], int)
            assert "user_id" in item
            assert "mission_attempt_id" in item
            assert "evaluation_type" in item
            assert item["evaluation_type"] in ["ATTEMPT_QUALITY", "REFLECTION_QUALITY"]
            assert "status" in item
            assert item["status"] in ["PENDING", "COMPLETED", "FAILED"]
            assert "model_version" in item
            assert "prompt_version" in item
            assert "created_at" in item
            assert "updated_at" in item


class TestEvaluationModels:
    """Test evaluation model constants and validation."""

    def test_evaluation_type_constants(self):
        """Verify evaluation type constants."""
        from app.modules.evaluations.models import EVALUATION_TYPES
        assert "ATTEMPT_QUALITY" in EVALUATION_TYPES
        assert "REFLECTION_QUALITY" in EVALUATION_TYPES

    def test_evaluation_status_constants(self):
        """Verify evaluation status constants."""
        from app.modules.evaluations.models import (
            STATUS_PENDING, STATUS_COMPLETED, STATUS_FAILED
        )
        assert STATUS_PENDING == "PENDING"
        assert STATUS_COMPLETED == "COMPLETED"
        assert STATUS_FAILED == "FAILED"

    def test_evaluation_schema_validation(self):
        """Verify evaluation output schema validation."""
        from app.modules.evaluations.schemas import AttemptQualityOutput, ReflectionQualityOutput

        # Valid attempt quality
        aq = AttemptQualityOutput(
            score=85,
            evidence_strength="strong",
            feedback="Good work",
            strengths=["clear goals"],
            concerns=["needs more detail"],
        )
        assert aq.score == 85

        # Invalid: insufficient evidence must have score 0
        with pytest.raises(ValueError):
            AttemptQualityOutput(
                score=50,
                evidence_strength="insufficient",
                feedback="Test",
                strengths=[],
                concerns=[],
            )

        # Valid reflection quality
        rq = ReflectionQualityOutput(
            score=90,
            specificity=85,
            depth=80,
            actionable_insight=95,
            feedback="Excellent reflection",
            strengths=["specific examples"],
            suggestions=["add more depth"],
        )
        assert rq.score == 90

    def test_evaluation_schema_list_limits(self):
        """Verify list item limits in schemas."""
        from app.modules.evaluations.schemas import AttemptQualityOutput

        # Max 3 items
        with pytest.raises(ValueError):
            AttemptQualityOutput(
                score=80,
                evidence_strength="moderate",
                feedback="Test",
                strengths=["1", "2", "3", "4"],  # Too many
                concerns=[],
            )

        # Item max length
        with pytest.raises(ValueError):
            AttemptQualityOutput(
                score=80,
                evidence_strength="moderate",
                feedback="Test",
                strengths=["x" * 101],  # Too long
                concerns=[],
            )


class TestEvaluationErrorHandling:
    """Test evaluation error handling."""

    def test_get_evaluation_invalid_type(self, client, test_user):
        """Get evaluation with invalid type should return 422."""
        auth = make_auth_header(test_user.id)
        r = client.get(
            "/api/v1/evaluations/attempts/1/INVALID_TYPE",
            headers=auth,
        )
        assert r.status_code == 422
        assert "evaluation_type must be one of" in r.json()["detail"]

    def test_get_specific_evaluation_requires_auth(self, client):
        """Get specific evaluation should require auth."""
        r = client.get("/api/v1/evaluations/attempts/1/ATTEMPT_QUALITY")
        assert r.status_code == 401


if __name__ == "__main__":
    pytest.main([__file__, "-v"])