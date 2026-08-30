"""
Mission Lifecycle E2E Tests
============================
Tests covering the full mission system lifecycle:
- POST /missions          -> generate daily missions from active roadmap
- GET /missions/today     -> retrieve today's missions
- POST /missions/{id}/complete -> complete a mission (idempotent)
- POST /missions/{id}/reflection -> submit a reflection

Uses FastAPI TestClient with in-memory SQLite database and the mock AI provider.

Test flow:
1. Signup a new user (creates account + initial refresh token cookie)
2. Update profile with future_goal (required for roadmap/mission generation)
3. Generate a roadmap (POST /roadmap)
4. Generate missions (POST /missions)
5. Retrieve today's missions (GET /missions/today)
6. Complete a mission (POST /missions/{id}/complete)
7. Reflect on a completed mission (POST /missions/{id}/reflection)
8. Verify idempotency / error handling across all steps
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
os.environ["DATABASE_URL"] = "sqlite:///./test_mission_lifecycle_tmp.db"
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
from app.modules.roadmap.schemas import Roadmap as RoadmapSchema
from app.core.dependencies import get_db


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #


@pytest.fixture(autouse=True)
def force_mock_provider(monkeypatch):
    """Force mock provider for all tests in this module."""
    monkeypatch.setenv("AI_PROVIDER", "mock")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./test_mission_lifecycle_tmp.db")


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
    import app.core.dependencies as core_dependencies

    monkeypatch.setattr(auth_service, "SessionLocal", test_db)
    monkeypatch.setattr(mission_persistence, "SessionLocal", test_db)
    monkeypatch.setattr(roadmap_persistence, "SessionLocal", test_db)
    monkeypatch.setattr(user_service, "SessionLocal", test_db)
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
        unique_email = f"mission_{uuid.uuid4().hex[:8]}@test.com"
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


class TestMissionLifecycle:
    """Test the complete mission lifecycle."""

    def test_full_mission_lifecycle_success(self, client, test_user):
        """Test complete mission lifecycle from signup to reflection."""
        auth = make_auth_header(test_user.id)

        # 1. Update profile with future_goal (required for roadmap)
        profile_data = {
            "future_goal": "Learn to build web applications",
            "current_skills": ["Python", "JavaScript"],
            "learning_style": "visual",
            "available_hours_per_week": 10,
            "preferred_difficulty": "beginner",
        }
        r = client.put(
            "/api/v1/users/me/profile",
            headers=auth,
            json=profile_data,
        )
        assert r.status_code == 200, f"Profile update failed: {r.json()}"

        # 2. Generate a roadmap (required for missions)
        roadmap_data = {
            "goal": "Learn to build web applications",
            "duration_days": 7,
            "summary": "One week intensive web dev course",
        }
        r = client.post(
            "/api/v1/roadmap",
            headers=auth,
            json=roadmap_data,
        )
        assert r.status_code in (200, 201), f"Roadmap generation returned {r.status_code}: {r.json()}"
        roadmap_resp = r.json()
        assert "roadmap" in roadmap_resp, f"Unexpected roadmap response: {roadmap_resp}"

        # 3. Generate missions (POST /missions)
        r = client.post(
            "/api/v1/missions",
            headers=auth,
        )
        assert r.status_code == 201, f"Missions generation failed: {r.json()}"
        missions_data = r.json()
        assert missions_data["generated"] is True
        assert len(missions_data["missions"]) >= 1
        assert len(missions_data["missions"]) <= 8  # Per schema limits

        mission_id = missions_data["missions"][0]["id"]
        assert mission_id > 0

        # 4. Retrieve today's missions (GET /missions/today)
        r = client.get(
            "/api/v1/missions/today",
            headers=auth,
        )
        assert r.status_code == 200, f"GET missions/today failed: {r.json()}"
        today_missions = r.json()
        assert "date" in today_missions
        assert len(today_missions["missions"]) >= 1
        assert today_missions["missions"][0]["id"] == mission_id

        # 5. Complete a mission (POST /missions/{id}/complete)
        r = client.post(
            f"/api/v1/missions/{mission_id}/complete",
            headers=auth,
        )
        assert r.status_code == 200, f"Mission completion failed: {r.json()}"
        completion_data = r.json()
        assert "mission" in completion_data
        assert "attempt" in completion_data
        assert completion_data["mission"]["is_completed"] is True
        assert completion_data["attempt"]["status"] == "completed"
        assert completion_data["attempt"]["mission_id"] == mission_id

        # 6. Verify idempotency - completing again should return same attempt
        r = client.post(
            f"/api/v1/missions/{mission_id}/complete",
            headers=auth,
        )
        assert r.status_code == 200, f"Mission completion idempotency failed: {r.json()}"
        completion_data_2 = r.json()
        assert completion_data_2["attempt"]["id"] == completion_data["attempt"]["id"]

        # 7. Reflect on a completed mission (POST /missions/{id}/reflection)
        reflection_data = {
            "content": "This mission helped me understand the basics of web development. I learned how to set up a development environment and create my first HTML page."
        }
        r = client.post(
            f"/api/v1/missions/{mission_id}/reflection",
            headers=auth,
            json=reflection_data,
        )
        assert r.status_code == 201, f"Reflection submission failed: {r.json()}"
        reflection_data_resp = r.json()
        assert "reflection" in reflection_data_resp
        assert reflection_data_resp["reflection"]["content"] == reflection_data["content"]
        assert reflection_data_resp["reflection"]["mission_id"] == mission_id
        assert reflection_data_resp["reflection"]["attempt_id"] == completion_data["attempt"]["id"]

    def test_mission_generation_no_active_roadmap(self, client, test_user):
        """Test that mission generation fails when user has no active roadmap."""
        auth = make_auth_header(test_user.id)
        # Don't create profile/roadmap - user has no active roadmap

        r = client.post(
            "/api/v1/missions",
            headers=auth,
        )
        assert r.status_code == 404, f"Expected 404 for no active roadmap, got {r.status_code}"
        assert "No active roadmap" in r.json()["detail"]

    def test_mission_complete_nonexistent_mission(self, client, test_user):
        """Test that completing a nonexistent mission returns 404."""
        auth = make_auth_header(test_user.id)

        r = client.post(
            "/api/v1/missions/99999/complete",
            headers=auth,
        )
        assert r.status_code == 404, f"Expected 404 for nonexistent mission, got {r.status_code}"

    def test_mission_reflection_before_completion(self, client, test_user):
        """Test that reflecting on a mission before completion fails."""
        auth = make_auth_header(test_user.id)

        # Setup: profile + roadmap
        profile_data = {
            "future_goal": "Learn data science",
            "current_skills": ["Python"],
            "learning_style": "hands-on",
            "available_hours_per_week": 5,
            "preferred_difficulty": "intermediate",
        }
        client.put(
            "/api/v1/users/me/profile",
            headers=auth,
            json=profile_data,
        )

        roadmap_data = {
            "goal": "Learn data science",
            "duration_days": 3,
            "summary": "Quick intro to data science",
        }
        client.post(
            "/api/v1/roadmap",
            headers=auth,
            json=roadmap_data,
        )

        # Generate missions
        r = client.post(
            "/api/v1/missions",
            headers=auth,
        )
        assert r.status_code == 201
        mission_id = r.json()["missions"][0]["id"]

        # Try to reflect BEFORE completing - should fail
        reflection_data = {
            "content": "I haven't done the mission yet but I want to reflect."
        }
        r = client.post(
            f"/api/v1/missions/{mission_id}/reflection",
            headers=auth,
            json=reflection_data,
        )
        assert r.status_code == 422, f"Expected 422 for reflection before completion, got {r.status_code}"
        assert "cannot reflect" in r.json()["detail"].lower() or "must complete the mission" in r.json()["detail"].lower()

    def test_mission_reflection_empty_content(self, client, test_user):
        """Test that reflection with empty content is rejected."""
        auth = make_auth_header(test_user.id)

        # Setup: profile + roadmap + missions + completion
        profile_data = {
            "future_goal": "Learn DevOps",
            "current_skills": ["Linux"],
            "learning_style": "reading",
            "available_hours_per_week": 8,
            "preferred_difficulty": "beginner",
        }
        client.put(
            "/api/v1/users/me/profile",
            headers=auth,
            json=profile_data,
        )

        roadmap_data = {
            "goal": "Learn DevOps",
            "duration_days": 5,
            "summary": "DevOps fundamentals",
        }
        client.post(
            "/api/v1/roadmap",
            headers=auth,
            json=roadmap_data,
        )

        # Generate and complete mission
        r = client.post(
            "/api/v1/missions",
            headers=auth,
        )
        assert r.status_code == 201
        mission_id = r.json()["missions"][0]["id"]

        r = client.post(
            f"/api/v1/missions/{mission_id}/complete",
            headers=auth,
        )
        assert r.status_code == 200

        # Try to reflect with empty content
        reflection_data = {
            "content": ""  # Empty content
        }
        r = client.post(
            f"/api/v1/missions/{mission_id}/reflection",
            headers=auth,
            json=reflection_data,
        )
        assert r.status_code == 422, f"Expected 422 for empty reflection, got {r.status_code}"
        assert "must not be empty" in r.json()["detail"].lower()

    def test_mission_reflection_too_long_content(self, client, test_user):
        """Test that reflection exceeding max length is rejected."""
        auth = make_auth_header(test_user.id)

        # Setup
        profile_data = {
            "future_goal": "Learn cybersecurity",
            "current_skills": ["Networking"],
            "learning_style": "mixed",
            "available_hours_per_week": 12,
            "preferred_difficulty": "advanced",
        }
        client.put(
            "/api/v1/users/me/profile",
            headers=auth,
            json=profile_data,
        )

        roadmap_data = {
            "goal": "Learn cybersecurity",
            "duration_days": 10,
            "summary": "Comprehensive cybersecurity course",
        }
        client.post(
            "/api/v1/roadmap",
            headers=auth,
            json=roadmap_data,
        )

        # Generate and complete mission
        r = client.post(
            "/api/v1/missions",
            headers=auth,
        )
        assert r.status_code == 201
        mission_id = r.json()["missions"][0]["id"]

        r = client.post(
            f"/api/v1/missions/{mission_id}/complete",
            headers=auth,
        )
        assert r.status_code == 200

        # Try to reflect with content too long
        reflection_data = {
            "content": "x" * 5000  # Exceeds MAX_REFLECTION_LEN (4000)
        }
        r = client.post(
            f"/api/v1/missions/{mission_id}/reflection",
            headers=auth,
            json=reflection_data,
        )
        assert r.status_code == 422, f"Expected 422 for overly long reflection, got {r.status_code}"
        assert "at most" in r.json()["detail"].lower()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])