"""
Phase 2.4.2 Part 1/3 — Verification Script
------------------------------------------
Verifies the minimum roadmap persistence model foundation:

  1. Model imports successfully.
  2. SQLAlchemy metadata recognizes the model.
  3. Foreign keys are valid (user_id + parent_version_id self-ref).
  4. Ownership constraint is valid (NOT NULL + indexed; 1:N for versioning).
  5. Persisted structure can represent the Phase 2.4.1 Roadmap.
  6. Existing modules (auth, users, ai, onboarding) still import.
  7. No regressions in existing model registration.
  8. Phase 2.4.1 service signature is intact.

NOTE: Phase 2.8 changed the ownership model from 1:1 to 1:N to support
non-destructive versioning. user_id is no longer UNIQUE; instead, each
user can have multiple roadmap versions, with exactly one marked
is_active=True at any time. A self-referential parent_version_id FK
tracks version lineage.

This script does NOT touch the database. It only inspects the
SQLAlchemy declarative metadata in-process.
"""

from __future__ import annotations

import sys
import traceback
from datetime import datetime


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
# 1. Import the new model
# ---------------------------------------------------------------------------

def t1_import_new_model() -> None:
    from app.modules.roadmap.models import Roadmap, RoadmapPhase  # noqa: F401
    _ok("imported app.modules.roadmap.models (Roadmap, RoadmapPhase)")


# ---------------------------------------------------------------------------
# 2. SQLAlchemy metadata recognizes the model
# ---------------------------------------------------------------------------

def t2_metadata_registration() -> None:
    from app.database.base import Base
    from app.modules.roadmap.models import Roadmap, RoadmapPhase

    tables = set(Base.metadata.tables.keys())
    assert "roadmaps" in tables, f"roadmaps not in metadata: {tables}"
    assert "roadmap_phases" in tables, f"roadmap_phases not in metadata: {tables}"
    _ok(f"metadata tables: {sorted(tables)}")


# ---------------------------------------------------------------------------
# 3. Foreign keys are valid (user_id + parent_version_id self-ref)
# ---------------------------------------------------------------------------

def t3_fk_to_users() -> None:
    from app.modules.roadmap.models import Roadmap

    fk_cols = list(Roadmap.__table__.foreign_keys)
    # Phase 2.8: Roadmap now has 2 FKs (user_id -> users, parent_version_id -> roadmaps self-ref)
    assert len(fk_cols) == 2, f"expected 2 FKs on Roadmap (user_id + parent_version_id), got {len(fk_cols)}"

    # Find the user_id FK
    user_fk = None
    parent_fk = None
    for fk in fk_cols:
        if fk.column.table.name == "users":
            user_fk = fk
        elif fk.column.table.name == "roadmaps":
            parent_fk = fk

    assert user_fk is not None, "user_id FK to users missing"
    assert user_fk.column.name == "id", f"FK column is {user_fk.column.name}, expected id"
    assert user_fk.ondelete == "CASCADE", f"FK ondelete is {user_fk.ondelete}, expected CASCADE"
    _ok("Roadmap.user_id -> users.id (ON DELETE CASCADE)")

    # Phase 2.8: self-referential parent_version_id FK for version lineage
    assert parent_fk is not None, "parent_version_id self-FK missing"
    assert parent_fk.column.name == "id", f"parent FK column is {parent_fk.column.name}, expected id"
    _ok("Roadmap.parent_version_id -> roadmaps.id (self-referential, version lineage)")

    # RoadmapPhase FK
    from app.modules.roadmap.models import RoadmapPhase

    phase_fks = list(RoadmapPhase.__table__.foreign_keys)
    assert len(phase_fks) == 1, f"expected 1 FK on RoadmapPhase, got {len(phase_fks)}"
    pfk = next(iter(phase_fks))
    assert pfk.column.table.name == "roadmaps", f"phase FK target is {pfk.column.table.name}"
    assert pfk.ondelete == "CASCADE", f"phase FK ondelete is {pfk.ondelete}"
    _ok("RoadmapPhase.roadmap_id -> roadmaps.id (ON DELETE CASCADE)")


# ---------------------------------------------------------------------------
# 4. Ownership constraint is valid (NOT NULL + indexed; 1:N for versioning)
# ---------------------------------------------------------------------------

def t4_ownership_constraint() -> None:
    from app.modules.roadmap.models import Roadmap

    user_id_col = Roadmap.__table__.columns["user_id"]
    # Phase 2.8: user_id is NOT unique (1:N for versioning history)
    # Note: SQLAlchemy Column.unique defaults to None (not False) when not set
    assert user_id_col.unique in (False, None), (
        f"user_id must NOT be unique (1:N for versioning), got unique={user_id_col.unique}"
    )
    assert user_id_col.nullable is False, "user_id must be NOT NULL"
    assert user_id_col.index is True, "user_id must be indexed"
    _ok("Roadmap.user_id is NOT NULL, INDEXED (1:N ownership for versioning)")

    # Phase 2.8: verify versioning columns exist
    required_cols = {"version_number", "is_active", "source", "parent_version_id"}
    actual_cols = set(c.name for c in Roadmap.__table__.columns)
    missing = required_cols - actual_cols
    assert not missing, f"Phase 2.8 versioning columns missing: {missing}"
    _ok(f"Phase 2.8 versioning columns present: {sorted(required_cols)}")


# ---------------------------------------------------------------------------
# 5. Persisted structure can represent the Phase 2.4.1 Roadmap
# ---------------------------------------------------------------------------

def t5_structure_representation() -> None:
    from app.modules.roadmap.models import Roadmap, RoadmapPhase
    from app.modules.roadmap.schemas import Roadmap as RoadmapSchema

    # Required Roadmap fields per Phase 2.4.1 schema
    required_top = {"goal", "duration_days", "summary", "phases"}
    schema_fields = set(RoadmapSchema.model_fields.keys())
    missing_top = required_top - schema_fields
    assert not missing_top, f"Phase 2.4.1 Roadmap missing fields: {missing_top}"

    # Required RoadmapPhase fields per Phase 2.4.1 schema
    from app.modules.roadmap.schemas import RoadmapPhase as RoadmapPhaseSchema

    required_phase = {"order", "title", "description"}
    phase_schema_fields = set(RoadmapPhaseSchema.model_fields.keys())
    missing_phase = required_phase - phase_schema_fields
    assert not missing_phase, f"Phase 2.4.1 RoadmapPhase missing fields: {missing_phase}"

    # DB columns on Roadmap
    db_cols = set(c.name for c in Roadmap.__table__.columns)
    # We persist goal, duration_days, summary, and phases_data (JSONB)
    for f in ("goal", "duration_days", "summary", "phases_data"):
        assert f in db_cols, f"Roadmap DB missing column: {f}"

    # DB columns on RoadmapPhase
    phase_db_cols = set(c.name for c in RoadmapPhase.__table__.columns)
    for f in ("order", "title", "description"):
        assert f in phase_db_cols, f"RoadmapPhase DB missing column: {f}"

    # JSONB column type
    from sqlalchemy.dialects.postgresql import JSONB

    assert isinstance(
        Roadmap.__table__.columns["phases_data"].type, JSONB
    ), "phases_data must be JSONB"
    _ok("DB model can represent Phase 2.4.1 Roadmap (goal, duration_days, summary, phases)")


# ---------------------------------------------------------------------------
# 6. Existing modules still import
# ---------------------------------------------------------------------------

def t6_existing_modules_import() -> None:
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

    _ok("auth, users, ai, onboarding, roadmap modules all import successfully")


# ---------------------------------------------------------------------------
# 7. No regressions in existing model registration
# ---------------------------------------------------------------------------

def t7_no_regressions_in_metadata() -> None:
    from app.database.base import Base
    from app.modules.users.models import User
    from app.modules.onboarding.models import OnboardingState

    tables = set(Base.metadata.tables.keys())
    assert "users" in tables, "users table missing from metadata"
    assert "onboarding_states" in tables, "onboarding_states table missing from metadata"
    assert "roadmaps" in tables, "roadmaps table missing from metadata"
    assert "roadmap_phases" in tables, "roadmap_phases table missing from metadata"
    _ok(f"all expected tables registered: {sorted(tables)}")


# ---------------------------------------------------------------------------
# 8. Phase 2.4.1 service is unchanged (sanity check)
# ---------------------------------------------------------------------------

def t8_phase241_service_intact() -> None:
    from app.modules.roadmap.service import generate_roadmap  # noqa: F401
    import inspect

    sig = inspect.signature(generate_roadmap)
    params = list(sig.parameters.keys())
    assert params == ["user"], f"generate_roadmap signature changed: {params}"
    _ok("Phase 2.4.1 generate_roadmap(user) signature intact")


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

def main() -> int:
    print("=" * 70)
    print("Phase 2.4.2 Part 1/3 — Roadmap Persistence Foundation Verification")
    print("=" * 70)

    check("1. Import new model", t1_import_new_model)
    check("2. Metadata registration", t2_metadata_registration)
    check("3. Foreign keys valid", t3_fk_to_users)
    check("4. Ownership constraint", t4_ownership_constraint)
    check("5. Structure representation", t5_structure_representation)
    check("6. Existing modules import", t6_existing_modules_import)
    check("7. No metadata regressions", t7_no_regressions_in_metadata)
    check("8. Phase 2.4.1 service intact", t8_phase241_service_intact)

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
