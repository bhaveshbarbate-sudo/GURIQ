"""
Phase 2.5 — Roadmap API / Application Boundary Verification
-----------------------------------------------------------
Verifies the roadmap HTTP boundary (POST /roadmap, GET /roadmap):

  1. Router module imports successfully.
  2. Router exposes `router` (APIRouter) and is registered in the
     API v1 router under the `/roadmap` prefix.
  3. POST /roadmap and GET /roadmap routes are registered.
  4. Both endpoints require authentication via `get_current_user`.
  5. POST /roadmap delegates to `generate_and_persist_roadmap_for_user`
     (no direct AI/provider calls in the router).
  6. GET /roadmap delegates to `get_roadmap_for_user` (no direct DB
     queries in the router).
  7. POST /roadmap returns 201 on success with a RoadmapGenerateResponse
     containing the persisted roadmap and `generated=True`.
  8. GET /roadmap returns 200 on success with a RoadmapResponse.
  9. GET /roadmap returns 404 when the user has no roadmap yet.
 10. POST /roadmap returns 422 when generation raises
     RoadmapValidationError.
 11. POST /roadmap returns 503 when generation raises
     RoadmapProviderError.
 12. POST /roadmap returns 503 when persistence raises
     RoadmapPersistenceError.
 13. GET /roadmap returns 503 when persistence raises
     RoadmapPersistenceError.
 14. Both endpoints return 401 when no Bearer token is supplied.
 15. Both endpoints return 401 when an invalid Bearer token is supplied.
 16. The router NEVER accepts a client-supplied user_id (no path
     parameter, no body field, no query parameter).
 17. The response schema NEVER exposes user_id, internal DB ids,
     provider metadata, raw AI responses, JWTs, or secrets.
 18. The router preserves 1:N User -> Roadmap versioning (a second
     POST creates a new version, not a duplicate) — Phase 2.8.
 19. The router does NOT call the AI provider directly (no litellm,
     no providers.complete, no _litellm_complete, no _mock_complete).
 20. The router does NOT perform direct DB persistence (no SessionLocal,
     no session.add, no session.commit, no session.query).
 21. The router does NOT log API keys, JWTs, passwords, provider raw
     responses, or unnecessary personal info.
 22. The router does NOT expose raw provider exception messages or
     SQLAlchemy tracebacks/details.
 23. The router does NOT implement onboarding completion triggers.
 24. The router does NOT implement background jobs (no Celery, no
     Redis, no BackgroundTasks).
 25. Existing modules (auth, users, ai, onboarding, roadmap service,
     roadmap persistence, roadmap integration) still import.
 26. Phase 2.4.1 generate_roadmap() signature and behavior unchanged.
 27. Phase 2.4.2 Part 2 save_roadmap_for_user() and
     get_roadmap_for_user() signatures unchanged.
 28. Phase 2.4.2 Part 3 generate_and_persist_roadmap_for_user()
     signature unchanged.
 29. Roadmap model from Part 1 supports 1:N versioning (Phase 2.8).
 30. Roadmap response schemas (RoadmapPhaseResponse, RoadmapResponse,
     RoadmapGenerateResponse) are exported from the roadmap package.

This script does NOT make real Groq calls. It uses an in-memory
SQLite engine and monkeypatches the integration helper to exercise
the router end-to-end (success, validation error, provider error,
persistence error, missing roadmap, auth failure).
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
# The verification script may be run from any CWD, so we explicitly
# load backend/.env to ensure SECRET_KEY and DATABASE_URL are set.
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
#
# The production Roadmap model uses PostgreSQL JSONB for `phases_data`.
# SQLite cannot compile PostgreSQL JSONB natively. This shim registers
# a SQLAlchemy DDL compiler that maps JSONB -> JSON ONLY for the SQLite
# dialect, ONLY inside this verification process.

def _install_sqlite_jsonb_shim() -> None:
    """
    Register a SQLAlchemy @compiles decorator that maps PostgreSQL
    JSONB to SQLite JSON for DDL compilation. This is a test-only
    shim and does not modify the production model.
    """
    from sqlalchemy.dialects.postgresql import JSONB
    from sqlalchemy.ext.compiler import compiles

    @compiles(JSONB, "sqlite")
    def _compile_jsonb_for_sqlite(type_, compiler, **kw):  # noqa: D401
        return "JSON"

    @compiles(JSONB, "pysqlite")
    def _compile_jsonb_for_pysqlite(type_, compiler, **kw):  # noqa: D401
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

    The TestSession is bound to the in-memory engine. The persistence
    module's SessionLocal AND the global app.database.session.SessionLocal
    are monkeypatched to use this TestSession so that:
      - the router's downstream calls hit the in-memory DB
      - get_current_user (which uses app.database.session.SessionLocal)
        also hits the in-memory DB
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

    # Use StaticPool so all connections share the same in-memory database.
    # Without StaticPool, each new connection to sqlite:///:memory: gets
    # its own private database, which means tables created on one
    # connection are invisible to sessions opened on another connection.
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    db_base.Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)

    # Monkeypatch SessionLocal in BOTH the persistence module AND the
    # global app.database.session module so that:
    #   - the router's downstream calls hit the in-memory DB
    #   - get_current_user (which uses app.database.session.SessionLocal)
    #     also hits the in-memory DB
    persistence.SessionLocal = TestSession  # type: ignore[assignment]
    db_session.SessionLocal = TestSession  # type: ignore[assignment]
    # app.core.dependencies imports SessionLocal at module load time
    # (`from app.database.session import SessionLocal`), so it has its
    # own reference. We must also patch that reference so get_current_user
    # uses the in-memory DB.
    core_dependencies.SessionLocal = TestSession  # type: ignore[assignment]

    app = FastAPI()
    app.include_router(roadmap_router, prefix="/roadmap")
    return app, TestSession, engine


def _create_user(TestSession, email: str = "phase25_test@example.com") -> int:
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


def _make_valid_roadmap():
    """Build a valid RoadmapGenerationResult for monkeypatching."""
    from app.modules.roadmap.schemas import (
        Roadmap as RoadmapSchema,
        RoadmapGenerationResult,
        RoadmapPhase as RoadmapPhaseSchema,
    )

    roadmap = RoadmapSchema(
        goal="Learn Python",
        duration_days=30,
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


# ---------------------------------------------------------------------------
# 1. Router module imports successfully
# ---------------------------------------------------------------------------

def t1_import_router() -> None:
    from app.modules.roadmap import router  # noqa: F401
    _ok("imported app.modules.roadmap.router")


# ---------------------------------------------------------------------------
# 2. Router exposes `router` (APIRouter) and is registered in the
#    API v1 router under the `/roadmap` prefix
# ---------------------------------------------------------------------------

def t2_router_registered_in_api_v1() -> None:
    from fastapi import APIRouter

    from app.api.v1.router import api_router
    from app.modules.roadmap.router import router as roadmap_router

    assert isinstance(roadmap_router, APIRouter), (
        "roadmap router must be a FastAPI APIRouter"
    )

    # The API v1 router must include the roadmap router under /roadmap.
    # When include_router(router, prefix="/roadmap") is called, the
    # routes are added to api_router.routes. In some FastAPI versions
    # these are _IncludedRouter objects (not regular APIRoute objects),
    # which expose their underlying routes via `effective_route_contexts`
    # or `effective_candidates`. We inspect both shapes.
    routes = api_router.routes
    roadmap_routes = []
    for r in routes:
        rtype = type(r).__name__
        path = getattr(r, "path", "")
        prefix = getattr(r, "prefix", "")
        if path.startswith("/roadmap") or prefix == "/roadmap":
            roadmap_routes.append((rtype, path, prefix))
            continue
        # _IncludedRouter: inspect its effective routes.
        # effective_route_contexts is a METHOD, not a property.
        if rtype == "_IncludedRouter":
            try:
                contexts = r.effective_route_contexts()
                for ctx in contexts:
                    ctx_path = getattr(ctx, "path", "")
                    ctx_prefix = getattr(ctx, "prefix", "")
                    if (
                        ctx_path.startswith("/roadmap")
                        or ctx_prefix == "/roadmap"
                    ):
                        roadmap_routes.append(
                            (rtype, ctx_path, ctx_prefix)
                        )
                        break
            except (AttributeError, TypeError):
                pass

    assert len(roadmap_routes) > 0, (
        f"api_router must include the roadmap router under /roadmap "
        f"prefix. Found routes: "
        f"{[(type(r).__name__, getattr(r, 'path', '?'), getattr(r, 'prefix', '?')) for r in routes]}"
    )

    _ok(
        "roadmap router is an APIRouter and is registered in api_router "
        "under /roadmap prefix"
    )


# ---------------------------------------------------------------------------
# 3. POST /roadmap and GET /roadmap routes are registered
# ---------------------------------------------------------------------------

def t3_routes_registered() -> None:
    from app.modules.roadmap.router import router as roadmap_router

    paths_methods = []
    for r in roadmap_router.routes:
        path = getattr(r, "path", "")
        methods = getattr(r, "methods", set()) or set()
        for m in methods:
            paths_methods.append((m, path))

    # POST "" -> POST /roadmap
    has_post = any(m == "POST" and p == "" for m, p in paths_methods)
    # GET "" -> GET /roadmap
    has_get = any(m == "GET" and p == "" for m, p in paths_methods)

    assert has_post, (
        f"POST /roadmap not registered. Found: {paths_methods}"
    )
    assert has_get, (
        f"GET /roadmap not registered. Found: {paths_methods}"
    )

    _ok("POST /roadmap and GET /roadmap routes are registered")


# ---------------------------------------------------------------------------
# 4. Both endpoints require authentication via `get_current_user`
# ---------------------------------------------------------------------------

def t4_endpoints_require_auth() -> None:
    from app.core.dependencies import get_current_user
    from app.modules.roadmap.router import router as roadmap_router

    # Inspect the route functions to confirm they depend on
    # get_current_user.
    for r in roadmap_router.routes:
        path = getattr(r, "path", "")
        if path != "":
            continue
        endpoint = getattr(r, "endpoint", None)
        assert endpoint is not None, f"route {path} has no endpoint"
        sig = inspect.signature(endpoint)
        for pname, param in sig.parameters.items():
            if param.default is inspect.Parameter.empty:
                continue
            # FastAPI dependencies are represented as Depends(...) in
            # the default. We check the default's dependency.
            dep = param.default
            if hasattr(dep, "dependency"):
                assert dep.dependency is get_current_user, (
                    f"route {path} param {pname} must depend on "
                    f"get_current_user"
                )

    _ok(
        "POST /roadmap and GET /roadmap both depend on get_current_user"
    )


# ---------------------------------------------------------------------------
# 5. POST /roadmap delegates to `generate_and_persist_roadmap_for_user`
#    (no direct AI/provider calls in the router)
# ---------------------------------------------------------------------------

def t5_post_delegates_to_integration() -> None:
    from app.modules.roadmap import router as router_module

    src = inspect.getsource(router_module)
    # The router must call the integration helper.
    assert "generate_and_persist_roadmap_for_user(" in src, (
        "POST /roadmap must call generate_and_persist_roadmap_for_user"
    )

    # The router must NOT call the AI provider directly.
    forbidden = [
        "import litellm",
        "from litellm",
        "providers.complete",
        "providers._litellm_complete",
        "providers._mock_complete",
        "generate_roadmap(",
    ]
    for f in forbidden:
        assert f not in src, (
            f"router must NOT call AI provider directly: {f}"
        )

    _ok(
        "POST /roadmap delegates to generate_and_persist_roadmap_for_user; "
        "no direct AI/provider calls"
    )


# ---------------------------------------------------------------------------
# 6. GET /roadmap delegates to `get_roadmap_for_user`
#    (no direct DB queries in the router)
# ---------------------------------------------------------------------------

def t6_get_delegates_to_persistence() -> None:
    from app.modules.roadmap import router as router_module

    src = inspect.getsource(router_module)
    # The router must call the persistence helper.
    assert "get_roadmap_for_user(" in src, (
        "GET /roadmap must call get_roadmap_for_user"
    )

    # The router must NOT perform direct DB queries.
    forbidden = [
        "SessionLocal",
        "session.add",
        "session.commit",
        "session.query",
        "session.flush",
        "session.rollback",
        "session.refresh",
        "session.close",
        "create_engine",
        "sessionmaker",
    ]
    for f in forbidden:
        assert f not in src, (
            f"router must NOT perform direct DB operations: {f}"
        )

    _ok(
        "GET /roadmap delegates to get_roadmap_for_user; "
        "no direct DB queries"
    )


# ---------------------------------------------------------------------------
# 7. POST /roadmap returns 201 on success with a RoadmapGenerateResponse
#    containing the persisted roadmap and `generated=True`
# ---------------------------------------------------------------------------

def t7_post_success_returns_201() -> None:
    from fastapi.testclient import TestClient

    from app.modules.roadmap import persistence
    from app.modules.roadmap import router as router_module

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession)

    # Monkeypatch the integration helper to return a valid Roadmap.
    result = _make_valid_roadmap()

    def _fake_generate_and_persist(user: Any) -> Any:
        # Actually persist via the real persistence layer so the
        # router's downstream read works.
        return persistence.save_roadmap_for_user(user, result)

    # Patch the router's local reference (the router imported the
    # function via `from app.modules.roadmap.integration import ...`,
    # so patching the integration module alone is not enough).
    router_module.generate_and_persist_roadmap_for_user = (  # type: ignore[assignment]
        _fake_generate_and_persist
    )

    try:
        client = TestClient(app)
        resp = client.post("/roadmap", headers=_make_auth_header(user_id))

        assert resp.status_code == 201, (
            f"expected 201, got {resp.status_code}: {resp.text}"
        )
        body = resp.json()
        assert "roadmap" in body, "response must contain 'roadmap'"
        assert "generated" in body, "response must contain 'generated'"
        assert body["generated"] is True, (
            f"expected generated=True, got {body['generated']}"
        )
        assert body["roadmap"]["goal"] == "Learn Python"
        assert body["roadmap"]["duration_days"] == 30
        assert len(body["roadmap"]["phases"]) == 2
        assert body["roadmap"]["phases"][0]["order"] == 1
        assert body["roadmap"]["phases"][1]["order"] == 2
        # Safe fields only — no user_id, no id, no provider metadata.
        assert "user_id" not in body["roadmap"]
        assert "id" not in body["roadmap"]
        assert "phases_data" not in body["roadmap"]
        assert "provider" not in body["roadmap"]
        assert "model" not in body["roadmap"]
    finally:
        # Restore the real integration helper on the router module.
        from app.modules.roadmap.integration import (
            generate_and_persist_roadmap_for_user as _real,
        )
        router_module.generate_and_persist_roadmap_for_user = _real  # type: ignore[assignment]

    _ok(
        "POST /roadmap returns 201 with RoadmapGenerateResponse "
        "(generated=True, safe fields only)"
    )


# ---------------------------------------------------------------------------
# 8. GET /roadmap returns 200 on success with a RoadmapResponse
# ---------------------------------------------------------------------------

def t8_get_success_returns_200() -> None:
    from fastapi.testclient import TestClient

    from app.modules.roadmap import persistence
    from app.modules.roadmap import router as router_module

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession)

    # First, persist a roadmap via the integration helper.
    result = _make_valid_roadmap()

    def _fake_generate_and_persist(user: Any) -> Any:
        return persistence.save_roadmap_for_user(user, result)

    # Patch the router's local reference.
    router_module.generate_and_persist_roadmap_for_user = (  # type: ignore[assignment]
        _fake_generate_and_persist
    )

    try:
        client = TestClient(app)
        # POST to create the roadmap.
        post_resp = client.post(
            "/roadmap", headers=_make_auth_header(user_id)
        )
        assert post_resp.status_code == 201, (
            f"POST failed: {post_resp.status_code}: {post_resp.text}"
        )

        # GET to retrieve it.
        get_resp = client.get("/roadmap", headers=_make_auth_header(user_id))
        assert get_resp.status_code == 200, (
            f"expected 200, got {get_resp.status_code}: {get_resp.text}"
        )
        body = get_resp.json()
        assert body["goal"] == "Learn Python"
        assert body["duration_days"] == 30
        assert len(body["phases"]) == 2
        assert "created_at" in body
        assert "updated_at" in body
        # Safe fields only.
        assert "user_id" not in body
        assert "id" not in body
        assert "phases_data" not in body
    finally:
        from app.modules.roadmap.integration import (
            generate_and_persist_roadmap_for_user as _real,
        )
        router_module.generate_and_persist_roadmap_for_user = _real  # type: ignore[assignment]

    _ok(
        "GET /roadmap returns 200 with RoadmapResponse "
        "(safe fields only)"
    )


# ---------------------------------------------------------------------------
# 9. GET /roadmap returns 404 when the user has no roadmap yet
# ---------------------------------------------------------------------------

def t9_get_returns_404_when_missing() -> None:
    from fastapi.testclient import TestClient

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession)

    client = TestClient(app)
    resp = client.get("/roadmap", headers=_make_auth_header(user_id))
    assert resp.status_code == 404, (
        f"expected 404, got {resp.status_code}: {resp.text}"
    )
    body = resp.json()
    assert "detail" in body, "404 response must contain 'detail'"

    _ok("GET /roadmap returns 404 when no roadmap exists")


# ---------------------------------------------------------------------------
# 10. POST /roadmap returns 422 when generation raises
#     RoadmapValidationError
# ---------------------------------------------------------------------------

def t10_post_validation_error_returns_422() -> None:
    from fastapi.testclient import TestClient

    from app.modules.roadmap import router as router_module
    from app.modules.roadmap.service import RoadmapValidationError

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession)

    def _fake_generate_and_persist(user: Any) -> Any:
        raise RoadmapValidationError("AI output failed validation.")

    # Patch the router's local reference.
    router_module.generate_and_persist_roadmap_for_user = (  # type: ignore[assignment]
        _fake_generate_and_persist
    )

    try:
        client = TestClient(app)
        resp = client.post("/roadmap", headers=_make_auth_header(user_id))
        assert resp.status_code == 422, (
            f"expected 422, got {resp.status_code}: {resp.text}"
        )
        body = resp.json()
        assert "detail" in body
    finally:
        from app.modules.roadmap.integration import (
            generate_and_persist_roadmap_for_user as _real,
        )
        router_module.generate_and_persist_roadmap_for_user = _real  # type: ignore[assignment]

    _ok(
        "POST /roadmap returns 422 on RoadmapValidationError"
    )


# ---------------------------------------------------------------------------
# 11. POST /roadmap returns 503 when generation raises
#     RoadmapProviderError
# ---------------------------------------------------------------------------

def t11_post_provider_error_returns_503() -> None:
    from fastapi.testclient import TestClient

    from app.modules.roadmap import router as router_module
    from app.modules.roadmap.service import RoadmapProviderError

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession)

    def _fake_generate_and_persist(user: Any) -> Any:
        raise RoadmapProviderError("AI provider is unavailable.")

    # Patch the router's local reference.
    router_module.generate_and_persist_roadmap_for_user = (  # type: ignore[assignment]
        _fake_generate_and_persist
    )

    try:
        client = TestClient(app)
        resp = client.post("/roadmap", headers=_make_auth_header(user_id))
        assert resp.status_code == 503, (
            f"expected 503, got {resp.status_code}: {resp.text}"
        )
        body = resp.json()
        assert "detail" in body
        # The detail must NOT leak the raw provider error message.
        assert "AI provider is unavailable" not in body["detail"], (
            "raw provider error message must NOT be leaked"
        )
    finally:
        from app.modules.roadmap.integration import (
            generate_and_persist_roadmap_for_user as _real,
        )
        router_module.generate_and_persist_roadmap_for_user = _real  # type: ignore[assignment]

    _ok(
        "POST /roadmap returns 503 on RoadmapProviderError "
        "(raw message not leaked)"
    )


# ---------------------------------------------------------------------------
# 12. POST /roadmap returns 503 when persistence raises
#     RoadmapPersistenceError
# ---------------------------------------------------------------------------

def t12_post_persistence_error_returns_503() -> None:
    from fastapi.testclient import TestClient

    from app.modules.roadmap import router as router_module
    from app.modules.roadmap.persistence import RoadmapPersistenceError

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession)

    def _fake_generate_and_persist(user: Any) -> Any:
        raise RoadmapPersistenceError("Failed to persist roadmap.")

    # Patch the router's local reference.
    router_module.generate_and_persist_roadmap_for_user = (  # type: ignore[assignment]
        _fake_generate_and_persist
    )

    try:
        client = TestClient(app)
        resp = client.post("/roadmap", headers=_make_auth_header(user_id))
        assert resp.status_code == 503, (
            f"expected 503, got {resp.status_code}: {resp.text}"
        )
        body = resp.json()
        assert "detail" in body
        # The detail must NOT leak the raw persistence error message.
        assert "Failed to persist roadmap" not in body["detail"], (
            "raw persistence error message must NOT be leaked"
        )
    finally:
        from app.modules.roadmap.integration import (
            generate_and_persist_roadmap_for_user as _real,
        )
        router_module.generate_and_persist_roadmap_for_user = _real  # type: ignore[assignment]

    _ok(
        "POST /roadmap returns 503 on RoadmapPersistenceError "
        "(raw message not leaked)"
    )


# ---------------------------------------------------------------------------
# 13. GET /roadmap returns 503 when persistence raises
#     RoadmapPersistenceError
# ---------------------------------------------------------------------------

def t13_get_persistence_error_returns_503() -> None:
    from fastapi.testclient import TestClient

    from app.modules.roadmap import persistence
    from app.modules.roadmap import router as router_module

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession)

    def _fake_get_roadmap(user: Any) -> Any:
        raise persistence.RoadmapPersistenceError("Failed to load roadmap.")

    # Patch the router's LOCAL reference (captured at import time via
    # `from app.modules.roadmap.persistence import get_roadmap_for_user`).
    # Patching `persistence.get_roadmap_for_user` alone does NOT affect
    # the router's local binding.
    router_module.get_roadmap_for_user = _fake_get_roadmap  # type: ignore[assignment]

    try:
        client = TestClient(app)
        resp = client.get("/roadmap", headers=_make_auth_header(user_id))
        assert resp.status_code == 503, (
            f"expected 503, got {resp.status_code}: {resp.text}"
        )
        body = resp.json()
        assert "detail" in body
        assert "Failed to load roadmap" not in body["detail"], (
            "raw persistence error message must NOT be leaked"
        )
    finally:
        from app.modules.roadmap.persistence import (
            get_roadmap_for_user as _real,
        )
        router_module.get_roadmap_for_user = _real  # type: ignore[assignment]

    _ok(
        "GET /roadmap returns 503 on RoadmapPersistenceError "
        "(raw message not leaked)"
    )


# ---------------------------------------------------------------------------
# 14. Both endpoints return 401 when no Bearer token is supplied
# ---------------------------------------------------------------------------

def t14_no_token_returns_401() -> None:
    from fastapi.testclient import TestClient

    app, TestSession, _ = _build_test_app()
    client = TestClient(app)

    post_resp = client.post("/roadmap")
    assert post_resp.status_code == 401, (
        f"POST without token: expected 401, got {post_resp.status_code}"
    )

    get_resp = client.get("/roadmap")
    assert get_resp.status_code == 401, (
        f"GET without token: expected 401, got {get_resp.status_code}"
    )

    _ok(
        "POST /roadmap and GET /roadmap return 401 without Bearer token"
    )


# ---------------------------------------------------------------------------
# 15. Both endpoints return 401 when an invalid Bearer token is supplied
# ---------------------------------------------------------------------------

def t15_invalid_token_returns_401() -> None:
    from fastapi.testclient import TestClient

    app, TestSession, _ = _build_test_app()
    client = TestClient(app)

    bad_headers = {"Authorization": "Bearer not-a-real-jwt"}

    post_resp = client.post("/roadmap", headers=bad_headers)
    assert post_resp.status_code == 401, (
        f"POST with bad token: expected 401, got {post_resp.status_code}"
    )

    get_resp = client.get("/roadmap", headers=bad_headers)
    assert get_resp.status_code == 401, (
        f"GET with bad token: expected 401, got {get_resp.status_code}"
    )

    _ok(
        "POST /roadmap and GET /roadmap return 401 with invalid Bearer token"
    )


# ---------------------------------------------------------------------------
# 16. The router NEVER accepts a client-supplied user_id
#     (no path parameter, no body field, no query parameter)
# ---------------------------------------------------------------------------

def t16_no_client_user_id() -> None:
    from app.modules.roadmap import router as router_module

    src = inspect.getsource(router_module)

    # No path parameter named user_id.
    assert '"/{user_id}' not in src, (
        "router must NOT have a /{user_id} path parameter"
    )
    assert "/{userId}" not in src, (
        "router must NOT have a /{userId} path parameter"
    )

    # No body field named user_id.
    assert "user_id: int" not in src, (
        "router must NOT accept user_id: int in any body"
    )
    assert "user_id:str" not in src, (
        "router must NOT accept user_id:str in any body"
    )

    # No query parameter named user_id.
    assert "Query(... user_id" not in src, (
        "router must NOT accept user_id as a query parameter"
    )

    # The route functions must not accept user_id as a parameter.
    for r in router_module.router.routes:
        endpoint = getattr(r, "endpoint", None)
        if endpoint is None:
            continue
        sig = inspect.signature(endpoint)
        params = list(sig.parameters.keys())
        for forbidden in ("user_id", "userId", "uid", "owner_id"):
            assert forbidden not in params, (
                f"route {getattr(r, 'path', '?')} must NOT accept "
                f"{forbidden} as a parameter"
            )

    _ok(
        "router NEVER accepts a client-supplied user_id "
        "(no path/body/query parameter)"
    )


# ---------------------------------------------------------------------------
# 17. The response schema NEVER exposes user_id, internal DB ids,
#     provider metadata, raw AI responses, JWTs, or secrets
# ---------------------------------------------------------------------------

def t17_response_schema_is_safe() -> None:
    from app.modules.roadmap.schemas import (
        RoadmapGenerateResponse,
        RoadmapPhaseResponse,
        RoadmapResponse,
    )

    for schema in (
        RoadmapPhaseResponse,
        RoadmapResponse,
        RoadmapGenerateResponse,
    ):
        fields = set(schema.model_fields.keys())
        forbidden = {
            "user_id",
            "id",
            "phases_data",
            "provider",
            "model",
            "raw_response",
            "jwt",
            "token",
            "secret",
            "password",
            "password_hash",
        }
        leaked = fields & forbidden
        assert not leaked, (
            f"{schema.__name__} leaks forbidden fields: {leaked}"
        )

    _ok(
        "response schemas NEVER expose user_id, id, phases_data, "
        "provider metadata, raw AI responses, JWTs, or secrets"
    )


# ---------------------------------------------------------------------------
# 18. The router preserves 1:N User -> Roadmap versioning
#     (a second POST creates a new version, not a duplicate)
#     (Phase 2.8: non-destructive versioning)
# ---------------------------------------------------------------------------

def t18_one_to_n_versioning_via_router() -> None:
    from fastapi.testclient import TestClient

    from app.modules.roadmap import persistence
    from app.modules.roadmap import router as router_module
    from app.modules.roadmap.models import Roadmap
    from app.modules.roadmap.schemas import (
        Roadmap as RoadmapSchema,
        RoadmapGenerationResult,
        RoadmapPhase as RoadmapPhaseSchema,
    )

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession)

    # First roadmap.
    roadmap1 = RoadmapSchema(
        goal="Learn Python",
        duration_days=30,
        summary="First summary of the plan",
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
    result1 = RoadmapGenerationResult(
        roadmap=roadmap1, provider="mock", model="mock-1"
    )

    def _fake_generate_and_persist_1(user: Any) -> Any:
        return persistence.save_roadmap_for_user(user, result1)

    # Patch the router's local reference.
    router_module.generate_and_persist_roadmap_for_user = (  # type: ignore[assignment]
        _fake_generate_and_persist_1
    )

    try:
        client = TestClient(app)
        first_resp = client.post(
            "/roadmap", headers=_make_auth_header(user_id)
        )
        assert first_resp.status_code == 201, (
            f"first POST failed: {first_resp.status_code}: {first_resp.text}"
        )
        first_id = first_resp.json()["roadmap"]["created_at"]

        # Second roadmap (different content).
        roadmap2 = RoadmapSchema(
            goal="Learn Rust",
            duration_days=60,
            summary="Second summary of the plan",
            phases=[
                RoadmapPhaseSchema(
                    order=1,
                    title="Phase Alpha",
                    description="Alpha phase description here",
                ),
                RoadmapPhaseSchema(
                    order=2,
                    title="Phase Beta",
                    description="Beta phase description here",
                ),
            ],
        )
        result2 = RoadmapGenerationResult(
            roadmap=roadmap2, provider="mock", model="mock-1"
        )

        def _fake_generate_and_persist_2(user: Any) -> Any:
            return persistence.save_roadmap_for_user(user, result2)

        # Patch the router's local reference again.
        router_module.generate_and_persist_roadmap_for_user = (  # type: ignore[assignment]
            _fake_generate_and_persist_2
        )

        second_resp = client.post(
            "/roadmap", headers=_make_auth_header(user_id)
        )
        assert second_resp.status_code == 201, (
            f"second POST failed: {second_resp.status_code}: {second_resp.text}"
        )
        second_body = second_resp.json()["roadmap"]
        assert second_body["goal"] == "Learn Rust"
        assert second_body["duration_days"] == 60
        # Phase 2.8: created_at is a NEW timestamp (new version, not in-place update).
        assert second_body["created_at"] != first_id, (
            "created_at must be a NEW timestamp on second POST "
            "(1:N versioning: new version, not in-place update)"
        )

        # Verify there are exactly TWO roadmap rows for this user
        # (Phase 2.8: non-destructive versioning preserves history).
        session = TestSession()
        try:
            count = (
                session.query(Roadmap)
                .filter(Roadmap.user_id == user_id)
                .count()
            )
            assert count == 2, (
                f"expected exactly 2 roadmap rows for user {user_id} "
                f"(1:N versioning preserves history), got {count}"
            )

            # Verify exactly one is active (the latest version).
            active_count = (
                session.query(Roadmap)
                .filter(Roadmap.user_id == user_id, Roadmap.is_active.is_(True))
                .count()
            )
            assert active_count == 1, (
                f"expected exactly 1 active roadmap for user {user_id}, "
                f"got {active_count}"
            )
        finally:
            session.close()
    finally:
        from app.modules.roadmap.integration import (
            generate_and_persist_roadmap_for_user as _real,
        )
        router_module.generate_and_persist_roadmap_for_user = _real  # type: ignore[assignment]

    _ok(
        "1:N User -> Roadmap versioning preserved via router; "
        "second POST creates new version, old version preserved with is_active=False"
    )


# ---------------------------------------------------------------------------
# 19. The router does NOT call the AI provider directly
# ---------------------------------------------------------------------------

def t19_no_direct_ai_calls() -> None:
    from app.modules.roadmap import router as router_module

    src = inspect.getsource(router_module)
    forbidden = [
        "import litellm",
        "from litellm",
        "providers.complete",
        "providers._litellm_complete",
        "providers._mock_complete",
        "generate_roadmap(",
        "service.generate_roadmap",
    ]
    for f in forbidden:
        assert f not in src, (
            f"router must NOT call AI provider directly: {f}"
        )

    _ok(
        "router does NOT call the AI provider directly "
        "(no litellm, no providers.complete, no generate_roadmap)"
    )


# ---------------------------------------------------------------------------
# 20. The router does NOT perform direct DB persistence
# ---------------------------------------------------------------------------

def t20_no_direct_db_persistence() -> None:
    from app.modules.roadmap import router as router_module

    src = inspect.getsource(router_module)
    forbidden = [
        "SessionLocal",
        "session.add",
        "session.commit",
        "session.query",
        "session.flush",
        "session.rollback",
        "session.refresh",
        "session.close",
        "create_engine",
        "sessionmaker",
        "save_roadmap_for_user(",
    ]
    for f in forbidden:
        assert f not in src, (
            f"router must NOT perform direct DB operations: {f}"
        )

    _ok(
        "router does NOT perform direct DB persistence "
        "(no SessionLocal, no session.*, no save_roadmap_for_user)"
    )


# ---------------------------------------------------------------------------
# 21. The router does NOT log API keys, JWTs, passwords, provider raw
#     responses, or unnecessary personal info
# ---------------------------------------------------------------------------

def t21_no_sensitive_logging() -> None:
    from app.modules.roadmap import router as router_module

    src = inspect.getsource(router_module)
    # The router may use logger for safe operational messages, but
    # must NOT log sensitive data. We check that no logger call
    # includes sensitive substrings.
    forbidden_substrings = [
        "api_key",
        "apikey",
        "jwt",
        "token",
        "password",
        "secret",
        "raw_response",
        "raw_ai",
        "provider_response",
    ]
    for line in src.splitlines():
        if "logger." not in line and "logging." not in line:
            continue
        for f in forbidden_substrings:
            assert f not in line.lower(), (
                f"router must NOT log sensitive data: {line!r}"
            )

    _ok(
        "router does NOT log API keys, JWTs, passwords, "
        "provider raw responses, or personal info"
    )


# ---------------------------------------------------------------------------
# 22. The router does NOT expose raw provider exception messages or
#     SQLAlchemy tracebacks/details
# ---------------------------------------------------------------------------

def t22_no_raw_error_leakage() -> None:
    from app.modules.roadmap import router as router_module

    src = inspect.getsource(router_module)
    # The router must not catch and re-raise raw exceptions with
    # their original messages.
    forbidden = [
        "except SQLAlchemyError",
        "except OperationalError",
        "except IntegrityError",
        "except ProviderError",
        "traceback.print_exc",
        "traceback.format_exc",
    ]
    for f in forbidden:
        assert f not in src, f"forbidden error handling pattern: {f}"

    # The router must not import SQLAlchemy error types.
    assert "from sqlalchemy.exc" not in src, (
        "router must NOT import SQLAlchemy error types"
    )
    assert "import sqlalchemy.exc" not in src, (
        "router must NOT import SQLAlchemy error types"
    )

    _ok(
        "router does NOT expose raw provider exceptions or "
        "SQLAlchemy tracebacks/details"
    )


# ---------------------------------------------------------------------------
# 23. The router does NOT implement onboarding completion triggers
# ---------------------------------------------------------------------------

def t23_no_onboarding_triggers() -> None:
    from app.modules.roadmap import router as router_module

    src = inspect.getsource(router_module)
    forbidden = [
        "onboarding_complete",
        "complete_onboarding",
        "start_onboarding",
        "advance_onboarding",
        "onboarding.service",
        "onboarding.router",
    ]
    for f in forbidden:
        assert f not in src, (
            f"router must NOT implement onboarding triggers: {f}"
        )

    _ok("router does NOT implement onboarding completion triggers")


# ---------------------------------------------------------------------------
# 24. The router does NOT implement background jobs
# ---------------------------------------------------------------------------

def t24_no_background_jobs() -> None:
    from app.modules.roadmap import router as router_module

    src = inspect.getsource(router_module)
    forbidden = [
        "celery",
        "Celery",
        "redis",
        "Redis",
        "BackgroundTasks",
        "add_task",
    ]
    for f in forbidden:
        assert f not in src, (
            f"router must NOT implement background jobs: {f}"
        )

    _ok(
        "router does NOT implement background jobs "
        "(no Celery, no Redis, no BackgroundTasks)"
    )


# ---------------------------------------------------------------------------
# 25. Existing modules still import
# ---------------------------------------------------------------------------

def t25_existing_modules_import() -> None:
    # Auth
    from app.modules.auth import models as auth_models  # noqa: F401
    from app.modules.auth import service as auth_service  # noqa: F401
    from app.modules.auth import router as auth_router  # noqa: F401

    # Users
    from app.modules.users import models as users_models  # noqa: F401
    from app.modules.users import service as users_service  # noqa: F401
    from app.modules.users import router as users_router  # noqa: F401

    # AI
    from app.modules.ai import providers  # noqa: F401
    from app.modules.ai import service as ai_service  # noqa: F401
    from app.modules.ai import nova  # noqa: F401

    # Onboarding
    from app.modules.onboarding import models as onboarding_models  # noqa: F401
    from app.modules.onboarding import service as onboarding_service  # noqa: F401
    from app.modules.onboarding import router as onboarding_router  # noqa: F401

    # Roadmap (existing + new)
    from app.modules.roadmap import service as roadmap_service  # noqa: F401
    from app.modules.roadmap import persistence as roadmap_persistence  # noqa: F401
    from app.modules.roadmap import schemas as roadmap_schemas  # noqa: F401
    from app.modules.roadmap import models as roadmap_models  # noqa: F401
    from app.modules.roadmap import integration as roadmap_integration  # noqa: F401
    from app.modules.roadmap import router as roadmap_router  # noqa: F401

    _ok(
        "auth, users, ai, onboarding, roadmap (service, persistence, "
        "schemas, models, integration, router) all import successfully"
    )


# ---------------------------------------------------------------------------
# 26. Phase 2.4.1 generate_roadmap() signature and behavior unchanged
# ---------------------------------------------------------------------------

def t26_phase241_service_intact() -> None:
    from app.modules.roadmap.service import (
        RoadmapError,
        RoadmapProviderError,
        RoadmapValidationError,
        generate_roadmap,
    )

    sig = inspect.signature(generate_roadmap)
    params = list(sig.parameters.keys())
    assert params == ["user"], f"generate_roadmap signature changed: {params}"

    assert issubclass(RoadmapValidationError, RoadmapError)
    assert issubclass(RoadmapProviderError, RoadmapError)

    _ok("Phase 2.4.1 generate_roadmap(user) signature and errors intact")


# ---------------------------------------------------------------------------
# 27. Phase 2.4.2 Part 2 save_roadmap_for_user() and
#     get_roadmap_for_user() signatures unchanged
# ---------------------------------------------------------------------------

def t27_phase242_part2_intact() -> None:
    from app.modules.roadmap.persistence import (
        RoadmapPersistenceError,
        get_roadmap_for_user,
        save_roadmap_for_user,
    )

    sig_save = inspect.signature(save_roadmap_for_user)
    params_save = list(sig_save.parameters.keys())
    assert params_save[0] == "user", (
        f"save_roadmap_for_user first param is {params_save[0]}, "
        f"expected 'user'"
    )

    sig_get = inspect.signature(get_roadmap_for_user)
    params_get = list(sig_get.parameters.keys())
    assert params_get[0] == "user", (
        f"get_roadmap_for_user first param is {params_get[0]}, "
        f"expected 'user'"
    )

    assert issubclass(RoadmapPersistenceError, Exception)

    _ok(
        "Phase 2.4.2 Part 2 save_roadmap_for_user(user, ...) and "
        "get_roadmap_for_user(user) signatures intact"
    )


# ---------------------------------------------------------------------------
# 28. Phase 2.4.2 Part 3 generate_and_persist_roadmap_for_user()
#     signature unchanged
# ---------------------------------------------------------------------------

def t28_phase242_part3_intact() -> None:
    from app.modules.roadmap.integration import (
        generate_and_persist_roadmap_for_user,
    )

    sig = inspect.signature(generate_and_persist_roadmap_for_user)
    params = list(sig.parameters.keys())
    assert params == ["user"], (
        f"generate_and_persist_roadmap_for_user signature changed: "
        f"{params}, expected ['user']"
    )

    _ok(
        "Phase 2.4.2 Part 3 generate_and_persist_roadmap_for_user(user) "
        "signature intact"
    )


# ---------------------------------------------------------------------------
# 29. Roadmap model supports 1:N versioning (Phase 2.8)
# ---------------------------------------------------------------------------

def t29_roadmap_model_versioning() -> None:
    from sqlalchemy.dialects.postgresql import JSONB

    from app.modules.roadmap.models import Roadmap, RoadmapPhase

    user_id_col = Roadmap.__table__.columns["user_id"]
    # Phase 2.8: user_id is NOT unique (1:N for versioning).
    assert user_id_col.unique in (False, None), (
        "user_id must NOT be UNIQUE (Phase 2.8: 1:N versioning)"
    )
    assert user_id_col.nullable is False, "user_id must remain NOT NULL"
    assert user_id_col.index is True, "user_id must remain INDEXED"

    # Phase 2.8: 2 FKs (user_id -> users, parent_version_id -> roadmaps self-ref).
    fk_cols = list(Roadmap.__table__.foreign_keys)
    assert len(fk_cols) == 2, (
        f"expected 2 FKs (user_id + parent_version_id), got {len(fk_cols)}"
    )
    fk_targets = {fk.column.table.name for fk in fk_cols}
    assert "users" in fk_targets, "user_id FK must target users table"
    assert "roadmaps" in fk_targets, (
        "parent_version_id FK must target roadmaps table (self-ref)"
    )
    user_fk = next(fk for fk in fk_cols if fk.column.table.name == "users")
    assert user_fk.ondelete == "CASCADE", "user_id FK must be CASCADE"

    # JSONB column still present
    assert isinstance(Roadmap.__table__.columns["phases_data"].type, JSONB)

    # Phase 2.8: versioning columns present
    assert "version_number" in Roadmap.__table__.columns
    assert "is_active" in Roadmap.__table__.columns
    assert "source" in Roadmap.__table__.columns
    assert "parent_version_id" in Roadmap.__table__.columns
    assert "modification_request" in Roadmap.__table__.columns
    assert "change_explanation" in Roadmap.__table__.columns

    # RoadmapPhase FK still CASCADE
    phase_fks = list(RoadmapPhase.__table__.foreign_keys)
    pfk = next(iter(phase_fks))
    assert pfk.ondelete == "CASCADE"

    _ok(
        "Roadmap model supports 1:N versioning "
        "(2 FKs, JSONB, versioning columns, CASCADE)"
    )


# ---------------------------------------------------------------------------
# 30. Roadmap response schemas are exported from the roadmap package
# ---------------------------------------------------------------------------

def t30_response_schemas_exported() -> None:
    from app.modules import roadmap

    for name in (
        "RoadmapPhaseResponse",
        "RoadmapResponse",
        "RoadmapGenerateResponse",
    ):
        assert hasattr(roadmap, name), (
            f"app.modules.roadmap must export {name}"
        )
        assert name in roadmap.__all__, (
            f"app.modules.roadmap.__all__ must include {name}"
        )

    # The package must also still export the existing public API.
    for name in (
        "Roadmap",
        "RoadmapPhase",
        "RoadmapGenerationResult",
        "generate_roadmap",
        "save_roadmap_for_user",
        "get_roadmap_for_user",
        "generate_and_persist_roadmap_for_user",
        "RoadmapError",
        "RoadmapValidationError",
        "RoadmapProviderError",
        "RoadmapPersistenceError",
    ):
        assert hasattr(roadmap, name), f"app.modules.roadmap missing: {name}"
        assert name in roadmap.__all__, (
            f"app.modules.roadmap.__all__ missing: {name}"
        )

    _ok(
        "response schemas exported from app.modules.roadmap; "
        "existing public API preserved"
    )


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

def main() -> int:
    print("=" * 70)
    print("Phase 2.5 — Roadmap API / Application Boundary Verification")
    print("=" * 70)

    check("1. Import router module", t1_import_router)
    check("2. Router registered in API v1", t2_router_registered_in_api_v1)
    check("3. Routes registered", t3_routes_registered)
    check("4. Endpoints require auth", t4_endpoints_require_auth)
    check("5. POST delegates to integration", t5_post_delegates_to_integration)
    check("6. GET delegates to persistence", t6_get_delegates_to_persistence)
    check("7. POST success returns 201", t7_post_success_returns_201)
    check("8. GET success returns 200", t8_get_success_returns_200)
    check("9. GET returns 404 when missing", t9_get_returns_404_when_missing)
    check(
        "10. POST validation error returns 422",
        t10_post_validation_error_returns_422,
    )
    check(
        "11. POST provider error returns 503",
        t11_post_provider_error_returns_503,
    )
    check(
        "12. POST persistence error returns 503",
        t12_post_persistence_error_returns_503,
    )
    check(
        "13. GET persistence error returns 503",
        t13_get_persistence_error_returns_503,
    )
    check("14. No token returns 401", t14_no_token_returns_401)
    check("15. Invalid token returns 401", t15_invalid_token_returns_401)
    check("16. No client user_id", t16_no_client_user_id)
    check("17. Response schema is safe", t17_response_schema_is_safe)
    check(
        "18. 1:N versioning via router",
        t18_one_to_n_versioning_via_router,
    )
    check("19. No direct AI calls", t19_no_direct_ai_calls)
    check("20. No direct DB persistence", t20_no_direct_db_persistence)
    check("21. No sensitive logging", t21_no_sensitive_logging)
    check("22. No raw error leakage", t22_no_raw_error_leakage)
    check("23. No onboarding triggers", t23_no_onboarding_triggers)
    check("24. No background jobs", t24_no_background_jobs)
    check("25. Existing modules import", t25_existing_modules_import)
    check("26. Phase 2.4.1 service intact", t26_phase241_service_intact)
    check("27. Phase 2.4.2 Part 2 intact", t27_phase242_part2_intact)
    check("28. Phase 2.4.2 Part 3 intact", t28_phase242_part3_intact)
    check("29. Roadmap model versioning", t29_roadmap_model_versioning)
    check("30. Response schemas exported", t30_response_schemas_exported)

    print("=" * 70)
    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print(f"Result: {passed}/{total} checks passed")
    print("=" * 70)

    if passed != total:
        print("\nFailures:")
        for name, ok, err in results:
            if not ok:
                print(f"  - {name}: {err}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
