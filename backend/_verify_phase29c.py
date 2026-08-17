"""
Phase 2.9c - Nova AI Evaluation Foundation
------------------------------------------
Verifies that the AI evaluation layer is safe, isolated,
ownership-checked, idempotent, and non-destructive.

This phase introduces:
  - AIEvaluation persistence model
  - Attempt-quality and reflection-quality AI evaluation
  - GET /api/v1/evaluations/attempts/{attempt_id}
  - GET /api/v1/evaluations/attempts/{attempt_id}/{evaluation_type}
  - Automatic evaluation triggers from mission completion/reflection

The verification covers:
   1.  All Phase 2.9c files exist.
   2.  AIEvaluation model is registered with Base.metadata.
   3.  AIEvaluation has UNIQUE(mission_attempt_id, evaluation_type).
   4.  AIEvaluation has required indexes.
   5.  AttemptQualityOutput schema validates correctly.
   6.  AttemptQualityOutput rejects score out of range.
   7.  AttemptQualityOutput rejects invalid evidence_strength.
   8.  AttemptQualityOutput enforces insufficient->score=0 invariant.
   9.  AttemptQualityOutput rejects too-long feedback.
  10.  AttemptQualityOutput rejects too many list items.
  11.  AttemptQualityOutput rejects too-long list items.
  12.  AttemptQualityOutput rejects extra fields.
  13.  ReflectionQualityOutput schema validates correctly.
  14.  ReflectionQualityOutput rejects score out of range.
  15.  ReflectionQualityOutput rejects too-long feedback.
  16.  ReflectionQualityOutput rejects too many list items.
  17.  EvaluationResponse schema does not expose raw_ai_output.
  18.  EvaluationResponse schema does not expose error_message.
  19.  create_pending_evaluation creates a PENDING row.
  20.  create_pending_evaluation is idempotent (returns existing row).
  21.  create_pending_evaluation rejects unknown evaluation_type.
  22.  create_pending_evaluation rejects None user.
  23.  update_evaluation_status transitions PENDING -> COMPLETED.
  24.  update_evaluation_status transitions PENDING -> FAILED.
  25.  update_evaluation_status is no-op for non-PENDING rows.
  26.  update_evaluation_status rejects COMPLETED without score.
  27.  update_evaluation_status rejects FAILED without error_message.
  28.  update_evaluation_status rejects unknown status.
  29.  get_evaluations_for_attempt returns empty list when none exist.
  30.  get_evaluations_for_attempt returns only user's evaluations.
  31.  get_evaluation_by_type returns None when not found.
  32.  get_evaluation_by_type returns only user's evaluations.
  33.  get_evaluation_by_type rejects unknown evaluation_type.
  34.  evaluate_attempt_quality creates and completes an evaluation.
  35.  evaluate_attempt_quality is idempotent (returns existing row).
  36.  evaluate_attempt_quality marks FAILED on invalid AI output.
  37.  evaluate_attempt_quality marks FAILED on provider error.
  38.  evaluate_reflection_quality creates and completes an evaluation.
  39.  evaluate_reflection_quality is idempotent.
  40.  evaluate_reflection_quality marks FAILED on invalid AI output.
  41.  trigger_attempt_evaluation_for_user returns None on failure.
  42.  trigger_reflection_evaluation_for_user returns None on failure.
  43.  trigger_attempt_evaluation_for_user returns None on None user.
  44.  trigger_reflection_evaluation_for_user returns None on None user.
  45.  GET /evaluations/attempts/{id} route exists.
  46.  GET /evaluations/attempts/{id}/{type} route exists.
  47.  GET /evaluations/attempts/{id} requires authentication.
  48.  GET /evaluations/attempts/{id}/{type} requires authentication.
  49.  GET /evaluations/attempts/{id} rejects foreign-owned attempt (404).
  50.  GET /evaluations/attempts/{id}/{type} rejects foreign-owned attempt (404).
  51.  GET /evaluations/attempts/{id} rejects nonexistent attempt (404).
  52.  GET /evaluations/attempts/{id}/{type} rejects nonexistent attempt (404).
  53.  GET /evaluations/attempts/{id} returns empty list when no evaluations.
  54.  GET /evaluations/attempts/{id} returns evaluations for owned attempt.
  55.  GET /evaluations/attempts/{id}/{type} returns specific evaluation.
  56.  GET /evaluations/attempts/{id}/{type} returns 404 when type not found.
  57.  GET /evaluations/attempts/{id}/{type} rejects invalid type (422).
  58.  GET /evaluations/attempts/{id} response does not expose raw_ai_output.
  59.  GET /evaluations/attempts/{id} response does not expose error_message.
  60.  POST /missions/{id}/complete triggers attempt evaluation.
  61.  POST /missions/{id}/reflection triggers reflection evaluation.
  62.  AI failure does NOT roll back mission completion.
  63.  AI failure does NOT roll back reflection.
  64.  Router has no direct DB operations.
  65.  Router has no direct AI provider calls.
  66.  No background jobs are introduced.
  67.  No sensitive logging is introduced.
  68.  Phase 2.9a POST /missions remains functional (regression).
  69.  Phase 2.9a GET /missions/today remains functional (regression).
  70.  Phase 2.9b POST /missions/{id}/complete remains functional (regression).
  71.  Phase 2.9b POST /missions/{id}/reflection remains functional (regression).
  72.  Phase 2.8 PATCH /roadmaps/{id} remains functional (regression).

This script does NOT make real AI provider calls. It uses an in-memory
SQLite engine and monkeypatches the AI provider to return controlled
responses.
"""

from __future__ import annotations

import inspect
import os
import sys
import traceback
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock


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
    missions and evaluations routers mounted. Returns
    (app, TestSession, engine).
    """
    from fastapi import FastAPI
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.core import dependencies as core_dependencies
    from app.database import base as db_base
    from app.database import session as db_session
    from app.modules.evaluations import persistence as evaluations_persistence
    from app.modules.evaluations.router import router as evaluations_router
    from app.modules.missions import persistence as missions_persistence
    from app.modules.missions.router import router as missions_router
    from app.modules.roadmap import persistence as roadmap_persistence
    from app.modules.roadmap.router import router as roadmap_router
    from app.modules.users import service as users_service

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    db_base.Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)

    missions_persistence.SessionLocal = TestSession  # type: ignore[assignment]
    roadmap_persistence.SessionLocal = TestSession  # type: ignore[assignment]
    evaluations_persistence.SessionLocal = TestSession  # type: ignore[assignment]
    db_session.SessionLocal = TestSession  # type: ignore[assignment]
    core_dependencies.SessionLocal = TestSession  # type: ignore[assignment]
    # users/service.py captured SessionLocal at import time via
    # `from app.database.session import SessionLocal`, so we must
    # also rebind it on the users_service module to point at TestSession.
    users_service.SessionLocal = TestSession  # type: ignore[assignment]

    app = FastAPI()
    app.include_router(missions_router, prefix="/missions")
    app.include_router(evaluations_router, prefix="/evaluations")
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


def _seed_user_profile(TestSession, user_id: int, future_goal: str = "Learn Python") -> None:
    """
    Seed a Profile with a future_goal for the given user. This is
    required for POST /missions to succeed (the mission generation
    service requires a user profile with a goal).
    """
    from app.modules.users.models import Profile, User

    s = TestSession()
    try:
        user = s.get(User, user_id)
        profile = Profile(
            user_id=user_id,
            name="Test User",
            age=25,
            skills="Python basics",
            interests="Learning",
            future_goal=future_goal,
        )
        s.add(profile)
        s.commit()
    finally:
        s.close()


def _make_attempt_quality_response() -> str:
    """Build a valid JSON string for an attempt-quality evaluation."""
    import json
    return json.dumps({
        "score": 75,
        "evidence_strength": "moderate",
        "feedback": "The attempt shows reasonable progress.",
        "strengths": ["Clear focus", "Good effort"],
        "concerns": ["Could be more thorough"],
    })


def _make_reflection_quality_response() -> str:
    """Build a valid JSON string for a reflection-quality evaluation."""
    import json
    return json.dumps({
        "score": 80,
        "specificity": 75,
        "depth": 70,
        "actionable_insight": 85,
        "feedback": "The reflection is thoughtful and specific.",
        "strengths": ["Honest self-assessment"],
        "suggestions": ["Consider next steps"],
    })


def _mock_ai_provider_success() -> Any:
    """
    Return a mock that replaces app.modules.ai.providers.complete
    with a function that returns a successful ProviderResult.
    """
    from app.modules.ai.providers import ProviderResult

    def _fake_complete(messages):
        # Detect which evaluation type by inspecting the user prompt.
        user_content = ""
        for m in messages:
            if m.get("role") == "user":
                user_content = str(m.get("content", ""))
                break

        content = ""
        # 1. Mission Generation (t68)
        if "generate my daily mission set now" in user_content.lower():
            res = _make_valid_mission_set()
            import json
            missions_data = [m.model_dump() for m in res.missions]
            missions_json = json.dumps({"missions": missions_data})
            print(f"DEBUG: returning content for mission generation")
            content = f"I have generated your missions.\n\n```json\n{missions_json}\n```"
        # 2. Roadmap Modification (t72)
        elif "make phase 2 focus on typescript instead of javascript" in user_content.lower():
            res = _make_valid_roadmap(goal="Learn TypeScript")
            roadmap_json = res.roadmap.model_dump_json()
            content = f"I have updated your roadmap.\n\n```json\n{roadmap_json}\n```"
        # 3. Attempt Quality (evaluation)
        elif "attempt at the mission" in user_content.lower():
            json_str = _make_attempt_quality_response()
            content = f"```json\n{json_str}\n```"
        # 4. Reflection Quality (evaluation)
        elif "reflection on the mission" in user_content.lower():
            json_str = _make_reflection_quality_response()
            content = f"```json\n{json_str}\n```"
        else:
            # Default fallback for any other prompts
            content = f"```json\n{_make_reflection_quality_response()}\n```"

        return ProviderResult(content=content, provider="mock", model="mock-1")

    return _fake_complete


def _mock_ai_provider_invalid_json() -> Any:
    """Return a mock that returns invalid JSON."""
    from app.modules.ai.providers import ProviderResult

    def _fake_complete(messages):
        return ProviderResult(
            content="This is not valid JSON at all.",
            provider="mock",
            model="mock-1",
        )

    return _fake_complete


def _mock_ai_provider_provider_error() -> Any:
    """Return a mock that raises a ProviderError."""
    from app.modules.ai.providers import ProviderError

    def _fake_complete(messages):
        raise ProviderError("Simulated provider failure.")

    return _fake_complete


# ---------------------------------------------------------------------------
# Tests t1 - t4: file existence and model registration
# ---------------------------------------------------------------------------

def t1_all_phase29c_files_exist() -> None:
    """All Phase 2.9c files must exist."""
    base = Path(__file__).resolve().parent / "app" / "modules" / "evaluations"
    required = [
        "__init__.py",
        "models.py",
        "schemas.py",
        "persistence.py",
        "prompts.py",
        "service.py",
        "integration.py",
        "router.py",
    ]
    for fname in required:
        path = base / fname
        assert path.exists(), f"missing file: {path}"


def t2_ai_evaluation_model_registered() -> None:
    """AIEvaluation must be registered with Base.metadata."""
    from app.database.base import Base
    from app.modules.evaluations.models import AIEvaluation

    assert "ai_evaluations" in Base.metadata.tables, (
        "ai_evaluations table not registered with Base.metadata"
    )
    assert AIEvaluation.__tablename__ == "ai_evaluations"


def t3_ai_evaluation_has_unique_constraint() -> None:
    """AIEvaluation must have UNIQUE(mission_attempt_id, evaluation_type)."""
    from app.modules.evaluations.models import AIEvaluation

    table = AIEvaluation.__table__
    unique_constraints = list(table.constraints)
    found = False
    for uc in unique_constraints:
        cols = [c.name for c in uc.columns]
        if "mission_attempt_id" in cols and "evaluation_type" in cols:
            found = True
            break
    assert found, (
        f"UNIQUE(mission_attempt_id, evaluation_type) not found. "
        f"Constraints: {unique_constraints}"
    )


def t4_ai_evaluation_has_indexes() -> None:
    """AIEvaluation must have required indexes."""
    from app.modules.evaluations.models import AIEvaluation

    table = AIEvaluation.__table__
    index_names = {idx.name for idx in table.indexes}
    assert "idx_ai_evaluations_user_id" in index_names, (
        f"idx_ai_evaluations_user_id not found. Indexes: {index_names}"
    )
    assert "idx_ai_evaluations_user_created" in index_names, (
        f"idx_ai_evaluations_user_created not found. Indexes: {index_names}"
    )


# ---------------------------------------------------------------------------
# Tests t5 - t12: AttemptQualityOutput schema
# ---------------------------------------------------------------------------

def t5_attempt_quality_output_validates() -> None:
    """AttemptQualityOutput must validate a correct payload."""
    from app.modules.evaluations.schemas import AttemptQualityOutput

    payload = {
        "score": 75,
        "evidence_strength": "moderate",
        "feedback": "Good attempt.",
        "strengths": ["Clear focus"],
        "concerns": ["Could be more thorough"],
    }
    out = AttemptQualityOutput.model_validate(payload)
    assert out.score == 75
    assert out.evidence_strength == "moderate"


def t6_attempt_quality_output_rejects_score_out_of_range() -> None:
    """AttemptQualityOutput must reject score < 0 or > 100."""
    from pydantic import ValidationError
    from app.modules.evaluations.schemas import AttemptQualityOutput

    for bad_score in [-1, 101, 200]:
        try:
            AttemptQualityOutput.model_validate({
                "score": bad_score,
                "evidence_strength": "moderate",
                "feedback": "x",
            })
            assert False, f"score={bad_score} should have been rejected"
        except ValidationError:
            pass


def t7_attempt_quality_output_rejects_invalid_evidence_strength() -> None:
    """AttemptQualityOutput must reject invalid evidence_strength values."""
    from pydantic import ValidationError
    from app.modules.evaluations.schemas import AttemptQualityOutput

    for bad in ["STRONG", "Moderate", "very_strong", ""]:
        try:
            AttemptQualityOutput.model_validate({
                "score": 50,
                "evidence_strength": bad,
                "feedback": "x",
            })
            assert False, f"evidence_strength={bad!r} should have been rejected"
        except ValidationError:
            pass


def t8_attempt_quality_output_enforces_insufficient_invariant() -> None:
    """AttemptQualityOutput must enforce score=0 when evidence_strength=insufficient."""
    from pydantic import ValidationError
    from app.modules.evaluations.schemas import AttemptQualityOutput

    # score=0 with insufficient is OK
    out = AttemptQualityOutput.model_validate({
        "score": 0,
        "evidence_strength": "insufficient",
        "feedback": "No evidence.",
    })
    assert out.score == 0

    # score>0 with insufficient must fail
    try:
        AttemptQualityOutput.model_validate({
            "score": 50,
            "evidence_strength": "insufficient",
            "feedback": "x",
        })
        assert False, "score>0 with insufficient should have been rejected"
    except ValidationError:
        pass


def t9_attempt_quality_output_rejects_too_long_feedback() -> None:
    """AttemptQualityOutput must reject feedback > 500 chars."""
    from pydantic import ValidationError
    from app.modules.evaluations.schemas import AttemptQualityOutput

    try:
        AttemptQualityOutput.model_validate({
            "score": 50,
            "evidence_strength": "moderate",
            "feedback": "x" * 501,
        })
        assert False, "feedback > 500 chars should have been rejected"
    except ValidationError:
        pass


def t10_attempt_quality_output_rejects_too_many_list_items() -> None:
    """AttemptQualityOutput must reject lists with > 3 items."""
    from pydantic import ValidationError
    from app.modules.evaluations.schemas import AttemptQualityOutput

    try:
        AttemptQualityOutput.model_validate({
            "score": 50,
            "evidence_strength": "moderate",
            "feedback": "x",
            "strengths": ["a", "b", "c", "d"],
        })
        assert False, "strengths with 4 items should have been rejected"
    except ValidationError:
        pass


def t11_attempt_quality_output_rejects_too_long_list_items() -> None:
    """AttemptQualityOutput must reject list items > 100 chars."""
    from pydantic import ValidationError
    from app.modules.evaluations.schemas import AttemptQualityOutput

    try:
        AttemptQualityOutput.model_validate({
            "score": 50,
            "evidence_strength": "moderate",
            "feedback": "x",
            "strengths": ["x" * 101],
        })
        assert False, "list item > 100 chars should have been rejected"
    except ValidationError:
        pass


def t12_attempt_quality_output_rejects_extra_fields() -> None:
    """AttemptQualityOutput must reject extra fields (extra='forbid')."""
    from pydantic import ValidationError
    from app.modules.evaluations.schemas import AttemptQualityOutput

    try:
        AttemptQualityOutput.model_validate({
            "score": 50,
            "evidence_strength": "moderate",
            "feedback": "x",
            "extra_field": "should be rejected",
        })
        assert False, "extra field should have been rejected"
    except ValidationError:
        pass


# ---------------------------------------------------------------------------
# Tests t13 - t16: ReflectionQualityOutput schema
# ---------------------------------------------------------------------------

def t13_reflection_quality_output_validates() -> None:
    """ReflectionQualityOutput must validate a correct payload."""
    from app.modules.evaluations.schemas import ReflectionQualityOutput

    payload = {
        "score": 80,
        "specificity": 75,
        "depth": 70,
        "actionable_insight": 85,
        "feedback": "Good reflection.",
        "strengths": ["Honest"],
        "suggestions": ["Next steps"],
    }
    out = ReflectionQualityOutput.model_validate(payload)
    assert out.score == 80
    assert out.specificity == 75


def t14_reflection_quality_output_rejects_score_out_of_range() -> None:
    """ReflectionQualityOutput must reject score < 0 or > 100."""
    from pydantic import ValidationError
    from app.modules.evaluations.schemas import ReflectionQualityOutput

    for bad_score in [-1, 101]:
        try:
            ReflectionQualityOutput.model_validate({
                "score": bad_score,
                "specificity": 50,
                "depth": 50,
                "actionable_insight": 50,
                "feedback": "x",
            })
            assert False, f"score={bad_score} should have been rejected"
        except ValidationError:
            pass


def t15_reflection_quality_output_rejects_too_long_feedback() -> None:
    """ReflectionQualityOutput must reject feedback > 500 chars."""
    from pydantic import ValidationError
    from app.modules.evaluations.schemas import ReflectionQualityOutput

    try:
        ReflectionQualityOutput.model_validate({
            "score": 50,
            "specificity": 50,
            "depth": 50,
            "actionable_insight": 50,
            "feedback": "x" * 501,
        })
        assert False, "feedback > 500 chars should have been rejected"
    except ValidationError:
        pass


def t16_reflection_quality_output_rejects_too_many_list_items() -> None:
    """ReflectionQualityOutput must reject lists with > 3 items."""
    from pydantic import ValidationError
    from app.modules.evaluations.schemas import ReflectionQualityOutput

    try:
        ReflectionQualityOutput.model_validate({
            "score": 50,
            "specificity": 50,
            "depth": 50,
            "actionable_insight": 50,
            "feedback": "x",
            "suggestions": ["a", "b", "c", "d"],
        })
        assert False, "suggestions with 4 items should have been rejected"
    except ValidationError:
        pass


# ---------------------------------------------------------------------------
# Tests t17 - t18: EvaluationResponse schema safety
# ---------------------------------------------------------------------------

def t17_evaluation_response_does_not_expose_raw_ai_output() -> None:
    """EvaluationResponse must not have a raw_ai_output field."""
    from app.modules.evaluations.schemas import EvaluationResponse

    fields = set(EvaluationResponse.model_fields.keys())
    assert "raw_ai_output" not in fields, (
        f"EvaluationResponse must not expose raw_ai_output. Fields: {fields}"
    )


def t18_evaluation_response_does_not_expose_error_message() -> None:
    """EvaluationResponse must not have an error_message field."""
    from app.modules.evaluations.schemas import EvaluationResponse

    fields = set(EvaluationResponse.model_fields.keys())
    assert "error_message" not in fields, (
        f"EvaluationResponse must not expose error_message. Fields: {fields}"
    )


# ---------------------------------------------------------------------------
# Tests t19 - t33: persistence layer
# ---------------------------------------------------------------------------

def t19_create_pending_evaluation_creates_pending_row() -> None:
    """create_pending_evaluation must create a PENDING row."""
    from app.modules.evaluations.models import (
        AIEvaluation,
        EVAL_TYPE_ATTEMPT_QUALITY,
        STATUS_PENDING,
    )
    from app.modules.evaluations.persistence import create_pending_evaluation
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u19@example.com")

    s = TestSession()
    try:
        user = s.get(User, user_id)
        row = create_pending_evaluation(
            user=user,
            mission_attempt_id=1,
            evaluation_type=EVAL_TYPE_ATTEMPT_QUALITY,
            model_version="mock-1",
            prompt_version="attempt_quality_v1",
        )
        assert row.id is not None
        assert row.status == STATUS_PENDING
        assert row.user_id == user_id
        assert row.mission_attempt_id == 1
        assert row.evaluation_type == EVAL_TYPE_ATTEMPT_QUALITY
    finally:
        s.close()


def t20_create_pending_evaluation_is_idempotent() -> None:
    """create_pending_evaluation must return existing row on second call."""
    from app.modules.evaluations.models import EVAL_TYPE_ATTEMPT_QUALITY
    from app.modules.evaluations.persistence import create_pending_evaluation
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u20@example.com")

    s = TestSession()
    try:
        user = s.get(User, user_id)
        row1 = create_pending_evaluation(
            user=user,
            mission_attempt_id=1,
            evaluation_type=EVAL_TYPE_ATTEMPT_QUALITY,
            model_version="mock-1",
            prompt_version="attempt_quality_v1",
        )
        row2 = create_pending_evaluation(
            user=user,
            mission_attempt_id=1,
            evaluation_type=EVAL_TYPE_ATTEMPT_QUALITY,
            model_version="mock-1",
            prompt_version="attempt_quality_v1",
        )
        assert row1.id == row2.id, (
            f"idempotent call must return same row, got {row1.id} then {row2.id}"
        )
    finally:
        s.close()


def t21_create_pending_evaluation_rejects_unknown_type() -> None:
    """create_pending_evaluation must reject unknown evaluation_type."""
    from app.modules.evaluations.persistence import create_pending_evaluation
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u21@example.com")

    s = TestSession()
    try:
        user = s.get(User, user_id)
        try:
            create_pending_evaluation(
                user=user,
                mission_attempt_id=1,
                evaluation_type="UNKNOWN_TYPE",
                model_version="mock-1",
                prompt_version="attempt_quality_v1",
            )
            assert False, "unknown evaluation_type should have been rejected"
        except ValueError:
            pass
    finally:
        s.close()


def t22_create_pending_evaluation_rejects_none_user() -> None:
    """create_pending_evaluation must reject None user."""
    from app.modules.evaluations.models import EVAL_TYPE_ATTEMPT_QUALITY
    from app.modules.evaluations.persistence import create_pending_evaluation

    try:
        create_pending_evaluation(
            user=None,
            mission_attempt_id=1,
            evaluation_type=EVAL_TYPE_ATTEMPT_QUALITY,
            model_version="mock-1",
            prompt_version="attempt_quality_v1",
        )
        assert False, "None user should have been rejected"
    except ValueError:
        pass


def t23_update_evaluation_status_to_completed() -> None:
    """update_evaluation_status must transition PENDING -> COMPLETED."""
    from app.modules.evaluations.models import (
        EVAL_TYPE_ATTEMPT_QUALITY,
        STATUS_COMPLETED,
    )
    from app.modules.evaluations.persistence import (
        create_pending_evaluation,
        update_evaluation_status,
    )
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u23@example.com")

    s = TestSession()
    try:
        user = s.get(User, user_id)
        row = create_pending_evaluation(
            user=user,
            mission_attempt_id=1,
            evaluation_type=EVAL_TYPE_ATTEMPT_QUALITY,
            model_version="mock-1",
            prompt_version="attempt_quality_v1",
        )
        updated = update_evaluation_status(
            user=user,
            evaluation_id=int(row.id),
            new_status=STATUS_COMPLETED,
            raw_ai_output={"score": 75},
            validated_output={"score": 75, "feedback": "ok"},
            score=75,
        )
        assert updated.status == STATUS_COMPLETED
        assert updated.score == 75
        assert updated.validated_output is not None
        assert updated.error_message is None
    finally:
        s.close()


def t24_update_evaluation_status_to_failed() -> None:
    """update_evaluation_status must transition PENDING -> FAILED."""
    from app.modules.evaluations.models import (
        EVAL_TYPE_ATTEMPT_QUALITY,
        STATUS_FAILED,
    )
    from app.modules.evaluations.persistence import (
        create_pending_evaluation,
        update_evaluation_status,
    )
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u24@example.com")

    s = TestSession()
    try:
        user = s.get(User, user_id)
        row = create_pending_evaluation(
            user=user,
            mission_attempt_id=1,
            evaluation_type=EVAL_TYPE_ATTEMPT_QUALITY,
            model_version="mock-1",
            prompt_version="attempt_quality_v1",
        )
        updated = update_evaluation_status(
            user=user,
            evaluation_id=int(row.id),
            new_status=STATUS_FAILED,
            raw_ai_output={"error": "bad"},
            error_message="AI evaluation failed: ValidationError",
        )
        assert updated.status == STATUS_FAILED
        assert updated.error_message is not None
        assert updated.score is None
        assert updated.validated_output is None
    finally:
        s.close()


def t25_update_evaluation_status_is_noop_for_non_pending() -> None:
    """update_evaluation_status must be no-op for non-PENDING rows."""
    from app.modules.evaluations.models import (
        EVAL_TYPE_ATTEMPT_QUALITY,
        STATUS_COMPLETED,
    )
    from app.modules.evaluations.persistence import (
        create_pending_evaluation,
        update_evaluation_status,
    )
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u25@example.com")

    s = TestSession()
    try:
        user = s.get(User, user_id)
        row = create_pending_evaluation(
            user=user,
            mission_attempt_id=1,
            evaluation_type=EVAL_TYPE_ATTEMPT_QUALITY,
            model_version="mock-1",
            prompt_version="attempt_quality_v1",
        )
        # First transition to COMPLETED
        update_evaluation_status(
            user=user,
            evaluation_id=int(row.id),
            new_status=STATUS_COMPLETED,
            raw_ai_output={"score": 75},
            validated_output={"score": 75, "feedback": "ok"},
            score=75,
        )
        # Second call must be no-op
        result = update_evaluation_status(
            user=user,
            evaluation_id=int(row.id),
            new_status=STATUS_COMPLETED,
            raw_ai_output={"score": 99},
            validated_output={"score": 99, "feedback": "different"},
            score=99,
        )
        assert result.status == STATUS_COMPLETED
        assert result.score == 75, (
            f"no-op must preserve original score, got {result.score}"
        )
    finally:
        s.close()


def t26_update_evaluation_status_rejects_completed_without_score() -> None:
    """update_evaluation_status must reject COMPLETED without score."""
    from app.modules.evaluations.models import EVAL_TYPE_ATTEMPT_QUALITY, STATUS_COMPLETED
    from app.modules.evaluations.persistence import (
        create_pending_evaluation,
        update_evaluation_status,
    )
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u26@example.com")

    s = TestSession()
    try:
        user = s.get(User, user_id)
        row = create_pending_evaluation(
            user=user,
            mission_attempt_id=1,
            evaluation_type=EVAL_TYPE_ATTEMPT_QUALITY,
            model_version="mock-1",
            prompt_version="attempt_quality_v1",
        )
        try:
            update_evaluation_status(
                user=user,
                evaluation_id=int(row.id),
                new_status=STATUS_COMPLETED,
                raw_ai_output={"score": 75},
                validated_output={"score": 75, "feedback": "ok"},
                score=None,
            )
            assert False, "COMPLETED without score should have been rejected"
        except ValueError:
            pass
    finally:
        s.close()


def t27_update_evaluation_status_rejects_failed_without_error() -> None:
    """update_evaluation_status must reject FAILED without error_message."""
    from app.modules.evaluations.models import EVAL_TYPE_ATTEMPT_QUALITY, STATUS_FAILED
    from app.modules.evaluations.persistence import (
        create_pending_evaluation,
        update_evaluation_status,
    )
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u27@example.com")

    s = TestSession()
    try:
        user = s.get(User, user_id)
        row = create_pending_evaluation(
            user=user,
            mission_attempt_id=1,
            evaluation_type=EVAL_TYPE_ATTEMPT_QUALITY,
            model_version="mock-1",
            prompt_version="attempt_quality_v1",
        )
        try:
            update_evaluation_status(
                user=user,
                evaluation_id=int(row.id),
                new_status=STATUS_FAILED,
                raw_ai_output={"error": "bad"},
                error_message=None,
            )
            assert False, "FAILED without error_message should have been rejected"
        except ValueError:
            pass
    finally:
        s.close()


def t28_update_evaluation_status_rejects_unknown_status() -> None:
    """update_evaluation_status must reject unknown status."""
    from app.modules.evaluations.models import EVAL_TYPE_ATTEMPT_QUALITY
    from app.modules.evaluations.persistence import (
        create_pending_evaluation,
        update_evaluation_status,
    )
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u28@example.com")

    s = TestSession()
    try:
        user = s.get(User, user_id)
        row = create_pending_evaluation(
            user=user,
            mission_attempt_id=1,
            evaluation_type=EVAL_TYPE_ATTEMPT_QUALITY,
            model_version="mock-1",
            prompt_version="attempt_quality_v1",
        )
        try:
            update_evaluation_status(
                user=user,
                evaluation_id=int(row.id),
                new_status="UNKNOWN_STATUS",
                raw_ai_output={"x": 1},
            )
            assert False, "unknown status should have been rejected"
        except ValueError:
            pass
    finally:
        s.close()


def t29_get_evaluations_for_attempt_returns_empty() -> None:
    """get_evaluations_for_attempt must return empty list when none exist."""
    from app.modules.evaluations.persistence import get_evaluations_for_attempt
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u29@example.com")

    s = TestSession()
    try:
        user = s.get(User, user_id)
        result = get_evaluations_for_attempt(user, 999)
        assert result == [], f"expected empty list, got {result}"
    finally:
        s.close()


def t30_get_evaluations_for_attempt_returns_only_user_evaluations() -> None:
    """get_evaluations_for_attempt must return only the user's evaluations."""
    from app.modules.evaluations.models import EVAL_TYPE_ATTEMPT_QUALITY
    from app.modules.evaluations.persistence import (
        create_pending_evaluation,
        get_evaluations_for_attempt,
    )
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    a_id = _create_user(TestSession, "a30@example.com")
    b_id = _create_user(TestSession, "b30@example.com")

    s = TestSession()
    try:
        user_a = s.get(User, a_id)
        user_b = s.get(User, b_id)
        # User A creates an evaluation for attempt 1
        create_pending_evaluation(
            user=user_a,
            mission_attempt_id=1,
            evaluation_type=EVAL_TYPE_ATTEMPT_QUALITY,
            model_version="mock-1",
            prompt_version="attempt_quality_v1",
        )
        # User B queries for attempt 1
        result_b = get_evaluations_for_attempt(user_b, 1)
        assert result_b == [], (
            f"user B must not see user A's evaluations, got {result_b}"
        )
        # User A queries for attempt 1
        result_a = get_evaluations_for_attempt(user_a, 1)
        assert len(result_a) == 1, (
            f"user A must see their own evaluation, got {len(result_a)}"
        )
    finally:
        s.close()


def t31_get_evaluation_by_type_returns_none_when_not_found() -> None:
    """get_evaluation_by_type must return None when not found."""
    from app.modules.evaluations.models import EVAL_TYPE_ATTEMPT_QUALITY
    from app.modules.evaluations.persistence import get_evaluation_by_type
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u31@example.com")

    s = TestSession()
    try:
        user = s.get(User, user_id)
        result = get_evaluation_by_type(user, 999, EVAL_TYPE_ATTEMPT_QUALITY)
        assert result is None, f"expected None, got {result}"
    finally:
        s.close()


def t32_get_evaluation_by_type_returns_only_user_evaluations() -> None:
    """get_evaluation_by_type must return only the user's evaluations."""
    from app.modules.evaluations.models import EVAL_TYPE_ATTEMPT_QUALITY
    from app.modules.evaluations.persistence import (
        create_pending_evaluation,
        get_evaluation_by_type,
    )
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    a_id = _create_user(TestSession, "a32@example.com")
    b_id = _create_user(TestSession, "b32@example.com")

    s = TestSession()
    try:
        user_a = s.get(User, a_id)
        user_b = s.get(User, b_id)
        create_pending_evaluation(
            user=user_a,
            mission_attempt_id=1,
            evaluation_type=EVAL_TYPE_ATTEMPT_QUALITY,
            model_version="mock-1",
            prompt_version="attempt_quality_v1",
        )
        result_b = get_evaluation_by_type(user_b, 1, EVAL_TYPE_ATTEMPT_QUALITY)
        assert result_b is None, (
            f"user B must not see user A's evaluation, got {result_b}"
        )
    finally:
        s.close()


def t33_get_evaluation_by_type_rejects_unknown_type() -> None:
    """get_evaluation_by_type must reject unknown evaluation_type."""
    from app.modules.evaluations.persistence import get_evaluation_by_type
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u33@example.com")

    s = TestSession()
    try:
        user = s.get(User, user_id)
        try:
            get_evaluation_by_type(user, 1, "UNKNOWN_TYPE")
            assert False, "unknown evaluation_type should have been rejected"
        except ValueError:
            pass
    finally:
        s.close()


# ---------------------------------------------------------------------------
# Tests t34 - t40: service layer
# ---------------------------------------------------------------------------

def t34_evaluate_attempt_quality_creates_and_completes() -> None:
    """evaluate_attempt_quality must create and complete an evaluation."""
    from app.modules.ai import providers as ai_providers
    from app.modules.evaluations.models import (
        EVAL_TYPE_ATTEMPT_QUALITY,
        STATUS_COMPLETED,
    )
    from app.modules.evaluations.persistence import get_evaluation_by_type
    from app.modules.evaluations.service import evaluate_attempt_quality
    from app.modules.missions.models import Mission, MissionAttempt
    from app.modules.missions.persistence import (
        create_missions_for_user,
        complete_mission_for_user,
    )
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u34@example.com")

    # Monkeypatch the AI provider
    original_complete = ai_providers.complete
    ai_providers.complete = _mock_ai_provider_success()
    try:
        s = TestSession()
        try:
            user = s.get(User, user_id)
            # Seed roadmap and missions
            save_roadmap_for_user(user, _make_valid_roadmap())
            missions = create_missions_for_user(
                user=user,
                missions=_make_valid_mission_set().missions,
                roadmap_id=None,
                mission_date=None,
            )
            mission = missions[0]
            # Complete the mission to create an attempt
            attempt = complete_mission_for_user(user, int(mission.id))

            # Now evaluate
            result = evaluate_attempt_quality(
                user=user, mission=mission, attempt=attempt
            )
            assert result.status == STATUS_COMPLETED, (
                f"expected COMPLETED, got {result.status}"
            )
            assert result.score is not None
            assert result.score >= 0 and result.score <= 100
            assert result.validated_output is not None
        finally:
            s.close()
    finally:
        ai_providers.complete = original_complete


def t35_evaluate_attempt_quality_is_idempotent() -> None:
    """evaluate_attempt_quality must be idempotent."""
    from app.modules.ai import providers as ai_providers
    from app.modules.evaluations.models import (
        EVAL_TYPE_ATTEMPT_QUALITY,
        STATUS_COMPLETED,
    )
    from app.modules.evaluations.service import evaluate_attempt_quality
    from app.modules.missions.persistence import (
        create_missions_for_user,
        complete_mission_for_user,
    )
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u35@example.com")

    original_complete = ai_providers.complete
    ai_providers.complete = _mock_ai_provider_success()
    try:
        s = TestSession()
        try:
            user = s.get(User, user_id)
            save_roadmap_for_user(user, _make_valid_roadmap())
            missions = create_missions_for_user(
                user=user,
                missions=_make_valid_mission_set().missions,
                roadmap_id=None,
                mission_date=None,
            )
            mission = missions[0]
            attempt = complete_mission_for_user(user, int(mission.id))

            result1 = evaluate_attempt_quality(
                user=user, mission=mission, attempt=attempt
            )
            result2 = evaluate_attempt_quality(
                user=user, mission=mission, attempt=attempt
            )
            assert result1.id == result2.id, (
                f"idempotent call must return same row, got {result1.id} then {result2.id}"
            )
            assert result2.status == STATUS_COMPLETED
        finally:
            s.close()
    finally:
        ai_providers.complete = original_complete


def t36_evaluate_attempt_quality_marks_failed_on_invalid_json() -> None:
    """evaluate_attempt_quality must mark FAILED on invalid AI output."""
    from app.modules.ai import providers as ai_providers
    from app.modules.evaluations.models import STATUS_FAILED
    from app.modules.evaluations.service import evaluate_attempt_quality
    from app.modules.missions.persistence import (
        create_missions_for_user,
        complete_mission_for_user,
    )
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u36@example.com")

    original_complete = ai_providers.complete
    ai_providers.complete = _mock_ai_provider_invalid_json()
    try:
        s = TestSession()
        try:
            user = s.get(User, user_id)
            save_roadmap_for_user(user, _make_valid_roadmap())
            missions = create_missions_for_user(
                user=user,
                missions=_make_valid_mission_set().missions,
                roadmap_id=None,
                mission_date=None,
            )
            mission = missions[0]
            attempt = complete_mission_for_user(user, int(mission.id))

            result = evaluate_attempt_quality(
                user=user, mission=mission, attempt=attempt
            )
            assert result.status == STATUS_FAILED, (
                f"expected FAILED, got {result.status}"
            )
            assert result.error_message is not None
        finally:
            s.close()
    finally:
        ai_providers.complete = original_complete


def t37_evaluate_attempt_quality_marks_failed_on_provider_error() -> None:
    """evaluate_attempt_quality must mark FAILED on provider error."""
    from app.modules.ai import providers as ai_providers
    from app.modules.evaluations.models import STATUS_FAILED
    from app.modules.evaluations.service import evaluate_attempt_quality
    from app.modules.missions.persistence import (
        create_missions_for_user,
        complete_mission_for_user,
    )
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u37@example.com")

    original_complete = ai_providers.complete
    ai_providers.complete = _mock_ai_provider_provider_error()
    try:
        s = TestSession()
        try:
            user = s.get(User, user_id)
            save_roadmap_for_user(user, _make_valid_roadmap())
            missions = create_missions_for_user(
                user=user,
                missions=_make_valid_mission_set().missions,
                roadmap_id=None,
                mission_date=None,
            )
            mission = missions[0]
            attempt = complete_mission_for_user(user, int(mission.id))

            result = evaluate_attempt_quality(
                user=user, mission=mission, attempt=attempt
            )
            assert result.status == STATUS_FAILED, (
                f"expected FAILED, got {result.status}"
            )
            assert result.error_message is not None
        finally:
            s.close()
    finally:
        ai_providers.complete = original_complete


def t38_evaluate_reflection_quality_creates_and_completes() -> None:
    """evaluate_reflection_quality must create and complete an evaluation."""
    from app.modules.ai import providers as ai_providers
    from app.modules.evaluations.models import STATUS_COMPLETED
    from app.modules.evaluations.service import evaluate_reflection_quality
    from app.modules.missions.persistence import (
        create_missions_for_user,
        complete_mission_for_user,
    )
    from app.modules.missions.schemas import Reflection as ReflectionSchema
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u38@example.com")

    original_complete = ai_providers.complete
    ai_providers.complete = _mock_ai_provider_success()
    try:
        s = TestSession()
        try:
            user = s.get(User, user_id)
            save_roadmap_for_user(user, _make_valid_roadmap())
            missions = create_missions_for_user(
                user=user,
                missions=_make_valid_mission_set().missions,
                roadmap_id=None,
                mission_date=None,
            )
            mission = missions[0]
            attempt = complete_mission_for_user(user, int(mission.id))
            reflection = ReflectionSchema(content="I learned a lot.")
            result = evaluate_reflection_quality(
                user=user,
                mission=mission,
                attempt=attempt,
                reflection=reflection,
            )
            assert result.status == STATUS_COMPLETED, (
                f"expected COMPLETED, got {result.status}"
            )
            assert result.score is not None
        finally:
            s.close()
    finally:
        ai_providers.complete = original_complete


def t39_evaluate_reflection_quality_is_idempotent() -> None:
    """evaluate_reflection_quality must be idempotent."""
    from app.modules.ai import providers as ai_providers
    from app.modules.evaluations.models import STATUS_COMPLETED
    from app.modules.evaluations.service import evaluate_reflection_quality
    from app.modules.missions.persistence import (
        create_missions_for_user,
        complete_mission_for_user,
    )
    from app.modules.missions.schemas import Reflection as ReflectionSchema
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u39@example.com")

    original_complete = ai_providers.complete
    ai_providers.complete = _mock_ai_provider_success()
    try:
        s = TestSession()
        try:
            user = s.get(User, user_id)
            save_roadmap_for_user(user, _make_valid_roadmap())
            missions = create_missions_for_user(
                user=user,
                missions=_make_valid_mission_set().missions,
                roadmap_id=None,
                mission_date=None,
            )
            mission = missions[0]
            attempt = complete_mission_for_user(user, int(mission.id))
            reflection = ReflectionSchema(content="I learned a lot.")
            result1 = evaluate_reflection_quality(
                user=user,
                mission=mission,
                attempt=attempt,
                reflection=reflection,
            )
            result2 = evaluate_reflection_quality(
                user=user,
                mission=mission,
                attempt=attempt,
                reflection=reflection,
            )
            assert result1.id == result2.id
            assert result2.status == STATUS_COMPLETED
        finally:
            s.close()
    finally:
        ai_providers.complete = original_complete


def t40_evaluate_reflection_quality_marks_failed_on_invalid_json() -> None:
    """evaluate_reflection_quality must mark FAILED on invalid AI output."""
    from app.modules.ai import providers as ai_providers
    from app.modules.evaluations.models import STATUS_FAILED
    from app.modules.evaluations.service import evaluate_reflection_quality
    from app.modules.missions.persistence import (
        create_missions_for_user,
        complete_mission_for_user,
    )
    from app.modules.missions.schemas import Reflection as ReflectionSchema
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u40@example.com")

    original_complete = ai_providers.complete
    ai_providers.complete = _mock_ai_provider_invalid_json()
    try:
        s = TestSession()
        try:
            user = s.get(User, user_id)
            save_roadmap_for_user(user, _make_valid_roadmap())
            missions = create_missions_for_user(
                user=user,
                missions=_make_valid_mission_set().missions,
                roadmap_id=None,
                mission_date=None,
            )
            mission = missions[0]
            attempt = complete_mission_for_user(user, int(mission.id))
            reflection = ReflectionSchema(content="I learned a lot.")
            result = evaluate_reflection_quality(
                user=user,
                mission=mission,
                attempt=attempt,
                reflection=reflection,
            )
            assert result.status == STATUS_FAILED
            assert result.error_message is not None
        finally:
            s.close()
    finally:
        ai_providers.complete = original_complete


# ---------------------------------------------------------------------------
# Tests t41 - t44: integration layer
# ---------------------------------------------------------------------------

def t41_trigger_attempt_evaluation_returns_none_on_failure() -> None:
    """trigger_attempt_evaluation_for_user must return None on failure."""
    from app.modules.ai import providers as ai_providers
    from app.modules.evaluations.integration import (
        trigger_attempt_evaluation_for_user,
    )
    from app.modules.missions.persistence import (
        create_missions_for_user,
        complete_mission_for_user,
    )
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u41@example.com")

    original_complete = ai_providers.complete
    ai_providers.complete = _mock_ai_provider_provider_error()
    try:
        s = TestSession()
        try:
            user = s.get(User, user_id)
            save_roadmap_for_user(user, _make_valid_roadmap())
            missions = create_missions_for_user(
                user=user,
                missions=_make_valid_mission_set().missions,
                roadmap_id=None,
                mission_date=None,
            )
            mission = missions[0]
            attempt = complete_mission_for_user(user, int(mission.id))

            result = trigger_attempt_evaluation_for_user(
                user=user, mission=mission, attempt=attempt
            )
            assert result is None, (
                f"trigger must return None on failure, got {result}"
            )
        finally:
            s.close()
    finally:
        ai_providers.complete = original_complete


def t42_trigger_reflection_evaluation_returns_none_on_failure() -> None:
    """trigger_reflection_evaluation_for_user must return None on failure."""
    from app.modules.ai import providers as ai_providers
    from app.modules.evaluations.integration import (
        trigger_reflection_evaluation_for_user,
    )
    from app.modules.missions.persistence import (
        create_missions_for_user,
        complete_mission_for_user,
    )
    from app.modules.roadmap.persistence import save_roadmap_for_user
    from app.modules.users.models import User

    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u42@example.com")

    original_complete = ai_providers.complete
    ai_providers.complete = _mock_ai_provider_provider_error()
    try:
        s = TestSession()
        try:
            user = s.get(User, user_id)
            save_roadmap_for_user(user, _make_valid_roadmap())
            missions = create_missions_for_user(
                user=user,
                missions=_make_valid_mission_set().missions,
                roadmap_id=None,
                mission_date=None,
            )
            mission = missions[0]
            attempt = complete_mission_for_user(user, int(mission.id))
            # Create a fake reflection ORM-like object
            from app.modules.missions.models import Reflection
            reflection = Reflection(
                user_id=user_id,
                mission_id=int(mission.id),
                attempt_id=int(attempt.id),
                content="test",
            )
            s.add(reflection)
            s.commit()
            s.refresh(reflection)

            result = trigger_reflection_evaluation_for_user(
                user=user,
                mission=mission,
                attempt=attempt,
                reflection=reflection,
            )
            assert result is None, (
                f"trigger must return None on failure, got {result}"
            )
        finally:
            s.close()
    finally:
        ai_providers.complete = original_complete


def t43_trigger_attempt_evaluation_returns_none_on_none_user() -> None:
    """trigger_attempt_evaluation_for_user must return None on None user."""
    from app.modules.evaluations.integration import (
        trigger_attempt_evaluation_for_user,
    )

    result = trigger_attempt_evaluation_for_user(
        user=None, mission=None, attempt=None
    )
    assert result is None


def t44_trigger_reflection_evaluation_returns_none_on_none_user() -> None:
    """trigger_reflection_evaluation_for_user must return None on None user."""
    from app.modules.evaluations.integration import (
        trigger_reflection_evaluation_for_user,
    )

    result = trigger_reflection_evaluation_for_user(
        user=None, mission=None, attempt=None, reflection=None
    )
    assert result is None


# ---------------------------------------------------------------------------
# Tests t45 - t46: route existence
# ---------------------------------------------------------------------------

def t45_get_evaluations_for_attempt_route_exists() -> None:
    """GET /evaluations/attempts/{id} must be registered."""
    from app.modules.evaluations.router import router as evaluations_router

    found = False
    for r in evaluations_router.routes:
        if hasattr(r, "methods") and "GET" in r.methods:
            path = getattr(r, "path", "")
            if path == "/attempts/{attempt_id}":
                found = True
                break
    assert found, "GET /attempts/{attempt_id} route not found in evaluations router"

    # Also verify the router is mounted under /evaluations in the main app.
    from app.api.v1.router import api_router
    mounted = False
    for r in api_router.routes:
        ctx = getattr(r, "include_context", None)
        if ctx is not None and getattr(ctx, "prefix", None) == "/evaluations":
            mounted = True
            break
    assert mounted, "evaluations router not mounted under /evaluations in main api_router"


def t46_get_evaluation_by_type_route_exists() -> None:
    """GET /evaluations/attempts/{id}/{type} must be registered."""
    from app.modules.evaluations.router import router as evaluations_router

    found = False
    for r in evaluations_router.routes:
        if hasattr(r, "methods") and "GET" in r.methods:
            path = getattr(r, "path", "")
            if path == "/attempts/{attempt_id}/{evaluation_type}":
                found = True
                break
    assert found, "GET /attempts/{attempt_id}/{evaluation_type} route not found"


# ---------------------------------------------------------------------------
# Tests t47 - t48: authentication
# ---------------------------------------------------------------------------

def t47_get_evaluations_requires_auth() -> None:
    """GET /evaluations/attempts/{id} without auth must return 401."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    client = TestClient(app)
    resp = client.get("/evaluations/attempts/1")
    assert resp.status_code == 401, f"expected 401, got {resp.status_code}"


def t48_get_evaluation_by_type_requires_auth() -> None:
    """GET /evaluations/attempts/{id}/{type} without auth must return 401."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    client = TestClient(app)
    resp = client.get("/evaluations/attempts/1/ATTEMPT_QUALITY")
    assert resp.status_code == 401, f"expected 401, got {resp.status_code}"


# ---------------------------------------------------------------------------
# Tests t49 - t52: ownership / existence
# ---------------------------------------------------------------------------

def t49_get_evaluations_rejects_foreign_attempt() -> None:
    """GET /evaluations/attempts/{id} must reject foreign-owned attempt (404)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    a_id = _create_user(TestSession, "a49@example.com")
    b_id = _create_user(TestSession, "b49@example.com")
    _seed_initial_roadmap(TestSession, a_id)
    a_mission_ids = _seed_missions(TestSession, a_id)

    # User A completes a mission
    client = TestClient(app)
    resp = client.post(
        f"/missions/{a_mission_ids[0]}/complete",
        headers=_make_auth_header(a_id),
    )
    assert resp.status_code == 200
    attempt_id = resp.json()["attempt"]["id"]

    # User B tries to read User A's evaluations
    resp = client.get(
        f"/evaluations/attempts/{attempt_id}",
        headers=_make_auth_header(b_id),
    )
    assert resp.status_code == 404, f"expected 404, got {resp.status_code}: {resp.text}"


def t50_get_evaluation_by_type_rejects_foreign_attempt() -> None:
    """GET /evaluations/attempts/{id}/{type} must reject foreign-owned attempt (404)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    a_id = _create_user(TestSession, "a50@example.com")
    b_id = _create_user(TestSession, "b50@example.com")
    _seed_initial_roadmap(TestSession, a_id)
    a_mission_ids = _seed_missions(TestSession, a_id)

    client = TestClient(app)
    resp = client.post(
        f"/missions/{a_mission_ids[0]}/complete",
        headers=_make_auth_header(a_id),
    )
    assert resp.status_code == 200
    attempt_id = resp.json()["attempt"]["id"]

    resp = client.get(
        f"/evaluations/attempts/{attempt_id}/ATTEMPT_QUALITY",
        headers=_make_auth_header(b_id),
    )
    assert resp.status_code == 404, f"expected 404, got {resp.status_code}: {resp.text}"


def t51_get_evaluations_rejects_nonexistent_attempt() -> None:
    """GET /evaluations/attempts/{id} must reject nonexistent attempt (404)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u51@example.com")

    client = TestClient(app)
    resp = client.get(
        "/evaluations/attempts/99999",
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 404, f"expected 404, got {resp.status_code}: {resp.text}"


def t52_get_evaluation_by_type_rejects_nonexistent_attempt() -> None:
    """GET /evaluations/attempts/{id}/{type} must reject nonexistent attempt (404)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u52@example.com")

    client = TestClient(app)
    resp = client.get(
        "/evaluations/attempts/99999/ATTEMPT_QUALITY",
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 404, f"expected 404, got {resp.status_code}: {resp.text}"


# ---------------------------------------------------------------------------
# Tests t53 - t59: read behavior
# ---------------------------------------------------------------------------

def t53_get_evaluations_returns_empty_list() -> None:
    """GET /evaluations/attempts/{id} must return empty list when no evaluations."""
    from app.modules.ai import providers as ai_providers
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u53@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)

    # Use provider_error mock so the AI evaluation fails and no
    # COMPLETED evaluation is created. The PENDING row is created
    # but the trigger returns None on FAILED status, so the
    # evaluation is not visible via the read API (which only
    # returns COMPLETED evaluations).
    original_complete = ai_providers.complete
    ai_providers.complete = _mock_ai_provider_provider_error()
    try:
        client = TestClient(app)
        # Complete the mission (creates attempt but no evaluation yet)
        resp = client.post(
            f"/missions/{mission_ids[0]}/complete",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200
        attempt_id = resp.json()["attempt"]["id"]

        # Read evaluations (should be empty since AI failed)
        resp = client.get(
            f"/evaluations/attempts/{attempt_id}",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "items" in body
        assert "count" in body
        assert body["count"] == 0
        assert body["items"] == []
    finally:
        ai_providers.complete = original_complete


def t54_get_evaluations_returns_evaluations_for_owned_attempt() -> None:
    """GET /evaluations/attempts/{id} must return evaluations for owned attempt."""
    from app.modules.ai import providers as ai_providers
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u54@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)

    original_complete = ai_providers.complete
    ai_providers.complete = _mock_ai_provider_success()
    try:
        client = TestClient(app)
        # Complete the mission (triggers evaluation)
        resp = client.post(
            f"/missions/{mission_ids[0]}/complete",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200
        attempt_id = resp.json()["attempt"]["id"]

        # Read evaluations
        resp = client.get(
            f"/evaluations/attempts/{attempt_id}",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["count"] >= 1
        assert len(body["items"]) >= 1
    finally:
        ai_providers.complete = original_complete


def t55_get_evaluation_by_type_returns_specific_evaluation() -> None:
    """GET /evaluations/attempts/{id}/{type} must return specific evaluation."""
    from app.modules.ai import providers as ai_providers
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u55@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)

    original_complete = ai_providers.complete
    ai_providers.complete = _mock_ai_provider_success()
    try:
        client = TestClient(app)
        resp = client.post(
            f"/missions/{mission_ids[0]}/complete",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200
        attempt_id = resp.json()["attempt"]["id"]

        resp = client.get(
            f"/evaluations/attempts/{attempt_id}/ATTEMPT_QUALITY",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["evaluation_type"] == "ATTEMPT_QUALITY"
        assert body["mission_attempt_id"] == attempt_id
    finally:
        ai_providers.complete = original_complete


def t56_get_evaluation_by_type_returns_404_when_not_found() -> None:
    """GET /evaluations/attempts/{id}/{type} must return 404 when type not found."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u56@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)

    client = TestClient(app)
    resp = client.post(
        f"/missions/{mission_ids[0]}/complete",
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 200
    attempt_id = resp.json()["attempt"]["id"]

    # Request REFLECTION_QUALITY (not yet created)
    resp = client.get(
        f"/evaluations/attempts/{attempt_id}/REFLECTION_QUALITY",
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 404, f"expected 404, got {resp.status_code}: {resp.text}"


def t57_get_evaluation_by_type_rejects_invalid_type() -> None:
    """GET /evaluations/attempts/{id}/{type} must reject invalid type (422)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u57@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)

    client = TestClient(app)
    resp = client.post(
        f"/missions/{mission_ids[0]}/complete",
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 200
    attempt_id = resp.json()["attempt"]["id"]

    resp = client.get(
        f"/evaluations/attempts/{attempt_id}/INVALID_TYPE",
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 422, f"expected 422, got {resp.status_code}: {resp.text}"


def t58_get_evaluations_response_does_not_expose_raw_ai_output() -> None:
    """GET /evaluations/attempts/{id} response must not expose raw_ai_output."""
    from app.modules.ai import providers as ai_providers
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u58@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)

    original_complete = ai_providers.complete
    ai_providers.complete = _mock_ai_provider_success()
    try:
        client = TestClient(app)
        resp = client.post(
            f"/missions/{mission_ids[0]}/complete",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200
        attempt_id = resp.json()["attempt"]["id"]

        resp = client.get(
            f"/evaluations/attempts/{attempt_id}",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200
        body = resp.json()
        for item in body["items"]:
            assert "raw_ai_output" not in item, (
                f"raw_ai_output must not be exposed: {item}"
            )
    finally:
        ai_providers.complete = original_complete


def t59_get_evaluations_response_does_not_expose_error_message() -> None:
    """GET /evaluations/attempts/{id} response must not expose error_message."""
    from app.modules.ai import providers as ai_providers
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u59@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)

    original_complete = ai_providers.complete
    ai_providers.complete = _mock_ai_provider_success()
    try:
        client = TestClient(app)
        resp = client.post(
            f"/missions/{mission_ids[0]}/complete",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200
        attempt_id = resp.json()["attempt"]["id"]

        resp = client.get(
            f"/evaluations/attempts/{attempt_id}",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200
        body = resp.json()
        for item in body["items"]:
            assert "error_message" not in item, (
                f"error_message must not be exposed: {item}"
            )
    finally:
        ai_providers.complete = original_complete


# ---------------------------------------------------------------------------
# Tests t60 - t63: trigger integration
# ---------------------------------------------------------------------------

def t60_post_mission_complete_triggers_attempt_evaluation() -> None:
    """POST /missions/{id}/complete must trigger attempt evaluation."""
    from app.modules.ai import providers as ai_providers
    from app.modules.evaluations.models import (
        EVAL_TYPE_ATTEMPT_QUALITY,
        STATUS_COMPLETED,
    )
    from app.modules.evaluations.persistence import get_evaluation_by_type
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u60@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)

    original_complete = ai_providers.complete
    ai_providers.complete = _mock_ai_provider_success()
    try:
        client = TestClient(app)
        resp = client.post(
            f"/missions/{mission_ids[0]}/complete",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200
        attempt_id = resp.json()["attempt"]["id"]

        # Verify evaluation was created
        from app.modules.users.models import User
        s = TestSession()
        try:
            user = s.get(User, user_id)
            evaluation = get_evaluation_by_type(
                user, attempt_id, EVAL_TYPE_ATTEMPT_QUALITY
            )
            assert evaluation is not None, "evaluation must be created"
            assert evaluation.status == STATUS_COMPLETED
        finally:
            s.close()
    finally:
        ai_providers.complete = original_complete


def t61_post_mission_reflection_triggers_reflection_evaluation() -> None:
    """POST /missions/{id}/reflection must trigger reflection evaluation."""
    from app.modules.ai import providers as ai_providers
    from app.modules.evaluations.models import (
        EVAL_TYPE_REFLECTION_QUALITY,
        STATUS_COMPLETED,
    )
    from app.modules.evaluations.persistence import get_evaluation_by_type
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u61@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)

    original_complete = ai_providers.complete
    ai_providers.complete = _mock_ai_provider_success()
    try:
        client = TestClient(app)
        # Complete first
        resp = client.post(
            f"/missions/{mission_ids[0]}/complete",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200
        attempt_id = resp.json()["attempt"]["id"]

        # Reflect
        resp = client.post(
            f"/missions/{mission_ids[0]}/reflection",
            json={"content": "I learned a lot."},
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 201

        # Verify reflection evaluation was created
        from app.modules.users.models import User
        s = TestSession()
        try:
            user = s.get(User, user_id)
            evaluation = get_evaluation_by_type(
                user, attempt_id, EVAL_TYPE_REFLECTION_QUALITY
            )
            assert evaluation is not None, "reflection evaluation must be created"
            assert evaluation.status == STATUS_COMPLETED
        finally:
            s.close()
    finally:
        ai_providers.complete = original_complete


def t62_ai_failure_does_not_rollback_mission_completion() -> None:
    """AI failure must NOT roll back mission completion."""
    from app.modules.ai import providers as ai_providers
    from app.modules.missions.models import Mission, MissionAttempt
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u62@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)

    original_complete = ai_providers.complete
    ai_providers.complete = _mock_ai_provider_provider_error()
    try:
        client = TestClient(app)
        resp = client.post(
            f"/missions/{mission_ids[0]}/complete",
            headers=_make_auth_header(user_id),
        )
        # Mission completion must succeed even if AI fails
        assert resp.status_code == 200, f"expected 200, got {resp.status_code}: {resp.text}"

        # Verify mission is still completed
        s = TestSession()
        try:
            mission = s.get(Mission, mission_ids[0])
            assert mission.is_completed is True
            attempts = (
                s.query(MissionAttempt)
                .filter_by(user_id=user_id, mission_id=mission_ids[0])
                .all()
            )
            assert len(attempts) == 1
            assert attempts[0].status == "completed"
        finally:
            s.close()
    finally:
        ai_providers.complete = original_complete


def t63_ai_failure_does_not_rollback_reflection() -> None:
    """AI failure must NOT roll back reflection."""
    from app.modules.ai import providers as ai_providers
    from app.modules.missions.models import Reflection
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u63@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)

    original_complete = ai_providers.complete
    ai_providers.complete = _mock_ai_provider_provider_error()
    try:
        client = TestClient(app)
        # Complete first
        resp = client.post(
            f"/missions/{mission_ids[0]}/complete",
            headers=_make_auth_header(user_id),
        )
        assert resp.status_code == 200

        # Reflect (AI will fail)
        resp = client.post(
            f"/missions/{mission_ids[0]}/reflection",
            json={"content": "I learned a lot."},
            headers=_make_auth_header(user_id),
        )
        # Reflection must succeed even if AI fails
        assert resp.status_code == 201, f"expected 201, got {resp.status_code}: {resp.text}"

        # Verify reflection is persisted
        s = TestSession()
        try:
            reflections = (
                s.query(Reflection)
                .filter_by(user_id=user_id, mission_id=mission_ids[0])
                .all()
            )
            assert len(reflections) == 1
            assert reflections[0].content == "I learned a lot."
        finally:
            s.close()
    finally:
        ai_providers.complete = original_complete


# ---------------------------------------------------------------------------
# Tests t64 - t67: architectural invariants
# ---------------------------------------------------------------------------

def t64_router_has_no_direct_db_operations() -> None:
    """Router must not perform direct DB operations."""
    from app.modules.evaluations import router as evaluations_router

    source = inspect.getsource(evaluations_router)
    # Check for direct SQLAlchemy usage
    forbidden = ["session.query(", "session.add(", "session.commit(", "session.rollback("]
    for f in forbidden:
        assert f not in source, (
            f"router must not use direct DB operation {f!r}"
        )


def t65_router_has_no_direct_ai_provider_calls() -> None:
    """Router must not call the AI provider directly."""
    from app.modules.evaluations import router as evaluations_router

    source = inspect.getsource(evaluations_router)
    forbidden = ["ai_complete", "providers.complete", "from app.modules.ai.providers import complete"]
    for f in forbidden:
        assert f not in source, (
            f"router must not call AI provider directly: {f!r}"
        )


def t66_no_background_jobs_introduced() -> None:
    """No background jobs must be introduced."""
    from app.modules.evaluations import (
        integration,
        persistence,
        router,
        service,
    )

    for module in [integration, persistence, router, service]:
        source = inspect.getsource(module)
        forbidden = [
            "BackgroundTasks",
            "asyncio.create_task",
            "threading.Thread",
            "celery",
            "@app.task",
        ]
        for f in forbidden:
            assert f not in source, (
                f"{module.__name__} must not use background jobs: {f!r}"
            )


def t67_no_sensitive_logging_introduced() -> None:
    """No sensitive logging must be introduced."""
    from app.modules.evaluations import (
        integration,
        persistence,
        router,
        service,
    )

    for module in [integration, persistence, router, service]:
        source = inspect.getsource(module)
        # Check for logging of sensitive data
        forbidden = [
            "logger.info(f\"{user",
            "logger.info(f\"{password",
            "logger.info(f\"{token",
            "logger.info(f\"{secret",
            "logger.debug(f\"{user",
            "logger.debug(f\"{password",
            "logger.debug(f\"{token",
            "logger.debug(f\"{secret",
        ]
        for f in forbidden:
            assert f not in source, (
                f"{module.__name__} must not log sensitive data: {f!r}"
            )


# ---------------------------------------------------------------------------
# Tests t68 - t72: regression tests
# ---------------------------------------------------------------------------

def t68_phase29a_post_missions_remains_functional() -> None:
    """Phase 2.9a POST /missions must remain functional (regression)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u68@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    # POST /missions requires a user profile with a future_goal.
    _seed_user_profile(TestSession, user_id)

    client = TestClient(app)
    # Mock the AI provider to return a valid mission JSON block
    from app.modules.ai import providers as ai_providers
    original_complete = ai_providers.complete
    ai_providers.complete = _mock_ai_provider_success()
    # We also need to mock os.getenv to return AI_PROVIDER=mock so the
    # provider doesn't try to call real LiteLLM if keys are present.
    import os
    old_provider = os.getenv("AI_PROVIDER")
    os.environ["AI_PROVIDER"] = "mock"
    try:
        resp = client.post(
            "/missions",
            headers=_make_auth_header(user_id),
        )
    finally:
        ai_providers.complete = original_complete
        if old_provider is not None:
            os.environ["AI_PROVIDER"] = old_provider
        else:
            del os.environ["AI_PROVIDER"]
    # POST /missions returns 201 CREATED
    assert resp.status_code == 201, f"expected 201, got {resp.status_code}: {resp.text}"
def t69_phase29a_get_missions_today_remains_functional() -> None:
    """Phase 2.9a GET /missions/today must remain functional (regression)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u69@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    _seed_missions(TestSession, user_id)

    client = TestClient(app)
    resp = client.get(
        "/missions/today",
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 200, f"expected 200, got {resp.status_code}: {resp.text}"


def t70_phase29b_post_complete_remains_functional() -> None:
    """Phase 2.9b POST /missions/{id}/complete must remain functional (regression)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u70@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)

    client = TestClient(app)
    resp = client.post(
        f"/missions/{mission_ids[0]}/complete",
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 200, f"expected 200, got {resp.status_code}: {resp.text}"


def t71_phase29b_post_reflection_remains_functional() -> None:
    """Phase 2.9b POST /missions/{id}/reflection must remain functional (regression)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u71@example.com")
    _seed_initial_roadmap(TestSession, user_id)
    mission_ids = _seed_missions(TestSession, user_id)

    client = TestClient(app)
    # Complete first
    client.post(
        f"/missions/{mission_ids[0]}/complete",
        headers=_make_auth_header(user_id),
    )
    # Reflect
    resp = client.post(
        f"/missions/{mission_ids[0]}/reflection",
        json={"content": "I learned a lot."},
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 201, f"expected 201, got {resp.status_code}: {resp.text}"


def t72_phase28_patch_roadmap_remains_functional() -> None:
    """Phase 2.8 PATCH /roadmaps/{id} must remain functional (regression)."""
    from fastapi.testclient import TestClient
    app, TestSession, _ = _build_test_app()
    user_id = _create_user(TestSession, "u72@example.com")
    roadmap_id = _seed_initial_roadmap(TestSession, user_id)

    client = TestClient(app)
    # Seed a user profile for the test
    _seed_user_profile(TestSession, user_id)

    # Mock the AI provider to return a valid roadmap JSON block
    from app.modules.ai import providers as ai_providers
    original_complete = ai_providers.complete
    ai_providers.complete = _mock_ai_provider_success()
    import os
    old_provider = os.getenv("AI_PROVIDER")
    os.environ["AI_PROVIDER"] = "mock"

    try:
        resp = client.patch(
            f"/roadmaps/{roadmap_id}",
            json={"modification_request": "Make phase 2 focus on TypeScript instead of JavaScript."},
            headers=_make_auth_header(user_id),
        )
    finally:
        ai_providers.complete = original_complete
        if old_provider is not None:
            os.environ["AI_PROVIDER"] = old_provider
        else:
            del os.environ["AI_PROVIDER"]

    assert resp.status_code == 200, f"expected 200, got {resp.status_code}: {resp.text}"
# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    """Run all Phase 2.9c verification tests."""
    print("=" * 70)
    print("Phase 2.9c - Nova AI Evaluation Foundation Verification")
    print("=" * 70)
    print()

    tests = [
        # File existence and model registration
        ("t1_all_phase29c_files_exist", t1_all_phase29c_files_exist),
        ("t2_ai_evaluation_model_registered", t2_ai_evaluation_model_registered),
        ("t3_ai_evaluation_has_unique_constraint", t3_ai_evaluation_has_unique_constraint),
        ("t4_ai_evaluation_has_indexes", t4_ai_evaluation_has_indexes),
        # AttemptQualityOutput schema
        ("t5_attempt_quality_output_validates", t5_attempt_quality_output_validates),
        ("t6_attempt_quality_output_rejects_score_out_of_range", t6_attempt_quality_output_rejects_score_out_of_range),
        ("t7_attempt_quality_output_rejects_invalid_evidence_strength", t7_attempt_quality_output_rejects_invalid_evidence_strength),
        ("t8_attempt_quality_output_enforces_insufficient_invariant", t8_attempt_quality_output_enforces_insufficient_invariant),
        ("t9_attempt_quality_output_rejects_too_long_feedback", t9_attempt_quality_output_rejects_too_long_feedback),
        ("t10_attempt_quality_output_rejects_too_many_list_items", t10_attempt_quality_output_rejects_too_many_list_items),
        ("t11_attempt_quality_output_rejects_too_long_list_items", t11_attempt_quality_output_rejects_too_long_list_items),
        ("t12_attempt_quality_output_rejects_extra_fields", t12_attempt_quality_output_rejects_extra_fields),
        # ReflectionQualityOutput schema
        ("t13_reflection_quality_output_validates", t13_reflection_quality_output_validates),
        ("t14_reflection_quality_output_rejects_score_out_of_range", t14_reflection_quality_output_rejects_score_out_of_range),
        ("t15_reflection_quality_output_rejects_too_long_feedback", t15_reflection_quality_output_rejects_too_long_feedback),
        ("t16_reflection_quality_output_rejects_too_many_list_items", t16_reflection_quality_output_rejects_too_many_list_items),
        # EvaluationResponse schema safety
        ("t17_evaluation_response_does_not_expose_raw_ai_output", t17_evaluation_response_does_not_expose_raw_ai_output),
        ("t18_evaluation_response_does_not_expose_error_message", t18_evaluation_response_does_not_expose_error_message),
        # Persistence layer
        ("t19_create_pending_evaluation_creates_pending_row", t19_create_pending_evaluation_creates_pending_row),
        ("t20_create_pending_evaluation_is_idempotent", t20_create_pending_evaluation_is_idempotent),
        ("t21_create_pending_evaluation_rejects_unknown_type", t21_create_pending_evaluation_rejects_unknown_type),
        ("t22_create_pending_evaluation_rejects_none_user", t22_create_pending_evaluation_rejects_none_user),
        ("t23_update_evaluation_status_to_completed", t23_update_evaluation_status_to_completed),
        ("t24_update_evaluation_status_to_failed", t24_update_evaluation_status_to_failed),
        ("t25_update_evaluation_status_is_noop_for_non_pending", t25_update_evaluation_status_is_noop_for_non_pending),
        ("t26_update_evaluation_status_rejects_completed_without_score", t26_update_evaluation_status_rejects_completed_without_score),
        ("t27_update_evaluation_status_rejects_failed_without_error", t27_update_evaluation_status_rejects_failed_without_error),
        ("t28_update_evaluation_status_rejects_unknown_status", t28_update_evaluation_status_rejects_unknown_status),
        ("t29_get_evaluations_for_attempt_returns_empty", t29_get_evaluations_for_attempt_returns_empty),
        ("t30_get_evaluations_for_attempt_returns_only_user_evaluations", t30_get_evaluations_for_attempt_returns_only_user_evaluations),
        ("t31_get_evaluation_by_type_returns_none_when_not_found", t31_get_evaluation_by_type_returns_none_when_not_found),
        ("t32_get_evaluation_by_type_returns_only_user_evaluations", t32_get_evaluation_by_type_returns_only_user_evaluations),
        ("t33_get_evaluation_by_type_rejects_unknown_type", t33_get_evaluation_by_type_rejects_unknown_type),
        # Service layer
        ("t34_evaluate_attempt_quality_creates_and_completes", t34_evaluate_attempt_quality_creates_and_completes),
        ("t35_evaluate_attempt_quality_is_idempotent", t35_evaluate_attempt_quality_is_idempotent),
        ("t36_evaluate_attempt_quality_marks_failed_on_invalid_json", t36_evaluate_attempt_quality_marks_failed_on_invalid_json),
        ("t37_evaluate_attempt_quality_marks_failed_on_provider_error", t37_evaluate_attempt_quality_marks_failed_on_provider_error),
        ("t38_evaluate_reflection_quality_creates_and_completes", t38_evaluate_reflection_quality_creates_and_completes),
        ("t39_evaluate_reflection_quality_is_idempotent", t39_evaluate_reflection_quality_is_idempotent),
        ("t40_evaluate_reflection_quality_marks_failed_on_invalid_json", t40_evaluate_reflection_quality_marks_failed_on_invalid_json),
        # Integration layer
        ("t41_trigger_attempt_evaluation_returns_none_on_failure", t41_trigger_attempt_evaluation_returns_none_on_failure),
        ("t42_trigger_reflection_evaluation_returns_none_on_failure", t42_trigger_reflection_evaluation_returns_none_on_failure),
        ("t43_trigger_attempt_evaluation_returns_none_on_none_user", t43_trigger_attempt_evaluation_returns_none_on_none_user),
        ("t44_trigger_reflection_evaluation_returns_none_on_none_user", t44_trigger_reflection_evaluation_returns_none_on_none_user),
        # Route existence
        ("t45_get_evaluations_for_attempt_route_exists", t45_get_evaluations_for_attempt_route_exists),
        ("t46_get_evaluation_by_type_route_exists", t46_get_evaluation_by_type_route_exists),
        # Authentication
        ("t47_get_evaluations_requires_auth", t47_get_evaluations_requires_auth),
        ("t48_get_evaluation_by_type_requires_auth", t48_get_evaluation_by_type_requires_auth),
        # Ownership / existence
        ("t49_get_evaluations_rejects_foreign_attempt", t49_get_evaluations_rejects_foreign_attempt),
        ("t50_get_evaluation_by_type_rejects_foreign_attempt", t50_get_evaluation_by_type_rejects_foreign_attempt),
        ("t51_get_evaluations_rejects_nonexistent_attempt", t51_get_evaluations_rejects_nonexistent_attempt),
        ("t52_get_evaluation_by_type_rejects_nonexistent_attempt", t52_get_evaluation_by_type_rejects_nonexistent_attempt),
        # Read behavior
        ("t53_get_evaluations_returns_empty_list", t53_get_evaluations_returns_empty_list),
        ("t54_get_evaluations_returns_evaluations_for_owned_attempt", t54_get_evaluations_returns_evaluations_for_owned_attempt),
        ("t55_get_evaluation_by_type_returns_specific_evaluation", t55_get_evaluation_by_type_returns_specific_evaluation),
        ("t56_get_evaluation_by_type_returns_404_when_not_found", t56_get_evaluation_by_type_returns_404_when_not_found),
        ("t57_get_evaluation_by_type_rejects_invalid_type", t57_get_evaluation_by_type_rejects_invalid_type),
        ("t58_get_evaluations_response_does_not_expose_raw_ai_output", t58_get_evaluations_response_does_not_expose_raw_ai_output),
        ("t59_get_evaluations_response_does_not_expose_error_message", t59_get_evaluations_response_does_not_expose_error_message),
        # Trigger integration
        ("t60_post_mission_complete_triggers_attempt_evaluation", t60_post_mission_complete_triggers_attempt_evaluation),
        ("t61_post_mission_reflection_triggers_reflection_evaluation", t61_post_mission_reflection_triggers_reflection_evaluation),
        ("t62_ai_failure_does_not_rollback_mission_completion", t62_ai_failure_does_not_rollback_mission_completion),
        ("t63_ai_failure_does_not_rollback_reflection", t63_ai_failure_does_not_rollback_reflection),
        # Architectural invariants
        ("t64_router_has_no_direct_db_operations", t64_router_has_no_direct_db_operations),
        ("t65_router_has_no_direct_ai_provider_calls", t65_router_has_no_direct_ai_provider_calls),
        ("t66_no_background_jobs_introduced", t66_no_background_jobs_introduced),
        ("t67_no_sensitive_logging_introduced", t67_no_sensitive_logging_introduced),
        # Regression tests
        ("t68_phase29a_post_missions_remains_functional", t68_phase29a_post_missions_remains_functional),
        ("t69_phase29a_get_missions_today_remains_functional", t69_phase29a_get_missions_today_remains_functional),
        ("t70_phase29b_post_complete_remains_functional", t70_phase29b_post_complete_remains_functional),
        ("t71_phase29b_post_reflection_remains_functional", t71_phase29b_post_reflection_remains_functional),
        ("t72_phase28_patch_roadmap_remains_functional", t72_phase28_patch_roadmap_remains_functional),
    ]

    for name, fn in tests:
        check(name, fn)

    print()
    print("=" * 70)
    passed = sum(1 for _, ok, _ in results if ok)
    failed = sum(1 for _, ok, _ in results if not ok)
    total = len(results)
    print(f"Results: {passed}/{total} passed, {failed} failed")
    print("=" * 70)

    if failed > 0:
        print()
        print("FAILED TESTS:")
        for name, ok, err in results:
            if not ok:
                print(f"  - {name}: {err}")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
