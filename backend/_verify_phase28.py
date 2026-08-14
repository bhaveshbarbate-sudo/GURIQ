"""
Phase 2.8 - Roadmap Modification & Rebuild Boundary Hardening
-------------------------------------------------------------
Verifies that the new PATCH /roadmaps/{id} and POST /roadmaps/rebuild
endpoints are safe, isolated, deterministic, Nova-mediated, and
non-destructive versioning boundaries.

This phase introduces:
  - PATCH /api/v1/roadmaps/{id}    (Nova-mediated modification)
  - POST /api/v1/roadmaps/rebuild  (Nova-mediated rebuild)

The verification covers:
   1.  PATCH /roadmaps/{id} route exists.
   2.  POST /roadmaps/rebuild route exists.
   3.  PATCH requires authentication.
   4.  POST /roadmaps/rebuild requires authentication.
   5.  Missing token returns 401 for PATCH.
   6.  Missing token returns 401 for POST /roadmaps/rebuild.
   7.  Invalid token returns 401 for PATCH.
   8.  Invalid token returns 401 for POST /roadmaps/rebuild.
   9.  PATCH with empty modification_request returns 422.
  10.  PATCH with too-short modification_request returns 422.
  11.  PATCH with too-long modification_request returns 422.
  12.  PATCH with non-existent roadmap_id returns 404.
  13.  PATCH with another user's roadmap_id returns 404.
  14.  PATCH ownership check happens BEFORE Nova is invoked.
  15.  PATCH with valid request creates a new version.
  16.  PATCH increments version_number.
  17.  PATCH preserves the previous version (is_active=False).
  18.  PATCH sets source='modification' on the new version.
  19.  PATCH sets parent_version_id on the new version.
  20.  PATCH stores modification_request for audit.
  21.  PATCH returns a server-generated change_explanation.
  22.  PATCH response does not expose user_id, internal id, or provider metadata.
  23.  PATCH provider failure maps to 503.
  24.  PATCH invalid AI output maps to 422.
  25.  POST /roadmaps/rebuild requires an existing active roadmap.
  26.  POST /roadmaps/rebuild creates a new version.
  27.  POST /roadmaps/rebuild preserves the previous version.
  28.  POST /roadmaps/rebuild sets source='rebuild'.
  29.  POST /roadmaps/rebuild returns a change_explanation.
  30.  POST /roadmaps/rebuild provider failure maps to 503.
  31.  POST /roadmaps/rebuild failure does NOT destroy the previous version.
  32.  PATCH failure does NOT destroy the previous version.
  33.  PATCH does not accept client-supplied user_id.
  34.  POST /roadmaps/rebuild does not accept client-supplied user_id.
  35.  Router has no direct DB operations.
  36.  Router has no direct AI provider calls.
  37.  No background jobs are introduced.
  38.  No sensitive logging is introduced.
  39.  Phase 2.7 GET /roadmap remains functional (regression).
  40.  Phase 2.5 POST /roadmap remains functional (regression).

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
    roadmap router mounted under BOTH /roadmap (singular, Phase 2.5)
    and /roadmaps (plural, Phase 2.8) prefixes. Returns
    (app, TestSession, engine).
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
    # Mount under both prefixes to mirror the production api_router.
    app.include_router(roadmap_router, prefix="/roadmap")
    app.include_router(roadmap_router, prefix="/roadmaps")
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


def _make_modified_roadmap(goal: str = "Learn Python (Updated)", duration: int = 30):
    """Build a valid modified RoadmapGenerationResult for monkeypatching."""
    from app.modules.roadmap.schemas import (
        Roadmap as RoadmapSchema,
        RoadmapGenerationResult,
        RoadmapPhase as RoadmapPhaseSchema,
    )

    roadmap = RoadmapSchema(
        goal=goal,
        duration_days=duration,
        summary="An updated summary of the plan",
        phases=[
            RoadmapPhaseSchema(
                order=1,
                title="Phase One (Updated)",
                description="Updated first phase description here",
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

def t1_patch_roadmap_route_exists() -> None:
    """PATCH /roadmaps/{roadmap_id} must be registered."""
    from app.modules.roadmap.router import router as roadmap_router

    methods: set[str] = set()
    for r in roadmap_router.routes:
        if hasattr(r, "methods") and r.methods:
            methods.update(r.methods)
    assert "PATCH" in methods, f"PATCH route not found in roadmap router: {methods}"

    # Also verify the router is mounted under /roadmaps in the main app.
    from app.api.v1.router import api_router
    mounted = False
    for r in api_router.routes:
        ctx = getattr(r, "include_context", None)
        if ctx is not None and getattr(ctx, "prefix", None) == "/roadmaps":
            mounted = True
            break
    assert mounted, "roadmap router not mounted under /roadmaps in main api_router"


def t2_rebuild_route_exists() -> None:
    """POST /roadmaps/rebuild must be registered."""
    from app.modules.roadmap.router import router as roadmap_router

    # The rebuild route is POST /rebuild on the router. When mounted
    # under /roadmaps, the full path is POST /roadmaps/rebuild.
    found = False
    for r in roadmap_router.routes:
        if hasattr(r, "methods") and "POST" in r.methods:
            path = getattr(r, "path", "")
            if path == "/rebuild":
                found = True
                break
    assert found, "POST /rebuild route not found in roadmap router"

    # Also verify the router is mounted under /roadmaps in the main app.
    from app.api.v1.router import api_router
    mounted = False
    for r in api_router.routes:
        ctx = getattr(r, "include_context", None)
        if ctx is not None and getattr(ctx, "prefix", None) == "/roadmaps":
            mounted = True
            break
    assert mounted, "roadmap router not mounted under /roadmaps in main api_router"


# ---------------------------------------------------------------------------
# Tests t3 - t8: authentication
# ---------------------------------------------------------------------------

def t3_patch_requires_auth() -> None:
    """PATCH /roadmaps/{id} without auth must return 401."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    client = TestClient(app)
    resp = client.patch(
        "/roadmaps/1",
        json={"modification_request": "Make it better"},
    )
    assert resp.status_code == 401, f"expected 401, got {resp.status_code}"


def t4_rebuild_requires_auth() -> None:
    """POST /roadmaps/rebuild without auth must return 401."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    client = TestClient(app)
    resp = client.post("/roadmaps/rebuild", json={})
    assert resp.status_code == 401, f"expected 401, got {resp.status_code}"


def t5_patch_missing_token_returns_401() -> None:
    """PATCH with empty headers must return 401."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    client = TestClient(app)
    resp = client.patch(
        "/roadmaps/1",
        json={"modification_request": "Make it better"},
        headers={},
    )
    assert resp.status_code == 401, f"expected 401, got {resp.status_code}"


def t6_rebuild_missing_token_returns_401() -> None:
    """POST /roadmaps/rebuild with empty headers must return 401."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    client = TestClient(app)
    resp = client.post("/roadmaps/rebuild", json={}, headers={})
    assert resp.status_code == 401, f"expected 401, got {resp.status_code}"


def t7_patch_invalid_token_returns_401() -> None:
    """PATCH with invalid JWT must return 401."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    client = TestClient(app)
    resp = client.patch(
        "/roadmaps/1",
        json={"modification_request": "Make it better"},
        headers={"Authorization": "Bearer not-a-real-token"},
    )
    assert resp.status_code == 401, f"expected 401, got {resp.status_code}"


def t8_rebuild_invalid_token_returns_401() -> None:
    """POST /roadmaps/rebuild with invalid JWT must return 401."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    client = TestClient(app)
    resp = client.post(
        "/roadmaps/rebuild",
        json={},
        headers={"Authorization": "Bearer not-a-real-token"},
    )
    assert resp.status_code == 401, f"expected 401, got {resp.status_code}"


# ---------------------------------------------------------------------------
# Tests t9 - t11: modification request validation
# ---------------------------------------------------------------------------

def t9_patch_empty_modification_request_returns_422() -> None:
    """PATCH with empty modification_request must return 422."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u9@example.com")
    roadmap_id = _seed_initial_roadmap(TestSession, user_id)
    client = TestClient(app)
    resp = client.patch(
        f"/roadmaps/{roadmap_id}",
        json={"modification_request": ""},
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 422, f"expected 422, got {resp.status_code}: {resp.text}"


def t10_patch_too_short_modification_request_returns_422() -> None:
    """PATCH with modification_request shorter than 3 chars must return 422."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u10@example.com")
    roadmap_id = _seed_initial_roadmap(TestSession, user_id)
    client = TestClient(app)
    resp = client.patch(
        f"/roadmaps/{roadmap_id}",
        json={"modification_request": "ab"},
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 422, f"expected 422, got {resp.status_code}: {resp.text}"


def t11_patch_too_long_modification_request_returns_422() -> None:
    """PATCH with modification_request longer than 1000 chars must return 422."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u11@example.com")
    roadmap_id = _seed_initial_roadmap(TestSession, user_id)
    client = TestClient(app)
    resp = client.patch(
        f"/roadmaps/{roadmap_id}",
        json={"modification_request": "x" * 1001},
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 422, f"expected 422, got {resp.status_code}: {resp.text}"


# ---------------------------------------------------------------------------
# Tests t12 - t14: ownership
# ---------------------------------------------------------------------------

def t12_patch_nonexistent_roadmap_returns_404() -> None:
    """PATCH with non-existent roadmap_id must return 404."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u12@example.com")
    client = TestClient(app)
    resp = client.patch(
        "/roadmaps/99999",
        json={"modification_request": "Make it better"},
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 404, f"expected 404, got {resp.status_code}: {resp.text}"


def t13_patch_other_users_roadmap_returns_404() -> None:
    """PATCH with another user's roadmap_id must return 404 (not 403)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    a_id = _create_user(TestSession, "a13@example.com")
    b_id = _create_user(TestSession, "b13@example.com")
    a_roadmap_id = _seed_initial_roadmap(TestSession, a_id, goal="Secret A")
    client = TestClient(app)
    # User B tries to modify User A's roadmap
    resp = client.patch(
        f"/roadmaps/{a_roadmap_id}",
        json={"modification_request": "Steal it"},
        headers=_make_auth_header(b_id),
    )
    assert resp.status_code == 404, f"expected 404, got {resp.status_code}: {resp.text}"


def t14_patch_ownership_check_before_nova() -> None:
    """Ownership check must happen BEFORE Nova is invoked."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    a_id = _create_user(TestSession, "a14@example.com")
    b_id = _create_user(TestSession, "b14@example.com")
    a_roadmap_id = _seed_initial_roadmap(TestSession, a_id)

    # Patch the SERVICE-level modify_roadmap (which calls Nova) to
    # detect any call. The ownership check lives in the integration
    # layer (modify_and_persist_roadmap_for_user), so if the
    # ownership check works correctly, modify_roadmap should NEVER
    # be called when user B tries to modify user A's roadmap.
    from app.modules.roadmap import service as roadmap_service_module
    called = {"flag": False}

    def _explode(*a, **kw):
        called["flag"] = True
        raise AssertionError("Nova must NOT be called when ownership check fails")

    original = roadmap_service_module.modify_roadmap
    roadmap_service_module.modify_roadmap = _explode
    try:
        client = TestClient(app)
        resp = client.patch(
            f"/roadmaps/{a_roadmap_id}",
            json={"modification_request": "Steal it"},
            headers=_make_auth_header(b_id),
        )
        assert resp.status_code == 404, f"expected 404, got {resp.status_code}"
        assert called["flag"] is False, "modify_roadmap (Nova) was called despite ownership failure"
    finally:
        roadmap_service_module.modify_roadmap = original


# ---------------------------------------------------------------------------
# Tests t15 - t22: versioning and change metadata
# ---------------------------------------------------------------------------

def t15_patch_creates_new_version() -> None:
    """PATCH with valid request must create a new version."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u15@example.com")
    roadmap_id = _seed_initial_roadmap(TestSession, user_id)

    from app.modules.roadmap import router as roadmap_router_module
    original = roadmap_router_module.modify_and_persist_roadmap_for_user

    def _fake(user, roadmap_id, modification_request):
        from app.modules.roadmap.persistence import create_new_roadmap_version
        return create_new_roadmap_version(
            user=user,
            roadmap_or_result=_make_modified_roadmap(),
            source="modification",
            modification_request=modification_request,
            change_explanation="Goal and phase 1 updated.",
        ), "Goal and phase 1 updated."

    roadmap_router_module.modify_and_persist_roadmap_for_user = _fake
    try:
        client = TestClient(app)
        resp = client.patch(
            f"/roadmaps/{roadmap_id}",
            json={"modification_request": "Update phase 1"},
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200, f"expected 200, got {resp.status_code}: {resp.text}"
        body = resp.json()
        assert "roadmap" in body
        assert body["roadmap"]["goal"] == "Learn Python (Updated)"
    finally:
        roadmap_router_module.modify_and_persist_roadmap_for_user = original


def t16_patch_increments_version_number() -> None:
    """PATCH must increment version_number (1 -> 2)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u16@example.com")
    roadmap_id = _seed_initial_roadmap(TestSession, user_id)

    from app.modules.roadmap import router as roadmap_router_module
    original = roadmap_router_module.modify_and_persist_roadmap_for_user

    def _fake(user, roadmap_id, modification_request):
        from app.modules.roadmap.persistence import create_new_roadmap_version
        return create_new_roadmap_version(
            user=user,
            roadmap_or_result=_make_modified_roadmap(),
            source="modification",
            modification_request=modification_request,
            change_explanation="Updated.",
        ), "Updated."

    roadmap_router_module.modify_and_persist_roadmap_for_user = _fake
    try:
        client = TestClient(app)
        resp = client.patch(
            f"/roadmaps/{roadmap_id}",
            json={"modification_request": "Update phase 1"},
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["version_number"] == 2, f"expected version_number=2, got {body['version_number']}"
    finally:
        roadmap_router_module.modify_and_persist_roadmap_for_user = original


def t17_patch_preserves_previous_version() -> None:
    """PATCH must preserve the previous version (is_active=False)."""
    from fastapi.testclient import TestClient
    from app.modules.roadmap.models import Roadmap
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u17@example.com")
    roadmap_id = _seed_initial_roadmap(TestSession, user_id)

    from app.modules.roadmap import router as roadmap_router_module
    original = roadmap_router_module.modify_and_persist_roadmap_for_user

    def _fake(user, roadmap_id, modification_request):
        from app.modules.roadmap.persistence import create_new_roadmap_version
        return create_new_roadmap_version(
            user=user,
            roadmap_or_result=_make_modified_roadmap(),
            source="modification",
            modification_request=modification_request,
            change_explanation="Updated.",
        ), "Updated."

    roadmap_router_module.modify_and_persist_roadmap_for_user = _fake
    try:
        client = TestClient(app)
        resp = client.patch(
            f"/roadmaps/{roadmap_id}",
            json={"modification_request": "Update phase 1"},
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200

        # Check DB state: previous version is preserved with is_active=False
        s = TestSession()
        try:
            all_versions = s.query(Roadmap).filter_by(user_id=user_id).order_by(Roadmap.version_number).all()
            assert len(all_versions) == 2, f"expected 2 versions, got {len(all_versions)}"
            assert all_versions[0].is_active is False, "previous version should be inactive"
            assert all_versions[1].is_active is True, "new version should be active"
        finally:
            s.close()
    finally:
        roadmap_router_module.modify_and_persist_roadmap_for_user = original


def t18_patch_sets_source_modification() -> None:
    """PATCH must set source='modification' on the new version."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u18@example.com")
    roadmap_id = _seed_initial_roadmap(TestSession, user_id)

    from app.modules.roadmap import router as roadmap_router_module
    original = roadmap_router_module.modify_and_persist_roadmap_for_user

    def _fake(user, roadmap_id, modification_request):
        from app.modules.roadmap.persistence import create_new_roadmap_version
        return create_new_roadmap_version(
            user=user,
            roadmap_or_result=_make_modified_roadmap(),
            source="modification",
            modification_request=modification_request,
            change_explanation="Updated.",
        ), "Updated."

    roadmap_router_module.modify_and_persist_roadmap_for_user = _fake
    try:
        client = TestClient(app)
        resp = client.patch(
            f"/roadmaps/{roadmap_id}",
            json={"modification_request": "Update phase 1"},
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["source"] == "modification", f"expected source='modification', got {body['source']!r}"
    finally:
        roadmap_router_module.modify_and_persist_roadmap_for_user = original


def t19_patch_sets_parent_version_id() -> None:
    """PATCH must set parent_version_id on the new version."""
    from fastapi.testclient import TestClient
    from app.modules.roadmap.models import Roadmap
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u19@example.com")
    roadmap_id = _seed_initial_roadmap(TestSession, user_id)

    from app.modules.roadmap import router as roadmap_router_module
    original = roadmap_router_module.modify_and_persist_roadmap_for_user

    def _fake(user, roadmap_id, modification_request):
        from app.modules.roadmap.persistence import create_new_roadmap_version
        return create_new_roadmap_version(
            user=user,
            roadmap_or_result=_make_modified_roadmap(),
            source="modification",
            modification_request=modification_request,
            change_explanation="Updated.",
        ), "Updated."

    roadmap_router_module.modify_and_persist_roadmap_for_user = _fake
    try:
        client = TestClient(app)
        resp = client.patch(
            f"/roadmaps/{roadmap_id}",
            json={"modification_request": "Update phase 1"},
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200

        s = TestSession()
        try:
            new_version = s.query(Roadmap).filter_by(user_id=user_id, is_active=True).one()
            assert new_version.parent_version_id == roadmap_id, (
                f"expected parent_version_id={roadmap_id}, got {new_version.parent_version_id}"
            )
        finally:
            s.close()
    finally:
        roadmap_router_module.modify_and_persist_roadmap_for_user = original


def t20_patch_stores_modification_request() -> None:
    """PATCH must store modification_request for audit."""
    from fastapi.testclient import TestClient
    from app.modules.roadmap.models import Roadmap
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u20@example.com")
    roadmap_id = _seed_initial_roadmap(TestSession, user_id)

    from app.modules.roadmap import router as roadmap_router_module
    original = roadmap_router_module.modify_and_persist_roadmap_for_user

    def _fake(user, roadmap_id, modification_request):
        from app.modules.roadmap.persistence import create_new_roadmap_version
        return create_new_roadmap_version(
            user=user,
            roadmap_or_result=_make_modified_roadmap(),
            source="modification",
            modification_request=modification_request,
            change_explanation="Updated.",
        ), "Updated."

    roadmap_router_module.modify_and_persist_roadmap_for_user = _fake
    try:
        client = TestClient(app)
        resp = client.patch(
            f"/roadmaps/{roadmap_id}",
            json={"modification_request": "Make phase 2 focus on TypeScript"},
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200

        s = TestSession()
        try:
            new_version = s.query(Roadmap).filter_by(user_id=user_id, is_active=True).one()
            assert new_version.modification_request == "Make phase 2 focus on TypeScript"
        finally:
            s.close()
    finally:
        roadmap_router_module.modify_and_persist_roadmap_for_user = original


def t21_patch_returns_change_explanation() -> None:
    """PATCH must return a server-generated change_explanation."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u21@example.com")
    roadmap_id = _seed_initial_roadmap(TestSession, user_id)

    from app.modules.roadmap import router as roadmap_router_module
    original = roadmap_router_module.modify_and_persist_roadmap_for_user

    def _fake(user, roadmap_id, modification_request):
        from app.modules.roadmap.persistence import create_new_roadmap_version
        return create_new_roadmap_version(
            user=user,
            roadmap_or_result=_make_modified_roadmap(),
            source="modification",
            modification_request=modification_request,
            change_explanation="Goal and phase 1 updated.",
        ), "Goal and phase 1 updated."

    roadmap_router_module.modify_and_persist_roadmap_for_user = _fake
    try:
        client = TestClient(app)
        resp = client.patch(
            f"/roadmaps/{roadmap_id}",
            json={"modification_request": "Update phase 1"},
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "change_explanation" in body
        assert isinstance(body["change_explanation"], str)
        assert len(body["change_explanation"]) > 0
    finally:
        roadmap_router_module.modify_and_persist_roadmap_for_user = original


def t22_patch_response_safety() -> None:
    """PATCH response must not expose user_id, internal id, or provider metadata."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u22@example.com")
    roadmap_id = _seed_initial_roadmap(TestSession, user_id)

    from app.modules.roadmap import router as roadmap_router_module
    original = roadmap_router_module.modify_and_persist_roadmap_for_user

    def _fake(user, roadmap_id, modification_request):
        from app.modules.roadmap.persistence import create_new_roadmap_version
        return create_new_roadmap_version(
            user=user,
            roadmap_or_result=_make_modified_roadmap(),
            source="modification",
            modification_request=modification_request,
            change_explanation="Updated.",
        ), "Updated."

    roadmap_router_module.modify_and_persist_roadmap_for_user = _fake
    try:
        client = TestClient(app)
        resp = client.patch(
            f"/roadmaps/{roadmap_id}",
            json={"modification_request": "Update phase 1"},
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200
        body = resp.json()
        # Top-level safety
        assert "user_id" not in body
        assert "userId" not in body
        assert "id" not in body
        assert "parent_version_id" not in body
        assert "is_active" not in body
        assert "modification_request" not in body
        assert "provider" not in body
        assert "model" not in body
        assert "raw" not in body
        assert "phases_data" not in body
        # Nested roadmap safety
        roadmap = body.get("roadmap", {})
        assert "user_id" not in roadmap
        assert "id" not in roadmap
        assert "phases_data" not in roadmap
    finally:
        roadmap_router_module.modify_and_persist_roadmap_for_user = original


# ---------------------------------------------------------------------------
# Tests t23 - t24: error mapping
# ---------------------------------------------------------------------------

def t23_patch_provider_failure_maps_to_503() -> None:
    """PATCH provider failure must map to 503."""
    from fastapi.testclient import TestClient
    from app.modules.roadmap.service import RoadmapProviderError
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u23@example.com")
    roadmap_id = _seed_initial_roadmap(TestSession, user_id)

    from app.modules.roadmap import router as roadmap_router_module
    original = roadmap_router_module.modify_and_persist_roadmap_for_user

    def _explode(user, roadmap_id, modification_request):
        raise RoadmapProviderError("provider down")

    roadmap_router_module.modify_and_persist_roadmap_for_user = _explode
    try:
        client = TestClient(app)
        resp = client.patch(
            f"/roadmaps/{roadmap_id}",
            json={"modification_request": "Update phase 1"},
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 503, f"expected 503, got {resp.status_code}: {resp.text}"
    finally:
        roadmap_router_module.modify_and_persist_roadmap_for_user = original


def t24_patch_invalid_ai_output_maps_to_422() -> None:
    """PATCH invalid AI output must map to 422."""
    from fastapi.testclient import TestClient
    from app.modules.roadmap.service import RoadmapValidationError
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u24@example.com")
    roadmap_id = _seed_initial_roadmap(TestSession, user_id)

    from app.modules.roadmap import router as roadmap_router_module
    original = roadmap_router_module.modify_and_persist_roadmap_for_user

    def _explode(user, roadmap_id, modification_request):
        raise RoadmapValidationError("AI output malformed")

    roadmap_router_module.modify_and_persist_roadmap_for_user = _explode
    try:
        client = TestClient(app)
        resp = client.patch(
            f"/roadmaps/{roadmap_id}",
            json={"modification_request": "Update phase 1"},
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 422, f"expected 422, got {resp.status_code}: {resp.text}"
    finally:
        roadmap_router_module.modify_and_persist_roadmap_for_user = original


# ---------------------------------------------------------------------------
# Tests t25 - t30: rebuild
# ---------------------------------------------------------------------------

def t25_rebuild_requires_existing_roadmap() -> None:
    """POST /roadmaps/rebuild without an existing roadmap must return 404."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u25@example.com")
    # No roadmap seeded
    client = TestClient(app)
    resp = client.post(
        "/roadmaps/rebuild",
        json={},
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 404, f"expected 404, got {resp.status_code}: {resp.text}"


def t26_rebuild_creates_new_version() -> None:
    """POST /roadmaps/rebuild must create a new version."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u26@example.com")
    _seed_initial_roadmap(TestSession, user_id)

    from app.modules.roadmap import router as roadmap_router_module
    original = roadmap_router_module.rebuild_and_persist_roadmap_for_user

    def _fake(user):
        from app.modules.roadmap.persistence import create_new_roadmap_version
        return create_new_roadmap_version(
            user=user,
            roadmap_or_result=_make_modified_roadmap(goal="Rebuilt Goal"),
            source="rebuild",
            modification_request=None,
            change_explanation="Roadmap rebuilt from scratch.",
        ), "Roadmap rebuilt from scratch."

    roadmap_router_module.rebuild_and_persist_roadmap_for_user = _fake
    try:
        client = TestClient(app)
        resp = client.post(
            "/roadmaps/rebuild",
            json={},
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200, f"expected 200, got {resp.status_code}: {resp.text}"
        body = resp.json()
        assert body["roadmap"]["goal"] == "Rebuilt Goal"
        assert body["version_number"] == 2
        assert body["source"] == "rebuild"
    finally:
        roadmap_router_module.rebuild_and_persist_roadmap_for_user = original


def t27_rebuild_preserves_previous_version() -> None:
    """POST /roadmaps/rebuild must preserve the previous version."""
    from fastapi.testclient import TestClient
    from app.modules.roadmap.models import Roadmap
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u27@example.com")
    _seed_initial_roadmap(TestSession, user_id)

    from app.modules.roadmap import router as roadmap_router_module
    original = roadmap_router_module.rebuild_and_persist_roadmap_for_user

    def _fake(user):
        from app.modules.roadmap.persistence import create_new_roadmap_version
        return create_new_roadmap_version(
            user=user,
            roadmap_or_result=_make_modified_roadmap(goal="Rebuilt Goal"),
            source="rebuild",
            modification_request=None,
            change_explanation="Rebuilt.",
        ), "Rebuilt."

    roadmap_router_module.rebuild_and_persist_roadmap_for_user = _fake
    try:
        client = TestClient(app)
        resp = client.post(
            "/roadmaps/rebuild",
            json={},
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200

        s = TestSession()
        try:
            all_versions = s.query(Roadmap).filter_by(user_id=user_id).order_by(Roadmap.version_number).all()
            assert len(all_versions) == 2, f"expected 2 versions, got {len(all_versions)}"
            assert all_versions[0].is_active is False, "previous version should be inactive"
            assert all_versions[1].is_active is True, "new version should be active"
        finally:
            s.close()
    finally:
        roadmap_router_module.rebuild_and_persist_roadmap_for_user = original


def t28_rebuild_sets_source_rebuild() -> None:
    """POST /roadmaps/rebuild must set source='rebuild'."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u28@example.com")
    _seed_initial_roadmap(TestSession, user_id)

    from app.modules.roadmap import router as roadmap_router_module
    original = roadmap_router_module.rebuild_and_persist_roadmap_for_user

    def _fake(user):
        from app.modules.roadmap.persistence import create_new_roadmap_version
        return create_new_roadmap_version(
            user=user,
            roadmap_or_result=_make_modified_roadmap(goal="Rebuilt Goal"),
            source="rebuild",
            modification_request=None,
            change_explanation="Rebuilt.",
        ), "Rebuilt."

    roadmap_router_module.rebuild_and_persist_roadmap_for_user = _fake
    try:
        client = TestClient(app)
        resp = client.post(
            "/roadmaps/rebuild",
            json={},
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["source"] == "rebuild", f"expected source='rebuild', got {body['source']!r}"
    finally:
        roadmap_router_module.rebuild_and_persist_roadmap_for_user = original


def t29_rebuild_returns_change_explanation() -> None:
    """POST /roadmaps/rebuild must return a change_explanation."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u29@example.com")
    _seed_initial_roadmap(TestSession, user_id)

    from app.modules.roadmap import router as roadmap_router_module
    original = roadmap_router_module.rebuild_and_persist_roadmap_for_user

    def _fake(user):
        from app.modules.roadmap.persistence import create_new_roadmap_version
        return create_new_roadmap_version(
            user=user,
            roadmap_or_result=_make_modified_roadmap(goal="Rebuilt Goal"),
            source="rebuild",
            modification_request=None,
            change_explanation="Roadmap rebuilt from scratch.",
        ), "Roadmap rebuilt from scratch."

    roadmap_router_module.rebuild_and_persist_roadmap_for_user = _fake
    try:
        client = TestClient(app)
        resp = client.post(
            "/roadmaps/rebuild",
            json={},
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "change_explanation" in body
        assert isinstance(body["change_explanation"], str)
        assert len(body["change_explanation"]) > 0
    finally:
        roadmap_router_module.rebuild_and_persist_roadmap_for_user = original


def t30_rebuild_provider_failure_maps_to_503() -> None:
    """POST /roadmaps/rebuild provider failure must map to 503."""
    from fastapi.testclient import TestClient
    from app.modules.roadmap.service import RoadmapProviderError
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u30@example.com")
    _seed_initial_roadmap(TestSession, user_id)

    from app.modules.roadmap import router as roadmap_router_module
    original = roadmap_router_module.rebuild_and_persist_roadmap_for_user

    def _explode(user):
        raise RoadmapProviderError("provider down")

    roadmap_router_module.rebuild_and_persist_roadmap_for_user = _explode
    try:
        client = TestClient(app)
        resp = client.post(
            "/roadmaps/rebuild",
            json={},
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 503, f"expected 503, got {resp.status_code}: {resp.text}"
    finally:
        roadmap_router_module.rebuild_and_persist_roadmap_for_user = original


# ---------------------------------------------------------------------------
# Tests t31 - t32: atomicity (failure does not destroy previous version)
# ---------------------------------------------------------------------------

def t31_rebuild_failure_preserves_previous() -> None:
    """If rebuild fails, the previous active version must remain intact."""
    from fastapi.testclient import TestClient
    from app.modules.roadmap.models import Roadmap
    from app.modules.roadmap.service import RoadmapProviderError
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u31@example.com")
    _seed_initial_roadmap(TestSession, user_id)

    from app.modules.roadmap import router as roadmap_router_module
    original = roadmap_router_module.rebuild_and_persist_roadmap_for_user

    def _explode(user):
        raise RoadmapProviderError("provider down")

    roadmap_router_module.rebuild_and_persist_roadmap_for_user = _explode
    try:
        client = TestClient(app)
        resp = client.post(
            "/roadmaps/rebuild",
            json={},
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 503

        # Previous version must still be active
        s = TestSession()
        try:
            active = s.query(Roadmap).filter_by(user_id=user_id, is_active=True).one()
            assert active.goal == "Learn Python", f"previous roadmap was modified: {active.goal}"
            all_versions = s.query(Roadmap).filter_by(user_id=user_id).all()
            assert len(all_versions) == 1, f"expected 1 version, got {len(all_versions)}"
        finally:
            s.close()
    finally:
        roadmap_router_module.rebuild_and_persist_roadmap_for_user = original


def t32_patch_failure_preserves_previous() -> None:
    """If PATCH fails, the previous active version must remain intact."""
    from fastapi.testclient import TestClient
    from app.modules.roadmap.models import Roadmap
    from app.modules.roadmap.service import RoadmapProviderError
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u32@example.com")
    roadmap_id = _seed_initial_roadmap(TestSession, user_id)

    from app.modules.roadmap import router as roadmap_router_module
    original = roadmap_router_module.modify_and_persist_roadmap_for_user

    def _explode(user, roadmap_id, modification_request):
        raise RoadmapProviderError("provider down")

    roadmap_router_module.modify_and_persist_roadmap_for_user = _explode
    try:
        client = TestClient(app)
        resp = client.patch(
            f"/roadmaps/{roadmap_id}",
            json={"modification_request": "Update phase 1"},
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 503

        # Previous version must still be active and unchanged
        s = TestSession()
        try:
            active = s.query(Roadmap).filter_by(user_id=user_id, is_active=True).one()
            assert active.goal == "Learn Python", f"previous roadmap was modified: {active.goal}"
            all_versions = s.query(Roadmap).filter_by(user_id=user_id).all()
            assert len(all_versions) == 1, f"expected 1 version, got {len(all_versions)}"
        finally:
            s.close()
    finally:
        roadmap_router_module.modify_and_persist_roadmap_for_user = original


# ---------------------------------------------------------------------------
# Tests t33 - t34: no client-supplied user_id
# ---------------------------------------------------------------------------

def t33_patch_no_client_user_id() -> None:
    """PATCH must not accept client-supplied user_id in body or query."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    a_id = _create_user(TestSession, "a33@example.com")
    b_id = _create_user(TestSession, "b33@example.com")
    a_roadmap_id = _seed_initial_roadmap(TestSession, a_id, goal="Secret A")

    from app.modules.roadmap import router as roadmap_router_module
    original = roadmap_router_module.modify_and_persist_roadmap_for_user

    def _spy(user, roadmap_id, modification_request):
        from app.modules.roadmap.persistence import create_new_roadmap_version
        return create_new_roadmap_version(
            user=user,
            roadmap_or_result=_make_modified_roadmap(),
            source="modification",
            modification_request=modification_request,
            change_explanation="Updated.",
        ), "Updated."

    roadmap_router_module.modify_and_persist_roadmap_for_user = _spy
    try:
        client = TestClient(app)
        # User B tries to pass user_id=a_id in body
        resp = client.patch(
            f"/roadmaps/{a_roadmap_id}",
            json={"modification_request": "Steal it", "user_id": a_id},
            headers=_make_auth_header(b_id),
        )
        # Should be 422 (schema rejects extra fields), NOT 200.
        # The schema boundary rejects user_id BEFORE the ownership
        # check, which is the correct defense-in-depth behavior.
        assert resp.status_code == 422, f"expected 422, got {resp.status_code}: {resp.text}"
        # Verify the error mentions user_id
        body = resp.json()
        detail_str = str(body)
        assert "user_id" in detail_str, f"expected error to mention user_id, got: {body}"
    finally:
        roadmap_router_module.modify_and_persist_roadmap_for_user = original


def t34_rebuild_no_client_user_id() -> None:
    """POST /roadmaps/rebuild must not accept client-supplied user_id."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    a_id = _create_user(TestSession, "a34@example.com")
    b_id = _create_user(TestSession, "b34@example.com")
    _seed_initial_roadmap(TestSession, a_id, goal="Secret A")

    from app.modules.roadmap import router as roadmap_router_module
    original = roadmap_router_module.rebuild_and_persist_roadmap_for_user

    def _spy(user):
        from app.modules.roadmap.persistence import create_new_roadmap_version
        return create_new_roadmap_version(
            user=user,
            roadmap_or_result=_make_modified_roadmap(goal="Rebuilt"),
            source="rebuild",
            modification_request=None,
            change_explanation="Rebuilt.",
        ), "Rebuilt."

    roadmap_router_module.rebuild_and_persist_roadmap_for_user = _spy
    try:
        client = TestClient(app)
        # User B tries to pass user_id=a_id in body
        resp = client.post(
            "/roadmaps/rebuild",
            json={"user_id": a_id},
            headers=_make_auth_header(b_id),
        )
        # Should be 422 (schema rejects extra fields), NOT 200.
        # The schema boundary rejects user_id BEFORE the ownership
        # check, which is the correct defense-in-depth behavior.
        assert resp.status_code == 422, f"expected 422, got {resp.status_code}: {resp.text}"
        # Verify the error mentions user_id
        body = resp.json()
        detail_str = str(body)
        assert "user_id" in detail_str, f"expected error to mention user_id, got: {body}"
    finally:
        roadmap_router_module.rebuild_and_persist_roadmap_for_user = original


# ---------------------------------------------------------------------------
# Tests t35 - t38: boundary discipline
# ---------------------------------------------------------------------------

def t35_router_has_no_direct_db_operations() -> None:
    """The router source must not contain direct SQLAlchemy session usage."""
    from pathlib import Path
    router_path = Path(_BACKEND_DIR) / "app" / "modules" / "roadmap" / "router.py"
    src = router_path.read_text(encoding="utf-8")
    forbidden = ["SessionLocal(", ".query(", ".execute("]
    for token in forbidden:
        assert token not in src, f"router contains forbidden token: {token!r}"


def t36_router_has_no_direct_ai_calls() -> None:
    """The router source must not import or call AI provider modules."""
    from pathlib import Path
    router_path = Path(_BACKEND_DIR) / "app" / "modules" / "roadmap" / "router.py"
    src = router_path.read_text(encoding="utf-8")
    forbidden = [
        "from app.ai",
        "import groq",
        "from groq",
        "generate_roadmap(",
        "call_provider(",
        "provider_complete(",
    ]
    for token in forbidden:
        assert token not in src, f"router contains forbidden AI token: {token!r}"


def t37_no_background_jobs_introduced() -> None:
    """The router source must not contain background-job primitives."""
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


def t38_no_sensitive_logging_introduced() -> None:
    """The router source must not log sensitive fields."""
    from pathlib import Path
    router_path = Path(_BACKEND_DIR) / "app" / "modules" / "roadmap" / "router.py"
    src = router_path.read_text(encoding="utf-8")
    forbidden = [
        "logger.info(token",
        "logger.info(password",
        "logger.info(secret",
        "logger.info(modification_request",
        "logger.info(change_explanation",
        "print(token",
        "print(password",
    ]
    for token in forbidden:
        assert token not in src, f"router contains sensitive log token: {token!r}"


# ---------------------------------------------------------------------------
# Tests t39 - t40: regression (Phase 2.7 GET, Phase 2.5 POST)
# ---------------------------------------------------------------------------

def t39_get_roadmap_remains_functional() -> None:
    """Phase 2.7 GET /roadmap must still work (regression)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u39@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    client = TestClient(app)
    resp = client.get("/roadmap", headers=_make_auth_header(user_id))
    assert resp.status_code == 200, f"expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert body["goal"] == "Learn Python"


def t40_post_roadmap_remains_functional() -> None:
    """Phase 2.5 POST /roadmap must still work (regression)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u40@example.com")

    from app.modules.roadmap import router as roadmap_router_module
    original = roadmap_router_module.generate_and_persist_roadmap_for_user

    def _fake(user):
        from app.modules.roadmap.persistence import save_roadmap_for_user
        return save_roadmap_for_user(user, _make_valid_roadmap(goal="POST Goal"))

    roadmap_router_module.generate_and_persist_roadmap_for_user = _fake
    try:
        client = TestClient(app)
        resp = client.post("/roadmap", headers=_make_auth_header(user_id))
        assert resp.status_code in (200, 201), f"expected 200/201, got {resp.status_code}: {resp.text}"
    finally:
        roadmap_router_module.generate_and_persist_roadmap_for_user = original


# ---------------------------------------------------------------------------
# Main runner
# ---------------------------------------------------------------------------

def main() -> int:
    print("=" * 72)
    print("Phase 2.8 - Roadmap Modification & Rebuild Boundary Hardening")
    print("=" * 72)
    print()

    tests = [
        ("t1_patch_roadmap_route_exists", t1_patch_roadmap_route_exists),
        ("t2_rebuild_route_exists", t2_rebuild_route_exists),
        ("t3_patch_requires_auth", t3_patch_requires_auth),
        ("t4_rebuild_requires_auth", t4_rebuild_requires_auth),
        ("t5_patch_missing_token_returns_401", t5_patch_missing_token_returns_401),
        ("t6_rebuild_missing_token_returns_401", t6_rebuild_missing_token_returns_401),
        ("t7_patch_invalid_token_returns_401", t7_patch_invalid_token_returns_401),
        ("t8_rebuild_invalid_token_returns_401", t8_rebuild_invalid_token_returns_401),
        ("t9_patch_empty_modification_request_returns_422", t9_patch_empty_modification_request_returns_422),
        ("t10_patch_too_short_modification_request_returns_422", t10_patch_too_short_modification_request_returns_422),
        ("t11_patch_too_long_modification_request_returns_422", t11_patch_too_long_modification_request_returns_422),
        ("t12_patch_nonexistent_roadmap_returns_404", t12_patch_nonexistent_roadmap_returns_404),
        ("t13_patch_other_users_roadmap_returns_404", t13_patch_other_users_roadmap_returns_404),
        ("t14_patch_ownership_check_before_nova", t14_patch_ownership_check_before_nova),
        ("t15_patch_creates_new_version", t15_patch_creates_new_version),
        ("t16_patch_increments_version_number", t16_patch_increments_version_number),
        ("t17_patch_preserves_previous_version", t17_patch_preserves_previous_version),
        ("t18_patch_sets_source_modification", t18_patch_sets_source_modification),
        ("t19_patch_sets_parent_version_id", t19_patch_sets_parent_version_id),
        ("t20_patch_stores_modification_request", t20_patch_stores_modification_request),
        ("t21_patch_returns_change_explanation", t21_patch_returns_change_explanation),
        ("t22_patch_response_safety", t22_patch_response_safety),
        ("t23_patch_provider_failure_maps_to_503", t23_patch_provider_failure_maps_to_503),
        ("t24_patch_invalid_ai_output_maps_to_422", t24_patch_invalid_ai_output_maps_to_422),
        ("t25_rebuild_requires_existing_roadmap", t25_rebuild_requires_existing_roadmap),
        ("t26_rebuild_creates_new_version", t26_rebuild_creates_new_version),
        ("t27_rebuild_preserves_previous_version", t27_rebuild_preserves_previous_version),
        ("t28_rebuild_sets_source_rebuild", t28_rebuild_sets_source_rebuild),
        ("t29_rebuild_returns_change_explanation", t29_rebuild_returns_change_explanation),
        ("t30_rebuild_provider_failure_maps_to_503", t30_rebuild_provider_failure_maps_to_503),
        ("t31_rebuild_failure_preserves_previous", t31_rebuild_failure_preserves_previous),
        ("t32_patch_failure_preserves_previous", t32_patch_failure_preserves_previous),
        ("t33_patch_no_client_user_id", t33_patch_no_client_user_id),
        ("t34_rebuild_no_client_user_id", t34_rebuild_no_client_user_id),
        ("t35_router_has_no_direct_db_operations", t35_router_has_no_direct_db_operations),
        ("t36_router_has_no_direct_ai_calls", t36_router_has_no_direct_ai_calls),
        ("t37_no_background_jobs_introduced", t37_no_background_jobs_introduced),
        ("t38_no_sensitive_logging_introduced", t38_no_sensitive_logging_introduced),
        ("t39_get_roadmap_remains_functional", t39_get_roadmap_remains_functional),
        ("t40_post_roadmap_remains_functional", t40_post_roadmap_remains_functional),
    ]

    for name, fn in tests:
        check(name, fn)

    print()
    print("=" * 72)
    passed = sum(1 for _, ok, _ in results if ok)
    failed = sum(1 for _, ok, _ in results if not ok)
    total = len(results)
    print(f"Phase 2.8 Results: {passed}/{total} passed, {failed} failed")
    print("=" * 72)

    if failed:
        print()
        print("FAILED TESTS:")
        for name, ok, err in results:
            if not ok:
                print(f"  - {name}: {err}")
        return 1
    print()
    print("ALL PHASE 2.8 TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
