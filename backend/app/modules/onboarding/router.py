"""
Onboarding Router
-----------------
HTTP endpoints for the onboarding module.

Currently exposes:
- GET  /onboarding/state     ->  Returns the authenticated user's
                                  onboarding state. Lazily creates a
                                  not_started state if none exists.
- POST /onboarding/start      ->  Starts onboarding for the
                                  authenticated user. Idempotent if
                                  already in_progress.
- POST /onboarding/advance    ->  Advances onboarding to the next
                                  stage (or a specified stage).
- POST /onboarding/complete   ->  Completes onboarding for the
                                  authenticated user. Idempotent if
                                  already completed. After successful
                                  completion, triggers roadmap
                                  generation + persistence via the
                                  onboarding -> roadmap integration
                                  (Phase 2.6).

Security notes:
- All endpoints in this router require a valid Bearer JWT.
- Authentication is enforced via the `get_current_user` dependency
  defined in `app.core.dependencies`.
- Responses use `OnboardingStateResponse`, which NEVER exposes
  user_id, password_hash, JWT, secret key, or any internal database
  information.
- The client can NEVER supply a user_id. Ownership is ALWAYS derived
  from the authenticated User injected by `get_current_user`.
- There is intentionally NO `/onboarding/{user_id}/...` endpoint. A
  user can only access or modify their own onboarding state.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.dependencies import get_current_user
from app.core.rate_limiter import rate_limit_ai, rate_limit_general
from app.modules.onboarding.integration import (
    OnboardingIncompleteError,
    complete_onboarding_and_generate_roadmap,
)
from app.modules.onboarding.schemas import (
    OnboardingAdvanceRequest,
    OnboardingCompleteRequest,
    OnboardingStateResponse,
)
from app.modules.onboarding.service import (
    InvalidOnboardingTransition,
    OnboardingPersistenceError,
    advance_onboarding,
    complete_onboarding,
    get_state_for_user,
    start_onboarding,
)
from app.modules.roadmap.integration import (
    RoadmapPersistenceError,
    RoadmapProviderError,
    RoadmapValidationError,
)
from app.modules.users.models import User


logger = logging.getLogger(__name__)

router = APIRouter()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _state_to_response(state) -> OnboardingStateResponse:
    """
    Build an OnboardingStateResponse from an OnboardingState ORM object.

    Explicitly constructs the response from safe fields only. The
    internal `id` and `user_id` fields are NEVER serialized.
    """
    return OnboardingStateResponse(
        status=state.status,
        current_stage=state.current_stage,
        conversation_id=state.conversation_id,
        started_at=state.started_at,
        completed_at=state.completed_at,
        updated_at=state.updated_at,
    )


# ---------------------------------------------------------------------------
# GET /onboarding/state
# ---------------------------------------------------------------------------

@router.get(
    "/state",
    response_model=OnboardingStateResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current authenticated user's onboarding state",
    dependencies=[Depends(rate_limit_general)],
    description=(
        "Returns the onboarding state belonging to the currently "
        "authenticated user. Requires a valid Bearer JWT in the "
        "`Authorization` header. "
        "Ownership is derived from the authenticated User — the client "
        "cannot supply a user_id. "
        "If the user has no onboarding state yet, a new one is created "
        "in the `not_started` state and returned. "
        "The response contains only safe public fields: "
        "status, current_stage, conversation_id, started_at, "
        "completed_at, updated_at. "
        "Sensitive fields such as user_id, password_hash, JWT, or any "
        "internal database information are NEVER returned."
    ),
    responses={
        status.HTTP_200_OK: {
            "description": "Onboarding state successfully retrieved.",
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
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "description": "Onboarding state could not be loaded.",
        },
    },
)
def get_onboarding_state(
    current_user: User = Depends(get_current_user),
) -> OnboardingStateResponse:
    """
    Return the currently authenticated user's onboarding state.

    The `current_user` is injected by the `get_current_user` dependency,
    which validates the Bearer JWT and loads the corresponding User
    from the database. If authentication fails for any reason, the
    dependency raises HTTP 401 before this function is ever called.

    The OnboardingState is loaded via `get_state_for_user`, which
    always scopes the lookup to `current_user.id`. The client cannot
    supply a user_id and there is no `/onboarding/{user_id}/state`
    endpoint.
    """
    try:
        state = get_state_for_user(current_user)
    except OnboardingPersistenceError:
        logger.warning("Failed to load onboarding state.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Onboarding state is temporarily unavailable.",
        )
    return _state_to_response(state)


# ---------------------------------------------------------------------------
# POST /onboarding/start
# ---------------------------------------------------------------------------

@router.post(
    "/start",
    response_model=OnboardingStateResponse,
    status_code=status.HTTP_200_OK,
    summary="Start onboarding for the current authenticated user",
    description=(
        "Starts onboarding for the currently authenticated user. "
        "Requires a valid Bearer JWT in the `Authorization` header. "
        "Ownership is derived from the authenticated User — the client "
        "cannot supply a user_id. "
        "If the user has no onboarding state yet, one is created. "
        "If onboarding is already in_progress, the existing state is "
        "returned unchanged (idempotent — supports partial recovery). "
        "If onboarding is already completed, returns HTTP 409 Conflict. "
        "On a successful start, the response contains a new "
        "conversation_id that the client should use with "
        "`/api/v1/ai/chat` to conduct the onboarding conversation."
    ),
    responses={
        status.HTTP_200_OK: {
            "description": "Onboarding successfully started (or already in progress).",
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
        status.HTTP_409_CONFLICT: {
            "description": "Onboarding has already been completed.",
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "description": "Onboarding state could not be persisted.",
        },
    },
)
def post_onboarding_start(
    current_user: User = Depends(get_current_user),
) -> OnboardingStateResponse:
    """
    Start onboarding for the currently authenticated user.

    The `current_user` is injected by the `get_current_user` dependency,
    which validates the Bearer JWT and loads the corresponding User
    from the database. If authentication fails for any reason, the
    dependency raises HTTP 401 before this function is ever called.

    The OnboardingState is created or updated via `start_onboarding`,
    which always scopes the operation to `current_user.id`. The client
    cannot supply a user_id and there is no
    `/onboarding/{user_id}/start` endpoint.
    """
    try:
        state = start_onboarding(current_user)
    except InvalidOnboardingTransition as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        )
    except OnboardingPersistenceError:
        logger.warning("Failed to start onboarding.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Onboarding state is temporarily unavailable.",
        )
    return _state_to_response(state)


# ---------------------------------------------------------------------------
# POST /onboarding/advance
# ---------------------------------------------------------------------------

@router.post(
    "/advance",
    response_model=OnboardingStateResponse,
    status_code=status.HTTP_200_OK,
    summary="Advance onboarding to the next stage",
    description=(
        "Advances onboarding to the next stage for the currently "
        "authenticated user. Requires a valid Bearer JWT in the "
        "`Authorization` header. "
        "Ownership is derived from the authenticated User — the client "
        "cannot supply a user_id. "
        "If the user has no onboarding state yet, one is created and "
        "onboarding is started. "
        "If onboarding is already completed, returns HTTP 409 Conflict. "
        "The optional `stage` field in the request body lets the caller "
        "request a specific stage; if omitted, the next stage in the "
        "canonical order is used. The stage cannot be moved backwards."
    ),
    responses={
        status.HTTP_200_OK: {
            "description": "Onboarding successfully advanced.",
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
        status.HTTP_409_CONFLICT: {
            "description": "Invalid onboarding state transition.",
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "description": "Validation error in the request body.",
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "description": "Onboarding state could not be persisted.",
        },
    },
)
def post_onboarding_advance(
    payload: OnboardingAdvanceRequest,
    current_user: User = Depends(get_current_user),
) -> OnboardingStateResponse:
    """
    Advance onboarding for the currently authenticated user.

    The `current_user` is injected by the `get_current_user` dependency,
    which validates the Bearer JWT and loads the corresponding User
    from the database. If authentication fails for any reason, the
    dependency raises HTTP 401 before this function is ever called.

    The OnboardingState is updated via `advance_onboarding`, which
    always scopes the operation to `current_user.id`. The client
    cannot supply a user_id and there is no
    `/onboarding/{user_id}/advance` endpoint.
    """
    try:
        state = advance_onboarding(
            user=current_user,
            target_stage=payload.stage,
        )
    except ValueError as exc:
        # Pydantic should catch most of these, but be defensive.
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )
    except InvalidOnboardingTransition as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        )
    except OnboardingPersistenceError:
        logger.warning("Failed to advance onboarding.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Onboarding state is temporarily unavailable.",
        )
    return _state_to_response(state)


# ---------------------------------------------------------------------------
# POST /onboarding/complete
# ---------------------------------------------------------------------------

@router.post(
    "/complete",
    response_model=OnboardingStateResponse,
    status_code=status.HTTP_200_OK,
    summary="Complete onboarding for the current authenticated user",
    dependencies=[Depends(rate_limit_ai)],
    description=(
        "Completes onboarding for the currently authenticated user. "
        "Requires a valid Bearer JWT in the `Authorization` header. "
        "Ownership is derived from the authenticated User — the client "
        "cannot supply a user_id. "
        "If the user has no onboarding state yet, one is created and "
        "onboarding is started and immediately completed. "
        "If onboarding is already completed, the existing state is "
        "returned unchanged (idempotent). "
        "After successful completion, a personalized roadmap is "
        "generated and persisted for the user via the onboarding -> "
        "roadmap integration. The roadmap is owned 1:1 by the user "
        "(re-completing onboarding replaces the existing roadmap in "
        "place, never duplicates it)."
    ),
    responses={
        status.HTTP_200_OK: {
            "description": (
                "Onboarding successfully completed (or already "
                "completed) and roadmap generated + persisted."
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
        status.HTTP_409_CONFLICT: {
            "description": (
                "Onboarding is not in a state that allows roadmap "
                "generation (defensive guard)."
            ),
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "description": (
                "Roadmap generation failed because the AI output was "
                "malformed or required profile data is missing."
            ),
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "description": (
                "Onboarding state or roadmap could not be persisted, "
                "or the AI provider is unavailable."
            ),
        },
    },
)
def post_onboarding_complete(
    payload: OnboardingCompleteRequest = OnboardingCompleteRequest(),
    current_user: User = Depends(get_current_user),
) -> OnboardingStateResponse:
    """
    Complete onboarding for the currently authenticated user and
    trigger roadmap generation + persistence.

    The `current_user` is injected by the `get_current_user` dependency,
    which validates the Bearer JWT and loads the corresponding User
    from the database. If authentication fails for any reason, the
    dependency raises HTTP 401 before this function is ever called.

    The OnboardingState is updated via the onboarding -> roadmap
    integration helper `complete_onboarding_and_generate_roadmap`,
    which always scopes the operation to `current_user.id`. The
    client cannot supply a user_id and there is no
    `/onboarding/{user_id}/complete` endpoint.

    The integration helper:
      1. Calls `complete_onboarding(user)` to transition the
         OnboardingState to "completed" (idempotent).
      2. Calls `generate_and_persist_roadmap_for_user(user)` to
         produce and persist the roadmap (1:1 ownership enforced
         at the persistence layer).

    The response contains only the OnboardingStateResponse (the
    roadmap is NOT included in this response — clients fetch it
    via GET /roadmap).
    """
    try:
        state, _roadmap = complete_onboarding_and_generate_roadmap(
            current_user
        )
    except OnboardingIncompleteError as exc:
        # Defensive guard: complete_onboarding is idempotent and
        # always returns status == "completed", but if a future
        # change breaks that contract we surface a 409.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        )
    except OnboardingPersistenceError:
        logger.warning("Failed to complete onboarding.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Onboarding state is temporarily unavailable.",
        )
    except RoadmapValidationError as exc:
        logger.warning("Roadmap validation failed during onboarding completion.")
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        )
    except RoadmapProviderError:
        # Do NOT leak the raw provider error message — it may contain
        # sensitive provider details. Use a generic safe message.
        logger.warning("Roadmap provider failed during onboarding completion.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Roadmap service is temporarily unavailable.",
        )
    except RoadmapPersistenceError:
        logger.warning("Failed to persist roadmap during onboarding completion.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Roadmap is temporarily unavailable.",
        )
    return _state_to_response(state)
