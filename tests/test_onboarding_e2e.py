"""
Signup → Onboarding → Roadmap E2E Tests
========================================
Tests covering the full onboarding lifecycle (Phase 2.6/2.7):
- GET  /onboarding/state   -> lazily create/read onboarding state
- POST /onboarding/start   -> begin onboarding (not_started -> in_progress)
- POST /onboarding/advance -> progress through stages (identity → goal → learning_profile)
- POST /onboarding/complete -> finish onboarding + trigger roadmap generation

Uses FastAPI TestClient with in-memory SQLite database and the mock AI provider.
Follows the same patterns established in tests/test_auth_refresh.py and
tests/test_mission_lifecycle.py.

Test flow:
1. Signup a new user (creates account + initial refresh token cookie)
2. GET onboarding state (lazily creates not_started state)
3. POST /onboarding/start (transitions to in_progress, stage=identity)
4. POST /onboarding/advance (identity → goal → learning_profile)
5. Update profile with future_goal (required for roadmap generation)
6. POST /onboarding/complete (transitions to completed, generates roadmap)
7. Verify onboarding state machine, error handling, ownership, and safe fields
"""

import os
import sys

# Set test environment BEFORE importing app — tests use development configuration.
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["DATABASE_URL"] = "sqlite:///./test_onboarding_tmp.db"
os.environ["RATE_LIMIT_ENABLED"] = "false"

import tempfile
from pathlib import Path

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
from app.modules.onboarding.models import (
    ONBOARDING_STATUS_NOT_STARTED,
    ONBOARDING_STATUS_IN_PROGRESS,
    ONBOARDING_STATUS_COMPLETED,
    ONBOARDING_STAGE_IDENTITY,
    ONBOARDING_STAGE_GOAL,
    ONBOARDING_STAGE_LEARNING_PROFILE,
)
from app.core.dependencies import get_db


# ---------------------------------------------------------------------------- #
# Fixtures
# ---------------------------------------------------------------------------- #

@pytest.fixture(autouse=True)
def force_mock_provider(monkeypatch):
    """Force mock provider for all tests in this module."""
    monkeypatch.setenv("AI_PROVIDER", "mock")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./test_onboarding_tmp.db")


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
    import app.modules.onboarding.service as onboarding_service
    import app.modules.evaluations.persistence as eval_persistence
    import app.core.dependencies as core_dependencies

    monkeypatch.setattr(auth_service, "SessionLocal", test_db)
    monkeypatch.setattr(mission_persistence, "SessionLocal", test_db)
    monkeypatch.setattr(roadmap_persistence, "SessionLocal", test_db)
    monkeypatch.setattr(user_service, "SessionLocal", test_db)
    monkeypatch.setattr(onboarding_service, "SessionLocal", test_db)
    monkeypatch.setattr(eval_persistence, "SessionLocal", test_db)
    monkeypatch.setattr(core_dependencies, "SessionLocal", test_db)

    def override_get_db():
        session = test_db()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture
def signup_headers(client, test_db):
    """Helper factory to create a signed-up user and return auth headers.

    Does NOT set future_goal initially (tests will update it as needed).
    """
    counter = [0]

    def _signup(email=None, password="Password123!", full_name=None):
        if email is None:
            counter[0] += 1
            email = f"onboarduser{counter[0]}@test.com"
        resp = client.post("/api/v1/auth/signup", json={
            "email": email,
            "password": password,
            "full_name": full_name,
        })
        assert resp.status_code == 201
        access_token = resp.json()["access_token"]

        return {
            "access_token": access_token,
            "headers": {"Authorization": f"Bearer {access_token}"},
            "email": email,
        }

    return _signup


@pytest.fixture
def authed_client(client, signup_headers):
    """Authenticated client without future_goal set.

    Returns: (client, access_token, email)
    """
    auth = signup_headers()
    return client, auth["access_token"], auth["email"]


@pytest.fixture
def authed_client_with_profile(client, signup_headers):
    """Authenticated client with future_goal in profile (for completion).

    Returns: (client, access_token, email)
    """
    auth = signup_headers()
    access_token = auth["access_token"]
    headers = auth["headers"]

    client.put(
        "/api/v1/users/me/profile",
        json={
            "future_goal": "Learn Python programming fundamentals",
            "skills": "Python",
            "interests": "AI",
            "name": "Test User",
            "age": 25,
        },
        headers=headers,
    )

    return client, access_token, auth["email"]


# ---------------------------------------------------------------------------- #
# Phase 3: Onboarding State Machine
# ---------------------------------------------------------------------------- #

class TestOnboardingState:
    """Tests for the onboarding state machine lifecycle."""

    def test_get_state_lazily_creates_not_started(self, authed_client):
        """GET /onboarding/state lazily creates a not_started state for new users."""
        client, access_token, _ = authed_client
        headers = {"Authorization": f"Bearer {access_token}"}

        resp = client.get("/api/v1/onboarding/state", headers=headers)
        assert resp.status_code == 200

        data = resp.json()
        assert data["status"] == ONBOARDING_STATUS_NOT_STARTED
        assert data["current_stage"] is None
        assert data["conversation_id"] is None
        assert data["started_at"] is None
        assert data["completed_at"] is None

    def test_get_state_requires_auth(self, client):
        """GET /onboarding/state without auth returns 401."""
        resp = client.get("/api/v1/onboarding/state")
        assert resp.status_code == 401

    def test_get_state_idempotent(self, authed_client):
        """GET /onboarding/state returns the same state on repeated calls."""
        client, access_token, _ = authed_client
        headers = {"Authorization": f"Bearer {access_token}"}

        resp1 = client.get("/api/v1/onboarding/state", headers=headers)
        resp2 = client.get("/api/v1/onboarding/state", headers=headers)

        assert resp1.status_code == 200
        assert resp2.status_code == 200
        assert resp2.json()["status"] == resp1.json()["status"]

    def test_get_state_excludes_user_id(self, authed_client):
        """Onboarding state response must NOT expose user_id."""
        client, access_token, _ = authed_client
        headers = {"Authorization": f"Bearer {access_token}"}

        resp = client.get("/api/v1/onboarding/state", headers=headers)
        response_str = str(resp.json()).lower()
        assert "user_id" not in response_str


class TestOnboardingStart:
    """Tests for POST /onboarding/start."""

    def test_start_transitions_to_in_progress(self, authed_client):
        """POST /onboarding/start transitions not_started -> in_progress."""
        client, access_token, _ = authed_client
        headers = {"Authorization": f"Bearer {access_token}"}

        resp = client.post("/api/v1/onboarding/start", headers=headers)
        assert resp.status_code == 200

        data = resp.json()
        assert data["status"] == ONBOARDING_STATUS_IN_PROGRESS
        assert data["current_stage"] == ONBOARDING_STAGE_IDENTITY
        assert data["conversation_id"] is not None
        assert data["started_at"] is not None

    def test_start_requires_auth(self, client):
        """POST /onboarding/start without auth returns 401."""
        resp = client.post("/api/v1/onboarding/start")
        assert resp.status_code == 401

    def test_start_idempotent_if_in_progress(self, authed_client):
        """Starting onboarding twice when already in_progress returns same state."""
        client, access_token, _ = authed_client
        headers = {"Authorization": f"Bearer {access_token}"}

        resp1 = client.post("/api/v1/onboarding/start", headers=headers)
        conversation_id = resp1.json()["conversation_id"]

        resp2 = client.post("/api/v1/onboarding/start", headers=headers)
        assert resp2.status_code == 200
        assert resp2.json()["conversation_id"] == conversation_id

    def test_start_returns_409_if_completed(self, client, signup_headers, test_db):
        """Starting onboarding when already completed returns 409."""
        from datetime import datetime
        auth = signup_headers("completed_user@test.com")
        access_token = auth["access_token"]
        headers = auth["headers"]

        # Get state to lazily create
        client.get("/api/v1/onboarding/state", headers=headers)

        session = test_db()
        try:
            from app.modules.users.models import User as UserModel
            from app.modules.onboarding.models import OnboardingState
            user = session.query(UserModel).filter_by(email="completed_user@test.com").first()
            state = session.query(OnboardingState).filter_by(user_id=user.id).first()
            state.status = ONBOARDING_STATUS_COMPLETED
            state.current_stage = ONBOARDING_STAGE_LEARNING_PROFILE
            state.started_at = datetime.utcnow()
            state.completed_at = datetime.utcnow()
            state.conversation_id = "test_conv"
            session.commit()
        finally:
            session.close()

        resp = client.post("/api/v1/onboarding/start", headers=headers)
        assert resp.status_code == 409


class TestOnboardingAdvance:
    """Tests for POST /onboarding/advance."""

    def test_advance_progresses_stages(self, authed_client):
        """POST /onboarding/advance progresses through stages in order."""
        client, access_token, _ = authed_client
        headers = {"Authorization": f"Bearer {access_token}"}

        # Start onboarding first
        client.post("/api/v1/onboarding/start", headers=headers)

        # Advance to goal stage
        resp1 = client.post("/api/v1/onboarding/advance", json={}, headers=headers)
        assert resp1.status_code == 200
        assert resp1.json()["current_stage"] == ONBOARDING_STAGE_GOAL

        # Advance to learning_profile stage
        resp2 = client.post("/api/v1/onboarding/advance", json={}, headers=headers)
        assert resp2.status_code == 200
        assert resp2.json()["current_stage"] == ONBOARDING_STAGE_LEARNING_PROFILE

    def test_advance_requires_auth(self, client):
        """POST /onboarding/advance without auth returns 401."""
        resp = client.post("/api/v1/onboarding/advance")
        assert resp.status_code == 401

    def test_advance_starts_if_not_started(self, authed_client):
        """POST /onboarding/advance starts onboarding if not yet started."""
        client, access_token, _ = authed_client
        headers = {"Authorization": f"Bearer {access_token}"}

        # Advance without explicitly starting first
        resp = client.post("/api/v1/onboarding/advance", json={}, headers=headers)
        assert resp.status_code == 200
        assert resp.json()["status"] == ONBOARDING_STATUS_IN_PROGRESS
        assert resp.json()["current_stage"] == ONBOARDING_STAGE_GOAL

    def test_advance_with_explicit_target_stage(self, authed_client):
        """POST /onboarding/advance with explicit stage target."""
        client, access_token, _ = authed_client
        headers = {"Authorization": f"Bearer {access_token}"}

        client.post("/api/v1/onboarding/start", headers=headers)

        # Skip to learning_profile directly
        resp = client.post(
            "/api/v1/onboarding/advance",
            json={"stage": ONBOARDING_STAGE_LEARNING_PROFILE},
            headers=headers,
        )
        assert resp.status_code == 200
        assert resp.json()["current_stage"] == ONBOARDING_STAGE_LEARNING_PROFILE

    def test_advance_422_invalid_stage(self, authed_client):
        """POST /onboarding/advance with invalid stage returns 422."""
        client, access_token, _ = authed_client
        headers = {"Authorization": f"Bearer {access_token}"}

        client.post("/api/v1/onboarding/start", headers=headers)

        resp = client.post(
            "/api/v1/onboarding/advance",
            json={"stage": "invalid_stage"},
            headers=headers,
        )
        assert resp.status_code == 422

    def test_advance_ignores_extra_fields(self, authed_client):
        """POST /onboarding/advance ignores extra fields (security: user_id not smuggled)."""
        client, access_token, _ = authed_client
        headers = {"Authorization": f"Bearer {access_token}"}

        client.post("/api/v1/onboarding/start", headers=headers)

        # Extra fields like user_id are silently ignored (not stored)
        resp = client.post(
            "/api/v1/onboarding/advance",
            json={"stage": "goal", "user_id": 999},
            headers=headers,
        )
        assert resp.status_code == 200
        # The client-supplied user_id must not override server-side ownership
        response_str = str(resp.json()).lower()
        assert "user_id" not in response_str

    def test_advance_returns_409_if_completed(self, client, signup_headers, test_db):
        """Advancing when already completed returns 409."""
        from datetime import datetime
        auth = signup_headers("completed_advance@test.com")
        access_token = auth["access_token"]
        headers = auth["headers"]

        client.get("/api/v1/onboarding/state", headers=headers)

        session = test_db()
        try:
            from app.modules.users.models import User as UserModel
            from app.modules.onboarding.models import OnboardingState
            user = session.query(UserModel).filter_by(email="completed_advance@test.com").first()
            state = session.query(OnboardingState).filter_by(user_id=user.id).first()
            state.status = ONBOARDING_STATUS_COMPLETED
            state.current_stage = ONBOARDING_STAGE_LEARNING_PROFILE
            state.started_at = datetime.utcnow()
            state.completed_at = datetime.utcnow()
            state.conversation_id = "test_conv"
            session.commit()
        finally:
            session.close()

        resp = client.post("/api/v1/onboarding/advance", json={}, headers=headers)
        assert resp.status_code == 409

    def test_advance_cannot_move_backwards(self, authed_client):
        """POST /onboarding/advance cannot move to an earlier stage."""
        client, access_token, _ = authed_client
        headers = {"Authorization": f"Bearer {access_token}"}

        client.post("/api/v1/onboarding/start", headers=headers)

        # Advance to goal
        client.post("/api/v1/onboarding/advance", json={}, headers=headers)

        # Try to go back to identity
        resp = client.post(
            "/api/v1/onboarding/advance",
            json={"stage": ONBOARDING_STAGE_IDENTITY},
            headers=headers,
        )
        assert resp.status_code == 409
        assert "backwards" in resp.json()["detail"].lower()


class TestOnboardingComplete:
    """Tests for POST /onboarding/complete."""

    def test_complete_transitions_to_completed(self, authed_client_with_profile):
        """POST /onboarding/complete transitions to completed and generates roadmap."""
        client, access_token, _ = authed_client_with_profile
        headers = {"Authorization": f"Bearer {access_token}"}

        resp = client.post("/api/v1/onboarding/complete", json={}, headers=headers)
        assert resp.status_code == 200

        data = resp.json()
        assert data["status"] == ONBOARDING_STATUS_COMPLETED
        assert data["completed_at"] is not None

    def test_complete_requires_auth(self, client):
        """POST /onboarding/complete without auth returns 401."""
        resp = client.post("/api/v1/onboarding/complete", json={})
        assert resp.status_code == 401

    def test_complete_generates_roadmap(self, authed_client_with_profile, test_db):
        """Completing onboarding generates and persists a roadmap."""
        client, access_token, email = authed_client_with_profile
        headers = {"Authorization": f"Bearer {access_token}"}

        resp = client.post("/api/v1/onboarding/complete", json={}, headers=headers)
        assert resp.status_code == 200

        # Verify roadmap was created in DB
        session = test_db()
        try:
            from app.modules.users.models import User as UserModel
            user = session.query(UserModel).filter_by(email=email).first()
            roadmap = session.query(Roadmap).filter_by(user_id=user.id, is_active=True).first()
            assert roadmap is not None
        finally:
            session.close()

    def test_complete_idempotent(self, authed_client_with_profile):
        """Completing onboarding twice returns the same completed state."""
        client, access_token, _ = authed_client_with_profile
        headers = {"Authorization": f"Bearer {access_token}"}

        resp1 = client.post("/api/v1/onboarding/complete", json={}, headers=headers)
        assert resp1.status_code == 200
        completed_at_1 = resp1.json()["completed_at"]

        resp2 = client.post("/api/v1/onboarding/complete", json={}, headers=headers)
        assert resp2.status_code == 200
        assert resp2.json()["status"] == ONBOARDING_STATUS_COMPLETED
        # completed_at should be the same (idempotent, not re-set)
        assert resp2.json()["completed_at"] == completed_at_1

    def test_complete_requires_future_goal(self, client, signup_headers):
        """Completing onboarding without future_goal returns 422."""
        auth = signup_headers("no_goal_user@test.com")
        access_token = auth["access_token"]
        headers = auth["headers"]

        resp = client.post("/api/v1/onboarding/complete", json={}, headers=headers)
        assert resp.status_code == 422
        assert "goal" in resp.json()["detail"].lower()

    def test_complete_response_excludes_internal_fields(self, authed_client_with_profile):
        """Onboarding complete response must NOT expose internal fields."""
        client, access_token, _ = authed_client_with_profile
        headers = {"Authorization": f"Bearer {access_token}"}

        resp = client.post("/api/v1/onboarding/complete", json={}, headers=headers)
        response_str = str(resp.json()).lower()

        assert "user_id" not in response_str

    def test_complete_with_explicit_stage(self, authed_client_with_profile):
        """Completing onboarding works when already on the last stage."""
        client, access_token, _ = authed_client_with_profile
        headers = {"Authorization": f"Bearer {access_token}"}

        # Start and advance through all stages
        client.post("/api/v1/onboarding/start", headers=headers)
        client.post("/api/v1/onboarding/advance", json={}, headers=headers)
        client.post("/api/v1/onboarding/advance", json={}, headers=headers)

        # Now complete
        resp = client.post("/api/v1/onboarding/complete", json={}, headers=headers)
        assert resp.status_code == 200
        assert resp.json()["status"] == ONBOARDING_STATUS_COMPLETED

    def test_complete_without_start(self, authed_client_with_profile):
        """Completing onboarding without explicitly starting first works (lazy creation)."""
        client, access_token, _ = authed_client_with_profile
        headers = {"Authorization": f"Bearer {access_token}"}

        # Don't start or advance — just complete
        resp = client.post("/api/v1/onboarding/complete", json={}, headers=headers)
        assert resp.status_code == 200
        assert resp.json()["status"] == ONBOARDING_STATUS_COMPLETED


# ---------------------------------------------------------------------------- #
# Phase 3: Full Signup → Onboarding → Roadmap Flow
# ---------------------------------------------------------------------------- #

class TestSignupOnboardingRoadmapFlow:
    """End-to-end tests of the complete signup → onboarding → roadmap flow."""

    def test_full_flow_signup_to_roadmap(self, client, signup_headers, test_db):
        """Full flow: signup → get state → start → advance → complete → roadmap exists."""
        auth = signup_headers("fullflow@test.com")
        access_token = auth["access_token"]
        headers = auth["headers"]

        # 1. Get onboarding state (lazily creates not_started)
        resp_state = client.get("/api/v1/onboarding/state", headers=headers)
        assert resp_state.status_code == 200
        assert resp_state.json()["status"] == "not_started"

        # 2. Set future_goal (required for roadmap generation on completion)
        client.put(
            "/api/v1/users/me/profile",
            json={
                "future_goal": "Learn Python programming fundamentals",
                "skills": "Python",
                "interests": "AI",
                "name": "Flow User",
                "age": 25,
            },
            headers=headers,
        )

        # 3. Start onboarding
        resp_start = client.post("/api/v1/onboarding/start", headers=headers)
        assert resp_start.status_code == 200
        assert resp_start.json()["status"] == "in_progress"
        assert resp_start.json()["current_stage"] == "identity"

        # 4. Advance through stages
        resp_adv1 = client.post("/api/v1/onboarding/advance", json={}, headers=headers)
        assert resp_adv1.status_code == 200
        assert resp_adv1.json()["current_stage"] == "goal"

        resp_adv2 = client.post("/api/v1/onboarding/advance", json={}, headers=headers)
        assert resp_adv2.status_code == 200
        assert resp_adv2.json()["current_stage"] == "learning_profile"

        # 5. Complete onboarding (triggers roadmap generation)
        resp_complete = client.post("/api/v1/onboarding/complete", json={}, headers=headers)
        assert resp_complete.status_code == 200
        assert resp_complete.json()["status"] == "completed"

        # 6. Verify roadmap was generated
        resp_roadmap = client.get("/api/v1/roadmap", headers=headers)
        assert resp_roadmap.status_code == 200
        roadmap = resp_roadmap.json()
        assert roadmap["goal"] == "Learn Python programming fundamentals"
        assert len(roadmap["phases"]) >= 2

        # 7. Verify onboarding state in DB matches
        session = test_db()
        try:
            from app.modules.users.models import User as UserModel
            from app.modules.onboarding.models import OnboardingState
            user = session.query(UserModel).filter_by(email="fullflow@test.com").first()
            state = session.query(OnboardingState).filter_by(user_id=user.id).first()
            assert state.status == "completed"
            assert state.current_stage == "learning_profile"
        finally:
            session.close()

    def test_401_then_refresh_then_onboarding(self, client, signup_headers):
        """The full signup→onboarding flow works with token refresh."""
        auth = signup_headers("refreshflow@test.com")
        access_token = auth["access_token"]
        headers = auth["headers"]

        # Set future_goal
        client.put(
            "/api/v1/users/me/profile",
            json={"future_goal": "Learn Python programming fundamentals"},
            headers=headers,
        )

        # Refresh token
        resp_refresh = client.post("/api/v1/auth/refresh")
        assert resp_refresh.status_code == 200
        new_token = resp_refresh.json()["access_token"]
        new_headers = {"Authorization": f"Bearer {new_token}"}

        # Start onboarding with new token
        resp_start = client.post("/api/v1/onboarding/start", headers=new_headers)
        assert resp_start.status_code == 200

        # Complete onboarding with new token
        resp_complete = client.post("/api/v1/onboarding/complete", json={}, headers=new_headers)
        assert resp_complete.status_code == 200
        assert resp_complete.json()["status"] == "completed"
