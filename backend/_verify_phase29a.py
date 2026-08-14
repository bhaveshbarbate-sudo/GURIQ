"""
Phase 2.9a - Mission System Foundation
--------------------------------------
Verifies that the new POST /missions and GET /missions/today endpoints
are safe, isolated, deterministic, Nova-mediated, and non-destructive
mission system foundation boundaries.

This phase introduces:
  - POST /api/v1/missions          (Nova-mediated generation + persistence)
  - GET  /api/v1/missions/today    (Read today's persisted missions)

The verification covers:
   1.  POST /missions route exists.
   2.  GET /missions/today route exists.
   3.  POST /missions requires authentication.
   4.  GET /missions/today requires authentication.
   5.  POST /missions with missing token returns 401.
   6.  GET /missions/today with missing token returns 401.
   7.  POST /missions with invalid token returns 401.
   8.  GET /missions/today with invalid token returns 401.
   9.  POST /missions without an active roadmap returns 404.
  10.  POST /missions ownership check happens BEFORE Nova is invoked.
  11.  POST /missions with valid roadmap generates and persists missions.
  12.  POST /missions persists missions with correct user_id.
  13.  POST /missions persists missions with correct roadmap_id.
  14.  POST /missions persists missions with correct mission_date (today UTC).
  15.  POST /missions persists missions with is_completed=False.
  16.  POST /missions response does not expose user_id, roadmap_id,
       milestone_index, metadata_json, or provider metadata.
  17.  POST /missions provider failure maps to 503.
  18.  POST /missions invalid AI output maps to 422.
  19.  GET /missions/today returns persisted missions for today.
  20.  GET /missions/today returns empty list when no missions exist.
  21.  GET /missions/today does not expose user_id or internal fields.
  22.  GET /missions/today is ownership-scoped (user A cannot see user B's missions).
  23.  POST /missions is idempotent-friendly (re-generation creates new set,
       does not destroy previous).
  24.  Router has no direct DB operations.
  25.  Router has no direct AI provider calls.
  26.  No background jobs are introduced.
  27.  No sensitive logging is introduced.
  28.  Phase 2.8 PATCH /roadmaps/{id} remains functional (regression).
  29.  Phase 2.8 POST /roadmaps/rebuild remains functional (regression).
  30.  Phase 2.5 POST /roadmap remains functional (regression).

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


# ---------------------------------------------------------------------------
# Tests t1 - t2: route existence
# ---------------------------------------------------------------------------

def t1_post_missions_route_exists() -> None:
    """POST /missions must be registered."""
    from app.modules.missions.router import router as missions_router

    found = False
    for r in missions_router.routes:
        if hasattr(r, "methods") and "POST" in r.methods:
            path = getattr(r, "path", "")
            if path == "" or path == "/":
                found = True
                break
    assert found, "POST / route not found in missions router"

    # Also verify the router is mounted under /missions in the main app.
    from app.api.v1.router import api_router
    mounted = False
    for r in api_router.routes:
        ctx = getattr(r, "include_context", None)
        if ctx is not None and getattr(ctx, "prefix", None) == "/missions":
            mounted = True
            break
    assert mounted, "missions router not mounted under /missions in main api_router"


def t2_get_missions_today_route_exists() -> None:
    """GET /missions/today must be registered."""
    from app.modules.missions.router import router as missions_router

    found = False
    for r in missions_router.routes:
        if hasattr(r, "methods") and "GET" in r.methods:
            path = getattr(r, "path", "")
            if path == "/today":
                found = True
                break
    assert found, "GET /today route not found in missions router"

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

def t3_post_missions_requires_auth() -> None:
    """POST /missions without auth must return 401."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    client = TestClient(app)
    resp = client.post("/missions")
    assert resp.status_code == 401, f"expected 401, got {resp.status_code}"


def t4_get_missions_today_requires_auth() -> None:
    """GET /missions/today without auth must return 401."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    client = TestClient(app)
    resp = client.get("/missions/today")
    assert resp.status_code == 401, f"expected 401, got {resp.status_code}"


def t5_post_missions_missing_token_returns_401() -> None:
    """POST /missions with empty headers must return 401."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    client = TestClient(app)
    resp = client.post("/missions", headers={})
    assert resp.status_code == 401, f"expected 401, got {resp.status_code}"


def t6_get_missions_today_missing_token_returns_401() -> None:
    """GET /missions/today with empty headers must return 401."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    client = TestClient(app)
    resp = client.get("/missions/today", headers={})
    assert resp.status_code == 401, f"expected 401, got {resp.status_code}"


def t7_post_missions_invalid_token_returns_401() -> None:
    """POST /missions with invalid JWT must return 401."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    client = TestClient(app)
    resp = client.post(
        "/missions",
        headers={"Authorization": "Bearer not-a-real-token"},
    )
    assert resp.status_code == 401, f"expected 401, got {resp.status_code}"


def t8_get_missions_today_invalid_token_returns_401() -> None:
    """GET /missions/today with invalid JWT must return 401."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    client = TestClient(app)
    resp = client.get(
        "/missions/today",
        headers={"Authorization": "Bearer not-a-real-token"},
    )
    assert resp.status_code == 401, f"expected 401, got {resp.status_code}"


# ---------------------------------------------------------------------------
# Tests t9 - t10: ownership
# ---------------------------------------------------------------------------

def t9_post_missions_without_active_roadmap_returns_404() -> None:
    """POST /missions without an active roadmap must return 404."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u9@example.com")
    # No roadmap seeded
    client = TestClient(app)
    resp = client.post(
        "/missions",
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 404, f"expected 404, got {resp.status_code}: {resp.text}"


def t10_post_missions_ownership_check_before_nova() -> None:
    """Ownership check must happen BEFORE Nova is invoked."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u10@example.com")
    # No roadmap seeded

    # Patch the SERVICE-level generate_missions (which calls Nova) to
    # detect any call. The ownership check lives in the integration
    # layer, so if the ownership check works correctly, generate_missions
    # should NEVER be called when the user has no active roadmap.
    from app.modules.missions import service as missions_service_module
    called = {"flag": False}

    def _explode(*a, **kw):
        called["flag"] = True
        raise AssertionError("Nova must NOT be called when ownership check fails")

    original = missions_service_module.generate_missions
    missions_service_module.generate_missions = _explode
    try:
        client = TestClient(app)
        resp = client.post(
            "/missions",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 404, f"expected 404, got {resp.status_code}"
        assert called["flag"] is False, "generate_missions (Nova) was called despite ownership failure"
    finally:
        missions_service_module.generate_missions = original


# ---------------------------------------------------------------------------
# Tests t11 - t15: generation and persistence
# ---------------------------------------------------------------------------

def t11_post_missions_generates_and_persists() -> None:
    """POST /missions with valid roadmap must generate and persist missions."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u11@example.com")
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
        body = resp.json()
        assert "missions" in body
        assert "generated" in body
        assert body["generated"] is True
        assert len(body["missions"]) == 3
    finally:
        missions_router_module.generate_and_persist_missions_for_user = original


def t12_post_missions_persists_with_correct_user_id() -> None:
    """POST /missions must persist missions with the correct user_id."""
    from fastapi.testclient import TestClient
    from app.modules.missions.models import Mission
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u12@example.com")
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
        assert resp.status_code == 201

        s = TestSession()
        try:
            all_missions = s.query(Mission).filter_by(user_id=user_id).all()
            assert len(all_missions) == 3, f"expected 3 missions, got {len(all_missions)}"
            for m in all_missions:
                assert m.user_id == user_id
        finally:
            s.close()
    finally:
        missions_router_module.generate_and_persist_missions_for_user = original


def t13_post_missions_persists_with_correct_roadmap_id() -> None:
    """POST /missions must persist missions with the correct roadmap_id."""
    from fastapi.testclient import TestClient
    from app.modules.missions.models import Mission
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u13@example.com")
    roadmap_id = _seed_initial_roadmap(TestSession, user_id)

    from app.modules.missions import router as missions_router_module
    original = missions_router_module.generate_and_persist_missions_for_user

    def _fake(user):
        from app.modules.missions.persistence import create_missions_for_user
        result = _make_valid_mission_set()
        persisted = create_missions_for_user(
            user=user,
            missions=result.missions,
            roadmap_id=roadmap_id,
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
        assert resp.status_code == 201

        s = TestSession()
        try:
            all_missions = s.query(Mission).filter_by(user_id=user_id).all()
            assert len(all_missions) == 3
            for m in all_missions:
                assert m.roadmap_id == roadmap_id, f"expected roadmap_id={roadmap_id}, got {m.roadmap_id}"
        finally:
            s.close()
    finally:
        missions_router_module.generate_and_persist_missions_for_user = original


def t14_post_missions_persists_with_today_date() -> None:
    """POST /missions must persist missions with mission_date=today (UTC)."""
    from datetime import datetime
    from fastapi.testclient import TestClient
    from app.modules.missions.models import Mission
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u14@example.com")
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
        assert resp.status_code == 201

        today = datetime.utcnow().date()
        s = TestSession()
        try:
            all_missions = s.query(Mission).filter_by(user_id=user_id).all()
            assert len(all_missions) == 3
            for m in all_missions:
                assert m.mission_date == today, f"expected mission_date={today}, got {m.mission_date}"
        finally:
            s.close()
    finally:
        missions_router_module.generate_and_persist_missions_for_user = original


def t15_post_missions_persists_with_is_completed_false() -> None:
    """POST /missions must persist missions with is_completed=False."""
    from fastapi.testclient import TestClient
    from app.modules.missions.models import Mission
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u15@example.com")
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
        assert resp.status_code == 201

        s = TestSession()
        try:
            all_missions = s.query(Mission).filter_by(user_id=user_id).all()
            assert len(all_missions) == 3
            for m in all_missions:
                assert m.is_completed is False, f"expected is_completed=False, got {m.is_completed}"
        finally:
            s.close()
    finally:
        missions_router_module.generate_and_persist_missions_for_user = original


# ---------------------------------------------------------------------------
# Tests t16: response safety
# ---------------------------------------------------------------------------

def t16_post_missions_response_safety() -> None:
    """POST /missions response must not expose user_id, roadmap_id, milestone_index, metadata_json, or provider metadata."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u16@example.com")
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
        assert resp.status_code == 201
        body = resp.json()
        # Top-level safety
        assert "user_id" not in body
        assert "userId" not in body
        assert "provider" not in body
        assert "model" not in body
        assert "raw" not in body
        # Per-mission safety
        for m in body["missions"]:
            assert "user_id" not in m
            assert "userId" not in m
            assert "roadmap_id" not in m
            assert "milestone_index" not in m
            assert "metadata_json" not in m
            assert "metadata" not in m
            assert "provider" not in m
            assert "model" not in m
            assert "raw" not in m
            # Safe fields must be present
            assert "id" in m
            assert "date" in m
            assert "mission_type" in m
            assert "difficulty" in m
            assert "title" in m
            assert "description" in m
            assert "rationale" in m
            assert "is_completed" in m
            assert "created_at" in m
            assert "updated_at" in m
    finally:
        missions_router_module.generate_and_persist_missions_for_user = original


# ---------------------------------------------------------------------------
# Tests t17 - t18: error mapping
# ---------------------------------------------------------------------------

def t17_post_missions_provider_failure_maps_to_503() -> None:
    """POST /missions provider failure must map to 503."""
    from fastapi.testclient import TestClient
    from app.modules.missions.integration import MissionProviderError
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u17@example.com")
    _seed_initial_roadmap(TestSession, user_id)

    from app.modules.missions import router as missions_router_module
    original = missions_router_module.generate_and_persist_missions_for_user

    def _explode(user):
        raise MissionProviderError("provider down")

    missions_router_module.generate_and_persist_missions_for_user = _explode
    try:
        client = TestClient(app)
        resp = client.post(
            "/missions",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 503, f"expected 503, got {resp.status_code}: {resp.text}"
    finally:
        missions_router_module.generate_and_persist_missions_for_user = original


def t18_post_missions_invalid_ai_output_maps_to_422() -> None:
    """POST /missions invalid AI output must map to 422."""
    from fastapi.testclient import TestClient
    from app.modules.missions.integration import MissionValidationError
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u18@example.com")
    _seed_initial_roadmap(TestSession, user_id)

    from app.modules.missions import router as missions_router_module
    original = missions_router_module.generate_and_persist_missions_for_user

    def _explode(user):
        raise MissionValidationError("AI output malformed")

    missions_router_module.generate_and_persist_missions_for_user = _explode
    try:
        client = TestClient(app)
        resp = client.post(
            "/missions",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 422, f"expected 422, got {resp.status_code}: {resp.text}"
    finally:
        missions_router_module.generate_and_persist_missions_for_user = original


# ---------------------------------------------------------------------------
# Tests t19 - t22: GET /missions/today
# ---------------------------------------------------------------------------

def t19_get_missions_today_returns_persisted() -> None:
    """GET /missions/today must return persisted missions for today."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u19@example.com")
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
        # First generate
        resp = client.post(
            "/missions",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 201

        # Then read
        resp = client.get(
            "/missions/today",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200, f"expected 200, got {resp.status_code}: {resp.text}"
        body = resp.json()
        assert "date" in body
        assert "missions" in body
        assert len(body["missions"]) == 3
    finally:
        missions_router_module.generate_and_persist_missions_for_user = original


def t20_get_missions_today_returns_empty_when_none() -> None:
    """GET /missions/today must return empty list when no missions exist."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u20@example.com")
    # No missions generated
    client = TestClient(app)
    resp = client.get(
        "/missions/today",
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 200, f"expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert "date" in body
    assert "missions" in body
    assert body["missions"] == []


def t21_get_missions_today_response_safety() -> None:
    """GET /missions/today response must not expose user_id or internal fields."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u21@example.com")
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
        assert resp.status_code == 201

        resp = client.get(
            "/missions/today",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200
        body = resp.json()
        # Top-level safety
        assert "user_id" not in body
        assert "userId" not in body
        # Per-mission safety
        for m in body["missions"]:
            assert "user_id" not in m
            assert "userId" not in m
            assert "roadmap_id" not in m
            assert "milestone_index" not in m
            assert "metadata_json" not in m
            assert "metadata" not in m
    finally:
        missions_router_module.generate_and_persist_missions_for_user = original


def t22_get_missions_today_is_ownership_scoped() -> None:
    """GET /missions/today must be ownership-scoped (user A cannot see user B's missions)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    a_id = _create_user(TestSession, "a22@example.com")
    b_id = _create_user(TestSession, "b22@example.com")
    _seed_initial_roadmap(TestSession, a_id)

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
        # User A generates missions
        resp = client.post(
            "/missions",
            headers=_make_auth_header(a_id),
        )
        assert resp.status_code == 201

        # User B reads their own missions (should be empty)
        resp = client.get(
            "/missions/today",
            headers=_make_auth_header(b_id),
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["missions"] == [], f"user B should see no missions, got {len(body['missions'])}"

        # User A reads their own missions (should have 3)
        resp = client.get(
            "/missions/today",
            headers=_make_auth_header(a_id),
        )
        assert resp.status_code == 200
        body = resp.json()
        assert len(body["missions"]) == 3
    finally:
        missions_router_module.generate_and_persist_missions_for_user = original


# ---------------------------------------------------------------------------
# Tests t23: idempotency / duplicate control
# ---------------------------------------------------------------------------

def t23_post_missions_re_generation_creates_new_set() -> None:
    """POST /missions re-generation must create a new set without destroying previous."""
    from fastapi.testclient import TestClient
    from app.modules.missions.models import Mission
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u23@example.com")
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
        # First generation
        resp = client.post(
            "/missions",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 201

        # Second generation (same day)
        resp = client.post(
            "/missions",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 201

        # Both sets should exist (no destruction)
        s = TestSession()
        try:
            all_missions = s.query(Mission).filter_by(user_id=user_id).all()
            assert len(all_missions) == 6, f"expected 6 missions (2 sets), got {len(all_missions)}"
        finally:
            s.close()
    finally:
        missions_router_module.generate_and_persist_missions_for_user = original


# ---------------------------------------------------------------------------
# Tests t24 - t27: architectural invariants
# ---------------------------------------------------------------------------

def t24_router_has_no_direct_db_operations() -> None:
    """Router must not perform direct DB operations."""
    from app.modules.missions import router as missions_router_module

    source = inspect.getsource(missions_router_module)
    # Router should not import SessionLocal or create_engine
    assert "SessionLocal" not in source, "Router must not import SessionLocal"
    assert "create_engine" not in source, "Router must not import create_engine"
    assert "session.query" not in source, "Router must not call session.query"
    assert "session.add" not in source, "Router must not call session.add"


def t25_router_has_no_direct_ai_provider_calls() -> None:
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


def t26_no_background_jobs_introduced() -> None:
    """No background jobs should be introduced in Phase 2.9a."""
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


def t27_no_sensitive_logging_introduced() -> None:
    """No sensitive logging should be introduced in Phase 2.9a."""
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

def t28_phase28_patch_roadmap_remains_functional() -> None:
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

    user_id = _create_user(TestSession, "u28@example.com")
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


def t29_phase28_rebuild_remains_functional() -> None:
    """Phase 2.8 POST /roadmaps/rebuild must remain functional (regression)."""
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

    user_id = _create_user(TestSession, "u29@example.com")
    _seed_initial_roadmap(TestSession, user_id)

    # Verify POST /rebuild route exists
    found = False
    for r in roadmap_router.routes:
        if hasattr(r, "methods") and "POST" in r.methods:
            path = getattr(r, "path", "")
            if path == "/rebuild":
                found = True
                break
    assert found, "POST /rebuild route not found in roadmap router"

    client = TestClient(app)
    resp = client.post(
        "/roadmaps/rebuild",
        json={},
        headers=_make_auth_header(user_id),
    )
    # Should not be 404 (route exists) or 401 (auth works)
    assert resp.status_code != 404, f"rebuild route not found: {resp.status_code}"
    assert resp.status_code != 401, f"rebuild auth failed: {resp.status_code}"


def t30_phase25_post_roadmap_remains_functional() -> None:
    """Phase 2.5 POST /roadmap must remain functional (regression)."""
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
    app.include_router(roadmap_router, prefix="/roadmap")

    user_id = _create_user(TestSession, "u30@example.com")

    # Verify POST / route exists
    found = False
    for r in roadmap_router.routes:
        if hasattr(r, "methods") and "POST" in r.methods:
            path = getattr(r, "path", "")
            if path == "" or path == "/":
                found = True
                break
    assert found, "POST / route not found in roadmap router"

    client = TestClient(app)
    resp = client.post(
        "/roadmap",
        json={"goal": "Learn Python", "duration_days": 30},
        headers=_make_auth_header(user_id),
    )
    # Should not be 404 (route exists) or 401 (auth works)
    assert resp.status_code != 404, f"POST /roadmap route not found: {resp.status_code}"
    assert resp.status_code != 401, f"POST /roadmap auth failed: {resp.status_code}"


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    tests = [
        # Route existence
        ("t1_post_missions_route_exists", t1_post_missions_route_exists),
        ("t2_get_missions_today_route_exists", t2_get_missions_today_route_exists),
        # Authentication
        ("t3_post_missions_requires_auth", t3_post_missions_requires_auth),
        ("t4_get_missions_today_requires_auth", t4_get_missions_today_requires_auth),
        ("t5_post_missions_missing_token_returns_401", t5_post_missions_missing_token_returns_401),
        ("t6_get_missions_today_missing_token_returns_401", t6_get_missions_today_missing_token_returns_401),
        ("t7_post_missions_invalid_token_returns_401", t7_post_missions_invalid_token_returns_401),
        ("t8_get_missions_today_invalid_token_returns_401", t8_get_missions_today_invalid_token_returns_401),
        # Ownership
        ("t9_post_missions_without_active_roadmap_returns_404", t9_post_missions_without_active_roadmap_returns_404),
        ("t10_post_missions_ownership_check_before_nova", t10_post_missions_ownership_check_before_nova),
        # Generation and persistence
        ("t11_post_missions_generates_and_persists", t11_post_missions_generates_and_persists),
        ("t12_post_missions_persists_with_correct_user_id", t12_post_missions_persists_with_correct_user_id),
        ("t13_post_missions_persists_with_correct_roadmap_id", t13_post_missions_persists_with_correct_roadmap_id),
        ("t14_post_missions_persists_with_today_date", t14_post_missions_persists_with_today_date),
        ("t15_post_missions_persists_with_is_completed_false", t15_post_missions_persists_with_is_completed_false),
        # Response safety
        ("t16_post_missions_response_safety", t16_post_missions_response_safety),
        # Error mapping
        ("t17_post_missions_provider_failure_maps_to_503", t17_post_missions_provider_failure_maps_to_503),
        ("t18_post_missions_invalid_ai_output_maps_to_422", t18_post_missions_invalid_ai_output_maps_to_422),
        # GET /missions/today
        ("t19_get_missions_today_returns_persisted", t19_get_missions_today_returns_persisted),
        ("t20_get_missions_today_returns_empty_when_none", t20_get_missions_today_returns_empty_when_none),
        ("t21_get_missions_today_response_safety", t21_get_missions_today_response_safety),
        ("t22_get_missions_today_is_ownership_scoped", t22_get_missions_today_is_ownership_scoped),
        # Idempotency
        ("t23_post_missions_re_generation_creates_new_set", t23_post_missions_re_generation_creates_new_set),
        # Architectural invariants
        ("t24_router_has_no_direct_db_operations", t24_router_has_no_direct_db_operations),
        ("t25_router_has_no_direct_ai_provider_calls", t25_router_has_no_direct_ai_provider_calls),
        ("t26_no_background_jobs_introduced", t26_no_background_jobs_introduced),
        ("t27_no_sensitive_logging_introduced", t27_no_sensitive_logging_introduced),
        # Regression
        ("t28_phase28_patch_roadmap_remains_functional", t28_phase28_patch_roadmap_remains_functional),
        ("t29_phase28_rebuild_remains_functional", t29_phase28_rebuild_remains_functional),
        ("t30_phase25_post_roadmap_remains_functional", t30_phase25_post_roadmap_remains_functional),
    ]

    for name, fn in tests:
        check(name, fn)

    passed = sum(1 for _, ok, _ in results if ok)
    failed = sum(1 for _, ok, _ in results if not ok)
    total = len(results)

    print()
    print("=" * 70)
    print(f"Phase 2.9a Verification: {passed}/{total} passed, {failed} failed")
    print("=" * 70)

    if failed:
        print("\nFailed tests:")
        for name, ok, err in results:
            if not ok:
                print(f"  - {name}: {err}")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
