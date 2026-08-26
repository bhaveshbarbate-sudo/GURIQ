"""
Evaluation Router
-----------------
HTTP endpoints for the evaluations module (Phase 2.9c).

Phase 2.9c — Nova AI Evaluation Foundation:
- GET /evaluations/attempts/{attempt_id}
    ->  Returns all AIEvaluation rows for the given
        MissionAttempt, scoped to the authenticated user.
        Returns an empty list if no evaluations exist.
- GET /evaluations/attempts/{attempt_id}/{evaluation_type}
    ->  Returns a specific AIEvaluation row by type, scoped to
        the authenticated user. Returns 404 if not found.

Security notes:
- All endpoints in this router require a valid Bearer JWT.
- Authentication is enforced via the `get_current_user` dependency
  defined in `app.core.dependencies`.
- Responses use the safe response schemas, which NEVER expose
  raw_ai_output, error_message, internal DB ids, JWTs, secret
  keys, or any internal database information.
- The client can NEVER supply a user_id. Ownership is ALWAYS
  derived from the authenticated User injected by `get_current_user`.
- The router does NOT call the AI provider directly. It delegates
  to the integration service layer.
- The router does NOT perform direct DB persistence. It delegates
  to the persistence service layer.
- Attempt ownership is verified BEFORE returning evaluations. If
  the attempt does not exist OR does not belong to the user, the
  endpoint returns 404 without ever querying the evaluations
  table (the standard ownership-or-existence pattern).

Error mapping:
- EvaluationNotFoundError     -> 404 Not Found
- EvaluationPersistenceError  -> 503 Service Unavailable
- ValueError                  -> 500 Internal Server Error (defensive)
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.dependencies import get_current_user
from app.core.rate_limiter import rate_limit_general
from app.modules.evaluations.integration import (
    get_evaluations_for_attempt_for_user,
)
from app.modules.evaluations.models import (
    AIEvaluation,
    EVALUATION_TYPES,
)
from app.modules.evaluations.persistence import (
    EvaluationNotFoundError,
    EvaluationPersistenceError,
    get_evaluation_by_type,
)
from app.modules.evaluations.schemas import (
    EvaluationListResponse,
    EvaluationResponse,
)
from app.modules.missions.integration import (
    MissionAttemptNotFoundError,
    get_attempt_by_id_for_user,
)
from app.modules.users.models import User


logger = logging.getLogger(__name__)

router = APIRouter()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _evaluation_to_response(evaluation_orm: AIEvaluation) -> EvaluationResponse:
    """
    Build an EvaluationResponse from an AIEvaluation ORM object.

    Explicitly constructs the response from safe fields only. The
    internal `raw_ai_output` and `error_message` fields are NEVER
    serialized. The `user_id` and `mission_attempt_id` are
    included because they are part of the safe public contract
    (the client needs them to correlate evaluations with attempts).

    Args:
        evaluation_orm: The persisted AIEvaluation ORM object.

    Returns:
        A safe EvaluationResponse containing only public fields.
    """
    return EvaluationResponse(
        id=int(evaluation_orm.id),
        user_id=int(evaluation_orm.user_id),
        mission_attempt_id=int(evaluation_orm.mission_attempt_id),
        evaluation_type=str(evaluation_orm.evaluation_type),
        status=str(evaluation_orm.status),
        score=(int(evaluation_orm.score) if evaluation_orm.score is not None else None),
        validated_output=(
            dict(evaluation_orm.validated_output)
            if evaluation_orm.validated_output is not None
            else None
        ),
        model_version=str(evaluation_orm.model_version),
        prompt_version=str(evaluation_orm.prompt_version),
        created_at=evaluation_orm.created_at,
        updated_at=evaluation_orm.updated_at,
    )


# ---------------------------------------------------------------------------
# GET /evaluations/attempts/{attempt_id}
# ---------------------------------------------------------------------------

@router.get(
    "/attempts/{attempt_id}",
    response_model=EvaluationListResponse,
    status_code=status.HTTP_200_OK,
    summary="List all AI evaluations for a mission attempt",
    dependencies=[Depends(rate_limit_general)],
    description=(
        "Returns all AIEvaluation rows for the MissionAttempt with "
        "the given id, scoped to the currently authenticated user. "
        "Requires a valid Bearer JWT in the `Authorization` header. "
        "Ownership is derived from the authenticated User — the "
        "client cannot supply a user_id. "
        "If the attempt does not exist OR does not belong to the "
        "user, returns HTTP 404 Not Found (the two cases are "
        "intentionally indistinguishable to avoid leaking the "
        "existence of other users' attempts). "
        "If the attempt exists but has no evaluations, returns an "
        "empty list (HTTP 200 with `items: []`). "
        "The response contains only safe public fields: id, "
        "user_id, mission_attempt_id, evaluation_type, status, "
        "score, validated_output, model_version, prompt_version, "
        "created_at, updated_at. "
        "Sensitive fields such as raw_ai_output, error_message, "
        "JWTs, or any internal database information are NEVER "
        "returned."
    ),
    responses={
        status.HTTP_200_OK: {
            "description": (
                "Evaluations successfully retrieved (may be empty)."
            ),
        },
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Invalid or missing authentication credentials.",
            "headers": {
                "WWW-Authenticate": {
                    "schema": {"type": "string"},
                    "description": "Standard HTTP authentication challenge.",
                }
            },
        },
        status.HTTP_404_NOT_FOUND: {
            "description": (
                "Attempt does not exist or does not belong to the "
                "authenticated user."
            ),
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "description": "Evaluation retrieval is temporarily unavailable.",
        },
    },
)
def get_evaluations_for_attempt(
    attempt_id: int,
    current_user: User = Depends(get_current_user),
) -> EvaluationListResponse:
    """
    Return all AIEvaluation rows for the given attempt.

    Phase 2.9c — Nova AI Evaluation Foundation.

    The `current_user` is injected by the `get_current_user`
    dependency, which validates the Bearer JWT and loads the
    corresponding User from the database. If authentication fails
    for any reason, the dependency raises HTTP 401 before this
    function is ever called.

    Attempt ownership is verified FIRST via
    `get_attempt_by_id_for_user`. If the attempt does not exist OR
    does not belong to the user, the function raises
    `MissionAttemptNotFoundError` (the standard
    ownership-or-existence pattern). The evaluations table is NEVER
    queried in this case.

    The router does NOT perform direct DB queries. All read logic
    lives in the persistence service layer.
    """
    # Step 1: Verify attempt ownership BEFORE querying evaluations.
    # This prevents leaking the existence of other users' attempts
    # via timing or response differences.
    try:
        attempt_orm = get_attempt_by_id_for_user(current_user, attempt_id)
    except MissionAttemptNotFoundError:
        # Ownership-or-existence: do not distinguish between
        # nonexistent and foreign-owned.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Attempt does not exist or does not belong to the user.",
        )
    except ValueError:
        # Defensive: programming error (e.g., None user or bad
        # attempt_id type). Should not happen because
        # get_current_user guarantees a real User and FastAPI
        # validates the path parameter type.
        logger.error("Unexpected ValueError in attempt ownership check.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Evaluation retrieval failed.",
        )

    if attempt_orm is None:
        # Defensive: get_attempt_by_id_for_user should raise
        # MissionAttemptNotFoundError instead of returning None, but
        # we handle both cases for safety.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Attempt does not exist or does not belong to the user.",
        )

    # Step 2: Load evaluations for the attempt.
    try:
        evaluations_orm = get_evaluations_for_attempt_for_user(
            current_user, attempt_id
        )
    except EvaluationPersistenceError:
        logger.warning("Failed to load evaluations for attempt.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Evaluation retrieval is temporarily unavailable.",
        )
    except ValueError:
        # Defensive: programming error (e.g., None user or bad
        # attempt_id type). Should not happen because
        # get_current_user guarantees a real User and FastAPI
        # validates the path parameter type.
        logger.error("Unexpected ValueError in evaluation retrieval.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Evaluation retrieval failed.",
        )

    return EvaluationListResponse(
        items=[_evaluation_to_response(e) for e in evaluations_orm],
        count=len(evaluations_orm),
    )


# ---------------------------------------------------------------------------
# GET /evaluations/attempts/{attempt_id}/{evaluation_type}
# ---------------------------------------------------------------------------

@router.get(
    "/attempts/{attempt_id}/{evaluation_type}",
    response_model=EvaluationResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a specific AI evaluation by type",
    dependencies=[Depends(rate_limit_general)],
    description=(
        "Returns a specific AIEvaluation row for the MissionAttempt "
        "with the given id and the given evaluation_type, scoped to "
        "the currently authenticated user. Requires a valid Bearer "
        "JWT in the `Authorization` header. "
        "Ownership is derived from the authenticated User — the "
        "client cannot supply a user_id. "
        "If the attempt does not exist OR does not belong to the "
        "user, returns HTTP 404 Not Found (the two cases are "
        "intentionally indistinguishable to avoid leaking the "
        "existence of other users' attempts). "
        "If the attempt exists but no evaluation of the given type "
        "exists, returns HTTP 404 Not Found. "
        "The `evaluation_type` path parameter must be one of: "
        "`ATTEMPT_QUALITY`, `REFLECTION_QUALITY`. "
        "The response contains only safe public fields: id, "
        "user_id, mission_attempt_id, evaluation_type, status, "
        "score, validated_output, model_version, prompt_version, "
        "created_at, updated_at. "
        "Sensitive fields such as raw_ai_output, error_message, "
        "JWTs, or any internal database information are NEVER "
        "returned."
    ),
    responses={
        status.HTTP_200_OK: {
            "description": "Evaluation successfully retrieved.",
        },
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Invalid or missing authentication credentials.",
            "headers": {
                "WWW-Authenticate": {
                    "schema": {"type": "string"},
                    "description": "Standard HTTP authentication challenge.",
                }
            },
        },
        status.HTTP_404_NOT_FOUND: {
            "description": (
                "Attempt or evaluation does not exist, or does not "
                "belong to the authenticated user."
            ),
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "description": "Invalid evaluation_type path parameter.",
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "description": "Evaluation retrieval is temporarily unavailable.",
        },
    },
)
def get_evaluation_by_type_for_attempt(
    attempt_id: int,
    evaluation_type: str,
    current_user: User = Depends(get_current_user),
) -> EvaluationResponse:
    """
    Return a specific AIEvaluation row by type for the given attempt.

    Phase 2.9c — Nova AI Evaluation Foundation.

    The `current_user` is injected by the `get_current_user`
    dependency, which validates the Bearer JWT and loads the
    corresponding User from the database. If authentication fails
    for any reason, the dependency raises HTTP 401 before this
    function is ever called.

    Attempt ownership is verified FIRST via
    `get_attempt_by_id_for_user`. If the attempt does not exist OR
    does not belong to the user, the function raises
    `MissionAttemptNotFoundError` (the standard
    ownership-or-existence pattern). The evaluations table is NEVER
    queried in this case.

    The `evaluation_type` path parameter is validated against the
    known set of evaluation types. Unknown types return 422.

    The router does NOT perform direct DB queries. All read logic
    lives in the persistence service layer.
    """
    # Step 1: Validate the evaluation_type path parameter.
    if evaluation_type not in EVALUATION_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"evaluation_type must be one of "
                f"{sorted(EVALUATION_TYPES)}."
            ),
        )

    # Step 2: Verify attempt ownership BEFORE querying evaluations.
    # This prevents leaking the existence of other users' attempts
    # via timing or response differences.
    try:
        attempt_orm = get_attempt_by_id_for_user(current_user, attempt_id)
    except MissionAttemptNotFoundError:
        # Ownership-or-existence: do not distinguish between
        # nonexistent and foreign-owned.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Attempt does not exist or does not belong to the user.",
        )
    except ValueError:
        # Defensive: programming error (e.g., None user or bad
        # attempt_id type). Should not happen because
        # get_current_user guarantees a real User and FastAPI
        # validates the path parameter type.
        logger.error("Unexpected ValueError in attempt ownership check.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Evaluation retrieval failed.",
        )

    if attempt_orm is None:
        # Defensive: get_attempt_by_id_for_user should raise
        # MissionAttemptNotFoundError instead of returning None, but
        # we handle both cases for safety.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Attempt does not exist or does not belong to the user.",
        )

    # Step 3: Load the specific evaluation by type.
    try:
        evaluation_orm = get_evaluation_by_type(
            current_user, attempt_id, evaluation_type
        )
    except EvaluationPersistenceError:
        logger.warning("Failed to load evaluation by type.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Evaluation retrieval is temporarily unavailable.",
        )
    except ValueError:
        # Defensive: programming error (e.g., None user or bad
        # attempt_id type). Should not happen because
        # get_current_user guarantees a real User and FastAPI
        # validates the path parameter type.
        logger.error("Unexpected ValueError in evaluation retrieval.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Evaluation retrieval failed.",
        )

    if evaluation_orm is None:
        # The attempt exists and belongs to the user, but no
        # evaluation of this type exists yet. Return 404.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evaluation does not exist for this attempt.",
        )

    return _evaluation_to_response(evaluation_orm)


__all__ = ["router"]
