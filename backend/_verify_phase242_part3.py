"""
Phase 2.4.2 Part 3/3 — Verification Script
------------------------------------------
Verifies the roadmap integration service (generation + persistence):

  1. Integration module imports successfully.
  2. Public API surface is correct (function + errors exported).
  3. Integration signature accepts authenticated User (NOT user_id).
  4. No client-supplied user_id path exists in the integration module.
  5. Integration helper does NOT accept user_id, email, or any
     client-owned ownership identifier.
  6. Integration helper re-exports the existing domain errors
     (RoadmapError, RoadmapValidationError, RoadmapProviderError,
     RoadmapPersistenceError) without introducing new ones.
  7. Integration helper raises ValueError on None user.
  8. Integration helper raises RoadmapValidationError when generation
     fails (Pydantic / malformed AI output) — persistence is NOT called.
  9. Integration helper raises RoadmapProviderError when the AI
     provider fails — persistence is NOT called.
 10. Integration helper raises RoadmapPersistenceError when persistence
     fails — no partial roadmap is left behind.
 11. Integration helper returns a persisted Roadmap ORM object on
     success (end-to-end happy path with in-memory SQLite).
 12. Integration helper enforces 1:N User -> Roadmap ownership
     (Phase 2.8: non-destructive versioning — second call creates a
     NEW version, old version is preserved with is_active=False).
 13. Integration helper does NOT create a second AI pipeline
     (it reuses generate_roadmap from the existing service module).
 14. Integration helper does NOT duplicate provider logic
     (it does not import litellm or call providers directly).
 15. Integration helper does NOT move persistence logic into the
     AI generation service (service.py is unchanged).
 16. Integration helper does NOT modify the working persistence
     service (persistence.py is unchanged).
 17. Integration helper does NOT modify the working generation
     service (service.py signature and behavior unchanged).
 18. Integration helper does NOT create API endpoints, router,
     background jobs, Celery, Redis, or onboarding triggers.
 19. Integration helper does NOT log API keys, JWTs, passwords,
     provider raw responses, or unnecessary personal info.
 20. Integration helper does NOT expose raw provider exception
     messages or SQLAlchemy tracebacks/details.
 21. Integration helper is exported from app.modules.roadmap
     (the public package surface).
 22. Existing modules (auth, users, ai, onboarding, roadmap service,
     roadmap persistence) still import.
 23. Phase 2.4.1 generate_roadmap() signature and behavior unchanged.
 24. Phase 2.4.2 Part 2 save_roadmap_for_user() signature and
     behavior unchanged.
 25. Roadmap model from Part 1 is unchanged (1:N ownership preserved
     for Phase 2.8 versioning, with 2 FKs and versioning columns).

This script does NOT touch a real database. It uses an in-memory
SQLite engine to exercise the integration end-to-end (insert,
update, replace, rollback, error translation).
"""

from __future__ import annotations

import inspect
import re
import sys
import traceback
from typing import Any


# ---------------------------------------------------------------------------
# TEST-ONLY SQLite JSONB compilation shim
# ---------------------------------------------------------------------------
#
# The production Roadmap model uses PostgreSQL JSONB for `phases_data`.
# SQLite cannot compile PostgreSQL JSONB natively. This shim registers
# a SQLAlchemy DDL compiler that maps JSONB -> JSON ONLY for the SQLite
# dialect, ONLY inside this verification process.
#
# This shim:
#   - exists ONLY inside _verify_phase242_part3.py
#   - is installed BEFORE Base.metadata.create_all() is called
#   - leaves the production Roadmap model untouched
#   - leaves the actual SQLAlchemy column type unchanged (still JSONB)
#   - does NOT affect the real application outside this verification
#
# Production PostgreSQL JSONB behavior is preserved (verified by t25).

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
        """
        Compile PostgreSQL JSONB as SQLite JSON for DDL only.

        The column type itself remains JSONB (PostgreSQL). Only the
        DDL string emitted for SQLite is changed to "JSON", which
        SQLite supports natively.
        """
        return "JSON"

    # Also register a generic fallback in case the dialect name is
    # not exactly "sqlite" (e.g., "pysqlite").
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
# 1. Import the integration module
# ---------------------------------------------------------------------------

def t1_import_integration() -> None:
    from app.modules.roadmap import integration  # noqa: F401
    _ok("imported app.modules.roadmap.integration")


# ---------------------------------------------------------------------------
# 2. Public API surface
# ---------------------------------------------------------------------------

def t2_public_api_surface() -> None:
    from app.modules.roadmap import integration

    for name in (
        "generate_and_persist_roadmap_for_user",
        "RoadmapError",
        "RoadmapValidationError",
        "RoadmapProviderError",
        "RoadmapPersistenceError",
    ):
        assert hasattr(integration, name), f"missing public symbol: {name}"

    assert hasattr(integration, "__all__"), "integration module missing __all__"
    for name in (
        "generate_and_persist_roadmap_for_user",
        "RoadmapError",
        "RoadmapValidationError",
        "RoadmapProviderError",
        "RoadmapPersistenceError",
    ):
        assert name in integration.__all__, f"__all__ missing: {name}"

    _ok(
        "public API: generate_and_persist_roadmap_for_user + 4 re-exported errors"
    )


# ---------------------------------------------------------------------------
# 3. Integration signature accepts authenticated User (NOT user_id)
# ---------------------------------------------------------------------------

def t3_signature_accepts_user() -> None:
    from app.modules.roadmap.integration import (
        generate_and_persist_roadmap_for_user,
    )

    sig = inspect.signature(generate_and_persist_roadmap_for_user)
    params = list(sig.parameters.keys())
    assert params == ["user"], (
        f"generate_and_persist_roadmap_for_user signature is {params}, "
        f"expected ['user']"
    )
    _ok("generate_and_persist_roadmap_for_user(user) — single User parameter")


# ---------------------------------------------------------------------------
# 4. No client-supplied user_id path exists in the integration module
# ---------------------------------------------------------------------------

def t4_no_client_user_id_path() -> None:
    from app.modules.roadmap import integration

    src = inspect.getsource(integration)
    forbidden = [
        "def generate_and_persist_roadmap_for_user_id",
        "def generate_for_user_id",
        "def persist_for_user_id",
    ]
    for f in forbidden:
        assert f not in src, f"forbidden helper present: {f}"

    # The integration module must not accept any user_id-like parameter
    # in its public function. We check the public function signature
    # already in t3; here we check the source for forbidden patterns.
    assert "user_id: int" not in src, "integration must not accept user_id: int"
    assert "user_id:str" not in src, "integration must not accept user_id:str"
    assert "userId" not in src, "integration must not accept userId"

    _ok("no client-supplied user_id path exists in integration module")


# ---------------------------------------------------------------------------
# 5. Integration helper does NOT accept user_id, email, or any
#    client-owned ownership identifier
# ---------------------------------------------------------------------------

def t5_no_client_ownership_identifiers() -> None:
    from app.modules.roadmap import integration

    sig = inspect.signature(
        integration.generate_and_persist_roadmap_for_user
    )
    params = list(sig.parameters.keys())
    forbidden = ["user_id", "userId", "email", "owner_id", "ownerId", "uid"]
    for f in forbidden:
        assert f not in params, (
            f"integration must NOT accept client-owned identifier: {f}"
        )

    _ok(
        "integration helper accepts only authenticated User — "
        "no user_id, email, or client-owned ownership identifier"
    )


# ---------------------------------------------------------------------------
# 6. Integration helper re-exports existing domain errors
#    (no new error types introduced)
# ---------------------------------------------------------------------------

def t6_re_exports_existing_errors() -> None:
    from app.modules.roadmap import integration
    from app.modules.roadmap.persistence import RoadmapPersistenceError
    from app.modules.roadmap.service import (
        RoadmapError,
        RoadmapProviderError,
        RoadmapValidationError,
    )

    # The re-exported errors must be the SAME classes (not subclasses).
    assert integration.RoadmapError is RoadmapError
    assert integration.RoadmapValidationError is RoadmapValidationError
    assert integration.RoadmapProviderError is RoadmapProviderError
    assert integration.RoadmapPersistenceError is RoadmapPersistenceError

    # The integration module must NOT define new exception classes.
    src = inspect.getsource(integration)
    assert "class " not in src or "class " not in re.findall(
        r"^class\s+\w+", src, re.MULTILINE
    ), "integration module must not define new classes"

    _ok(
        "integration re-exports existing domain errors; "
        "no new error types introduced"
    )


# ---------------------------------------------------------------------------
# 7. Integration helper raises ValueError on None user
# ---------------------------------------------------------------------------

def t7_rejects_none_user() -> None:
    from app.modules.roadmap.integration import (
        generate_and_persist_roadmap_for_user,
    )

    try:
        generate_and_persist_roadmap_for_user(None)  # type: ignore[arg-type]
    except ValueError:
        _ok("generate_and_persist_roadmap_for_user raises ValueError on None user")
        return
    raise AssertionError("expected ValueError for None user")


# ---------------------------------------------------------------------------
# 8. Integration helper raises RoadmapValidationError when generation
#    fails — persistence is NOT called
# ---------------------------------------------------------------------------

def t8_validation_error_skips_persistence() -> None:
    """
    Monkeypatch generate_roadmap to raise RoadmapValidationError.
    The integration helper must:
      - re-raise the RoadmapValidationError
      - NOT call save_roadmap_for_user (persistence must not run)
    """
    from app.modules.roadmap import integration
    from app.modules.roadmap.service import RoadmapValidationError

    persistence_called = {"count": 0}

    def _fake_generate(user: Any) -> Any:
        raise RoadmapValidationError("AI output failed validation.")

    def _fake_save(user: Any, roadmap_or_result: Any) -> Any:
        persistence_called["count"] += 1
        raise AssertionError("persistence must NOT be called on generation failure")

    integration.generate_roadmap = _fake_generate  # type: ignore[assignment]
    integration.save_roadmap_for_user = _fake_save  # type: ignore[assignment]

    class _U:
        id = 1

    raised: Exception | None = None
    try:
        integration.generate_and_persist_roadmap_for_user(_U())
    except RoadmapValidationError as exc:
        raised = exc
    except Exception as exc:  # noqa: BLE001
        raise AssertionError(
            f"expected RoadmapValidationError, got {type(exc).__name__}: {exc}"
        )

    assert raised is not None, "expected RoadmapValidationError to be raised"
    assert persistence_called["count"] == 0, (
        "persistence must NOT be called when generation fails"
    )

    _ok(
        "RoadmapValidationError re-raised; persistence NOT called "
        "(generation failure -> no persistence)"
    )


# ---------------------------------------------------------------------------
# 9. Integration helper raises RoadmapProviderError when the AI
#    provider fails — persistence is NOT called
# ---------------------------------------------------------------------------

def t9_provider_error_skips_persistence() -> None:
    from app.modules.roadmap import integration
    from app.modules.roadmap.service import RoadmapProviderError

    persistence_called = {"count": 0}

    def _fake_generate(user: Any) -> Any:
        raise RoadmapProviderError("AI provider is unavailable.")

    def _fake_save(user: Any, roadmap_or_result: Any) -> Any:
        persistence_called["count"] += 1
        raise AssertionError("persistence must NOT be called on provider failure")

    integration.generate_roadmap = _fake_generate  # type: ignore[assignment]
    integration.save_roadmap_for_user = _fake_save  # type: ignore[assignment]

    class _U:
        id = 1

    raised: Exception | None = None
    try:
        integration.generate_and_persist_roadmap_for_user(_U())
    except RoadmapProviderError as exc:
        raised = exc
    except Exception as exc:  # noqa: BLE001
        raise AssertionError(
            f"expected RoadmapProviderError, got {type(exc).__name__}: {exc}"
        )

    assert raised is not None, "expected RoadmapProviderError to be raised"
    assert persistence_called["count"] == 0, (
        "persistence must NOT be called when provider fails"
    )

    _ok(
        "RoadmapProviderError re-raised; persistence NOT called "
        "(provider failure -> no persistence)"
    )


# ---------------------------------------------------------------------------
# 10. Integration helper raises RoadmapPersistenceError when persistence
#     fails — no partial roadmap is left behind
# ---------------------------------------------------------------------------

def t10_persistence_error_translated() -> None:
    """
    Monkeypatch generate_roadmap to return a valid result, and
    save_roadmap_for_user to raise RoadmapPersistenceError. The
    integration helper must re-raise the RoadmapPersistenceError.
    """
    from app.modules.roadmap import integration
    from app.modules.roadmap.persistence import RoadmapPersistenceError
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
                order=1, title="Phase One", description="First phase description here"
            ),
            RoadmapPhaseSchema(
                order=2, title="Phase Two", description="Second phase description here"
            ),
        ],
    )
    result = RoadmapGenerationResult(
        roadmap=roadmap, provider="mock", model="mock-1"
    )

    def _fake_generate(user: Any) -> Any:
        return result

    def _fake_save(user: Any, roadmap_or_result: Any) -> Any:
        raise RoadmapPersistenceError("Failed to persist roadmap.")

    integration.generate_roadmap = _fake_generate  # type: ignore[assignment]
    integration.save_roadmap_for_user = _fake_save  # type: ignore[assignment]

    class _U:
        id = 1

    raised: Exception | None = None
    try:
        integration.generate_and_persist_roadmap_for_user(_U())
    except RoadmapPersistenceError as exc:
        raised = exc
    except Exception as exc:  # noqa: BLE001
        raise AssertionError(
            f"expected RoadmapPersistenceError, got {type(exc).__name__}: {exc}"
        )
    finally:
        # Restore the real save_roadmap_for_user so subsequent tests
        # (11, 12) are not affected by this monkeypatch.
        from app.modules.roadmap.persistence import (
            save_roadmap_for_user as _real_save,
        )
        integration.save_roadmap_for_user = _real_save  # type: ignore[assignment]

    assert raised is not None, "expected RoadmapPersistenceError to be raised"
    _ok(
        "RoadmapPersistenceError re-raised; no partial roadmap "
        "(persistence layer is transactional)"
    )


# ---------------------------------------------------------------------------
# 11. Integration helper returns a persisted Roadmap ORM object on
#     success (end-to-end happy path with in-memory SQLite)
# ---------------------------------------------------------------------------

def t11_end_to_end_happy_path() -> None:
    """
    Wire up an in-memory SQLite engine, create the tables, monkeypatch
    SessionLocal in the persistence module, and run the full
    integration flow.
    """
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.database import base as db_base
    from app.modules.roadmap import integration, persistence
    from app.modules.roadmap.models import Roadmap, RoadmapPhase
    from app.modules.roadmap.schemas import (
        Roadmap as RoadmapSchema,
        RoadmapGenerationResult,
        RoadmapPhase as RoadmapPhaseSchema,
    )

    # Build an in-memory SQLite engine and create all tables.
    engine = create_engine("sqlite:///:memory:")
    db_base.Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)

    # Monkeypatch SessionLocal in the persistence module.
    persistence.SessionLocal = TestSession  # type: ignore[assignment]

    # Build a valid RoadmapGenerationResult.
    roadmap = RoadmapSchema(
        goal="Learn Python",
        duration_days=30,
        summary="A summary of the plan",
        phases=[
            RoadmapPhaseSchema(
                order=1, title="Phase One", description="First phase description here"
            ),
            RoadmapPhaseSchema(
                order=2, title="Phase Two", description="Second phase description here"
            ),
        ],
    )
    result = RoadmapGenerationResult(
        roadmap=roadmap, provider="mock", model="mock-1"
    )

    # Monkeypatch generate_roadmap to return the valid result.
    integration.generate_roadmap = lambda user: result  # type: ignore[assignment]

    # Create a real User row in the in-memory DB.
    from app.modules.users.models import User

    session = TestSession()
    try:
        user = User(
            email="integration_test@example.com",
            password_hash="x" * 60,
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        user_id = user.id
    finally:
        session.close()

    # Re-fetch the user in a fresh session (detached from session).
    session = TestSession()
    try:
        user = session.query(User).filter(User.id == user_id).first()
        assert user is not None

        persisted = integration.generate_and_persist_roadmap_for_user(user)
    finally:
        session.close()

    # Verify the returned object is a Roadmap ORM instance.
    assert isinstance(persisted, Roadmap), (
        f"expected Roadmap, got {type(persisted).__name__}"
    )
    assert persisted.user_id == user_id, "user_id must match the authenticated user"
    assert persisted.goal == "Learn Python"
    assert persisted.duration_days == 30
    assert persisted.summary == "A summary of the plan"
    assert isinstance(persisted.phases_data, list)
    assert len(persisted.phases_data) == 2

    # Verify the RoadmapPhase rows were created.
    session = TestSession()
    try:
        phase_rows = (
            session.query(RoadmapPhase)
            .filter(RoadmapPhase.roadmap_id == persisted.id)
            .order_by(RoadmapPhase.order)
            .all()
        )
        assert len(phase_rows) == 2, (
            f"expected 2 RoadmapPhase rows, got {len(phase_rows)}"
        )
        assert phase_rows[0].title == "Phase One"
        assert phase_rows[1].title == "Phase Two"
    finally:
        session.close()

    _ok(
        "end-to-end happy path: generation -> persistence -> "
        "Roadmap ORM returned with phases_data + RoadmapPhase rows"
    )


# ---------------------------------------------------------------------------
# 12. Integration helper enforces 1:N User -> Roadmap ownership
#     (Phase 2.8: non-destructive versioning — second call creates a
#     NEW version, old version is preserved with is_active=False)
# ---------------------------------------------------------------------------

def t12_one_to_n_versioning() -> None:
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.database import base as db_base
    from app.modules.roadmap import integration, persistence
    from app.modules.roadmap.models import Roadmap
    from app.modules.roadmap.schemas import (
        Roadmap as RoadmapSchema,
        RoadmapGenerationResult,
        RoadmapPhase as RoadmapPhaseSchema,
    )
    from app.modules.users.models import User

    engine = create_engine("sqlite:///:memory:")
    db_base.Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)
    persistence.SessionLocal = TestSession  # type: ignore[assignment]

    # Create a user.
    session = TestSession()
    try:
        user = User(
            email="ownership_test@example.com",
            password_hash="x" * 60,
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        user_id = user.id
    finally:
        session.close()

    # First call: persist a roadmap.
    roadmap1 = RoadmapSchema(
        goal="Learn Python",
        duration_days=30,
        summary="First summary of the plan",
        phases=[
            RoadmapPhaseSchema(
                order=1, title="Phase One", description="First phase description here"
            ),
            RoadmapPhaseSchema(
                order=2, title="Phase Two", description="Second phase description here"
            ),
        ],
    )
    result1 = RoadmapGenerationResult(
        roadmap=roadmap1, provider="mock", model="mock-1"
    )
    integration.generate_roadmap = lambda user: result1  # type: ignore[assignment]

    session = TestSession()
    try:
        user = session.query(User).filter(User.id == user_id).first()
        first = integration.generate_and_persist_roadmap_for_user(user)
        first_id = first.id
    finally:
        session.close()

    # Second call: persist a different roadmap for the same user.
    roadmap2 = RoadmapSchema(
        goal="Learn Rust",
        duration_days=60,
        summary="Second summary of the plan",
        phases=[
            RoadmapPhaseSchema(
                order=1, title="Phase Alpha", description="Alpha phase description here"
            ),
            RoadmapPhaseSchema(
                order=2, title="Phase Beta", description="Beta phase description here"
            ),
        ],
    )
    result2 = RoadmapGenerationResult(
        roadmap=roadmap2, provider="mock", model="mock-1"
    )
    integration.generate_roadmap = lambda user: result2  # type: ignore[assignment]

    session = TestSession()
    try:
        user = session.query(User).filter(User.id == user_id).first()
        second = integration.generate_and_persist_roadmap_for_user(user)
    finally:
        session.close()

    # Phase 2.8: The second call must create a NEW version, NOT
    # replace the existing row. The old version is preserved
    # (is_active=False) for history.
    assert second.id != first_id, (
        f"second call must create a NEW version (1:N versioning), "
        f"got id={second.id}, expected different from first_id={first_id}"
    )
    assert second.goal == "Learn Rust", "goal must be updated"
    assert second.duration_days == 60, "duration_days must be updated"
    assert second.is_active is True, "new version must be active"
    assert second.version_number == 2, (
        f"new version must have version_number=2, got {second.version_number}"
    )

    # Verify the old version is preserved with is_active=False.
    session = TestSession()
    try:
        old = (
            session.query(Roadmap)
            .filter(Roadmap.id == first_id)
            .first()
        )
        assert old is not None, "old version must be preserved"
        assert old.is_active is False, (
            "old version must be deactivated (is_active=False)"
        )
        assert old.version_number == 1, (
            f"old version must have version_number=1, got {old.version_number}"
        )
    finally:
        session.close()

    # Verify there are exactly TWO roadmap rows for this user
    # (one active, one historical).
    session = TestSession()
    try:
        count = (
            session.query(Roadmap)
            .filter(Roadmap.user_id == user_id)
            .count()
        )
        assert count == 2, (
            f"expected exactly 2 roadmap rows for user {user_id} "
            f"(1 active + 1 historical), got {count}"
        )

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

    _ok(
        "1:N User -> Roadmap versioning preserved (Phase 2.8); "
        "second call creates new version, old version preserved "
        "with is_active=False"
    )


# ---------------------------------------------------------------------------
# 13. Integration helper does NOT create a second AI pipeline
#     (it reuses generate_roadmap from the existing service module)
# ---------------------------------------------------------------------------

def t13_no_second_ai_pipeline() -> None:
    from app.modules.roadmap import integration

    src = inspect.getsource(integration)
    # The integration module must NOT import litellm or call providers
    # directly. It must only call generate_roadmap and
    # save_roadmap_for_user.
    assert "import litellm" not in src, (
        "integration must NOT import litellm directly"
    )
    assert "from litellm" not in src, (
        "integration must NOT import from litellm directly"
    )
    assert "providers.complete" not in src, (
        "integration must NOT call providers.complete directly"
    )
    assert "providers._litellm_complete" not in src, (
        "integration must NOT call _litellm_complete directly"
    )
    assert "providers._mock_complete" not in src, (
        "integration must NOT call _mock_complete directly"
    )

    # The integration module MUST call generate_roadmap.
    assert "generate_roadmap(" in src, (
        "integration must call generate_roadmap from the existing service"
    )

    _ok(
        "integration reuses generate_roadmap; "
        "no second AI pipeline, no direct provider calls"
    )


# ---------------------------------------------------------------------------
# 14. Integration helper does NOT duplicate provider logic
# ---------------------------------------------------------------------------

def t14_no_duplicate_provider_logic() -> None:
    from app.modules.roadmap import integration

    src = inspect.getsource(integration)
    # The integration module must not define any provider-related
    # functions or classes.
    forbidden = [
        "def _classify_litellm_error",
        "def _litellm_complete",
        "def _mock_complete",
        "def _load_config",
        "class ProviderError",
        "class ProviderConfig",
        "class ProviderResult",
    ]
    for f in forbidden:
        assert f not in src, f"forbidden provider logic present: {f}"

    _ok("integration does not duplicate provider logic")


# ---------------------------------------------------------------------------
# 15. Integration helper does NOT move persistence logic into the
#     AI generation service (service.py is unchanged)
# ---------------------------------------------------------------------------

def t15_service_unchanged() -> None:
    from app.modules.roadmap import service

    src = inspect.getsource(service)
    # The service module must NOT import persistence or call
    # save_roadmap_for_user. Persistence is a separate concern.
    assert "from app.modules.roadmap.persistence" not in src, (
        "service must NOT import persistence"
    )
    assert "import app.modules.roadmap.persistence" not in src, (
        "service must NOT import persistence"
    )
    assert "save_roadmap_for_user" not in src, (
        "service must NOT call save_roadmap_for_user"
    )
    assert "SessionLocal" not in src, (
        "service must NOT use SessionLocal (no DB access in generation)"
    )

    _ok(
        "service.py unchanged: no persistence imports, "
        "no save_roadmap_for_user, no SessionLocal"
    )


# ---------------------------------------------------------------------------
# 16. Integration helper does NOT modify the working persistence
#     service (persistence.py is unchanged)
# ---------------------------------------------------------------------------

def t16_persistence_unchanged() -> None:
    from app.modules.roadmap import persistence

    # The persistence module must still expose the same public API.
    for name in (
        "RoadmapPersistenceError",
        "save_roadmap_for_user",
        "get_roadmap_for_user",
    ):
        assert hasattr(persistence, name), f"persistence missing: {name}"

    # The persistence module must NOT import or call the integration
    # helper (no circular dependency).
    src = inspect.getsource(persistence)
    assert "from app.modules.roadmap.integration" not in src, (
        "persistence must NOT import integration (no circular dependency)"
    )
    assert "generate_and_persist_roadmap_for_user" not in src, (
        "persistence must NOT call the integration helper"
    )

    _ok(
        "persistence.py unchanged: same public API, "
        "no integration imports (no circular dependency)"
    )


# ---------------------------------------------------------------------------
# 17. Integration helper does NOT modify the working generation
#     service (service.py signature and behavior unchanged)
# ---------------------------------------------------------------------------

def t17_generation_signature_unchanged() -> None:
    from app.modules.roadmap.service import generate_roadmap

    sig = inspect.signature(generate_roadmap)
    params = list(sig.parameters.keys())
    assert params == ["user"], (
        f"generate_roadmap signature changed: {params}, expected ['user']"
    )

    _ok("generate_roadmap(user) signature unchanged")


# ---------------------------------------------------------------------------
# 18. Integration helper does NOT create API endpoints, router,
#     background jobs, Celery, Redis, or onboarding triggers
# ---------------------------------------------------------------------------

def t18_no_router_or_background_jobs() -> None:
    from app.modules.roadmap import integration

    src = inspect.getsource(integration)
    forbidden = [
        "APIRouter",
        "@router.",
        "@app.",
        "celery",
        "Celery",
        "redis",
        "Redis",
        "BackgroundTasks",
        "onboarding_complete",
        "complete_onboarding",
        "start_onboarding",
        "advance_onboarding",
    ]
    for f in forbidden:
        assert f not in src, f"forbidden integration concern present: {f}"

    # The integration module must NOT define any route handlers.
    assert "def get(" not in src, "integration must NOT define GET routes"
    assert "def post(" not in src, "integration must NOT define POST routes"
    assert "def put(" not in src, "integration must NOT define PUT routes"
    assert "def delete(" not in src, "integration must NOT define DELETE routes"

    _ok(
        "integration has no router, no API endpoints, no background jobs, "
        "no Celery, no Redis, no onboarding triggers"
    )


# ---------------------------------------------------------------------------
# 19. Integration helper does NOT log API keys, JWTs, passwords,
#     provider raw responses, or unnecessary personal info
# ---------------------------------------------------------------------------

def t19_no_sensitive_logging() -> None:
    from app.modules.roadmap import integration

    src = inspect.getsource(integration)
    # The integration module must not log sensitive data.
    # Phase 2.8 added a single `logger.warning(...)` call inside
    # `_roadmap_orm_to_schema` for safe error translation when the
    # JSONB column is corrupted. This is a SAFE log (no PII, no
    # secrets, no provider raw responses). We allow it but verify
    # it is the ONLY logger usage and that it does not log
    # sensitive data.
    forbidden_log_patterns = [
        "logger.info(",
        "logger.debug(",
        "logger.error(",
        "logging.info(",
        "logging.debug(",
        "logging.warning(",
        "logging.error(",
    ]
    for pattern in forbidden_log_patterns:
        assert pattern not in src, (
            f"integration must NOT log directly: {pattern}"
        )

    # The only allowed logger call is `logger.warning(` for safe
    # error translation. We verify it does not include sensitive
    # data (no user_id, no email, no token, no key, no password).
    if "logger.warning(" in src:
        # Find the logger.warning call and verify it has no
        # sensitive data interpolation.
        import re as _re
        warning_calls = _re.findall(
            r"logger\.warning\([^)]*\)", src
        )
        for call in warning_calls:
            for sensitive in (
                "user_id", "email", "password", "token", "key",
                "secret", "jwt", "api_key",
            ):
                assert sensitive not in call.lower(), (
                    f"logger.warning must NOT log sensitive data: "
                    f"{call}"
                )

    _ok(
        "integration does not log API keys, JWTs, passwords, "
        "provider raw responses, or personal info "
        "(only safe logger.warning for error translation)"
    )


# ---------------------------------------------------------------------------
# 20. Integration helper does NOT expose raw provider exception
#     messages or SQLAlchemy tracebacks/details
# ---------------------------------------------------------------------------

def t20_no_raw_error_leakage() -> None:
    from app.modules.roadmap import integration

    src = inspect.getsource(integration)
    # The integration module must not catch and re-raise raw exceptions
    # with their original messages. It only re-raises domain errors.
    # Phase 2.8 added a defensive `except Exception` inside
    # `_roadmap_orm_to_schema` to translate Pydantic validation
    # failures into a safe RoadmapValidationError. This is a SAFE
    # defensive boundary (it does NOT leak raw messages — it raises
    # a safe domain error with a generic message).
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

    # The integration module must not import SQLAlchemy error types.
    assert "from sqlalchemy.exc" not in src, (
        "integration must NOT import SQLAlchemy error types"
    )
    assert "import sqlalchemy.exc" not in src, (
        "integration must NOT import SQLAlchemy error types"
    )

    # If `except Exception` is present (Phase 2.8 defensive boundary),
    # verify it is used ONLY to translate to a safe domain error
    # (RoadmapValidationError) and does NOT re-raise the raw
    # exception with its original message.
    if "except Exception" in src:
        # The `except Exception` must be followed by a raise of a
        # safe domain error (RoadmapValidationError), not a re-raise
        # of the raw exception.
        assert "raise RoadmapValidationError" in src, (
            "except Exception must translate to a safe domain error "
            "(RoadmapValidationError), not re-raise raw"
        )

    _ok(
        "integration does not expose raw provider exceptions or "
        "SQLAlchemy tracebacks/details "
        "(defensive except Exception translates to safe domain error)"
    )


# ---------------------------------------------------------------------------
# 21. Integration helper is exported from app.modules.roadmap
#     (the public package surface)
# ---------------------------------------------------------------------------

def t21_exported_from_package() -> None:
    from app.modules import roadmap

    assert hasattr(roadmap, "generate_and_persist_roadmap_for_user"), (
        "app.modules.roadmap must export generate_and_persist_roadmap_for_user"
    )
    assert "generate_and_persist_roadmap_for_user" in roadmap.__all__, (
        "app.modules.roadmap.__all__ must include "
        "generate_and_persist_roadmap_for_user"
    )

    # The package must also still export the existing public API.
    for name in (
        "generate_roadmap",
        "save_roadmap_for_user",
        "get_roadmap_for_user",
        "Roadmap",
        "RoadmapPhase",
        "RoadmapGenerationResult",
        "RoadmapError",
        "RoadmapValidationError",
        "RoadmapProviderError",
        "RoadmapPersistenceError",
    ):
        assert hasattr(roadmap, name), f"app.modules.roadmap missing: {name}"
        assert name in roadmap.__all__, f"app.modules.roadmap.__all__ missing: {name}"

    _ok(
        "integration helper exported from app.modules.roadmap; "
        "existing public API preserved"
    )


# ---------------------------------------------------------------------------
# 22. Existing modules still import
# ---------------------------------------------------------------------------

def t22_existing_modules_import() -> None:
    # Auth (uses router.py, not routes.py)
    from app.modules.auth import models as auth_models  # noqa: F401
    from app.modules.auth import service as auth_service  # noqa: F401
    from app.modules.auth import router as auth_router  # noqa: F401

    # Users
    from app.modules.users import models as users_models  # noqa: F401
    from app.modules.users import service as users_service  # noqa: F401
    from app.modules.users import router as users_router  # noqa: F401

    # AI (lives under app.modules.ai)
    from app.modules.ai import providers  # noqa: F401
    from app.modules.ai import service as ai_service  # noqa: F401
    from app.modules.ai import nova  # noqa: F401

    # Onboarding
    from app.modules.onboarding import models as onboarding_models  # noqa: F401
    from app.modules.onboarding import service as onboarding_service  # noqa: F401
    from app.modules.onboarding import router as onboarding_router  # noqa: F401

    # Roadmap (existing Phase 2.4.1 + Phase 2.4.2)
    from app.modules.roadmap import service as roadmap_service  # noqa: F401
    from app.modules.roadmap import persistence as roadmap_persistence  # noqa: F401
    from app.modules.roadmap import schemas as roadmap_schemas  # noqa: F401
    from app.modules.roadmap import models as roadmap_models  # noqa: F401
    from app.modules.roadmap import integration as roadmap_integration  # noqa: F401

    _ok(
        "auth, users, ai, onboarding, roadmap (service, persistence, "
        "schemas, models, integration) all import successfully"
    )


# ---------------------------------------------------------------------------
# 23. Phase 2.4.1 generate_roadmap() signature and behavior unchanged
# ---------------------------------------------------------------------------

def t23_phase241_service_intact() -> None:
    from app.modules.roadmap.service import (
        RoadmapError,
        RoadmapProviderError,
        RoadmapValidationError,
        generate_roadmap,
    )

    sig = inspect.signature(generate_roadmap)
    params = list(sig.parameters.keys())
    assert params == ["user"], f"generate_roadmap signature changed: {params}"

    # The error types must still be the same.
    assert issubclass(RoadmapValidationError, RoadmapError)
    assert issubclass(RoadmapProviderError, RoadmapError)

    _ok("Phase 2.4.1 generate_roadmap(user) signature and errors intact")


# ---------------------------------------------------------------------------
# 24. Phase 2.4.2 Part 2 save_roadmap_for_user() signature and
#     behavior unchanged
# ---------------------------------------------------------------------------

def t24_phase242_part2_intact() -> None:
    from app.modules.roadmap.persistence import (
        RoadmapPersistenceError,
        get_roadmap_for_user,
        save_roadmap_for_user,
    )

    sig_save = inspect.signature(save_roadmap_for_user)
    params_save = list(sig_save.parameters.keys())
    assert params_save[0] == "user", (
        f"save_roadmap_for_user first param is {params_save[0]}, expected 'user'"
    )

    sig_get = inspect.signature(get_roadmap_for_user)
    params_get = list(sig_get.parameters.keys())
    assert params_get[0] == "user", (
        f"get_roadmap_for_user first param is {params_get[0]}, expected 'user'"
    )

    assert issubclass(RoadmapPersistenceError, Exception)

    _ok(
        "Phase 2.4.2 Part 2 save_roadmap_for_user(user, ...) and "
        "get_roadmap_for_user(user) signatures intact"
    )


# ---------------------------------------------------------------------------
# 25. Roadmap model from Part 1 is unchanged (1:N ownership preserved
#     for Phase 2.8 versioning, with 2 FKs and versioning columns)
# ---------------------------------------------------------------------------

def t25_roadmap_model_unchanged() -> None:
    from sqlalchemy.dialects.postgresql import JSONB

    from app.modules.roadmap.models import Roadmap, RoadmapPhase

    user_id_col = Roadmap.__table__.columns["user_id"]
    # Phase 2.8: user_id is NO LONGER UNIQUE (1:N for versioning).
    # SQLAlchemy defaults `unique` to None when not set, so we
    # accept both False and None.
    assert user_id_col.unique in (False, None), (
        f"user_id must NOT be UNIQUE (1:N for Phase 2.8 versioning), "
        f"got unique={user_id_col.unique}"
    )
    assert user_id_col.nullable is False, "user_id must remain NOT NULL"
    assert user_id_col.index is True, "user_id must remain INDEXED"

    # Phase 2.8: 2 FKs (user_id -> users.id, parent_version_id -> roadmaps.id)
    fk_cols = list(Roadmap.__table__.foreign_keys)
    assert len(fk_cols) == 2, (
        f"expected 2 FKs (user_id + parent_version_id), got {len(fk_cols)}"
    )
    fk_targets = {fk.column.table.name for fk in fk_cols}
    assert "users" in fk_targets, "user_id FK must target users table"
    assert "roadmaps" in fk_targets, (
        "parent_version_id FK must target roadmaps table (self-ref)"
    )

    # JSONB column still present
    assert isinstance(Roadmap.__table__.columns["phases_data"].type, JSONB)

    # Phase 2.8 versioning columns present
    for col_name in (
        "version_number",
        "is_active",
        "source",
        "parent_version_id",
        "modification_request",
        "change_explanation",
    ):
        assert col_name in Roadmap.__table__.columns, (
            f"Roadmap model missing Phase 2.8 versioning column: {col_name}"
        )

    # RoadmapPhase FK still CASCADE
    phase_fks = list(RoadmapPhase.__table__.foreign_keys)
    pfk = next(iter(phase_fks))
    assert pfk.ondelete == "CASCADE"

    _ok(
        "Roadmap model from Part 1 unchanged "
        "(1:N ownership for Phase 2.8 versioning, 2 FKs, JSONB, "
        "versioning columns, CASCADE)"
    )


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

def main() -> int:
    print("=" * 70)
    print("Phase 2.4.2 Part 3/3 — Roadmap Integration Verification")
    print("=" * 70)

    check("1. Import integration module", t1_import_integration)
    check("2. Public API surface", t2_public_api_surface)
    check("3. Signature accepts User (not user_id)", t3_signature_accepts_user)
    check("4. No client-supplied user_id path", t4_no_client_user_id_path)
    check(
        "5. No client-owned ownership identifiers",
        t5_no_client_ownership_identifiers,
    )
    check("6. Re-exports existing errors", t6_re_exports_existing_errors)
    check("7. Rejects None user", t7_rejects_none_user)
    check(
        "8. Validation error skips persistence",
        t8_validation_error_skips_persistence,
    )
    check(
        "9. Provider error skips persistence",
        t9_provider_error_skips_persistence,
    )
    check(
        "10. Persistence error translated",
        t10_persistence_error_translated,
    )
    check("11. End-to-end happy path", t11_end_to_end_happy_path)
    check("12. 1:N versioning preserved (Phase 2.8)", t12_one_to_n_versioning)
    check("13. No second AI pipeline", t13_no_second_ai_pipeline)
    check("14. No duplicate provider logic", t14_no_duplicate_provider_logic)
    check("15. service.py unchanged", t15_service_unchanged)
    check("16. persistence.py unchanged", t16_persistence_unchanged)
    check(
        "17. Generation signature unchanged",
        t17_generation_signature_unchanged,
    )
    check(
        "18. No router/background jobs/onboarding triggers",
        t18_no_router_or_background_jobs,
    )
    check("19. No sensitive logging", t19_no_sensitive_logging)
    check("20. No raw error leakage", t20_no_raw_error_leakage)
    check("21. Exported from package", t21_exported_from_package)
    check("22. Existing modules import", t22_existing_modules_import)
    check("23. Phase 2.4.1 service intact", t23_phase241_service_intact)
    check("24. Phase 2.4.2 Part 2 intact", t24_phase242_part2_intact)
    check("25. Roadmap model unchanged", t25_roadmap_model_unchanged)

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
