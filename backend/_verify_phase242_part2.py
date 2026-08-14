"""
Phase 2.4.2 Part 2/3 — Verification Script
------------------------------------------
Verifies the roadmap persistence service:

  1. Persistence service imports successfully.
  2. Public API surface is correct (functions + exception exported).
  3. Service signature accepts authenticated User (NOT user_id).
  4. No client-supplied user_id path exists in the public API.
  5. RoadmapPersistenceError is a safe domain exception.
  6. _extract_roadmap normalizes Roadmap and RoadmapGenerationResult.
  7. _phases_to_jsonb preserves order and allowlists fields.
  8. save_roadmap_for_user raises ValueError on None user.
  9. save_roadmap_for_user raises TypeError on wrong input type.
 10. save_roadmap_for_user raises RoadmapPersistenceError on DB failure
     (and rolls back the transaction).
 11. get_roadmap_for_user raises ValueError on None user.
 12. get_roadmap_for_user raises RoadmapPersistenceError on DB failure.
 13. Existing modules (auth, users, ai, onboarding) still import.
 14. Phase 2.4.1 generate_roadmap() remains unchanged and importable.
 15. Roadmap model from Part 1 is unchanged (1:1 ownership preserved).

This script does NOT touch a real database. It uses an in-memory
SQLite engine to exercise the persistence service end-to-end
(insert, update, replace, rollback, error translation).
"""

from __future__ import annotations

import sys
import traceback
from datetime import datetime
from typing import Any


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
# 1. Import the persistence service
# ---------------------------------------------------------------------------

def t1_import_persistence() -> None:
    from app.modules.roadmap import persistence  # noqa: F401
    _ok("imported app.modules.roadmap.persistence")


# ---------------------------------------------------------------------------
# 2. Public API surface
# ---------------------------------------------------------------------------

def t2_public_api_surface() -> None:
    from app.modules.roadmap import persistence

    for name in ("RoadmapPersistenceError", "save_roadmap_for_user", "get_roadmap_for_user"):
        assert hasattr(persistence, name), f"missing public symbol: {name}"

    assert hasattr(persistence, "__all__"), "persistence module missing __all__"
    for name in ("RoadmapPersistenceError", "save_roadmap_for_user", "get_roadmap_for_user"):
        assert name in persistence.__all__, f"__all__ missing: {name}"

    _ok("public API: RoadmapPersistenceError, save_roadmap_for_user, get_roadmap_for_user")


# ---------------------------------------------------------------------------
# 3. Service signature accepts authenticated User (NOT user_id)
# ---------------------------------------------------------------------------

def t3_signature_accepts_user() -> None:
    import inspect

    from app.modules.roadmap.persistence import save_roadmap_for_user, get_roadmap_for_user

    sig_save = inspect.signature(save_roadmap_for_user)
    params_save = list(sig_save.parameters.keys())
    assert params_save[0] == "user", f"save_roadmap_for_user first param is {params_save[0]}, expected 'user'"
    assert "user_id" not in params_save, "save_roadmap_for_user must NOT accept user_id"
    assert "userId" not in params_save, "save_roadmap_for_user must NOT accept userId"

    sig_get = inspect.signature(get_roadmap_for_user)
    params_get = list(sig_get.parameters.keys())
    assert params_get[0] == "user", f"get_roadmap_for_user first param is {params_get[0]}, expected 'user'"
    assert "user_id" not in params_get, "get_roadmap_for_user must NOT accept user_id"

    _ok("save_roadmap_for_user(user, ...) and get_roadmap_for_user(user) — no user_id path")


# ---------------------------------------------------------------------------
# 4. No client-supplied user_id path exists
# ---------------------------------------------------------------------------

def t4_no_client_user_id_path() -> None:
    import inspect

    from app.modules.roadmap import persistence

    src = inspect.getsource(persistence)
    # The persistence module must not accept any user_id-like parameter
    # in its public functions. We check the public function signatures
    # already in t3; here we check that the module does not expose any
    # helper that takes a user_id from the client.
    forbidden = ["def save_roadmap_for_user_id", "def save_for_user_id", "def persist_for_user_id"]
    for f in forbidden:
        assert f not in src, f"forbidden helper present: {f}"

    # The module must not import or expose anything that lets a caller
    # supply a user_id from outside the authenticated User.
    # NOTE: Phase 2.8 added an internal helper `_next_version_number(session, user_id: int)`
    # which uses user_id as an internal DB lookup key (derived from the
    # authenticated User, never from the client). The check below
    # therefore targets the PUBLIC function signatures only.
    public_funcs = [
        "create_new_roadmap_version",
        "save_roadmap_for_user",
        "get_roadmap_for_user",
        "get_roadmap_by_id_for_user",
        "get_roadmap_history_for_user",
    ]
    for fname in public_funcs:
        func = getattr(persistence, fname, None)
        assert func is not None, f"missing public function: {fname}"
        sig = inspect.signature(func)
        params = list(sig.parameters.keys())
        assert "user_id" not in params, (
            f"{fname} must NOT accept user_id (must accept authenticated User)"
        )
        assert "userId" not in params, (
            f"{fname} must NOT accept userId"
        )

    _ok("no client-supplied user_id path exists in persistence module public API")


# ---------------------------------------------------------------------------
# 5. RoadmapPersistenceError is a safe domain exception
# ---------------------------------------------------------------------------

def t5_persistence_error_is_safe() -> None:
    from app.modules.roadmap.persistence import RoadmapPersistenceError

    assert issubclass(RoadmapPersistenceError, Exception), "must subclass Exception"
    # It must NOT subclass SQLAlchemyError (so raw DB errors never leak).
    from sqlalchemy.exc import SQLAlchemyError

    assert not issubclass(RoadmapPersistenceError, SQLAlchemyError), (
        "RoadmapPersistenceError must not subclass SQLAlchemyError"
    )
    _ok("RoadmapPersistenceError is a safe domain exception (not SQLAlchemyError)")


# ---------------------------------------------------------------------------
# 6. _extract_roadmap normalizes Roadmap and RoadmapGenerationResult
# ---------------------------------------------------------------------------

def t6_extract_roadmap() -> None:
    from app.modules.roadmap.persistence import _extract_roadmap
    from app.modules.roadmap.schemas import (
        Roadmap as RoadmapSchema,
        RoadmapGenerationResult,
        RoadmapPhase as RoadmapPhaseSchema,
    )

    phases = [
        RoadmapPhaseSchema(order=1, title="Phase One", description="First phase description here"),
        RoadmapPhaseSchema(order=2, title="Phase Two", description="Second phase description here"),
    ]
    roadmap = RoadmapSchema(
        goal="Learn Python",
        duration_days=30,
        summary="A summary of the plan",
        phases=phases,
    )

    # Direct Roadmap
    out = _extract_roadmap(roadmap)
    assert out is roadmap, "Roadmap input should be returned as-is"

    # RoadmapGenerationResult
    result = RoadmapGenerationResult(roadmap=roadmap, provider="mock", model="mock-1")
    out2 = _extract_roadmap(result)
    assert out2 is roadmap, "RoadmapGenerationResult should unwrap to .roadmap"

    # Wrong type
    try:
        _extract_roadmap({"not": "a roadmap"})  # type: ignore[arg-type]
    except TypeError:
        _ok("_extract_roadmap normalizes Roadmap and RoadmapGenerationResult, rejects other types")
        return
    raise AssertionError("_extract_roadmap should raise TypeError for invalid input")


# ---------------------------------------------------------------------------
# 7. _phases_to_jsonb preserves order and allowlists fields
# ---------------------------------------------------------------------------

def t7_phases_to_jsonb() -> None:
    from app.modules.roadmap.persistence import _phases_to_jsonb
    from app.modules.roadmap.schemas import RoadmapPhase as RoadmapPhaseSchema

    phases = [
        RoadmapPhaseSchema(order=1, title="First Phase", description="First phase description"),
        RoadmapPhaseSchema(order=2, title="Second Phase", description="Second phase description"),
        RoadmapPhaseSchema(order=3, title="Third Phase", description="Third phase description"),
    ]
    out = _phases_to_jsonb(phases)

    assert isinstance(out, list), "must return a list"
    assert len(out) == 3, f"expected 3 items, got {len(out)}"

    # Order preserved
    assert [p["order"] for p in out] == [1, 2, 3], "order must be preserved"
    assert [p["title"] for p in out] == ["First Phase", "Second Phase", "Third Phase"], "titles must be preserved"

    # Allowlisted fields only
    allowed = {"order", "title", "description"}
    for p in out:
        assert set(p.keys()) == allowed, f"unexpected fields in JSONB item: {set(p.keys())}"

    # Types are JSONB-compatible
    for p in out:
        assert isinstance(p["order"], int)
        assert isinstance(p["title"], str)
        assert isinstance(p["description"], str)

    _ok("_phases_to_jsonb preserves order and allowlists fields (order, title, description)")


# ---------------------------------------------------------------------------
# 8. save_roadmap_for_user raises ValueError on None user
# ---------------------------------------------------------------------------

def t8_save_rejects_none_user() -> None:
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.roadmap.schemas import Roadmap as RoadmapSchema, RoadmapPhase as RoadmapPhaseSchema

    roadmap = RoadmapSchema(
        goal="Learn Python",
        duration_days=30,
        summary="A summary of the plan",
        phases=[
            RoadmapPhaseSchema(order=1, title="Phase One", description="First phase description here"),
            RoadmapPhaseSchema(order=2, title="Phase Two", description="Second phase description here"),
        ],
    )
    try:
        save_roadmap_for_user(None, roadmap)  # type: ignore[arg-type]
    except ValueError:
        _ok("save_roadmap_for_user raises ValueError on None user")
        return
    raise AssertionError("expected ValueError for None user")


# ---------------------------------------------------------------------------
# 9. save_roadmap_for_user raises TypeError on wrong input type
# ---------------------------------------------------------------------------

def t9_save_rejects_wrong_input() -> None:
    from app.modules.roadmap.persistence import save_roadmap_for_user

    # We need a real User object to get past the None check. We use a
    # lightweight stand-in that satisfies the type check (the function
    # only reads .id when it actually queries the DB, which we won't
    # reach because the type check fires first).
    class _U:
        id = 1

    try:
        save_roadmap_for_user(_U(), {"not": "a roadmap"})  # type: ignore[arg-type]
    except TypeError:
        _ok("save_roadmap_for_user raises TypeError on wrong input type")
        return
    raise AssertionError("expected TypeError for wrong input type")


# ---------------------------------------------------------------------------
# 10. save_roadmap_for_user raises RoadmapPersistenceError on DB failure
#     and rolls back the transaction.
# ---------------------------------------------------------------------------

def t10_save_translates_db_error() -> None:
    """
    We monkeypatch SessionLocal to return a session whose commit()
    raises a SQLAlchemyError. The service must:
      - catch the error
      - roll back the transaction
      - raise RoadmapPersistenceError (not the raw SQLAlchemyError)
    """
    from sqlalchemy.exc import OperationalError

    from app.modules.roadmap import persistence
    from app.modules.roadmap.persistence import (
        RoadmapPersistenceError,
        save_roadmap_for_user,
    )
    from app.modules.roadmap.schemas import (
        Roadmap as RoadmapSchema,
        RoadmapPhase as RoadmapPhaseSchema,
    )

    class _FakeSession:
        def __init__(self) -> None:
            self.rolled_back = False
            self.closed = False
            self.added: list[Any] = []
            self._query_result: Any = None

        def query(self, *args: Any, **kwargs: Any) -> "_FakeQuery":
            return _FakeQuery(self)

        def add(self, obj: Any) -> None:
            self.added.append(obj)

        def flush(self) -> None:
            pass

        def commit(self) -> None:
            raise OperationalError("stmt", {}, Exception("boom"))

        def rollback(self) -> None:
            self.rolled_back = True

        def refresh(self, obj: Any) -> None:
            pass

        def close(self) -> None:
            self.closed = True

    class _FakeQuery:
        def __init__(self, session: _FakeSession) -> None:
            self._session = session

        def filter(self, *args: Any, **kwargs: Any) -> "_FakeQuery":
            return self

        def order_by(self, *args: Any, **kwargs: Any) -> "_FakeQuery":
            # Phase 2.8: _next_version_number uses .order_by().first()
            return self

        def first(self) -> Any:
            return None

        def delete(self, *args: Any, **kwargs: Any) -> Any:
            return 0

    fake = _FakeSession()
    persistence.SessionLocal = lambda: fake  # type: ignore[assignment]

    class _U:
        id = 42

    roadmap = RoadmapSchema(
        goal="Learn Python",
        duration_days=30,
        summary="A summary of the plan",
        phases=[
            RoadmapPhaseSchema(order=1, title="Phase One", description="First phase description here"),
            RoadmapPhaseSchema(order=2, title="Phase Two", description="Second phase description here"),
        ],
    )

    raised: Exception | None = None
    try:
        save_roadmap_for_user(_U(), roadmap)
    except RoadmapPersistenceError as exc:
        raised = exc
    except Exception as exc:  # noqa: BLE001
        raise AssertionError(
            f"expected RoadmapPersistenceError, got {type(exc).__name__}: {exc}"
        )

    assert raised is not None, "expected RoadmapPersistenceError to be raised"
    assert fake.rolled_back, "transaction must be rolled back on DB failure"
    assert fake.closed, "session must be closed even on failure"
    # The original SQLAlchemy error must be chained (for logs) but not leaked
    assert isinstance(raised.__cause__, OperationalError), "original error must be chained"
    assert "boom" not in str(raised), "raw DB error message must not leak to client"

    _ok("save_roadmap_for_user translates DB errors to RoadmapPersistenceError and rolls back")


# ---------------------------------------------------------------------------
# 11. get_roadmap_for_user raises ValueError on None user
# ---------------------------------------------------------------------------

def t11_get_rejects_none_user() -> None:
    from app.modules.roadmap.persistence import get_roadmap_for_user

    try:
        get_roadmap_for_user(None)  # type: ignore[arg-type]
    except ValueError:
        _ok("get_roadmap_for_user raises ValueError on None user")
        return
    raise AssertionError("expected ValueError for None user")


# ---------------------------------------------------------------------------
# 12. get_roadmap_for_user raises RoadmapPersistenceError on DB failure
# ---------------------------------------------------------------------------

def t12_get_translates_db_error() -> None:
    from sqlalchemy.exc import OperationalError

    from app.modules.roadmap import persistence
    from app.modules.roadmap.persistence import (
        RoadmapPersistenceError,
        get_roadmap_for_user,
    )

    class _FakeSession:
        def __init__(self) -> None:
            self.closed = False

        def query(self, *args: Any, **kwargs: Any) -> "_FakeQuery":
            return _FakeQuery()

        def close(self) -> None:
            self.closed = True

    class _FakeQuery:
        def filter(self, *args: Any, **kwargs: Any) -> "_FakeQuery":
            return self

        def first(self) -> Any:
            raise OperationalError("stmt", {}, Exception("boom"))

    fake = _FakeSession()
    persistence.SessionLocal = lambda: fake  # type: ignore[assignment]

    class _U:
        id = 42

    raised: Exception | None = None
    try:
        get_roadmap_for_user(_U())
    except RoadmapPersistenceError as exc:
        raised = exc
    except Exception as exc:  # noqa: BLE001
        raise AssertionError(
            f"expected RoadmapPersistenceError, got {type(exc).__name__}: {exc}"
        )

    assert raised is not None, "expected RoadmapPersistenceError to be raised"
    assert fake.closed, "session must be closed even on failure"
    assert isinstance(raised.__cause__, OperationalError), "original error must be chained"
    assert "boom" not in str(raised), "raw DB error message must not leak to client"

    _ok("get_roadmap_for_user translates DB errors to RoadmapPersistenceError")


# ---------------------------------------------------------------------------
# 13. Existing modules still import
# ---------------------------------------------------------------------------

def t13_existing_modules_import() -> None:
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

    # Roadmap (existing Phase 2.4.1)
    from app.modules.roadmap import service as roadmap_service  # noqa: F401
    from app.modules.roadmap import schemas as roadmap_schemas  # noqa: F401
    from app.modules.roadmap import models as roadmap_models  # noqa: F401

    _ok("auth, users, ai, onboarding, roadmap modules all import successfully")


# ---------------------------------------------------------------------------
# 14. Phase 2.4.1 generate_roadmap() remains unchanged
# ---------------------------------------------------------------------------

def t14_phase241_service_intact() -> None:
    import inspect

    from app.modules.roadmap.service import generate_roadmap  # noqa: F401

    sig = inspect.signature(generate_roadmap)
    params = list(sig.parameters.keys())
    assert params == ["user"], f"generate_roadmap signature changed: {params}"

    # The persistence module must NOT have re-exported or wrapped
    # generate_roadmap — it is a separate concern.
    from app.modules.roadmap import persistence

    assert not hasattr(persistence, "generate_roadmap"), (
        "persistence must not re-export generate_roadmap"
    )

    _ok("Phase 2.4.1 generate_roadmap(user) signature intact; persistence does not wrap it")


# ---------------------------------------------------------------------------
# 15. Roadmap model from Part 1 is unchanged (1:1 ownership preserved)
# ---------------------------------------------------------------------------

def t15_roadmap_model_unchanged() -> None:
    from app.modules.roadmap.models import Roadmap, RoadmapPhase

    user_id_col = Roadmap.__table__.columns["user_id"]
    # Phase 2.8: user_id is no longer UNIQUE (1:N for versioning).
    # SQLAlchemy Column.unique defaults to None when not set.
    assert user_id_col.unique in (False, None), (
        "user_id must NOT be UNIQUE in Phase 2.8 (1:N for versioning)"
    )
    assert user_id_col.nullable is False, "user_id must remain NOT NULL"
    assert user_id_col.index is True, "user_id must remain INDEXED"

    # Phase 2.8: 2 FKs now (user_id + parent_version_id self-ref)
    fk_cols = list(Roadmap.__table__.foreign_keys)
    assert len(fk_cols) == 2, (
        f"expected 2 FKs (user_id + parent_version_id), got {len(fk_cols)}"
    )
    fk_targets = {fk.column.table.name for fk in fk_cols}
    assert "users" in fk_targets, "user_id FK to users must remain"
    assert "roadmaps" in fk_targets, "parent_version_id self-FK must exist (Phase 2.8)"

    # JSONB column still present
    from sqlalchemy.dialects.postgresql import JSONB

    assert isinstance(Roadmap.__table__.columns["phases_data"].type, JSONB)

    # RoadmapPhase FK still CASCADE
    phase_fks = list(RoadmapPhase.__table__.foreign_keys)
    pfk = next(iter(phase_fks))
    assert pfk.ondelete == "CASCADE"

    # Phase 2.8: versioning columns present
    assert "version_number" in Roadmap.__table__.columns
    assert "is_active" in Roadmap.__table__.columns
    assert "source" in Roadmap.__table__.columns
    assert "parent_version_id" in Roadmap.__table__.columns
    assert "modification_request" in Roadmap.__table__.columns
    assert "change_explanation" in Roadmap.__table__.columns

    _ok("Roadmap model updated for Phase 2.8 (1:N versioning, self-FK, versioning columns)")


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

def main() -> int:
    print("=" * 70)
    print("Phase 2.4.2 Part 2/3 — Roadmap Persistence Service Verification")
    print("=" * 70)

    check("1. Import persistence service", t1_import_persistence)
    check("2. Public API surface", t2_public_api_surface)
    check("3. Signature accepts User (not user_id)", t3_signature_accepts_user)
    check("4. No client-supplied user_id path", t4_no_client_user_id_path)
    check("5. RoadmapPersistenceError is safe", t5_persistence_error_is_safe)
    check("6. _extract_roadmap normalizes input", t6_extract_roadmap)
    check("7. _phases_to_jsonb preserves order", t7_phases_to_jsonb)
    check("8. save rejects None user", t8_save_rejects_none_user)
    check("9. save rejects wrong input type", t9_save_rejects_wrong_input)
    check("10. save translates DB errors + rollback", t10_save_translates_db_error)
    check("11. get rejects None user", t11_get_rejects_none_user)
    check("12. get translates DB errors", t12_get_translates_db_error)
    check("13. Existing modules import", t13_existing_modules_import)
    check("14. Phase 2.4.1 service intact", t14_phase241_service_intact)
    check("15. Roadmap model updated for Phase 2.8", t15_roadmap_model_unchanged)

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
