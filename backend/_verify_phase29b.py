"""
Phase 2.9b - Mission Lifecycle Foundation
-----------------------------------------
Verifies that the new POST /missions/{id}/complete and
POST /missions/{id}/reflection endpoints are safe, isolated,
ownership-checked, idempotent, and non-destructive lifecycle
boundaries.

This phase introduces:
  - POST /api/v1/missions/{mission_id}/complete
  - POST /api/v1/missions/{mission_id}/reflection

The verification covers:
   1.  POST /missions/{id}/complete route exists.
   2.  POST /missions/{id}/reflection route exists.
   3.  POST /missions/{id}/complete requires authentication.
   4.  POST /missions/{id}/reflection requires authentication.
   5.  POST /missions/{id}/complete with missing token returns 401.
   6.  POST /missions/{id}/reflection with missing token returns 401.
   7.  POST /missions/{id}/complete with invalid token returns 401.
   8.  POST /missions/{id}/reflection with invalid token returns 401.
   9.  POST /missions/{id}/complete rejects foreign-owned mission (404).
  10.  POST /missions/{id}/reflection rejects foreign-owned mission (404).
  11.  POST /missions/{id}/complete rejects nonexistent mission (404).
  12.  POST /missions/{id}/reflection rejects nonexistent mission (404).
  13.  POST /missions/{id}/complete completes an owned mission (200).
  14.  POST /missions/{id}/complete sets Mission.is_completed=True.
  15.  POST /missions/{id}/complete creates a MissionAttempt row.
  16.  POST /missions/{id}/complete attempt has status='completed'.
  17.  POST /missions/{id}/complete attempt has completed_at set.
  18.  POST /missions/{id}/complete is idempotent (no duplicate attempt).
  19.  POST /missions/{id}/complete response does not expose user_id
       or metadata_json.
  20.  POST /missions/{id}/reflection rejects when no attempt exists (422).
  21.  POST /missions/{id}/reflection persists a Reflection row.
  22.  POST /missions/{id}/reflection attaches to most recent attempt.
  23.  POST /missions/{id}/reflection rejects empty content (422).
  24.  POST /missions/{id}/reflection rejects whitespace-only content (422).
  25.  POST /missions/{id}/reflection rejects too-long content (422).
  26.  POST /missions/{id}/reflection rejects non-string content (422).
  27.  POST /missions/{id}/reflection rejects missing content field (422).
  28.  POST /missions/{id}/reflection response does not expose user_id
       or metadata_json.
  29.  POST /missions/{id}/reflection allows multiple reflections per attempt.
  30.  POST /missions/{id}/complete persistence failure maps to 503.
  31.  POST /missions/{id}/reflection persistence failure maps to 503.
  32.  Router has no direct DB operations.
  33.  Router has no direct AI provider calls.
  34.  No background jobs are introduced.
  35.  No sensitive logging is introduced.
  36.  Phase 2.9a POST /missions remains functional (regression).
  37.  Phase 2.9a GET /missions/today remains functional (regression).
  38.  Phase 2.8 PATCH /roadmaps/{id} remains functional (regression).

This script does NOT make real Groq calls. It uses an in-memory
SQLite engine and monkeypatches the integration helpers to exercise
the router end-to-end.
"""

from __future__ import annotations

import inspect
import os
import sys
import traceback
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Load .env from the backend directory BEFORE importing app modules.
# ---------------------------------------------------------------------------
_BACKEND_DIR = Path(__file__).resolve().parent
_DOTENV_PATH = _BACKEND_DIR / ".env"
if _DOTENV_PATH.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=str(_DOTENV_PATH), override=True)
else:
    print(f"[WARN] .env NOT found at {_DOTENV_PATH}")


# ---------------------------------------------------------------------------
# TEST-ONLY SQLite JSONB compilation shim
# ---------------------------------------------------------------------------

def _install_sqlite_jsonb_shim() -> None:
    """
    Register a SQLAlchemy @compiles decorator that maps PostgreSQL
    JSONB to SQLite JSON for DDL compilation. This is a test-only
    shim and does not modify the production model.
    """
    from sqlalchemy.dialects.postgresql import JSONB
    from sqlalchemy.ext.compiler import compiles

    @compiles(JSONB, "sqlite")
    def _compile_jsonb_for_sqlite(type_, compiler, **kw):
        return "JSON"

    @compiles(JSONB, "pysqlite")
    def _compile_jsonb_for_pysqlite(type_, compiler, **kw):
        return "JSON"


# Install the shim BEFORE any test that creates SQLite tables.
_install_sqlite_jsonb_shim()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

PASS = "[PASS]"
FAIL = "[FAIL]"


def _ok(msg: str) -> None:
    print(f"{PASS} {msg}")


def _fail(msg: str, exc: BaseException | None = None) -> None:
    print(f"{FAIL} {msg}")
    if exc is not None:
        traceback.print_exception(type(exc), exc, exc.__traceback__)


results: list[tuple[str, bool, str | None]] = []


def check(name: str, fn) -> None:
    try:
        fn()
        results.append((name, True, None))
    except Exception as exc:  # noqa: BLE001
        results.append((name, False, str(exc)))
        _fail(name, exc)


# ---------------------------------------------------------------------------
# Test fixtures: in-memory SQLite + TestClient
# ---------------------------------------------------------------------------

def _build_test_app():
    """
    Build a FastAPI app wired to an in-memory SQLite engine with the
    missions router mounted under /missions prefix. Returns
    (app, TestSession, engine).
    """
    from fastapi import FastAPI
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.core import dependencies as core_dependencies
    from app.database import base as db_base
    from app.database import session as db_session
    from app.modules.missions import persistence as missions_persistence
    from app.modules.missions.router import router as missions_router
    from app.modules.roadmap import persistence as roadmap_persistence

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    db_base.Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)

    missions_persistence.SessionLocal = TestSession  # type: ignore[assignment]
    roadmap_persistence.SessionLocal = TestSession  # type: ignore[assignment]
    db_session.SessionLocal = TestSession  # type: ignore[assignment]
    core_dependencies.SessionLocal = TestSession  # type: ignore[assignment]

    app = FastAPI()
    app.include_router(missions_router, prefix="/missions")
    return app, TestSession, engine


def _create_user(TestSession, email: str) -> int:
    """Create a real User row in the in-memory DB and return its id."""
    from app.modules.users.models import User

    session = TestSession()
    try:
        user = User(
            email=email,
            password_hash="x" * 60,
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        return int(user.id)
    finally:
        session.close()


def _make_valid_roadmap(goal: str = "Learn Python", duration: int = 30):
    """Build a valid RoadmapGenerationResult for monkeypatching."""
    from app.modules.roadmap.schemas import (
        Roadmap as RoadmapSchema,
        RoadmapGenerationResult,
        RoadmapPhase as RoadmapPhaseSchema,
    )

    roadmap = RoadmapSchema(
        goal=goal,
        duration_days=duration,
        summary="A summary of the plan",
        phases=[
            RoadmapPhaseSchema(
                order=1,
                title="Phase One",
                description="First phase description here",
            ),
            RoadmapPhaseSchema(
                order=2,
                title="Phase Two",
                description="Second phase description here",
            ),
        ],
    )
    return RoadmapGenerationResult(
        roadmap=roadmap, provider="mock", model="mock-1"
    )


def _make_valid_mission_set():
    """Build a valid MissionGenerationResult for monkeypatching."""
    from app.modules.missions.schemas import (
        Mission,
        MissionGenerationResult,
    )

    missions = [
        Mission(
            milestone_index=1,
            mission_type="learn",
            difficulty="beginner",
            title="Read the Python tutorial introduction",
            description="Read the official Python tutorial introduction to understand the basics.",
            rationale="This advances milestone 1 by building foundational knowledge.",
        ),
        Mission(
            milestone_index=1,
            mission_type="practice",
            difficulty="beginner",
            title="Write your first Python script",
            description="Write a simple Python script that prints 'Hello, World!' and run it.",
            rationale="This advances milestone 1 by practicing basic syntax.",
        ),
        Mission(
            milestone_index=2,
            mission_type="build",
            difficulty="intermediate",
            title="Build a small calculator",
            description="Build a small calculator program that handles basic arithmetic operations.",
            rationale="This advances milestone 2 by building a practical project.",
        ),
    ]
    return MissionGenerationResult(
        missions=missions, provider="mock", model="mock-1"
    )


def _make_auth_header(user_id: int) -> dict:
    """Build a valid Bearer JWT for the given user_id."""
    from app.core.security import create_access_token

    token = create_access_token(subject=str(user_id))
    return {"Authorization": f"Bearer {token}"}


def _seed_initial_roadmap(TestSession, user_id: int, goal: str = "Learn Python"):
    """Seed an initial roadmap for the given user. Returns the roadmap id."""
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User

    s = TestSession()
    try:
        user = s.get(User, user_id)
        persisted = save_roadmap_for_user(user, _make_valid_roadmap(goal=goal))
        return int(persisted.id)
    finally:
        s.close()


def _seed_missions(TestSession, user_id: int) -> list[int]:
    """
    Seed a set of missions for the given user. Returns a list of
    mission ids.
    """
    from app.modules.missions.persistence import create_missions_for_user

    s = TestSession()
    try:
        from app.modules.users.models import User
        user = s.get(User, user_id)
        result = _make_valid_mission_set()
        persisted = create_missions_for_user(
            user=user,
            missions=result.missions,
            roadmap_id=None,
            mission_date=None,
        )
        return [int(m.id) for m in persisted]
    finally:
        s.close()


# ---------------------------------------------------------------------------
# Tests t1 - t2: route existence
# ---------------------------------------------------------------------------

def t1_post_mission_complete_route_exists() -> None:
    """POST /missions/{id}/complete must be registered."""
    from app.modules.missions.router import router as missions_router

    found = False
    for r in missions_router.routes:
        if hasattr(r, "methods") and "POST" in r.methods:
            path = getattr(r, "path", "")
            if path == "/{mission_id}/complete":
                found = True
                break
    assert found, "POST /{mission_id}/complete route not found in missions router"

    # Also verify the router is mounted under /missions in the main app.
    from app.api.v1.router import api_router
    mounted = False
    for r in api_router.routes:
        ctx = getattr(r, "include_context", None)
        if ctx is not None and getattr(ctx, "prefix", None) == "/missions":
            mounted = True
            break
    assert mounted, "missions router not mounted under /missions in main api_router"


def t2_post_mission_reflection_route_exists() -> None:
    """POST /missions/{id}/reflection must be registered."""
    from app.modules.missions.router import router as missions_router

    found = False
    for r in missions_router.routes:
        if hasattr(r, "methods") and "POST" in r.methods:
            path = getattr(r, "path", "")
            if path == "/{mission_id}/reflection":
                found = True
                break
    assert found, "POST /{mission_id}/reflection route not found in missions router"

    # Also verify the router is mounted under /missions in the main app.
    from app.api.v1.router import api_router
    mounted = False
    for r in api_router.routes:
        ctx = getattr(r, "include_context", None)
        if ctx is not None and getattr(ctx, "prefix", None) == "/missions":
            mounted = True
            break
    assert mounted, "missions router not mounted under /missions in main api_router"


# ---------------------------------------------------------------------------
# Tests t3 - t8: authentication
# ---------------------------------------------------------------------------

def t3_post_mission_complete_requires_auth() -> None:
    """POST /missions/{id}/complete without auth must return 401."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    client = TestClient(app)
    resp = client.post("/missions/1/complete")
    assert resp.status_code == 401, f"expected 401, got {resp.status_code}"


def t4_post_mission_reflection_requires_auth() -> None:
    """POST /missions/{id}/reflection without auth must return 401."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    client = TestClient(app)
    resp = client.post("/missions/1/reflection", json={"content": "hello"})
    assert resp.status_code == 401, f"expected 401, got {resp.status_code}"


def t5_post_mission_complete_missing_token_returns_401() -> None:
    """POST /missions/{id}/complete with empty headers must return 401."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    client = TestClient(app)
    resp = client.post("/missions/1/complete", headers={})
    assert resp.status_code == 401, f"expected 401, got {resp.status_code}"


def t6_post_mission_reflection_missing_token_returns_401() -> None:
    """POST /missions/{id}/reflection with empty headers must return 401."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    client = TestClient(app)
    resp = client.post(
        "/missions/1/reflection",
        json={"content": "hello"},
        headers={},
    )
    assert resp.status_code == 401, f"expected 401, got {resp.status_code}"


def t7_post_mission_complete_invalid_token_returns_401() -> None:
    """POST /missions/{id}/complete with invalid JWT must return 401."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    client = TestClient(app)
    resp = client.post(
        "/missions/1/complete",
        headers={"Authorization": "Bearer not-a-real-token"},
    )
    assert resp.status_code == 401, f"expected 401, got {resp.status_code}"


def t8_post_mission_reflection_invalid_token_returns_401() -> None:
    """POST /missions/{id}/reflection with invalid JWT must return 401."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    client = TestClient(app)
    resp = client.post(
        "/missions/1/reflection",
        json={"content": "hello"},
        headers={"Authorization": "Bearer not-a-real-token"},
    )
    assert resp.status_code == 401, f"expected 401, got {resp.status_code}"


# ---------------------------------------------------------------------------
# Tests t9 - t12: ownership / existence
# ---------------------------------------------------------------------------

def t9_post_mission_complete_rejects_foreign_mission() -> None:
    """POST /missions/{id}/complete must reject foreign-owned mission (404)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    a_id = _create_user(TestSession, "a9@example.com")
    b_id = _create_user(TestSession, "b9@example.com")
    _seed_initial_roadmap(TestSession, a_id)
    a_mission_ids = _seed_missions(TestSession, a_id)
    target_mission_id = a_mission_ids[0]

    client = TestClient(app)
    # User B tries to complete User A's mission
    resp = client.post(
        f"/missions/{target_mission_id}/complete",
        headers=_make_auth_header(b_id),
    )
    assert resp.status_code == 404, f"expected 404, got {resp.status_code}: {resp.text}"


def t10_post_mission_reflection_rejects_foreign_mission() -> None:
    """POST /missions/{id}/reflection must reject foreign-owned mission (404)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    a_id = _create_user(TestSession, "a10@example.com")
    b_id = _create_user(TestSession, "b10@example.com")
    _seed_initial_roadmap(TestSession, a_id)
    a_mission_ids = _seed_missions(TestSession, a_id)
    target_mission_id = a_mission_ids[0]

    client = TestClient(app)
    # User B tries to reflect on User A's mission
    resp = client.post(
        f"/missions/{target_mission_id}/reflection",
        json={"content": "I learned a lot."},
        headers=_make_auth_header(b_id),
    )
    assert resp.status_code == 404, f"expected 404, got {resp.status_code}: {resp.text}"


def t11_post_mission_complete_rejects_nonexistent_mission() -> None:
    """POST /missions/{id}/complete must reject nonexistent mission (404)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u11@example.com")

    client = TestClient(app)
    resp = client.post(
        "/missions/99999/complete",
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 404, f"expected 404, got {resp.status_code}: {resp.text}"


def t12_post_mission_reflection_rejects_nonexistent_mission() -> None:
    """POST /missions/{id}/reflection must reject nonexistent mission (404)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u12@example.com")

    client = TestClient(app)
    resp = client.post(
        "/missions/99999/reflection",
        json={"content": "hello"},
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 404, f"expected 404, got {resp.status_code}: {resp.text}"


# ---------------------------------------------------------------------------
# Tests t13 - t18: completion behavior
# ---------------------------------------------------------------------------

def t13_post_mission_complete_completes_owned_mission() -> None:
    """POST /missions/{id}/complete must complete an owned mission (200)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u13@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)
    target_mission_id = mission_ids[0]

    client = TestClient(app)
    resp = client.post(
        f"/missions/{target_mission_id}/complete",
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 200, f"expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert "mission" in body
    assert "attempt" in body
    assert body["mission"]["id"] == target_mission_id
    assert body["mission"]["is_completed"] is True


def t14_post_mission_complete_sets_is_completed_true() -> None:
    """POST /missions/{id}/complete must set Mission.is_completed=True."""
    from fastapi.testclient import TestClient
    from app.modules.missions.models import Mission
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u14@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)
    target_mission_id = mission_ids[0]

    client = TestClient(app)
    resp = client.post(
        f"/missions/{target_mission_id}/complete",
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 200

    s = TestSession()
    try:
        m = s.get(Mission, target_mission_id)
        assert m is not None
        assert m.is_completed is True, f"expected is_completed=True, got {m.is_completed}"
    finally:
        s.close()


def t15_post_mission_complete_creates_attempt_row() -> None:
    """POST /missions/{id}/complete must create a MissionAttempt row."""
    from fastapi.testclient import TestClient
    from app.modules.missions.models import MissionAttempt
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u15@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)
    target_mission_id = mission_ids[0]

    client = TestClient(app)
    resp = client.post(
        f"/missions/{target_mission_id}/complete",
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 200

    s = TestSession()
    try:
        attempts = (
            s.query(MissionAttempt)
            .filter_by(user_id=user_id, mission_id=target_mission_id)
            .all()
        )
        assert len(attempts) == 1, f"expected 1 attempt, got {len(attempts)}"
    finally:
        s.close()


def t16_post_mission_complete_attempt_status_completed() -> None:
    """POST /missions/{id}/complete attempt must have status='completed'."""
    from fastapi.testclient import TestClient
    from app.modules.missions.models import MissionAttempt
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u16@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)
    target_mission_id = mission_ids[0]

    client = TestClient(app)
    resp = client.post(
        f"/missions/{target_mission_id}/complete",
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 200

    s = TestSession()
    try:
        attempt = (
            s.query(MissionAttempt)
            .filter_by(user_id=user_id, mission_id=target_mission_id)
            .first()
        )
        assert attempt is not None
        assert attempt.status == "completed", f"expected status='completed', got {attempt.status!r}"
    finally:
        s.close()


def t17_post_mission_complete_attempt_completed_at_set() -> None:
    """POST /missions/{id}/complete attempt must have completed_at set."""
    from fastapi.testclient import TestClient
    from app.modules.missions.models import MissionAttempt
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u17@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)
    target_mission_id = mission_ids[0]

    client = TestClient(app)
    resp = client.post(
        f"/missions/{target_mission_id}/complete",
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 200

    s = TestSession()
    try:
        attempt = (
            s.query(MissionAttempt)
            .filter_by(user_id=user_id, mission_id=target_mission_id)
            .first()
        )
        assert attempt is not None
        assert attempt.completed_at is not None, "completed_at must be set"
    finally:
        s.close()


def t18_post_mission_complete_is_idempotent() -> None:
    """POST /missions/{id}/complete must be idempotent (no duplicate attempt)."""
    from fastapi.testclient import TestClient
    from app.modules.missions.models import MissionAttempt
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u18@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)
    target_mission_id = mission_ids[0]

    client = TestClient(app)
    # First completion
    resp1 = client.post(
        f"/missions/{target_mission_id}/complete",
        headers=_make_auth_header(user_id),
    )
    assert resp1.status_code == 200
    body1 = resp1.json()
    attempt_id_1 = body1["attempt"]["id"]

    # Second completion (idempotent)
    resp2 = client.post(
        f"/missions/{target_mission_id}/complete",
        headers=_make_auth_header(user_id),
    )
    assert resp2.status_code == 200, f"expected 200, got {resp2.status_code}: {resp2.text}"
    body2 = resp2.json()
    attempt_id_2 = body2["attempt"]["id"]

    # Same attempt id returned
    assert attempt_id_1 == attempt_id_2, (
        f"idempotent completion must return same attempt id, "
        f"got {attempt_id_1} then {attempt_id_2}"
    )

    # Only one attempt row exists
    s = TestSession()
    try:
        attempts = (
            s.query(MissionAttempt)
            .filter_by(user_id=user_id, mission_id=target_mission_id)
            .all()
        )
        assert len(attempts) == 1, f"expected 1 attempt, got {len(attempts)}"
    finally:
        s.close()


# ---------------------------------------------------------------------------
# Tests t19: response safety (complete)
# ---------------------------------------------------------------------------

def t19_post_mission_complete_response_safety() -> None:
    """POST /missions/{id}/complete response must not expose user_id or metadata_json."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u19@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)
    target_mission_id = mission_ids[0]

    client = TestClient(app)
    resp = client.post(
        f"/missions/{target_mission_id}/complete",
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 200
    body = resp.json()

    # Top-level safety
    assert "user_id" not in body
    assert "userId" not in body

    # Mission safety
    mission = body["mission"]
    assert "user_id" not in mission
    assert "userId" not in mission
    assert "roadmap_id" not in mission
    assert "milestone_index" not in mission
    assert "metadata_json" not in mission
    assert "metadata" not in mission

    # Attempt safety
    attempt = body["attempt"]
    assert "user_id" not in attempt
    assert "userId" not in attempt
    assert "metadata_json" not in attempt
    assert "metadata" not in attempt

    # Safe fields must be present
    assert "id" in mission
    assert "is_completed" in mission
    assert "id" in attempt
    assert "mission_id" in attempt
    assert "status" in attempt


# ---------------------------------------------------------------------------
# Tests t20 - t29: reflection behavior
# ---------------------------------------------------------------------------

def t20_post_mission_reflection_rejects_when_no_attempt() -> None:
    """POST /missions/{id}/reflection must reject when no attempt exists (422)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u20@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)
    target_mission_id = mission_ids[0]
    # No completion yet

    client = TestClient(app)
    resp = client.post(
        f"/missions/{target_mission_id}/reflection",
        json={"content": "I learned a lot."},
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 422, f"expected 422, got {resp.status_code}: {resp.text}"


def t21_post_mission_reflection_persists_reflection() -> None:
    """POST /missions/{id}/reflection must persist a Reflection row."""
    from fastapi.testclient import TestClient
    from app.modules.missions.models import Reflection
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u21@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)
    target_mission_id = mission_ids[0]

    client = TestClient(app)
    # Complete first
    resp = client.post(
        f"/missions/{target_mission_id}/complete",
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 200

    # Then reflect
    resp = client.post(
        f"/missions/{target_mission_id}/reflection",
        json={"content": "I learned a lot about Python."},
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 201, f"expected 201, got {resp.status_code}: {resp.text}"

    s = TestSession()
    try:
        reflections = (
            s.query(Reflection)
            .filter_by(user_id=user_id, mission_id=target_mission_id)
            .all()
        )
        assert len(reflections) == 1, f"expected 1 reflection, got {len(reflections)}"
        assert reflections[0].content == "I learned a lot about Python."
    finally:
        s.close()


def t22_post_mission_reflection_attaches_to_most_recent_attempt() -> None:
    """POST /missions/{id}/reflection must attach to the most recent attempt."""
    from fastapi.testclient import TestClient
    from app.modules.missions.models import MissionAttempt, Reflection
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u22@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)
    target_mission_id = mission_ids[0]

    client = TestClient(app)
    # Complete first
    resp = client.post(
        f"/missions/{target_mission_id}/complete",
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 200

    # Then reflect
    resp = client.post(
        f"/missions/{target_mission_id}/reflection",
        json={"content": "First reflection."},
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 201

    s = TestSession()
    try:
        attempt = (
            s.query(MissionAttempt)
            .filter_by(user_id=user_id, mission_id=target_mission_id)
            .order_by(MissionAttempt.id.desc())
            .first()
        )
        assert attempt is not None
        reflection = (
            s.query(Reflection)
            .filter_by(user_id=user_id, mission_id=target_mission_id)
            .first()
        )
        assert reflection is not None
        assert reflection.attempt_id == attempt.id, (
            f"reflection.attempt_id={reflection.attempt_id} must equal "
            f"most recent attempt.id={attempt.id}"
        )
    finally:
        s.close()


def t23_post_mission_reflection_rejects_empty_content() -> None:
    """POST /missions/{id}/reflection must reject empty content (422)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u23@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)
    target_mission_id = mission_ids[0]

    client = TestClient(app)
    # Complete first
    client.post(
        f"/missions/{target_mission_id}/complete",
        headers=_make_auth_header(user_id),
    )

    # Empty content
    resp = client.post(
        f"/missions/{target_mission_id}/reflection",
        json={"content": ""},
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 422, f"expected 422, got {resp.status_code}: {resp.text}"


def t24_post_mission_reflection_rejects_whitespace_content() -> None:
    """POST /missions/{id}/reflection must reject whitespace-only content (422)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u24@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)
    target_mission_id = mission_ids[0]

    client = TestClient(app)
    # Complete first
    client.post(
        f"/missions/{target_mission_id}/complete",
        headers=_make_auth_header(user_id),
    )

    # Whitespace-only content
    resp = client.post(
        f"/missions/{target_mission_id}/reflection",
        json={"content": "   \n\t  "},
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 422, f"expected 422, got {resp.status_code}: {resp.text}"


def t25_post_mission_reflection_rejects_too_long_content() -> None:
    """POST /missions/{id}/reflection must reject too-long content (422)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u25@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)
    target_mission_id = mission_ids[0]

    client = TestClient(app)
    # Complete first
    client.post(
        f"/missions/{target_mission_id}/complete",
        headers=_make_auth_header(user_id),
    )

    # Too-long content (>4000 chars)
    long_content = "x" * 4001
    resp = client.post(
        f"/missions/{target_mission_id}/reflection",
        json={"content": long_content},
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 422, f"expected 422, got {resp.status_code}: {resp.text}"


def t26_post_mission_reflection_rejects_non_string_content() -> None:
    """POST /missions/{id}/reflection must reject non-string content (422)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u26@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)
    target_mission_id = mission_ids[0]

    client = TestClient(app)
    # Complete first
    client.post(
        f"/missions/{target_mission_id}/complete",
        headers=_make_auth_header(user_id),
    )

    # Non-string content
    resp = client.post(
        f"/missions/{target_mission_id}/reflection",
        json={"content": 12345},
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 422, f"expected 422, got {resp.status_code}: {resp.text}"


def t27_post_mission_reflection_rejects_missing_content() -> None:
    """POST /missions/{id}/reflection must reject missing content field (422)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u27@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)
    target_mission_id = mission_ids[0]

    client = TestClient(app)
    # Complete first
    client.post(
        f"/missions/{target_mission_id}/complete",
        headers=_make_auth_header(user_id),
    )

    # Missing content field
    resp = client.post(
        f"/missions/{target_mission_id}/reflection",
        json={},
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 422, f"expected 422, got {resp.status_code}: {resp.text}"


def t28_post_mission_reflection_response_safety() -> None:
    """POST /missions/{id}/reflection response must not expose user_id or metadata_json."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u28@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)
    target_mission_id = mission_ids[0]

    client = TestClient(app)
    # Complete first
    client.post(
        f"/missions/{target_mission_id}/complete",
        headers=_make_auth_header(user_id),
    )

    # Reflect
    resp = client.post(
        f"/missions/{target_mission_id}/reflection",
        json={"content": "A meaningful reflection."},
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 201
    body = resp.json()

    # Top-level safety
    assert "user_id" not in body
    assert "userId" not in body

    # Reflection safety
    reflection = body["reflection"]
    assert "user_id" not in reflection
    assert "userId" not in reflection
    assert "metadata_json" not in reflection
    assert "metadata" not in reflection

    # Safe fields must be present
    assert "id" in reflection
    assert "mission_id" in reflection
    assert "attempt_id" in reflection
    assert "content" in reflection
    assert "created_at" in reflection
    assert "updated_at" in reflection


def t29_post_mission_reflection_allows_multiple() -> None:
    """POST /missions/{id}/reflection must allow multiple reflections per attempt."""
    from fastapi.testclient import TestClient
    from app.modules.missions.models import Reflection
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u29@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)
    target_mission_id = mission_ids[0]

    client = TestClient(app)
    # Complete first
    client.post(
        f"/missions/{target_mission_id}/complete",
        headers=_make_auth_header(user_id),
    )

    # First reflection
    resp1 = client.post(
        f"/missions/{target_mission_id}/reflection",
        json={"content": "First reflection."},
        headers=_make_auth_header(user_id),
    )
    assert resp1.status_code == 201

    # Second reflection
    resp2 = client.post(
        f"/missions/{target_mission_id}/reflection",
        json={"content": "Second reflection."},
        headers=_make_auth_header(user_id),
    )
    assert resp2.status_code == 201, f"expected 201, got {resp2.status_code}: {resp2.text}"

    s = TestSession()
    try:
        reflections = (
            s.query(Reflection)
            .filter_by(user_id=user_id, mission_id=target_mission_id)
            .all()
        )
        assert len(reflections) == 2, f"expected 2 reflections, got {len(reflections)}"
    finally:
        s.close()


# ---------------------------------------------------------------------------
# Tests t30 - t31: error mapping
# ---------------------------------------------------------------------------

def t30_post_mission_complete_persistence_failure_maps_to_503() -> None:
    """POST /missions/{id}/complete persistence failure must map to 503."""
    from fastapi.testclient import TestClient
    from app.modules.missions.integration import MissionPersistenceError
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u30@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)
    target_mission_id = mission_ids[0]

    from app.modules.missions import router as missions_router_module
    original = missions_router_module.complete_mission_for_user

    def _explode(user, mission_id):
        raise MissionPersistenceError("db down")

    missions_router_module.complete_mission_for_user = _explode
    try:
        client = TestClient(app)
        resp = client.post(
            f"/missions/{target_mission_id}/complete",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 503, f"expected 503, got {resp.status_code}: {resp.text}"
    finally:
        missions_router_module.complete_mission_for_user = original


def t31_post_mission_reflection_persistence_failure_maps_to_503() -> None:
    """POST /missions/{id}/reflection persistence failure must map to 503."""
    from fastapi.testclient import TestClient
    from app.modules.missions.integration import MissionPersistenceError
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u31@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)
    target_mission_id = mission_ids[0]

    # Complete first (real)
    client = TestClient(app)
    client.post(
        f"/missions/{target_mission_id}/complete",
        headers=_make_auth_header(user_id),
    )

    from app.modules.missions import router as missions_router_module
    original = missions_router_module.create_reflection_for_user

    def _explode(user, mission_id, reflection):
        raise MissionPersistenceError("db down")

    missions_router_module.create_reflection_for_user = _explode
    try:
        resp = client.post(
            f"/missions/{target_mission_id}/reflection",
            json={"content": "hello"},
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 503, f"expected 503, got {resp.status_code}: {resp.text}"
    finally:
        missions_router_module.create_reflection_for_user = original


# ---------------------------------------------------------------------------
# Tests t32 - t35: architectural invariants
# ---------------------------------------------------------------------------

def t32_router_has_no_direct_db_operations() -> None:
    """Router must not perform direct DB operations."""
    from app.modules.missions import router as missions_router_module

    source = inspect.getsource(missions_router_module)
    # Router should not import SessionLocal or create_engine
    assert "SessionLocal" not in source, "Router must not import SessionLocal"
    assert "create_engine" not in source, "Router must not import create_engine"
    assert "session.query" not in source, "Router must not call session.query"
    assert "session.add" not in source, "Router must not call session.add"


def t33_router_has_no_direct_ai_provider_calls() -> None:
    """Router must not call the AI provider directly."""
    from app.modules.missions import router as missions_router_module

    source = inspect.getsource(missions_router_module)
    # Router should not import the provider directly
    assert "from app.modules.ai.providers import" not in source, (
        "Router must not import AI provider directly"
    )
    assert "provider_complete" not in source, (
        "Router must not call provider_complete directly"
    )
    assert "litellm" not in source.lower(), (
        "Router must not import litellm directly"
    )


def t34_no_background_jobs_introduced() -> None:
    """No background jobs should be introduced in Phase 2.9b."""
    from app.modules.missions import router as missions_router_module

    source = inspect.getsource(missions_router_module)
    # Router should not use BackgroundTasks
    assert "BackgroundTasks" not in source, (
        "Router must not use BackgroundTasks"
    )
    assert "asyncio.create_task" not in source, (
        "Router must not create async tasks"
    )
    assert "threading" not in source.lower(), (
        "Router must not use threading"
    )


def t35_no_sensitive_logging_introduced() -> None:
    """No sensitive logging should be introduced in Phase 2.9b."""
    import re
    from app.modules.missions import router as missions_router_module

    source = inspect.getsource(missions_router_module)
    # Strip docstrings and comments to avoid false positives on words
    # like "secret" or "token" that legitimately appear in security
    # documentation describing what is NEVER returned.
    code_only_lines: list[str] = []
    in_docstring = False
    for line in source.splitlines():
        stripped = line.strip()
        if '"""' in stripped or "'''" in stripped:
            in_docstring = not in_docstring
            continue
        if in_docstring:
            continue
        if stripped.startswith("#"):
            continue
        code_only_lines.append(line)
    code_only = "\n".join(code_only_lines).lower()

    sensitive_patterns = [
        (r"logger\.\w+\([^)]*password", "password"),
        (r"logger\.\w+\([^)]*api_key", "api_key"),
        (r"logger\.\w+\([^)]*secret", "secret"),
        (r"logger\.\w+\([^)]*token", "token"),
        (r"print\([^)]*password", "password"),
        (r"print\([^)]*api_key", "api_key"),
        (r"print\([^)]*secret", "secret"),
        (r"print\([^)]*token", "token"),
        (r"logging\.\w+\([^)]*password", "password"),
        (r"logging\.\w+\([^)]*api_key", "api_key"),
        (r"logging\.\w+\([^)]*secret", "secret"),
        (r"logging\.\w+\([^)]*token", "token"),
    ]
    for pattern, name in sensitive_patterns:
        match = re.search(pattern, code_only)
        assert match is None, (
            f"Router must not log {name} (found: {match.group(0)!r})"
        )


# ---------------------------------------------------------------------------
# Tests t36 - t38: regression
# ---------------------------------------------------------------------------

def t36_phase29a_post_missions_remains_functional() -> None:
    """Phase 2.9a POST /missions must remain functional (regression)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u36@example.com")
    _seed_initial_roadmap(TestSession, user_id)

    from app.modules.missions import router as missions_router_module
    original = missions_router_module.generate_and_persist_missions_for_user

    def _fake(user):
        from app.modules.missions.persistence import create_missions_for_user
        result = _make_valid_mission_set()
        persisted = create_missions_for_user(
            user=user,
            missions=result.missions,
            roadmap_id=None,
            mission_date=None,
        )
        return persisted, str(result.provider), str(result.model)

    missions_router_module.generate_and_persist_missions_for_user = _fake
    try:
        client = TestClient(app)
        resp = client.post(
            "/missions",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 201, f"expected 201, got {resp.status_code}: {resp.text}"
    finally:
        missions_router_module.generate_and_persist_missions_for_user = original


def t37_phase29a_get_missions_today_remains_functional() -> None:
    """Phase 2.9a GET /missions/today must remain functional (regression)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u37@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    _seed_missions(TestSession, user_id)

    client = TestClient(app)
    resp = client.get(
        "/missions/today",
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 200, f"expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert "missions" in body
    assert len(body["missions"]) == 3


def t38_phase28_patch_roadmap_remains_functional() -> None:
    """Phase 2.8 PATCH /roadmaps/{id} must remain functional (regression)."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.core import dependencies as core_dependencies
    from app.database import base as db_base
    from app.database import session as db_session
    from app.modules.roadmap import persistence as roadmap_persistence
    from app.modules.roadmap.router import router as roadmap_router

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    db_base.Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)
    roadmap_persistence.SessionLocal = TestSession  # type: ignore[assignment]
    db_session.SessionLocal = TestSession  # type: ignore[assignment]
    core_dependencies.SessionLocal = TestSession  # type: ignore[assignment]

    app = FastAPI()
    app.include_router(roadmap_router, prefix="/roadmaps")

    user_id = _create_user(TestSession, "u38@example.com")
    roadmap_id = _seed_initial_roadmap(TestSession, user_id)

    # Verify PATCH route exists
    found = False
    for r in roadmap_router.routes:
        if hasattr(r, "methods") and "PATCH" in r.methods:
            found = True
            break
    assert found, "PATCH route not found in roadmap router"

    client = TestClient(app)
    resp = client.patch(
        f"/roadmaps/{roadmap_id}",
        json={"modification_request": "Update phase 1"},
        headers=_make_auth_header(user_id),
    )
    # Should not be 404 (route exists) or 401 (auth works)
    assert resp.status_code != 404, f"PATCH route not found: {resp.status_code}"
    assert resp.status_code != 401, f"PATCH auth failed: {resp.status_code}"


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    tests = [
        # Route existence
        ("t1_post_mission_complete_route_exists", t1_post_mission_complete_route_exists),
        ("t2_post_mission_reflection_route_exists", t2_post_mission_reflection_route_exists),
        # Authentication
        ("t3_post_mission_complete_requires_auth", t3_post_mission_complete_requires_auth),
        ("t4_post_mission_reflection_requires_auth", t4_post_mission_reflection_requires_auth),
        ("t5_post_mission_complete_missing_token_returns_401", t5_post_mission_complete_missing_token_returns_401),
        ("t6_post_mission_reflection_missing_token_returns_401", t6_post_mission_reflection_missing_token_returns_401),
        ("t7_post_mission_complete_invalid_token_returns_401", t7_post_mission_complete_invalid_token_returns_401),
        ("t8_post_mission_reflection_invalid_token_returns_401", t8_post_mission_reflection_invalid_token_returns_401),
        # Ownership / existence
        ("t9_post_mission_complete_rejects_foreign_mission", t9_post_mission_complete_rejects_foreign_mission),
        ("t10_post_mission_reflection_rejects_foreign_mission", t10_post_mission_reflection_rejects_foreign_mission),
        ("t11_post_mission_complete_rejects_nonexistent_mission", t11_post_mission_complete_rejects_nonexistent_mission),
        ("t12_post_mission_reflection_rejects_nonexistent_mission", t12_post_mission_reflection_rejects_nonexistent_mission),
        # Completion behavior
        ("t13_post_mission_complete_completes_owned_mission", t13_post_mission_complete_completes_owned_mission),
        ("t14_post_mission_complete_sets_is_completed_true", t14_post_mission_complete_sets_is_completed_true),
        ("t15_post_mission_complete_creates_attempt_row", t15_post_mission_complete_creates_attempt_row),
        ("t16_post_mission_complete_attempt_status_completed", t16_post_mission_complete_attempt_status_completed),
        ("t17_post_mission_complete_attempt_completed_at_set", t17_post_mission_complete_attempt_completed_at_set),
        ("t18_post_mission_complete_is_idempotent", t18_post_mission_complete_is_idempotent),
        # Response safety (complete)
        ("t19_post_mission_complete_response_safety", t19_post_mission_complete_response_safety),
        # Reflection behavior
        ("t20_post_mission_reflection_rejects_when_no_attempt", t20_post_mission_reflection_rejects_when_no_attempt),
        ("t21_post_mission_reflection_persists_reflection", t21_post_mission_reflection_persists_reflection),
        ("t22_post_mission_reflection_attaches_to_most_recent_attempt", t22_post_mission_reflection_attaches_to_most_recent_attempt),
        ("t23_post_mission_reflection_rejects_empty_content", t23_post_mission_reflection_rejects_empty_content),
        ("t24_post_mission_reflection_rejects_whitespace_content", t24_post_mission_reflection_rejects_whitespace_content),
        ("t25_post_mission_reflection_rejects_too_long_content", t25_post_mission_reflection_rejects_too_long_content),
        ("t26_post_mission_reflection_rejects_non_string_content", t26_post_mission_reflection_rejects_non_string_content),
        ("t27_post_mission_reflection_rejects_missing_content", t27_post_mission_reflection_rejects_missing_content),
        ("t28_post_mission_reflection_response_safety", t28_post_mission_reflection_response_safety),
        ("t29_post_mission_reflection_allows_multiple", t29_post_mission_reflection_allows_multiple),
        # Error mapping
        ("t30_post_mission_complete_persistence_failure_maps_to_503", t30_post_mission_complete_persistence_failure_maps_to_503),
        ("t31_post_mission_reflection_persistence_failure_maps_to_503", t31_post_mission_reflection_persistence_failure_maps_to_503),
        # Architectural invariants
        ("t32_router_has_no_direct_db_operations", t32_router_has_no_direct_db_operations),
        ("t33_router_has_no_direct_ai_provider_calls", t33_router_has_no_direct_ai_provider_calls),
        ("t34_no_background_jobs_introduced", t34_no_background_jobs_introduced),
        ("t35_no_sensitive_logging_introduced", t35_no_sensitive_logging_introduced),
        # Regression
        ("t36_phase29a_post_missions_remains_functional", t36_phase29a_post_missions_remains_functional),
        ("t37_phase29a_get_missions_today_remains_functional", t37_phase29a_get_missions_today_remains_functional),
        ("t38_phase28_patch_roadmap_remains_functional", t38_phase28_patch_roadmap_remains_functional),
    ]

    for name, fn in tests:
        check(name, fn)

    passed = sum(1 for _, ok, _ in results if ok)
    failed = sum(1 for _, ok, _ in results if not ok)
    total = len(results)

    print()
    print("=" * 70)
    print(f"Phase 2.9b Verification: {passed}/{total} passed, {failed} failed")
    print("=" * 70)

    if failed:
        print("\nFailed tests:")
        for name, ok, err in results:
            if not ok:
                print(f"  - {name}: {err}")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
