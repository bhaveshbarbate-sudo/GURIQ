"""
Phase 2.7 - Roadmap Lifecycle / Retrieval Boundary Hardening
------------------------------------------------------------
Verifies that the existing GET /roadmap endpoint is a safe, isolated,
deterministic, read-only retrieval boundary.

This phase does NOT introduce new functionality. It hardens and
verifies the existing application boundary established in Phase 2.5
and Phase 2.6.

The verification covers:
  1.  GET /roadmap route exists.
  2.  GET /roadmap requires authentication.
  3.  Missing token returns 401.
  4.  Invalid token returns 401.
  5.  Authenticated user with roadmap receives 200.
  6.  Authenticated user without roadmap receives 404.
  7.  User A receives only User A's roadmap.
  8.  User B receives only User B's roadmap.
  9.  Cross-user roadmap access is impossible.
 10.  No client-supplied user_id is accepted for ownership.
 11.  No client-supplied email is accepted for ownership.
 12.  GET does not call the AI provider.
 13.  GET does not generate a new roadmap.
 14.  GET does not persist a new roadmap.
 15.  GET does not mutate onboarding state.
 16.  Response does not expose user_id.
 17.  Response does not expose internal database ID.
 18.  Response does not expose provider metadata.
 19.  Response does not expose raw AI/provider output.
 20.  Response contains the expected public roadmap content.
 21.  Retrieval delegates through the existing application/persistence
     boundary.
 22.  Router contains no direct database operations.
 23.  Router contains no direct AI/provider calls.
 24.  Raw database errors are not exposed.
 25.  Existing POST /roadmap remains functional.
 26.  Existing POST /onboarding/complete remains functional.
 27.  Existing 1:1 ownership constraint remains intact.
 28.  Existing roadmap generation behavior remains unchanged.
 29.  No background jobs are introduced.
 30.  No sensitive logging is introduced.

This script does NOT make real Groq calls. It uses an in-memory
SQLite engine and monkeypatches the integration helper to exercise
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
    roadmap router mounted. Returns (app, TestSession, engine).
    """
    from fastapi import FastAPI
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.core import dependencies as core_dependencies
    from app.database import base as db_base
    from app.database import session as db_session
    from app.modules.roadmap import persistence
    from app.modules.roadmap.router import router as roadmap_router

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    db_base.Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)

    persistence.SessionLocal = TestSession  # type: ignore[assignment]
    db_session.SessionLocal = TestSession  # type: ignore[assignment]
    core_dependencies.SessionLocal = TestSession  # type: ignore[assignment]

    app = FastAPI()
    app.include_router(roadmap_router, prefix="/roadmap")
    return app, TestSession, engine


def _build_test_app_with_onboarding():
    """
    Build a FastAPI app wired to an in-memory SQLite engine with the
    roadmap AND onboarding routers mounted. Returns (app, TestSession, engine).
    """
    from fastapi import FastAPI
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.core import dependencies as core_dependencies
    from app.database import base as db_base
    from app.database import session as db_session
    from app.modules.onboarding import router as onboarding_router
    from app.modules.roadmap import persistence
    from app.modules.roadmap.router import router as roadmap_router

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    db_base.Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)

    persistence.SessionLocal = TestSession  # type: ignore[assignment]
    db_session.SessionLocal = TestSession  # type: ignore[assignment]
    core_dependencies.SessionLocal = TestSession  # type: ignore[assignment]

    app = FastAPI()
    app.include_router(roadmap_router, prefix="/roadmap")
    app.include_router(onboarding_router, prefix="/onboarding")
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


def _make_auth_header(user_id: int) -> dict:
    """Build a valid Bearer JWT for the given user_id."""
    from app.core.security import create_access_token

    token = create_access_token(subject=str(user_id))
    return {"Authorization": f"Bearer {token}"}


def _make_fake_state(user: Any) -> Any:
    """Build a fake OnboardingState ORM object for monkeypatched tests."""
    from datetime import datetime, timezone

    from app.modules.onboarding.models import (
        ONBOARDING_STATUS_COMPLETED,
        OnboardingState,
    )

    now = datetime.now(timezone.utc)
    return OnboardingState(
        user_id=user.id,
        status=ONBOARDING_STATUS_COMPLETED,
        current_stage="learning_profile",
        conversation_id="test-conv-id",
        started_at=now,
        completed_at=now,
        updated_at=now,
    )


# ---------------------------------------------------------------------------
# Tests t1 - t10: route existence, auth, isolation
# ---------------------------------------------------------------------------

def t1_get_roadmap_route_exists() -> None:
    from app.modules.roadmap.router import router as roadmap_router
    # The router registers routes with empty path; the prefix is added
    # when the router is included in the app. We verify both the GET
    # route exists and that the router is mounted under /roadmap.
    methods: set[str] = set()
    for r in roadmap_router.routes:
        if hasattr(r, "methods") and r.methods:
            methods.update(r.methods)
    assert "GET" in methods, f"GET route not found in roadmap router: {methods}"
    # Also verify the router is included under /roadmap in the main app.
    # When include_router is called with a prefix, the api_router.routes
    # contains _IncludedRouter wrappers whose include_context.prefix
    # holds the mount prefix.
    from app.api.v1.router import api_router
    mounted = False
    for r in api_router.routes:
        ctx = getattr(r, "include_context", None)
        if ctx is not None and getattr(ctx, "prefix", None) == "/roadmap":
            mounted = True
            break
    assert mounted, "roadmap router not mounted under /roadmap in main api_router"


def t2_get_roadmap_requires_auth() -> None:
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    client = TestClient(app)
    resp = client.get("/roadmap")
    assert resp.status_code == 401, f"expected 401, got {resp.status_code}"


def t3_missing_token_returns_401() -> None:
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    client = TestClient(app)
    resp = client.get("/roadmap", headers={})
    assert resp.status_code == 401, f"expected 401, got {resp.status_code}"


def t4_invalid_token_returns_401() -> None:
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    client = TestClient(app)
    resp = client.get(
        "/roadmap",
        headers={"Authorization": "Bearer not-a-real-token"},
    )
    assert resp.status_code == 401, f"expected 401, got {resp.status_code}"


def t5_authenticated_user_with_roadmap_returns_200() -> None:
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u5@example.com")
    headers = _make_auth_header(user_id)
    client = TestClient(app)
    # Seed a roadmap directly via persistence
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User
    s = TestSession()
    try:
        user = s.get(User, user_id)
        save_roadmap_for_user(user, _make_valid_roadmap())
    finally:
        s.close()
    resp = client.get("/roadmap", headers=headers)
    assert resp.status_code == 200, f"expected 200, got {resp.status_code}: {resp.text}"


def t6_authenticated_user_without_roadmap_returns_404() -> None:
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u6@example.com")
    headers = _make_auth_header(user_id)
    client = TestClient(app)
    resp = client.get("/roadmap", headers=headers)
    assert resp.status_code == 404, f"expected 404, got {resp.status_code}"


def t7_user_a_receives_only_user_a_roadmap() -> None:
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    a_id = _create_user(TestSession, "a7@example.com")
    b_id = _create_user(TestSession, "b7@example.com")
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User
    s = TestSession()
    try:
        a = s.get(User, a_id)
        b = s.get(User, b_id)
        save_roadmap_for_user(a, _make_valid_roadmap(goal="Goal A"))
        save_roadmap_for_user(b, _make_valid_roadmap(goal="Goal B"))
    finally:
        s.close()
    client = TestClient(app)
    resp = client.get("/roadmap", headers=_make_auth_header(a_id))
    assert resp.status_code == 200
    body = resp.json()
    assert body["goal"] == "Goal A", f"expected Goal A, got {body['goal']}"


def t8_user_b_receives_only_user_b_roadmap() -> None:
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    a_id = _create_user(TestSession, "a8@example.com")
    b_id = _create_user(TestSession, "b8@example.com")
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User
    s = TestSession()
    try:
        a = s.get(User, a_id)
        b = s.get(User, b_id)
        save_roadmap_for_user(a, _make_valid_roadmap(goal="Goal A"))
        save_roadmap_for_user(b, _make_valid_roadmap(goal="Goal B"))
    finally:
        s.close()
    client = TestClient(app)
    resp = client.get("/roadmap", headers=_make_auth_header(b_id))
    assert resp.status_code == 200
    body = resp.json()
    assert body["goal"] == "Goal B", f"expected Goal B, got {body['goal']}"


def t9_cross_user_roadmap_access_impossible() -> None:
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    a_id = _create_user(TestSession, "a9@example.com")
    b_id = _create_user(TestSession, "b9@example.com")
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User
    s = TestSession()
    try:
        a = s.get(User, a_id)
        save_roadmap_for_user(a, _make_valid_roadmap(goal="Secret A"))
    finally:
        s.close()
    client = TestClient(app)
    # User B tries to access; should NOT see A's roadmap
    resp = client.get("/roadmap", headers=_make_auth_header(b_id))
    assert resp.status_code == 404, f"expected 404 for cross-user, got {resp.status_code}"


def t10_no_client_supplied_user_id_accepted() -> None:
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    a_id = _create_user(TestSession, "a10@example.com")
    b_id = _create_user(TestSession, "b10@example.com")
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User
    s = TestSession()
    try:
        a = s.get(User, a_id)
        save_roadmap_for_user(a, _make_valid_roadmap(goal="Goal A"))
    finally:
        s.close()
    client = TestClient(app)
    # User B authenticates but tries to pass user_id in query/body
    resp = client.get(
        f"/roadmap?user_id={a_id}",
        headers=_make_auth_header(b_id),
    )
    # Should still get 404 (B has no roadmap), NOT A's roadmap
    assert resp.status_code == 404, f"expected 404, got {resp.status_code}: {resp.text}"


def t11_no_client_supplied_email_accepted() -> None:
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    a_id = _create_user(TestSession, "a11@example.com")
    b_id = _create_user(TestSession, "b11@example.com")
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User
    s = TestSession()
    try:
        a = s.get(User, a_id)
        save_roadmap_for_user(a, _make_valid_roadmap(goal="Goal A"))
    finally:
        s.close()
    client = TestClient(app)
    # User B authenticates but tries to pass email in query
    resp = client.get(
        "/roadmap?email=a11@example.com",
        headers=_make_auth_header(b_id),
    )
    assert resp.status_code == 404, f"expected 404, got {resp.status_code}: {resp.text}"


# ---------------------------------------------------------------------------
# Tests t12 - t15: GET has no side effects
# ---------------------------------------------------------------------------

def t12_get_does_not_call_ai_provider(monkeypatch=None) -> None:
    """
    GET /roadmap must not invoke the AI provider. We monkeypatch the
    integration helper to raise if called.
    """
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u12@example.com")
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User
    s = TestSession()
    try:
        user = s.get(User, user_id)
        save_roadmap_for_user(user, _make_valid_roadmap())
    finally:
        s.close()

    # Patch the integration helper to detect any call.
    # The router imports it directly, so we must patch the router's
    # local reference, not the integration module's.
    from app.modules.roadmap import router as roadmap_router_module
    called = {"flag": False}
    def _explode(*a, **kw):
        called["flag"] = True
        raise AssertionError("AI provider must NOT be called by GET /roadmap")
    original = roadmap_router_module.generate_and_persist_roadmap_for_user
    roadmap_router_module.generate_and_persist_roadmap_for_user = _explode
    try:
        client = TestClient(app)
        resp = client.get("/roadmap", headers=_make_auth_header(user_id))
        assert resp.status_code == 200, f"expected 200, got {resp.status_code}: {resp.text}"
        assert called["flag"] is False, "AI provider was called by GET /roadmap"
    finally:
        roadmap_router_module.generate_and_persist_roadmap_for_user = original


def t13_get_does_not_generate_new_roadmap() -> None:
    """
    GET /roadmap must not create a new roadmap row. We count rows before
    and after the call.
    """
    from fastapi.testclient import TestClient
    from sqlalchemy import select, func
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u13@example.com")
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.roadmap.models import Roadmap
    from app.modules.users.models import User
    s = TestSession()
    try:
        user = s.get(User, user_id)
        save_roadmap_for_user(user, _make_valid_roadmap())
    finally:
        s.close()
    client = TestClient(app)
    # Count before
    s = TestSession()
    try:
        before = s.execute(select(func.count()).select_from(Roadmap)).scalar_one()
    finally:
        s.close()
    resp = client.get("/roadmap", headers=_make_auth_header(user_id))
    assert resp.status_code == 200
    s = TestSession()
    try:
        after = s.execute(select(func.count()).select_from(Roadmap)).scalar_one()
    finally:
        s.close()
    assert before == after, f"row count changed: {before} -> {after}"


def t14_get_does_not_persist_new_roadmap() -> None:
    """
    GET /roadmap must not write to the DB. We patch save_roadmap_for_user
    to detect any call.
    """
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u14@example.com")
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User
    s = TestSession()
    try:
        user = s.get(User, user_id)
        save_roadmap_for_user(user, _make_valid_roadmap())
    finally:
        s.close()
    from app.modules.roadmap import persistence as roadmap_persistence
    called = {"flag": False}
    def _explode(*a, **kw):
        called["flag"] = True
        raise AssertionError("save_roadmap_for_user must NOT be called by GET /roadmap")
    original = roadmap_persistence.save_roadmap_for_user
    roadmap_persistence.save_roadmap_for_user = _explode
    try:
        client = TestClient(app)
        resp = client.get("/roadmap", headers=_make_auth_header(user_id))
        assert resp.status_code == 200
        assert called["flag"] is False, "save_roadmap_for_user was called by GET /roadmap"
    finally:
        roadmap_persistence.save_roadmap_for_user = original


def t15_get_does_not_mutate_onboarding_state() -> None:
    """
    GET /roadmap must not modify the OnboardingState row.
    """
    from fastapi.testclient import TestClient
    # Import onboarding models so the table is created in the in-memory DB
    from app.modules.onboarding import models as _onboarding_models  # noqa: F401
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u15@example.com")
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User
    s = TestSession()
    try:
        user = s.get(User, user_id)
        save_roadmap_for_user(user, _make_valid_roadmap())
        # Seed an onboarding state
        state = _make_fake_state(user)
        s.add(state)
        s.commit()
        s.refresh(state)
        before_updated_at = state.updated_at
    finally:
        s.close()
    client = TestClient(app)
    resp = client.get("/roadmap", headers=_make_auth_header(user_id))
    assert resp.status_code == 200
    s = TestSession()
    try:
        from app.modules.onboarding.models import OnboardingState
        state = s.query(OnboardingState).filter_by(user_id=user_id).one()
        after_updated_at = state.updated_at
    finally:
        s.close()
    assert before_updated_at == after_updated_at, "onboarding state was mutated by GET /roadmap"


# ---------------------------------------------------------------------------
# Tests t16 - t20: response safety
# ---------------------------------------------------------------------------

def t16_response_does_not_expose_user_id() -> None:
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u16@example.com")
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User
    s = TestSession()
    try:
        user = s.get(User, user_id)
        save_roadmap_for_user(user, _make_valid_roadmap())
    finally:
        s.close()
    client = TestClient(app)
    resp = client.get("/roadmap", headers=_make_auth_header(user_id))
    assert resp.status_code == 200
    body = resp.json()
    assert "user_id" not in body, f"user_id leaked: {body}"
    assert "userId" not in body, f"userId leaked: {body}"


def t17_response_does_not_expose_internal_db_id() -> None:
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u17@example.com")
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User
    s = TestSession()
    try:
        user = s.get(User, user_id)
        save_roadmap_for_user(user, _make_valid_roadmap())
    finally:
        s.close()
    client = TestClient(app)
    resp = client.get("/roadmap", headers=_make_auth_header(user_id))
    assert resp.status_code == 200
    body = resp.json()
    assert "id" not in body, f"internal id leaked: {body}"
    assert "roadmap_id" not in body, f"roadmap_id leaked: {body}"


def t18_response_does_not_expose_provider_metadata() -> None:
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u18@example.com")
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User
    s = TestSession()
    try:
        user = s.get(User, user_id)
        save_roadmap_for_user(user, _make_valid_roadmap())
    finally:
        s.close()
    client = TestClient(app)
    resp = client.get("/roadmap", headers=_make_auth_header(user_id))
    assert resp.status_code == 200
    body = resp.json()
    assert "provider" not in body, f"provider leaked: {body}"
    assert "model" not in body, f"model leaked: {body}"


def t19_response_does_not_expose_raw_ai_output() -> None:
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u19@example.com")
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User
    s = TestSession()
    try:
        user = s.get(User, user_id)
        save_roadmap_for_user(user, _make_valid_roadmap())
    finally:
        s.close()
    client = TestClient(app)
    resp = client.get("/roadmap", headers=_make_auth_header(user_id))
    assert resp.status_code == 200
    body = resp.json()
    assert "raw" not in body, f"raw leaked: {body}"
    assert "phases_data" not in body, f"phases_data leaked: {body}"
    assert "raw_response" not in body, f"raw_response leaked: {body}"


def t20_response_contains_expected_public_content() -> None:
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u20@example.com")
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User
    s = TestSession()
    try:
        user = s.get(User, user_id)
        save_roadmap_for_user(user, _make_valid_roadmap(goal="Learn Rust", duration=45))
    finally:
        s.close()
    client = TestClient(app)
    resp = client.get("/roadmap", headers=_make_auth_header(user_id))
    assert resp.status_code == 200
    body = resp.json()
    assert body["goal"] == "Learn Rust"
    assert body["duration_days"] == 45
    assert isinstance(body.get("phases"), list)
    assert len(body["phases"]) == 2
    assert body["phases"][0]["title"] == "Phase One"
    assert body["phases"][1]["title"] == "Phase Two"


# ---------------------------------------------------------------------------
# Tests t21 - t24: delegation, no direct DB/AI in router, error translation
# ---------------------------------------------------------------------------

def t21_retrieval_delegates_through_persistence() -> None:
    """
    The GET handler must call get_roadmap_for_user from the persistence
    layer. We patch it to verify delegation.
    """
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u21@example.com")
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User
    s = TestSession()
    try:
        user = s.get(User, user_id)
        save_roadmap_for_user(user, _make_valid_roadmap())
    finally:
        s.close()
    # The router imports get_roadmap_for_user directly, so we must
    # patch the router's local reference.
    from app.modules.roadmap import router as roadmap_router_module
    called = {"flag": False, "args": None}
    original = roadmap_router_module.get_roadmap_for_user
    def _spy(user, *a, **kw):
        called["flag"] = True
        called["args"] = user
        return original(user, *a, **kw)
    roadmap_router_module.get_roadmap_for_user = _spy
    try:
        client = TestClient(app)
        resp = client.get("/roadmap", headers=_make_auth_header(user_id))
        assert resp.status_code == 200
        assert called["flag"] is True, "get_roadmap_for_user was not called"
        assert called["args"] is not None
        assert int(called["args"].id) == user_id
    finally:
        roadmap_router_module.get_roadmap_for_user = original


def t22_router_has_no_direct_db_operations() -> None:
    """
    The router source must not contain direct SQLAlchemy session usage
    (no SessionLocal(), no .query(), no .execute()).
    """
    from pathlib import Path
    router_path = Path(_BACKEND_DIR) / "app" / "modules" / "roadmap" / "router.py"
    src = router_path.read_text(encoding="utf-8")
    forbidden = ["SessionLocal(", ".query(", ".execute("]
    for token in forbidden:
        assert token not in src, f"router contains forbidden token: {token!r}"


def t23_router_has_no_direct_ai_calls() -> None:
    """
    The router source must not import or call AI provider modules.
    """
    from pathlib import Path
    router_path = Path(_BACKEND_DIR) / "app" / "modules" / "roadmap" / "router.py"
    src = router_path.read_text(encoding="utf-8")
    forbidden = [
        "from app.ai",
        "import groq",
        "from groq",
        "generate_roadmap(",
        "call_provider(",
    ]
    for token in forbidden:
        assert token not in src, f"router contains forbidden AI token: {token!r}"


def t24_raw_db_errors_not_exposed() -> None:
    """
    If the persistence layer raises a raw SQLAlchemy error, the router
    must translate it to a safe HTTP error (not leak the raw exception).
    """
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u24@example.com")
    # The router imports get_roadmap_for_user directly, so we must
    # patch the router's local reference.
    from app.modules.roadmap import router as roadmap_router_module
    def _explode(*a, **kw):
        raise RuntimeError("SECRET INTERNAL TRACE: connection string leaked")
    original = roadmap_router_module.get_roadmap_for_user
    roadmap_router_module.get_roadmap_for_user = _explode
    try:
        # raise_server_exceptions=False so we can inspect the HTTP
        # response instead of having the test client re-raise the
        # intentional server exception.
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/roadmap", headers=_make_auth_header(user_id))
        # Should be 500 (or 503) but NOT contain the secret string
        assert resp.status_code in (500, 503), f"expected 500/503, got {resp.status_code}"
        body_text = resp.text
        assert "SECRET INTERNAL TRACE" not in body_text, "raw error leaked to client"
        assert "connection string" not in body_text, "raw error leaked to client"
    finally:
        roadmap_router_module.get_roadmap_for_user = original


# ---------------------------------------------------------------------------
# Tests t25 - t28: existing behavior unchanged
# ---------------------------------------------------------------------------

def t25_existing_post_roadmap_remains_functional() -> None:
    """
    POST /roadmap must still work end-to-end (with AI monkeypatched).
    """
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u25@example.com")
    # The router imports generate_and_persist_roadmap_for_user directly,
    # so we must patch the router's local reference.
    from app.modules.roadmap import router as roadmap_router_module
    original = roadmap_router_module.generate_and_persist_roadmap_for_user
    def _fake(user):
        # The router expects the persisted Roadmap ORM object (with
        # phases_data), not the RoadmapGenerationResult. Return the
        # value of save_roadmap_for_user.
        from app.modules.roadmap.persistence import save_roadmap_for_user
        return save_roadmap_for_user(user, _make_valid_roadmap(goal="POST Goal"))
    roadmap_router_module.generate_and_persist_roadmap_for_user = _fake
    try:
        client = TestClient(app)
        resp = client.post("/roadmap", headers=_make_auth_header(user_id))
        assert resp.status_code in (200, 201), f"expected 200/201, got {resp.status_code}: {resp.text}"
    finally:
        roadmap_router_module.generate_and_persist_roadmap_for_user = original


def t26_existing_post_onboarding_complete_remains_functional() -> None:
    """
    POST /onboarding/complete must still work end-to-end.
    We use the main api_router (which already includes the onboarding
    router) to avoid double-include issues.
    """
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.v1.router import api_router
    from app.modules.onboarding import router as onboarding_router_module
    from app.modules.onboarding.models import OnboardingState
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    # Mount the main api_router (which already includes onboarding)
    app.include_router(api_router)
    user_id = _create_user(TestSession, "u26@example.com")

    # Seed an in-progress onboarding state
    s = TestSession()
    try:
        user = s.get(User, user_id)
        from datetime import datetime, timezone
        state = OnboardingState(
            user_id=user.id,
            status="in_progress",
            current_stage="learning_profile",
            conversation_id="conv-26",
            started_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        s.add(state)
        s.commit()
    finally:
        s.close()

    # The onboarding router imports complete_onboarding_and_generate_roadmap
    # directly, so we must patch the router's local reference, not the
    # integration module's.
    original = onboarding_router_module.complete_onboarding_and_generate_roadmap
    def _fake(user):
        # The integration helper returns (OnboardingState, Roadmap).
        # Return a tuple of (fake_state, persisted_roadmap_orm).
        from app.modules.roadmap.persistence import save_roadmap_for_user
        persisted = save_roadmap_for_user(user, _make_valid_roadmap(goal="Onboarding Goal"))
        return (_make_fake_state(user), persisted)
    onboarding_router_module.complete_onboarding_and_generate_roadmap = _fake
    try:
        client = TestClient(app)
        resp = client.post(
            "/onboarding/complete",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code in (200, 201), f"expected 200/201, got {resp.status_code}: {resp.text}"
    finally:
        onboarding_router_module.complete_onboarding_and_generate_roadmap = original


def t27_existing_one_to_n_versioning_intact() -> None:
    """
    Phase 2.8: User -> Roadmap is now 1:N (versioning). The user_id unique
    constraint is REMOVED. Each save creates a new version row; the previous
    version is preserved (is_active=False) and the new version is active.
    """
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u27@example.com")
    s = TestSession()
    try:
        user = s.get(User, user_id)
        save_roadmap_for_user(user, _make_valid_roadmap(goal="First"))
        # Second save for same user creates a new version (does NOT replace)
        save_roadmap_for_user(user, _make_valid_roadmap(goal="Second"))
    finally:
        s.close()
    from app.modules.roadmap.models import Roadmap
    s = TestSession()
    try:
        rows = s.query(Roadmap).filter_by(user_id=user_id).all()
        # 1:N versioning: two rows preserved
        assert len(rows) == 2, f"expected 2 roadmap versions, got {len(rows)}"
        # Exactly one is active
        active = [r for r in rows if r.is_active]
        assert len(active) == 1, f"expected exactly 1 active roadmap, got {len(active)}"
        # The active one is the latest (Second)
        assert active[0].goal == "Second", f"expected active goal 'Second', got {active[0].goal}"
        # The inactive one is the first (First)
        inactive = [r for r in rows if not r.is_active]
        assert len(inactive) == 1, f"expected exactly 1 inactive roadmap, got {len(inactive)}"
        assert inactive[0].goal == "First", f"expected inactive goal 'First', got {inactive[0].goal}"
    finally:
        s.close()


def t28_existing_generation_behavior_unchanged() -> None:
    """
    POST /roadmap must still produce a roadmap with the expected shape.
    """
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u28@example.com")
    # The router imports generate_and_persist_roadmap_for_user directly,
    # so we must patch the router's local reference.
    from app.modules.roadmap import router as roadmap_router_module
    original = roadmap_router_module.generate_and_persist_roadmap_for_user
    def _fake(user):
        # The router expects the persisted Roadmap ORM object (with
        # phases_data), not the RoadmapGenerationResult. Return the
        # value of save_roadmap_for_user.
        from app.modules.roadmap.persistence import save_roadmap_for_user
        return save_roadmap_for_user(user, _make_valid_roadmap(goal="Gen Goal", duration=60))
    roadmap_router_module.generate_and_persist_roadmap_for_user = _fake
    try:
        client = TestClient(app)
        resp = client.post("/roadmap", headers=_make_auth_header(user_id))
        assert resp.status_code in (200, 201)
        body = resp.json()
        # POST /roadmap returns RoadmapGenerateResponse: {roadmap: {...}, generated: bool}
        roadmap = body.get("roadmap", body)
        assert roadmap["goal"] == "Gen Goal"
        assert roadmap["duration_days"] == 60
        assert isinstance(roadmap.get("phases"), list)
        assert len(roadmap["phases"]) >= 1
    finally:
        roadmap_router_module.generate_and_persist_roadmap_for_user = original


# ---------------------------------------------------------------------------
# Tests t29 - t30: no background jobs, no sensitive logging
# ---------------------------------------------------------------------------

def t29_no_background_jobs_introduced() -> None:
    """
    The router source must not contain background-job primitives
    (BackgroundTasks, asyncio.create_task, threading.Thread, queue.Queue).
    """
    from pathlib import Path
    router_path = Path(_BACKEND_DIR) / "app" / "modules" / "roadmap" / "router.py"
    src = router_path.read_text(encoding="utf-8")
    forbidden = [
        "BackgroundTasks",
        "asyncio.create_task",
        "threading.Thread",
        "queue.Queue",
        "celery",
        "redis",
    ]
    for token in forbidden:
        assert token not in src, f"router contains forbidden background token: {token!r}"


def t30_no_sensitive_logging_introduced() -> None:
    """
    The router source must not log sensitive fields (password, token,
    secret, full roadmap content).
    """
    from pathlib import Path
    router_path = Path(_BACKEND_DIR) / "app" / "modules" / "roadmap" / "router.py"
    src = router_path.read_text(encoding="utf-8")
    # We allow generic logger.info calls but forbid logging sensitive tokens
    forbidden = [
        "logger.info(token",
        "logger.info(password",
        "logger.info(secret",
        "print(token",
        "print(password",
    ]
    for token in forbidden:
        assert token not in src, f"router contains sensitive log token: {token!r}"


# ---------------------------------------------------------------------------
# Main runner
# ---------------------------------------------------------------------------

def main() -> int:
    print("=" * 72)
    print("Phase 2.7 - Roadmap Lifecycle / Retrieval Boundary Hardening")
    print("=" * 72)
    print()

    tests = [
        ("t1_get_roadmap_route_exists", t1_get_roadmap_route_exists),
        ("t2_get_roadmap_requires_auth", t2_get_roadmap_requires_auth),
        ("t3_missing_token_returns_401", t3_missing_token_returns_401),
        ("t4_invalid_token_returns_401", t4_invalid_token_returns_401),
        ("t5_authenticated_user_with_roadmap_returns_200", t5_authenticated_user_with_roadmap_returns_200),
        ("t6_authenticated_user_without_roadmap_returns_404", t6_authenticated_user_without_roadmap_returns_404),
        ("t7_user_a_receives_only_user_a_roadmap", t7_user_a_receives_only_user_a_roadmap),
        ("t8_user_b_receives_only_user_b_roadmap", t8_user_b_receives_only_user_b_roadmap),
        ("t9_cross_user_roadmap_access_impossible", t9_cross_user_roadmap_access_impossible),
        ("t10_no_client_supplied_user_id_accepted", t10_no_client_supplied_user_id_accepted),
        ("t11_no_client_supplied_email_accepted", t11_no_client_supplied_email_accepted),
        ("t12_get_does_not_call_ai_provider", t12_get_does_not_call_ai_provider),
        ("t13_get_does_not_generate_new_roadmap", t13_get_does_not_generate_new_roadmap),
        ("t14_get_does_not_persist_new_roadmap", t14_get_does_not_persist_new_roadmap),
        ("t15_get_does_not_mutate_onboarding_state", t15_get_does_not_mutate_onboarding_state),
        ("t16_response_does_not_expose_user_id", t16_response_does_not_expose_user_id),
        ("t17_response_does_not_expose_internal_db_id", t17_response_does_not_expose_internal_db_id),
        ("t18_response_does_not_expose_provider_metadata", t18_response_does_not_expose_provider_metadata),
        ("t19_response_does_not_expose_raw_ai_output", t19_response_does_not_expose_raw_ai_output),
        ("t20_response_contains_expected_public_content", t20_response_contains_expected_public_content),
        ("t21_retrieval_delegates_through_persistence", t21_retrieval_delegates_through_persistence),
        ("t22_router_has_no_direct_db_operations", t22_router_has_no_direct_db_operations),
        ("t23_router_has_no_direct_ai_calls", t23_router_has_no_direct_ai_calls),
        ("t24_raw_db_errors_not_exposed", t24_raw_db_errors_not_exposed),
        ("t25_existing_post_roadmap_remains_functional", t25_existing_post_roadmap_remains_functional),
        ("t26_existing_post_onboarding_complete_remains_functional", t26_existing_post_onboarding_complete_remains_functional),
        ("t27_existing_one_to_n_versioning_intact", t27_existing_one_to_n_versioning_intact),
        ("t28_existing_generation_behavior_unchanged", t28_existing_generation_behavior_unchanged),
        ("t29_no_background_jobs_introduced", t29_no_background_jobs_introduced),
        ("t30_no_sensitive_logging_introduced", t30_no_sensitive_logging_introduced),
    ]

    for name, fn in tests:
        check(name, fn)

    print()
    print("=" * 72)
    passed = sum(1 for _, ok, _ in results if ok)
    failed = sum(1 for _, ok, _ in results if not ok)
    total = len(results)
    print(f"Phase 2.7 Results: {passed}/{total} passed, {failed} failed")
    print("=" * 72)

    if failed:
        print()
        print("FAILED TESTS:")
        for name, ok, err in results:
            if not ok:
                print(f"  - {name}: {err}")
        return 1
    print()
    print("ALL PHASE 2.7 TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
