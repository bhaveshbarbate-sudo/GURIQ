"""Content Foundation API Router

Phase 1: HTTP endpoints for curriculum content.
"""

from __future__ import annotations

import logging
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.dependencies import get_current_user, get_db
from app.core.rate_limiter import rate_limit_general
from app.modules.content.persistence import (
    ContentPersistenceError,
    ExerciseNotFoundError,
    LessonNotFoundError,
    SkillNotFoundError,
    create_evidence,
    get_evidence_by_version as get_evidence_by_version_fn,
    get_published_exercise,
    get_published_lesson,
    get_published_skill,
    list_published_exercises,
    list_published_lessons,
    list_published_skills,
    get_user_evidence,
)
from app.modules.content.evaluator import (
    EvaluationResult,
    evaluate_exercise,
)
from app.modules.content.schemas import (
    EvidenceResponse,
    ExerciseListResponse,
    ExerciseSubmitRequest,
    ExerciseSubmitResponse,
    ExerciseVersionResponse,
    LessonListResponse,
    LessonVersionResponse,
    SkillListResponse,
    SkillVersionResponse,
)
from app.modules.users.models import User
from app.services.growth import recalc_xp_for_user, update_growth_score_for_user


logger = logging.getLogger(__name__)

router = APIRouter(tags=["content"])


# ---------------------------------------------------------------------------
# Skills
# ---------------------------------------------------------------------------

@router.get(
    "/skills",
    response_model=SkillListResponse,
    status_code=status.HTTP_200_OK,
    summary="List all published skills",
    dependencies=[Depends(rate_limit_general)],
)
def list_skills(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> SkillListResponse:
    """List all skills with active publications."""
    try:
        items, total = list_published_skills(page=page, page_size=page_size)
        return SkillListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
        )
    except ContentPersistenceError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Skill listing temporarily unavailable.",
        )


@router.get(
    "/skills/{skill_identity_id}",
    response_model=SkillVersionResponse,
    status_code=status.HTTP_200_OK,
    summary="Get published skill version",
    dependencies=[Depends(rate_limit_general)],
)
def get_skill(
    skill_identity_id: UUID,
) -> SkillVersionResponse:
    """Get the currently published (ACTIVE) skill version."""
    try:
        version = get_published_skill(skill_identity_id)
        if version is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Skill not found or not published.",
            )
        return version
    except ContentPersistenceError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Skill retrieval temporarily unavailable.",
        )


# ---------------------------------------------------------------------------
# Lessons
# ---------------------------------------------------------------------------

@router.get(
    "/lessons",
    response_model=LessonListResponse,
    status_code=status.HTTP_200_OK,
    summary="List all published lessons",
    dependencies=[Depends(rate_limit_general)],
)
def list_lessons(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> LessonListResponse:
    """List all lessons with active publications."""
    try:
        items, total = list_published_lessons(page=page, page_size=page_size)
        return LessonListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
        )
    except ContentPersistenceError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Lesson listing temporarily unavailable.",
        )


@router.get(
    "/lessons/{lesson_identity_id}",
    response_model=LessonVersionResponse,
    status_code=status.HTTP_200_OK,
    summary="Get published lesson version",
    dependencies=[Depends(rate_limit_general)],
)
def get_lesson(
    lesson_identity_id: UUID,
) -> LessonVersionResponse:
    """Get the currently published (ACTIVE) lesson version."""
    try:
        version = get_published_lesson(lesson_identity_id)
        if version is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Lesson not found or not published.",
            )
        return version
    except ContentPersistenceError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Lesson retrieval temporarily unavailable.",
        )


# ---------------------------------------------------------------------------
# Exercises
# ---------------------------------------------------------------------------

@router.get(
    "/exercises",
    response_model=ExerciseListResponse,
    status_code=status.HTTP_200_OK,
    summary="List all published exercises",
    dependencies=[Depends(rate_limit_general)],
)
def list_exercises(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    skill_identity_id: Optional[UUID] = None,
    lesson_identity_id: Optional[UUID] = None,
) -> ExerciseListResponse:
    """List all exercises with active publications, optionally filtered."""
    try:
        items, total = list_published_exercises(
            page=page,
            page_size=page_size,
            skill_identity_id=skill_identity_id,
            lesson_identity_id=lesson_identity_id,
        )
        return ExerciseListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
        )
    except ContentPersistenceError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Exercise listing temporarily unavailable.",
        )


@router.get(
    "/exercises/{exercise_identity_id}",
    response_model=ExerciseVersionResponse,
    status_code=status.HTTP_200_OK,
    summary="Get published exercise version (NO solution)",
    dependencies=[Depends(rate_limit_general)],
)
def get_exercise(
    exercise_identity_id: UUID,
) -> ExerciseVersionResponse:
    """Get the currently published (ACTIVE) exercise version.
    
    NEVER exposes solution_data.
    """
    try:
        version = get_published_exercise(exercise_identity_id)
        if version is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Exercise not found or not published.",
            )
        return version
    except ContentPersistenceError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Exercise retrieval temporarily unavailable.",
        )


@router.post(
    "/exercises/{exercise_identity_id}/submit",
    response_model=ExerciseSubmitResponse,
    status_code=status.HTTP_200_OK,
    summary="Submit exercise answer against EXACT version",
    dependencies=[Depends(rate_limit_general)],
)
def submit_exercise(
    exercise_identity_id: UUID,
    payload: ExerciseSubmitRequest,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> ExerciseSubmitResponse:
    """Submit an exercise answer against an EXACT published version.
    
    Validates:
    - Exercise identity exists and is published
    - Exercise version is the currently ACTIVE version
    - Version matches the identity
    
    Evaluates deterministically (NO AI).
    Creates evidence record with exact version reference.
    """
    # Validate version matches identity
    if payload.exercise_identity_id != exercise_identity_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Exercise identity ID in path and body must match.",
        )
    
    try:
        # Get the published version
        published_version = get_published_exercise(exercise_identity_id, session=session)
        if published_version is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Exercise not found or not published.",
            )
        
        # Validate exact version match
        if payload.exercise_version_id != published_version.id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Submitted version does not match currently published version.",
            )
        
        # Get exercise type from content_json (public), evaluation params from solution_data (server-only)
        exercise_type = published_version.content_json.get("type")
        solution_data = published_version.solution_data or {}
        correct_answer = solution_data.get("correct_answer")
        normalization = solution_data.get("normalization", "trim_case_unicode")
        mode = solution_data.get("mode", "all")
        keywords = solution_data.get("keywords", [])
        
        # Evaluate deterministically
        result: EvaluationResult = evaluate_exercise(
            exercise_type=exercise_type,
            user_answer=payload.answer,
            correct_answer=correct_answer,
            normalization=normalization,
            mode=mode,
            keywords=keywords,
        )
        
        # Create evidence record
        evidence = create_evidence(
            user=current_user,
            exercise_identity_id=exercise_identity_id,
            exercise_version_id=published_version.id,
            submission_data=payload.answer,
            evaluation_result=result.evaluation,
        )
        
        # Recalculate XP and growth score after evidence creation (best-effort)
        # If recalc fails, the evidence record is still persisted.
        try:
            from app.database.session import SessionLocal
            session = SessionLocal()
            try:
                recalc_xp_for_user(session, current_user)
                update_growth_score_for_user(session, current_user)
                session.commit()
            except Exception as recalc_exc:
                session.rollback()
                logger.warning(
                    "Failed to recalc XP/growth after evidence creation for user %s: %s",
                    current_user.id, recalc_exc
                )
            finally:
                session.close()
        except Exception as outer_exc:
            logger.warning(
                "Unexpected error during XP recalc for user %s: %s",
                current_user.id, outer_exc
            )

        return ExerciseSubmitResponse(
            correct=result.correct,
            score=result.score,
            evaluation=result.evaluation,
            evidence_id=evidence.id,
        )
    except ExerciseNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Exercise not found.",
        )
    except ContentPersistenceError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Exercise submission temporarily unavailable.",
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        )


# ---------------------------------------------------------------------------
# Evidence
# ---------------------------------------------------------------------------

@router.get(
    "/evidence",
    response_model=List[EvidenceResponse],
    status_code=status.HTTP_200_OK,
    summary="Get user's evidence history",
    dependencies=[Depends(rate_limit_general)],
)
def get_evidence(
    exercise_identity_id: Optional[UUID] = None,
    current_user: User = Depends(get_current_user),
) -> List[EvidenceResponse]:
    """Get evidence records for the authenticated user."""
    try:
        evidence_records = get_user_evidence(current_user, exercise_identity_id)
        return evidence_records
    except ContentPersistenceError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Evidence retrieval temporarily unavailable.",
        )


@router.get(
    "/evidence/version/{exercise_version_id}",
    response_model=EvidenceResponse,
    status_code=status.HTTP_200_OK,
    summary="Get evidence for a specific exercise version",
    dependencies=[Depends(rate_limit_general)],
)
def get_evidence_by_version(
    exercise_version_id: UUID,
    current_user: User = Depends(get_current_user),
) -> EvidenceResponse:
    """Get evidence for a specific exercise version by the current user."""
    try:
        evidence = get_evidence_by_version_fn(current_user, exercise_version_id)
        if evidence is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No evidence found for this exercise version.",
            )
        return evidence
    except ContentPersistenceError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Evidence retrieval temporarily unavailable.",
        )


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

@router.get(
    "/health",
    status_code=status.HTTP_200_OK,
    summary="Content module health check",
)
def content_health() -> dict:
    return {"status": "healthy", "module": "content"}