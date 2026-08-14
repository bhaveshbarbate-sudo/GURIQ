"""
Phase 2.6 — Onboarding Completion -> Roadmap Generation Integration
--------------------------------------------------------------------
Verifies the application-layer integration between onboarding completion
and roadmap generation:

  1. Integration module imports successfully.
  2. OnboardingIncompleteError is a subclass of OnboardingError.
  3. complete_onboarding_and_generate_roadmap exists with correct signature.
  4. Integration module does NOT call AI provider directly.
  5. Integration module does NOT perform direct DB persistence.
  6. Integration module does NOT duplicate roadmap generation/persistence
     logic (delegates to existing helpers).
  7. Integration module re-raises existing domain errors unchanged.
  8. POST /onboarding/complete delegates to integration helper.
  9. POST /onboarding/complete returns 200 on success with
     OnboardingStateResponse.
 10. POST /onboarding/complete returns 401 without Bearer token.
 11. POST /onboarding/complete returns 401 with invalid Bearer token.
 12. POST /onboarding/complete returns 422 on RoadmapValidationError.
 13. POST /onboarding/complete returns 503 on RoadmapProviderError.
 14. POST /onboarding/complete returns 503 on RoadmapPersistenceError.
 15. POST /onboarding/complete returns 503 on OnboardingPersistenceError.
 16. POST /onboarding/complete preserves 1:N User -> Roadmap versioning
     (Phase 2.8: non-destructive versioning).
 17. POST /onboarding/complete is idempotent (re-completing returns same
     state, no duplicate active roadmap).
 18. POST /onboarding/complete does NOT expose user_id, internal DB ids,
     secrets, or provider metadata.
 19. POST /onboarding/complete does NOT log sensitive info.
 20. POST /onboarding/complete does NOT implement background jobs.
 21. Existing modules (auth, users, ai, onboarding, roadmap) still import.
 22. Phase 2.5 router signatures unchanged.
 23. Phase 2.4.1/2.4.2 signatures unchanged.
 24. Onboarding __init__.py exports new integration symbols.

This script does NOT make real Groq calls. It uses an in-memory
SQLite engine and monkeypatches the integration helper to exercise
the router end-to-end (success, validation error, provider error,
persistence error, auth failure).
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
    onboarding router mounted. Returns (app, TestSession, engine).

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
    from app.modules.onboarding import router as onboarding_router
    from app.modules.roadmap import persistence

    # Use StaticPool so all connections share the same in-memory database.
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
    app.include_router(onboarding_router.router, prefix="/onboarding")
    return app, TestSession, engine


def _create_user(TestSession, email: str = "phase26_test@example.com") -> int:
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


def _make_fake_state(user: Any) -> Any:
    """
    Build a fake OnboardingState ORM object for monkeypatched tests.

    The state has status=completed and all required datetime fields
    populated so that OnboardingStateResponse can be constructed
    without Pydantic validation errors.
    """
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
# 1. Integration module imports successfully
# ---------------------------------------------------------------------------

def t1_import_integration() -> None:
    from app.modules.onboarding import integration  # noqa: F401
    _ok("imported app.modules.onboarding.integration")


# ---------------------------------------------------------------------------
# 2. OnboardingIncompleteError is a subclass of OnboardingError
# ---------------------------------------------------------------------------

def t2_onboarding_incomplete_error_subclass() -> None:
    from app.modules.onboarding.integration import OnboardingIncompleteError
    from app.modules.onboarding.service import OnboardingError

    assert issubclass(OnboardingIncompleteError, OnboardingError), (
        "OnboardingIncompleteError must be a subclass of OnboardingError"
    )
    _ok(
        "OnboardingIncompleteError is a subclass of OnboardingError"
    )


# ---------------------------------------------------------------------------
# 3. complete_onboarding_and_generate_roadmap exists with correct signature
# ---------------------------------------------------------------------------

def t3_integration_function_signature() -> None:
    from app.modules.onboarding.integration import (
        complete_onboarding_and_generate_roadmap,
    )

    sig = inspect.signature(complete_onboarding_and_generate_roadmap)
    params = list(sig.parameters.keys())
    assert params == ["user"], (
        f"complete_onboarding_and_generate_roadmap signature changed: "
        f"{params}, expected ['user']"
    )

    # The function must NOT accept user_id, email, or any client-owned
    # ownership identifier.
    for forbidden in ("user_id", "userId", "uid", "email", "owner_id"):
        assert forbidden not in params, (
            f"integration must NOT accept {forbidden} as a parameter"
        )

    _ok(
        "complete_onboarding_and_generate_roadmap(user) signature is correct; "
        "no client-owned ownership identifier accepted"
    )


# ---------------------------------------------------------------------------
# 4. Integration module does NOT call AI provider directly
# ---------------------------------------------------------------------------

def t4_integration_no_direct_ai_calls() -> None:
    import re

    from app.modules.onboarding import integration as integration_module

    src = inspect.getsource(integration_module)
    forbidden = [
        "import litellm",
        "from litellm",
        "providers.complete",
        "providers._litellm_complete",
        "providers._mock_complete",
        "service.generate_roadmap",
    ]
    for f in forbidden:
        assert f not in src, (
            f"integration must NOT call AI provider directly: {f}"
        )

    # Use a regex with a negative lookbehind to ensure we don't match
    # `generate_and_persist_roadmap_for_user(` (which is the legitimate
    # delegation to the roadmap integration helper).
    pattern = r"(?<!_persist_roadmap_for_user\()(?<![a-z_])generate_roadmap\("
    matches = re.findall(pattern, src)
    assert not matches, (
        f"integration must NOT call AI provider directly: "
        f"generate_roadmap( found in source"
    )

    _ok(
        "integration module does NOT call AI provider directly "
        "(no litellm, no providers.complete, no generate_roadmap)"
    )


# ---------------------------------------------------------------------------
# 5. Integration module does NOT perform direct DB persistence
# ---------------------------------------------------------------------------

def t5_integration_no_direct_db_persistence() -> None:
    from app.modules.onboarding import integration as integration_module

    src = inspect.getsource(integration_module)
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
            f"integration must NOT perform direct DB operations: {f}"
        )

    _ok(
        "integration module does NOT perform direct DB persistence "
        "(no SessionLocal, no session.*, no save_roadmap_for_user)"
    )


# ---------------------------------------------------------------------------
# 6. Integration module does NOT duplicate roadmap generation/persistence
#    logic (delegates to existing helpers)
# ---------------------------------------------------------------------------

def t6_integration_delegates_to_existing_helpers() -> None:
    from app.modules.onboarding import integration as integration_module

    src = inspect.getsource(integration_module)
    # The integration must call the existing roadmap integration helper.
    assert "generate_and_persist_roadmap_for_user(" in src, (
        "integration must call generate_and_persist_roadmap_for_user"
    )
    # The integration must call the existing onboarding service helper.
    assert "complete_onboarding(" in src, (
        "integration must call complete_onboarding"
    )

    _ok(
        "integration delegates to existing helpers "
        "(complete_onboarding + generate_and_persist_roadmap_for_user); "
        "no duplication"
    )


# ---------------------------------------------------------------------------
# 7. Integration module re-raises existing domain errors unchanged
# ---------------------------------------------------------------------------

def t7_integration_reraises_domain_errors() -> None:
    from app.modules.onboarding import integration as integration_module

    src = inspect.getsource(integration_module)
    # The integration must NOT catch and swallow domain errors.
    # It should let them propagate naturally (no try/except wrapping
    # that re-raises as a different type).
    forbidden = [
        "except RoadmapValidationError",
        "except RoadmapProviderError",
        "except RoadmapPersistenceError",
        "except OnboardingPersistenceError",
    ]
    for f in forbidden:
        assert f not in src, (
            f"integration must NOT catch and re-wrap domain errors: {f}"
        )

    # The integration must NOT import SQLAlchemy error types.
    assert "from sqlalchemy.exc" not in src, (
        "integration must NOT import SQLAlchemy error types"
    )
    assert "import sqlalchemy.exc" not in src, (
        "integration must NOT import SQLAlchemy error types"
    )

    _ok(
        "integration re-raises existing domain errors unchanged "
        "(no try/except wrapping, no SQLAlchemy imports)"
    )


# ---------------------------------------------------------------------------
# 8. POST /onboarding/complete delegates to integration helper
# ---------------------------------------------------------------------------

def t8_router_delegates_to_integration() -> None:
    import re

    from app.modules.onboarding import router as router_module

    src = inspect.getsource(router_module)
    # The router must call the integration helper.
    assert "complete_onboarding_and_generate_roadmap(" in src, (
        "POST /onboarding/complete must call "
        "complete_onboarding_and_generate_roadmap"
    )

    # The router must NOT call the AI provider directly.
    forbidden = [
        "import litellm",
        "from litellm",
        "providers.complete",
        "providers._litellm_complete",
        "providers._mock_complete",
    ]
    for f in forbidden:
        assert f not in src, (
            f"router must NOT call AI provider directly: {f}"
        )

    # Use a regex with a negative lookbehind to ensure we don't match
    # `generate_and_persist_roadmap_for_user(` (which is the legitimate
    # delegation to the roadmap integration helper).
    pattern = r"(?<!_persist_roadmap_for_user\()(?<![a-z_])generate_roadmap\("
    matches = re.findall(pattern, src)
    assert not matches, (
        f"router must NOT call AI provider directly: "
        f"generate_roadmap( found in source"
    )

    _ok(
        "POST /onboarding/complete delegates to "
        "complete_onboarding_and_generate_roadmap; no direct AI/provider calls"
    )


# ---------------------------------------------------------------------------
# 9. POST /onboarding/complete returns 200 on success with
#    OnboardingStateResponse
# ---------------------------------------------------------------------------

def t9_complete_success_returns_200() -> None:
    from fastapi.testclient import TestClient

    from app.modules.onboarding import router as router_module
    from app.modules.roadmap import persistence

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession)

    # Monkeypatch the integration helper to return a valid roadmap.
    result = _make_valid_roadmap()

    def _fake_complete_and_generate(user: Any) -> Any:
        # Actually persist via the real persistence layer so the
        # roadmap is created in the DB.
        roadmap = persistence.save_roadmap_for_user(user, result)
        # Return a tuple-like (state, roadmap) — the router only uses state.
        state = _make_fake_state(user)
        return state, roadmap

    # Patch the router's local reference.
    router_module.complete_onboarding_and_generate_roadmap = (  # type: ignore[assignment]
        _fake_complete_and_generate
    )

    try:
        client = TestClient(app)
        resp = client.post(
            "/onboarding/complete", headers=_make_auth_header(user_id)
        )

        assert resp.status_code == 200, (
            f"expected 200, got {resp.status_code}: {resp.text}"
        )
        body = resp.json()
        # OnboardingStateResponse fields.
        assert "status" in body, "response must contain 'status'"
        assert body["status"] == "completed", (
            f"expected status=completed, got {body['status']}"
        )
        assert "current_stage" in body
        assert "conversation_id" in body
        assert "started_at" in body
        assert "completed_at" in body
        assert "updated_at" in body
        # Safe fields only — no user_id, no id, no roadmap fields.
        assert "user_id" not in body
        assert "id" not in body
        assert "roadmap" not in body
        assert "phases" not in body
    finally:
        from app.modules.onboarding.integration import (
            complete_onboarding_and_generate_roadmap as _real,
        )
        router_module.complete_onboarding_and_generate_roadmap = _real  # type: ignore[assignment]

    _ok(
        "POST /onboarding/complete returns 200 with OnboardingStateResponse "
        "(safe fields only, no roadmap in response)"
    )


# ---------------------------------------------------------------------------
# 10. POST /onboarding/complete returns 401 without Bearer token
# ---------------------------------------------------------------------------

def t10_no_token_returns_401() -> None:
    from fastapi.testclient import TestClient

    app, TestSession, _ = _build_test_app()
    client = TestClient(app)

    resp = client.post("/onboarding/complete")
    assert resp.status_code == 401, (
        f"expected 401, got {resp.status_code}: {resp.text}"
    )

    _ok("POST /onboarding/complete returns 401 without Bearer token")


# ---------------------------------------------------------------------------
# 11. POST /onboarding/complete returns 401 with invalid Bearer token
# ---------------------------------------------------------------------------

def t11_invalid_token_returns_401() -> None:
    from fastapi.testclient import TestClient

    app, TestSession, _ = _build_test_app()
    client = TestClient(app)

    bad_headers = {"Authorization": "Bearer not-a-real-jwt"}
    resp = client.post("/onboarding/complete", headers=bad_headers)
    assert resp.status_code == 401, (
        f"expected 401, got {resp.status_code}: {resp.text}"
    )

    _ok("POST /onboarding/complete returns 401 with invalid Bearer token")


# ---------------------------------------------------------------------------
# 12. POST /onboarding/complete returns 422 on RoadmapValidationError
# ---------------------------------------------------------------------------

def t12_validation_error_returns_422() -> None:
    from fastapi.testclient import TestClient

    from app.modules.onboarding import router as router_module
    from app.modules.roadmap.service import RoadmapValidationError

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession)

    def _fake_complete_and_generate(user: Any) -> Any:
        raise RoadmapValidationError("AI output failed validation.")

    # Patch the router's local reference.
    router_module.complete_onboarding_and_generate_roadmap = (  # type: ignore[assignment]
        _fake_complete_and_generate
    )

    try:
        client = TestClient(app)
        resp = client.post(
            "/onboarding/complete", headers=_make_auth_header(user_id)
        )
        assert resp.status_code == 422, (
            f"expected 422, got {resp.status_code}: {resp.text}"
        )
        body = resp.json()
        assert "detail" in body
    finally:
        from app.modules.onboarding.integration import (
            complete_onboarding_and_generate_roadmap as _real,
        )
        router_module.complete_onboarding_and_generate_roadmap = _real  # type: ignore[assignment]

    _ok(
        "POST /onboarding/complete returns 422 on RoadmapValidationError"
    )


# ---------------------------------------------------------------------------
# 13. POST /onboarding/complete returns 503 on RoadmapProviderError
# ---------------------------------------------------------------------------

def t13_provider_error_returns_503() -> None:
    from fastapi.testclient import TestClient

    from app.modules.onboarding import router as router_module
    from app.modules.roadmap.service import RoadmapProviderError

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession)

    def _fake_complete_and_generate(user: Any) -> Any:
        raise RoadmapProviderError("AI provider is unavailable.")

    # Patch the router's local reference.
    router_module.complete_onboarding_and_generate_roadmap = (  # type: ignore[assignment]
        _fake_complete_and_generate
    )

    try:
        client = TestClient(app)
        resp = client.post(
            "/onboarding/complete", headers=_make_auth_header(user_id)
        )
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
        from app.modules.onboarding.integration import (
            complete_onboarding_and_generate_roadmap as _real,
        )
        router_module.complete_onboarding_and_generate_roadmap = _real  # type: ignore[assignment]

    _ok(
        "POST /onboarding/complete returns 503 on RoadmapProviderError "
        "(raw message not leaked)"
    )


# ---------------------------------------------------------------------------
# 14. POST /onboarding/complete returns 503 on RoadmapPersistenceError
# ---------------------------------------------------------------------------

def t14_persistence_error_returns_503() -> None:
    from fastapi.testclient import TestClient

    from app.modules.onboarding import router as router_module
    from app.modules.roadmap.persistence import RoadmapPersistenceError

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession)

    def _fake_complete_and_generate(user: Any) -> Any:
        raise RoadmapPersistenceError("Failed to persist roadmap.")

    # Patch the router's local reference.
    router_module.complete_onboarding_and_generate_roadmap = (  # type: ignore[assignment]
        _fake_complete_and_generate
    )

    try:
        client = TestClient(app)
        resp = client.post(
            "/onboarding/complete", headers=_make_auth_header(user_id)
        )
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
        from app.modules.onboarding.integration import (
            complete_onboarding_and_generate_roadmap as _real,
        )
        router_module.complete_onboarding_and_generate_roadmap = _real  # type: ignore[assignment]

    _ok(
        "POST /onboarding/complete returns 503 on RoadmapPersistenceError "
        "(raw message not leaked)"
    )


# ---------------------------------------------------------------------------
# 15. POST /onboarding/complete returns 503 on OnboardingPersistenceError
# ---------------------------------------------------------------------------

def t15_onboarding_persistence_error_returns_503() -> None:
    from fastapi.testclient import TestClient

    from app.modules.onboarding import router as router_module
    from app.modules.onboarding.service import OnboardingPersistenceError

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession)

    def _fake_complete_and_generate(user: Any) -> Any:
        raise OnboardingPersistenceError("Failed to persist onboarding.")

    # Patch the router's local reference.
    router_module.complete_onboarding_and_generate_roadmap = (  # type: ignore[assignment]
        _fake_complete_and_generate
    )

    try:
        client = TestClient(app)
        resp = client.post(
            "/onboarding/complete", headers=_make_auth_header(user_id)
        )
        assert resp.status_code == 503, (
            f"expected 503, got {resp.status_code}: {resp.text}"
        )
        body = resp.json()
        assert "detail" in body
        # The detail must NOT leak the raw persistence error message.
        assert "Failed to persist onboarding" not in body["detail"], (
            "raw persistence error message must NOT be leaked"
        )
    finally:
        from app.modules.onboarding.integration import (
            complete_onboarding_and_generate_roadmap as _real,
        )
        router_module.complete_onboarding_and_generate_roadmap = _real  # type: ignore[assignment]

    _ok(
        "POST /onboarding/complete returns 503 on OnboardingPersistenceError "
        "(raw message not leaked)"
    )


# ---------------------------------------------------------------------------
# 16. POST /onboarding/complete preserves 1:N User -> Roadmap versioning
#     (Phase 2.8: non-destructive versioning)
# ---------------------------------------------------------------------------

def t16_one_to_n_versioning_via_complete() -> None:
    from fastapi.testclient import TestClient

    from app.modules.onboarding import router as router_module
    from app.modules.roadmap import persistence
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

    def _fake_complete_and_generate_1(user: Any) -> Any:
        roadmap = persistence.save_roadmap_for_user(user, result1)
        state = _make_fake_state(user)
        return state, roadmap

    # Patch the router's local reference.
    router_module.complete_onboarding_and_generate_roadmap = (  # type: ignore[assignment]
        _fake_complete_and_generate_1
    )

    try:
        client = TestClient(app)
        first_resp = client.post(
            "/onboarding/complete", headers=_make_auth_header(user_id)
        )
        assert first_resp.status_code == 200, (
            f"first POST failed: {first_resp.status_code}: {first_resp.text}"
        )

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

        def _fake_complete_and_generate_2(user: Any) -> Any:
            roadmap = persistence.save_roadmap_for_user(user, result2)
            state = _make_fake_state(user)
            return state, roadmap

        # Patch the router's local reference again.
        router_module.complete_onboarding_and_generate_roadmap = (  # type: ignore[assignment]
            _fake_complete_and_generate_2
        )

        second_resp = client.post(
            "/onboarding/complete", headers=_make_auth_header(user_id)
        )
        assert second_resp.status_code == 200, (
            f"second POST failed: {second_resp.status_code}: {second_resp.text}"
        )

        # Phase 2.8: verify there are exactly TWO roadmap rows for this user
        # (non-destructive versioning preserves history).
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
        from app.modules.onboarding.integration import (
            complete_onboarding_and_generate_roadmap as _real,
        )
        router_module.complete_onboarding_and_generate_roadmap = _real  # type: ignore[assignment]

    _ok(
        "1:N User -> Roadmap versioning preserved via "
        "POST /onboarding/complete; second POST creates new version, "
        "old version preserved with is_active=False"
    )


# ---------------------------------------------------------------------------
# 17. POST /onboarding/complete is idempotent
#     (re-completing returns same state, no duplicate active roadmap)
# ---------------------------------------------------------------------------

def t17_complete_is_idempotent() -> None:
    from fastapi.testclient import TestClient

    from app.modules.onboarding import router as router_module
    from app.modules.roadmap import persistence
    from app.modules.roadmap.models import Roadmap

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession)

    result = _make_valid_roadmap()
    call_count = {"n": 0}

    def _fake_complete_and_generate(user: Any) -> Any:
        call_count["n"] += 1
        roadmap = persistence.save_roadmap_for_user(user, result)
        state = _make_fake_state(user)
        return state, roadmap

    # Patch the router's local reference.
    router_module.complete_onboarding_and_generate_roadmap = (  # type: ignore[assignment]
        _fake_complete_and_generate
    )

    try:
        client = TestClient(app)
        # First call.
        first_resp = client.post(
            "/onboarding/complete", headers=_make_auth_header(user_id)
        )
        assert first_resp.status_code == 200, (
            f"first POST failed: {first_resp.status_code}: {first_resp.text}"
        )
        first_body = first_resp.json()
        assert first_body["status"] == "completed"

        # Second call (re-completing).
        second_resp = client.post(
            "/onboarding/complete", headers=_make_auth_header(user_id)
        )
        assert second_resp.status_code == 200, (
            f"second POST failed: {second_resp.status_code}: {second_resp.text}"
        )
        second_body = second_resp.json()
        assert second_body["status"] == "completed"

        # Phase 2.8: The integration helper was called twice (the router
        # delegates to it on every request), but the persistence layer
        # creates a new version each time. There should be exactly ONE
        # ACTIVE roadmap row (the latest version), with the old version
        # preserved with is_active=False.
        session = TestSession()
        try:
            active_count = (
                session.query(Roadmap)
                .filter(Roadmap.user_id == user_id, Roadmap.is_active.is_(True))
                .count()
            )
            assert active_count == 1, (
                f"expected exactly 1 active roadmap for user {user_id} "
                f"after re-completing, got {active_count}"
            )
        finally:
            session.close()
    finally:
        from app.modules.onboarding.integration import (
            complete_onboarding_and_generate_roadmap as _real,
        )
        router_module.complete_onboarding_and_generate_roadmap = _real  # type: ignore[assignment]

    _ok(
        "POST /onboarding/complete is idempotent; "
        "re-completing returns same state, exactly 1 active roadmap"
    )


# ---------------------------------------------------------------------------
# 18. POST /onboarding/complete does NOT expose user_id, internal DB ids,
#     secrets, or provider metadata
# ---------------------------------------------------------------------------

def t18_response_schema_is_safe() -> None:
    from app.modules.onboarding.schemas import OnboardingStateResponse

    fields = set(OnboardingStateResponse.model_fields.keys())
    forbidden = {
        "user_id",
        "id",
        "password",
        "password_hash",
        "jwt",
        "token",
        "secret",
        "api_key",
        "apikey",
        "provider",
        "model",
        "raw_response",
        "phases_data",
        "roadmap",
    }
    leaked = fields & forbidden
    assert not leaked, (
        f"OnboardingStateResponse leaks forbidden fields: {leaked}"
    )

    _ok(
        "OnboardingStateResponse NEVER exposes user_id, id, password, "
        "JWTs, secrets, provider metadata, or roadmap fields"
    )


# ---------------------------------------------------------------------------
# 19. POST /onboarding/complete does NOT log sensitive info
# ---------------------------------------------------------------------------

def t19_no_sensitive_logging() -> None:
    from app.modules.onboarding import router as router_module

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
# 20. POST /onboarding/complete does NOT implement background jobs
# ---------------------------------------------------------------------------

def t20_no_background_jobs() -> None:
    from app.modules.onboarding import router as router_module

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
# 21. Existing modules still import
# ---------------------------------------------------------------------------

def t21_existing_modules_import() -> None:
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

    # Onboarding (existing + new)
    from app.modules.onboarding import models as onboarding_models  # noqa: F401
    from app.modules.onboarding import service as onboarding_service  # noqa: F401
    from app.modules.onboarding import schemas as onboarding_schemas  # noqa: F401
    from app.modules.onboarding import integration as onboarding_integration  # noqa: F401
    from app.modules.onboarding import router as onboarding_router  # noqa: F401

    # Roadmap
    from app.modules.roadmap import service as roadmap_service  # noqa: F401
    from app.modules.roadmap import persistence as roadmap_persistence  # noqa: F401
    from app.modules.roadmap import schemas as roadmap_schemas  # noqa: F401
    from app.modules.roadmap import models as roadmap_models  # noqa: F401
    from app.modules.roadmap import integration as roadmap_integration  # noqa: F401
    from app.modules.roadmap import router as roadmap_router  # noqa: F401

    _ok(
        "auth, users, ai, onboarding (service, schemas, integration, "
        "router), roadmap (service, persistence, schemas, models, "
        "integration, router) all import successfully"
    )


# ---------------------------------------------------------------------------
# 22. Phase 2.5 router signatures unchanged
# ---------------------------------------------------------------------------

def t22_phase25_router_intact() -> None:
    from app.modules.roadmap import router as roadmap_router

    # The roadmap module exports `router` (the APIRouter), not `routes`.
    paths_methods = []
    for r in roadmap_router.router.routes:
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

    _ok(
        "Phase 2.5 router signatures unchanged "
        "(POST /roadmap and GET /roadmap still registered)"
    )


# ---------------------------------------------------------------------------
# 23. Phase 2.4.1/2.4.2 signatures unchanged
# ---------------------------------------------------------------------------

def t23_phase241_242_signatures_intact() -> None:
    # Phase 2.4.1: generate_roadmap(user)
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

    # Phase 2.4.2 Part 2: save_roadmap_for_user(user, ...), get_roadmap_for_user(user)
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

    # Phase 2.4.2 Part 3: generate_and_persist_roadmap_for_user(user)
    from app.modules.roadmap.integration import (
        generate_and_persist_roadmap_for_user,
    )

    sig_int = inspect.signature(generate_and_persist_roadmap_for_user)
    params_int = list(sig_int.parameters.keys())
    assert params_int == ["user"], (
        f"generate_and_persist_roadmap_for_user signature changed: "
        f"{params_int}, expected ['user']"
    )

    _ok(
        "Phase 2.4.1/2.4.2 signatures unchanged "
        "(generate_roadmap, save_roadmap_for_user, get_roadmap_for_user, "
        "generate_and_persist_roadmap_for_user)"
    )


# ---------------------------------------------------------------------------
# 24. Onboarding __init__.py exports new integration symbols
# ---------------------------------------------------------------------------

def t24_onboarding_init_exports_integration() -> None:
    from app.modules import onboarding

    for name in (
        "OnboardingIncompleteError",
        "complete_onboarding_and_generate_roadmap",
    ):
        assert hasattr(onboarding, name), (
            f"app.modules.onboarding must export {name}"
        )
        assert name in onboarding.__all__, (
            f"app.modules.onboarding.__all__ must include {name}"
        )

    _ok(
        "Onboarding __init__.py exports new integration symbols "
        "(OnboardingIncompleteError, complete_onboarding_and_generate_roadmap)"
    )


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

def main() -> int:
    print("=" * 70)
    print("Phase 2.6 — Onboarding Completion -> Roadmap Generation Integration")
    print("=" * 70)

    check("1. Import integration module", t1_import_integration)
    check(
        "2. OnboardingIncompleteError is OnboardingError subclass",
        t2_onboarding_incomplete_error_subclass,
    )
    check(
        "3. Integration function signature",
        t3_integration_function_signature,
    )
    check(
        "4. Integration has no direct AI calls",
        t4_integration_no_direct_ai_calls,
    )
    check(
        "5. Integration has no direct DB persistence",
        t5_integration_no_direct_db_persistence,
    )
    check(
        "6. Integration delegates to existing helpers",
        t6_integration_delegates_to_existing_helpers,
    )
    check(
        "7. Integration re-raises domain errors",
        t7_integration_reraises_domain_errors,
    )
    check(
        "8. Router delegates to integration",
        t8_router_delegates_to_integration,
    )
    check(
        "9. Complete success returns 200",
        t9_complete_success_returns_200,
    )
    check("10. No token returns 401", t10_no_token_returns_401)
    check("11. Invalid token returns 401", t11_invalid_token_returns_401)
    check(
        "12. Validation error returns 422",
        t12_validation_error_returns_422,
    )
    check(
        "13. Provider error returns 503",
        t13_provider_error_returns_503,
    )
    check(
        "14. Persistence error returns 503",
        t14_persistence_error_returns_503,
    )
    check(
        "15. Onboarding persistence error returns 503",
        t15_onboarding_persistence_error_returns_503,
    )
    check(
        "16. 1:N versioning via complete",
        t16_one_to_n_versioning_via_complete,
    )
    check(
        "17. Complete is idempotent",
        t17_complete_is_idempotent,
    )
    check(
        "18. Response schema is safe",
        t18_response_schema_is_safe,
    )
    check(
        "19. No sensitive logging",
        t19_no_sensitive_logging,
    )
    check(
        "20. No background jobs",
        t20_no_background_jobs,
    )
    check(
        "21. Existing modules import",
        t21_existing_modules_import,
    )
    check(
        "22. Phase 2.5 router intact",
        t22_phase25_router_intact,
    )
    check(
        "23. Phase 2.4.1/2.4.2 signatures intact",
        t23_phase241_242_signatures_intact,
    )
    check(
        "24. Onboarding __init__ exports integration",
        t24_onboarding_init_exports_integration,
    )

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
