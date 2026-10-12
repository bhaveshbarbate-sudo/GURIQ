"""
Mission Router
--------------
HTTP endpoints for the missions module.

Phase 2.9a — Mission System Foundation:
- POST /missions          ->  Generates a daily mission set for the
                                authenticated user from their CURRENT
                                ACTIVE roadmap and persists it.
                                Returns the persisted missions.
- GET  /missions/today    ->  Returns the authenticated user's
                                persisted missions for today (UTC).
                                Returns an empty list if no missions
                                exist for today.

Phase 2.9b — Mission Lifecycle Foundation:
- POST /missions/{id}/complete    ->  Marks a mission as completed
                                       and creates a MissionAttempt
                                       row. Idempotent.
- POST /missions/{id}/reflection  ->  Persists a user-authored
                                       Reflection attached to the
                                       most recent MissionAttempt
                                       for the mission.

Security notes:
- All endpoints in this router require a valid Bearer JWT.
- Authentication is enforced via the `get_current_user` dependency
  defined in `app.core.dependencies`.
- Responses use the safe response schemas, which NEVER expose
  user_id, internal DB ids, roadmap_id, milestone_index,
  metadata_json, provider metadata, raw AI responses, JWTs, secret
  keys, or any internal database information.
- The client can NEVER supply a user_id. Ownership is ALWAYS
  derived from the authenticated User injected by `get_current_user`.
- There is intentionally NO `/missions/{user_id}/...` endpoint. A
  user can only access or generate their own missions.
- The router does NOT call the AI provider directly. It delegates
  to the integration service layer.
- The router does NOT perform direct DB persistence. It delegates
  to the persistence service layer.
- For POST /missions, the user's active roadmap is loaded and
  ownership-checked BEFORE the AI provider is called. If the user
  has no active roadmap, the endpoint returns 404 without ever
  invoking Nova.

Error mapping:
- MissionNotFoundError            -> 404 Not Found
- MissionAttemptNotFoundError     -> 404 Not Found
- MissionValidationError          -> 422 Unprocessable Entity
- MissionLifecycleError           -> 422 Unprocessable Entity
- MissionProviderError            -> 503 Service Unavailable
- MissionPersistenceError         -> 503 Service Unavailable
- ValueError                      -> 500 Internal Server Error (defensive)
"""

from __future__ import annotations

import logging
from datetime import datetime

from fastapi import APIRouter, Body, Depends, HTTPException, status

from app.core.dependencies import get_current_user
from app.core.rate_limiter import rate_limit_ai, rate_limit_general
from app.modules.missions.integration import (
    MissionAttemptNotFoundError,
    MissionLifecycleError,
    MissionNotFoundError,
    MissionPersistenceError,
    MissionProviderError,
    MissionValidationError,
    complete_mission_for_user,
    create_reflection_for_user,
    generate_and_persist_missions_for_user,
    get_todays_missions_for_user,
)
from app.modules.missions.models import Mission, MissionAttempt, Reflection
from app.modules.missions.schemas import (
    MAX_REFLECTION_LEN,
    MIN_REFLECTION_LEN,
    MissionAttemptResponse,
    MissionCompleteResponse,
    MissionCreateResponse,
    MissionReflectionResponse,
    MissionResponse,
    MissionsTodayResponse,
    ReflectionResponse,
)
from app.modules.users.models import User
from app.services.growth import recalc_xp_for_user, update_growth_score_for_user


logger = logging.getLogger(__name__)

router = APIRouter()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _mission_to_response(mission_orm: Mission) -> MissionResponse:
    """
    Build a MissionResponse from a Mission ORM object.

    Explicitly constructs the response from safe fields only. The
    internal `user_id`, `roadmap_id`, `milestone_index`, and
    `metadata_json` fields are NEVER serialized.

    The persisted, server-assigned `exercise_version_id` is forwarded
    verbatim. It is read ONLY from the Mission ORM row, so it can never
    originate from a client-supplied or LLM-supplied value: the
    integration layer is the sole writer of that column. Legacy missions
    whose identifier is NULL serialize as `null`.

    Args:
        mission_orm: The persisted Mission ORM object.

    Returns:
        A safe MissionResponse containing only public fields.
    """
    return MissionResponse(
        id=int(mission_orm.id),
        date=mission_orm.mission_date,
        mission_type=str(mission_orm.mission_type),
        difficulty=str(mission_orm.difficulty),
        title=str(mission_orm.title),
        description=str(mission_orm.description),
        rationale=str(mission_orm.rationale or ""),
        is_completed=bool(mission_orm.is_completed),
        exercise_version_id=mission_orm.exercise_version_id,
        created_at=mission_orm.created_at,
        updated_at=mission_orm.updated_at,
    )


def _attempt_to_response(attempt_orm: MissionAttempt) -> MissionAttemptResponse:
    """
    Build a MissionAttemptResponse from a MissionAttempt ORM object.

    Explicitly constructs the response from safe fields only. The
    internal `user_id` and `metadata_json` fields are NEVER
    serialized.

    Args:
        attempt_orm: The persisted MissionAttempt ORM object.

    Returns:
        A safe MissionAttemptResponse containing only public fields.
    """
    return MissionAttemptResponse(
        id=int(attempt_orm.id),
        mission_id=int(attempt_orm.mission_id),
        status=str(attempt_orm.status),
        started_at=attempt_orm.started_at,
        completed_at=attempt_orm.completed_at,
        abandoned_at=attempt_orm.abandoned_at,
        created_at=attempt_orm.created_at,
        updated_at=attempt_orm.updated_at,
    )


def _reflection_to_response(reflection_orm: Reflection) -> ReflectionResponse:
    """
    Build a ReflectionResponse from a Reflection ORM object.

    Explicitly constructs the response from safe fields only. The
    internal `user_id` and `metadata_json` fields are NEVER
    serialized.

    Args:
        reflection_orm: The persisted Reflection ORM object.

    Returns:
        A safe ReflectionResponse containing only public fields.
    """
    return ReflectionResponse(
        id=int(reflection_orm.id),
        mission_id=int(reflection_orm.mission_id),
        attempt_id=int(reflection_orm.attempt_id),
        content=str(reflection_orm.content),
        created_at=reflection_orm.created_at,
        updated_at=reflection_orm.updated_at,
    )


# ---------------------------------------------------------------------------
# POST /missions
# ---------------------------------------------------------------------------

@router.post(
    "",
    response_model=MissionCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate and persist a daily mission set",
    dependencies=[Depends(rate_limit_ai)],
    description=(
        "Generates a daily mission set for the currently authenticated "
        "user from their CURRENT ACTIVE roadmap and persists it. "
        "Requires a valid Bearer JWT in the `Authorization` header. "
        "Ownership is derived from the authenticated User — the client "
        "cannot supply a user_id. "
        "If the user has no active roadmap, returns HTTP 404 Not Found "
        "without ever invoking Nova. "
        "The response contains only safe public fields: id, date, "
        "mission_type, difficulty, title, description, rationale, "
        "is_completed, created_at, updated_at. "
        "Sensitive fields such as user_id, internal DB ids, roadmap_id, "
        "milestone_index, metadata_json, provider metadata, raw AI "
        "responses, JWTs, or any internal database information are "
        "NEVER returned."
    ),
    responses={
        status.HTTP_201_CREATED: {
            "description": "Missions successfully generated and persisted.",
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
                "No active roadmap exists for the authenticated user. "
                "Missions cannot be generated without an active roadmap."
            ),
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "description": (
                "Mission validation failed (malformed AI output or "
                "missing profile data)."
            ),
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "description": (
                "Mission generation or persistence is temporarily "
                "unavailable."
            ),
        },
    },
)
def post_missions(
    current_user: User = Depends(get_current_user),
) -> MissionCreateResponse:
    """
    Generate and persist a daily mission set for the authenticated user.

    The `current_user` is injected by the `get_current_user` dependency,
    which validates the Bearer JWT and loads the corresponding User
    from the database. If authentication fails for any reason, the
    dependency raises HTTP 401 before this function is ever called.

    The mission set is generated and persisted via
    `generate_and_persist_missions_for_user`, which:
      1. Loads the user's CURRENT active roadmap (ownership-checked).
         If the user has no active roadmap, raises MissionNotFoundError
         WITHOUT calling the AI provider.
      2. Calls Nova to generate a daily mission set from the active
         roadmap milestones.
      3. Defensively validates Nova's output (allowlist fields,
         type-check values, length-cap strings).
      4. Persists the validated missions atomically (no partial writes).
      5. Returns the persisted missions and provider metadata.

    The router does NOT call the AI provider directly and does NOT
    perform direct DB persistence. All generation and persistence
    logic lives in the service layer.
    """
    try:
        persisted_missions, _provider, _model = (
            generate_and_persist_missions_for_user(current_user)
        )
    except MissionNotFoundError:
        # User has no active roadmap. We do NOT call the AI provider
        # in this case.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active roadmap exists for the authenticated user.",
        )
    except MissionValidationError as exc:
        # AI output failed validation, or required profile data is missing.
        # Safe to expose the message to the client.
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        )
    except MissionProviderError:
        # AI provider call failed (auth, rate limit, timeout, unavailable).
        logger.warning("Mission provider error during generation.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mission generation is temporarily unavailable.",
        )
    except MissionPersistenceError:
        # Database persistence failed.
        logger.warning("Failed to persist missions.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mission persistence is temporarily unavailable.",
        )
    except ValueError:
        # Defensive: programming error (e.g., None user). Should not
        # happen because get_current_user guarantees a real User.
        logger.error("Unexpected ValueError in mission generation.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Mission generation failed.",
        )

    return MissionCreateResponse(
        missions=[_mission_to_response(m) for m in persisted_missions],
        generated=True,
    )


# ---------------------------------------------------------------------------
# GET /missions/today
# ---------------------------------------------------------------------------

@router.get(
    "/today",
    response_model=MissionsTodayResponse,
    status_code=status.HTTP_200_OK,
    summary="Get the authenticated user's missions for today",
    dependencies=[Depends(rate_limit_general)],
    description=(
        "Returns the persisted missions belonging to the currently "
        "authenticated user for today (UTC). Requires a valid Bearer "
        "JWT in the `Authorization` header. "
        "Ownership is derived from the authenticated User — the client "
        "cannot supply a user_id. "
        "If the user has no missions for today, returns an empty list "
        "(HTTP 200 with `missions: []`). "
        "The response contains only safe public fields: id, date, "
        "mission_type, difficulty, title, description, rationale, "
        "is_completed, created_at, updated_at. "
        "Sensitive fields such as user_id, internal DB ids, roadmap_id, "
        "milestone_index, metadata_json, provider metadata, raw AI "
        "responses, JWTs, or any internal database information are "
        "NEVER returned."
    ),
    responses={
        status.HTTP_200_OK: {
            "description": "Missions successfully retrieved (may be empty).",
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
            "description": "Mission retrieval is temporarily unavailable.",
        },
    },
)
def get_missions_today(
    current_user: User = Depends(get_current_user),
) -> MissionsTodayResponse:
    """
    Return the authenticated user's missions for today (UTC).

    The `current_user` is injected by the `get_current_user` dependency,
    which validates the Bearer JWT and loads the corresponding User
    from the database. If authentication fails for any reason, the
    dependency raises HTTP 401 before this function is ever called.

    The missions are loaded via `get_todays_missions_for_user`, which
    always scopes the lookup to `current_user.id`. The client cannot
    supply a user_id and there is no `/missions/{user_id}/today`
    endpoint.

    The router does NOT perform direct DB queries. All read logic
    lives in the persistence service layer.
    """
    try:
        missions_orm = get_todays_missions_for_user(current_user)
    except MissionPersistenceError:
        logger.warning("Failed to load today's missions.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mission retrieval is temporarily unavailable.",
        )
    except ValueError:
        # Defensive: programming error (e.g., None user). Should not
        # happen because get_current_user guarantees a real User.
        logger.error("Unexpected ValueError in mission retrieval.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Mission retrieval failed.",
        )

    today = datetime.utcnow().date()
    return MissionsTodayResponse(
        date=today,
        missions=[_mission_to_response(m) for m in missions_orm],
    )


# ---------------------------------------------------------------------------
# POST /missions/{mission_id}/complete (Phase 2.9b)
# ---------------------------------------------------------------------------

@router.post(
    "/{mission_id}/complete",
    response_model=MissionCompleteResponse,
    status_code=status.HTTP_200_OK,
    summary="Mark a mission as completed",
    description=(
        "Marks the mission with the given id as completed for the "
        "currently authenticated user and creates a MissionAttempt "
        "row with status='completed'. Requires a valid Bearer JWT in "
        "the `Authorization` header. "
        "Ownership is derived from the authenticated User — the client "
        "cannot supply a user_id. "
        "If the mission does not exist OR does not belong to the user, "
        "returns HTTP 404 Not Found (the two cases are intentionally "
        "indistinguishable to avoid leaking the existence of other "
        "users' missions). "
        "This endpoint is IDEMPOTENT: re-completing an already-completed "
        "mission returns the existing completed attempt without "
        "creating a duplicate. "
        "The response contains only safe public fields: mission (id, "
        "date, mission_type, difficulty, title, description, rationale, "
        "is_completed, created_at, updated_at) and attempt (id, "
        "mission_id, status, started_at, completed_at, abandoned_at, "
        "created_at, updated_at). "
        "Sensitive fields such as user_id, internal DB ids, "
        "metadata_json, JWTs, or any internal database information are "
        "NEVER returned."
    ),
    responses={
        status.HTTP_200_OK: {
            "description": "Mission successfully marked as completed.",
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
                "Mission does not exist or does not belong to the "
                "authenticated user."
            ),
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "description": "Mission completion is temporarily unavailable.",
        },
    },
)
def post_mission_complete(
    mission_id: int,
    current_user: User = Depends(get_current_user),
) -> MissionCompleteResponse:
    """
    Mark a mission as completed for the authenticated user.

    Phase 2.9b — Mission Lifecycle Foundation.

    The `current_user` is injected by the `get_current_user` dependency,
    which validates the Bearer JWT and loads the corresponding User
    from the database. If authentication fails for any reason, the
    dependency raises HTTP 401 before this function is ever called.

    The mission is loaded with an ownership check via
    `complete_mission_for_user`. If the mission does not exist OR
    does not belong to the user, the function raises
    `MissionNotFoundError` (the standard ownership-or-existence
    pattern). If the mission is already completed, the function is
    idempotent and returns the existing completed attempt.

    The router does NOT perform direct DB queries. All lifecycle
    logic lives in the persistence service layer.
    """
    try:
        attempt_orm = complete_mission_for_user(current_user, mission_id)
    except MissionNotFoundError:
        # Ownership-or-existence: do not distinguish between
        # nonexistent and foreign-owned.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mission does not exist or does not belong to the user.",
        )
    except MissionPersistenceError:
        logger.warning("Failed to complete mission.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mission completion is temporarily unavailable.",
        )
    except ValueError:
        # Defensive: programming error (e.g., None user or bad
        # mission_id type). Should not happen because
        # get_current_user guarantees a real User and FastAPI
        # validates the path parameter type.
        logger.error("Unexpected ValueError in mission completion.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Mission completion failed.",
        )

    # Reload the mission to get the updated is_completed flag.
    # We use the persistence read path to keep the ownership check.
    from app.modules.missions.persistence import get_mission_by_id_for_user
    mission_orm = get_mission_by_id_for_user(current_user, mission_id)
    if mission_orm is None:
        # Defensive: should not happen because we just completed it.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mission does not exist or does not belong to the user.",
        )

    return MissionCompleteResponse(
        mission=_mission_to_response(mission_orm),
        attempt=_attempt_to_response(attempt_orm),
    )


# ---------------------------------------------------------------------------
# POST /missions/{mission_id}/reflection (Phase 2.9b)
# ---------------------------------------------------------------------------

@router.post(
    "/{mission_id}/reflection",
    response_model=MissionReflectionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a reflection for a mission",
    description=(
        "Persists a user-authored reflection attached to the most "
        "recent MissionAttempt for the mission with the given id. "
        "Requires a valid Bearer JWT in the `Authorization` header. "
        "Ownership is derived from the authenticated User — the client "
        "cannot supply a user_id. "
        "If the mission does not exist OR does not belong to the user, "
        "returns HTTP 404 Not Found (the two cases are intentionally "
        "indistinguishable to avoid leaking the existence of other "
        "users' missions). "
        "If the mission has not been attempted (no MissionAttempt "
        "exists), returns HTTP 422 Unprocessable Entity — the user "
        "must complete the mission before reflecting on it. "
        "The request body must contain a non-empty `content` string "
        "of bounded length. "
        "The response contains only safe public fields: id, "
        "mission_id, attempt_id, content, created_at, updated_at. "
        "Sensitive fields such as user_id, internal DB ids, "
        "metadata_json, JWTs, or any internal database information are "
        "NEVER returned."
    ),
    responses={
        status.HTTP_201_CREATED: {
            "description": "Reflection successfully persisted.",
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
                "Mission does not exist or does not belong to the "
                "authenticated user."
            ),
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "description": (
                "Invalid reflection payload (empty content, content "
                "too long) or invalid lifecycle state (mission has "
                "not been attempted)."
            ),
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "description": "Reflection persistence is temporarily unavailable.",
        },
    },
)
def post_mission_reflection(
    mission_id: int,
    payload: dict = Body(...),
    current_user: User = Depends(get_current_user),
) -> MissionReflectionResponse:
    """
    Persist a reflection for the authenticated user.

    Phase 2.9b — Mission Lifecycle Foundation.

    The `current_user` is injected by the `get_current_user` dependency,
    which validates the Bearer JWT and loads the corresponding User
    from the database. If authentication fails for any reason, the
    dependency raises HTTP 401 before this function is ever called.

    The reflection is validated and persisted via
    `create_reflection_for_user`. The mission is loaded with an
    ownership check. If the mission does not exist OR does not
    belong to the user, the function raises `MissionNotFoundError`.
    If the mission has not been attempted, the function raises
    `MissionLifecycleError`.

    The router does NOT perform direct DB queries. All lifecycle
    logic lives in the persistence service layer.
    """
    # Validate the request body shape. We accept a raw dict and
    # validate it manually so we can return a clean 422 with a
    # safe message (rather than leaking Pydantic internals).
    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Request body must be a JSON object.",
        )

    content = payload.get("content")
    if not isinstance(content, str):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Field 'content' must be a string.",
        )
    stripped = content.strip()
    if not stripped:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Field 'content' must not be empty or whitespace-only.",
        )
    if len(content) > MAX_REFLECTION_LEN:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Field 'content' must be at most {MAX_REFLECTION_LEN} "
                f"characters."
            ),
        )
    if len(content) < MIN_REFLECTION_LEN:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Field 'content' must be at least {MIN_REFLECTION_LEN} "
                f"character."
            ),
        )

    # Build the validated Reflection schema.
    from app.modules.missions.schemas import Reflection as ReflectionSchema
    try:
        reflection_schema = ReflectionSchema(content=content)
    except Exception as exc:
        # Defensive: Pydantic validation should have been caught
        # above, but if anything slips through, return a safe 422.
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid reflection payload.",
        ) from exc

    try:
        reflection_orm = create_reflection_for_user(
            current_user, mission_id, reflection_schema
        )
    except MissionNotFoundError:
        # Ownership-or-existence: do not distinguish between
        # nonexistent and foreign-owned.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mission does not exist or does not belong to the user.",
        )
    except MissionLifecycleError as exc:
        # The mission has not been attempted. The user must complete
        # the mission before reflecting on it.
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        )
    except MissionPersistenceError:
        logger.warning("Failed to persist reflection.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Reflection persistence is temporarily unavailable.",
        )
    except ValueError:
        # Defensive: programming error (e.g., None user or bad
        # mission_id type). Should not happen because
        # get_current_user guarantees a real User and FastAPI
        # validates the path parameter type.
        logger.error("Unexpected ValueError in reflection persistence.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Reflection persistence failed.",
        )

    # Recalculate XP and growth score after reflection creation (best-effort)
    # If recalc fails, the reflection record is still persisted.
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
                "Failed to recalc XP/growth after reflection creation for user %s: %s",
                current_user.id, recalc_exc
            )
        finally:
            session.close()
    except Exception as outer_exc:
        logger.warning(
            "Unexpected error during XP recalc for user %s: %s",
            current_user.id, outer_exc
        )

    return MissionReflectionResponse(
        reflection=_reflection_to_response(reflection_orm),
    )


__all__ = ["router"]
