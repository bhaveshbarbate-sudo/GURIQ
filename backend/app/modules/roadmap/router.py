"""
Roadmap Router
--------------
HTTP endpoints for the roadmap module.

Phase 2.5 — Roadmap API / Application Boundary.
Phase 2.8 — Roadmap Modification & Rebuild Boundary Hardening.

Currently exposes:
- POST   /roadmap          ->  Generates a personalized roadmap for the
                                authenticated user and persists it.
                                Returns the persisted roadmap.
- GET    /roadmap          ->  Returns the authenticated user's persisted
                                roadmap, or 404 if none exists.
- PATCH  /roadmaps/{id}    ->  Mediates a natural-language modification
                                request through Nova and persists a new
                                non-destructive version of the roadmap.
                                Returns the new version.
- POST   /roadmaps/rebuild ->  Rebuilds the authenticated user's current
                                roadmap from scratch via Nova and
                                persists a new non-destructive version.
                                Returns the new version.

Security notes:
- All endpoints in this router require a valid Bearer JWT.
- Authentication is enforced via the `get_current_user` dependency
  defined in `app.core.dependencies`.
- Responses use `RoadmapResponse` / `RoadmapGenerateResponse` /
  `RoadmapModifyResponse` / `RoadmapRebuildResponse`, which NEVER
  expose user_id, internal DB ids, provider metadata, raw AI
  responses, JWTs, secret keys, or any internal database information.
- The client can NEVER supply a user_id. Ownership is ALWAYS derived
  from the authenticated User injected by `get_current_user`.
- There is intentionally NO `/roadmap/{user_id}/...` endpoint. A user
  can only access or modify their own roadmap.
- The router does NOT call the AI provider directly. It delegates to
  the integration service layer.
- The router does NOT perform direct DB persistence. It delegates to
  the persistence service layer.
- For PATCH, the `roadmap_id` in the path is validated against the
  authenticated user BEFORE the AI provider is called. If the
  roadmap does not exist OR does not belong to the user, the
  endpoint returns 404 without ever invoking Nova.

Error mapping:
- RoadmapNotFoundError     -> 404 Not Found
- RoadmapValidationError   -> 422 Unprocessable Entity
- RoadmapProviderError     -> 503 Service Unavailable
- RoadmapPersistenceError  -> 503 Service Unavailable
- ValueError               -> 500 Internal Server Error (defensive)
- Missing roadmap (GET)    -> 404 Not Found
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Path, status

from app.core.dependencies import get_current_user
from app.core.rate_limiter import rate_limit_ai, rate_limit_general
from app.modules.roadmap.integration import (
    RoadmapNotFoundError,
    RoadmapPersistenceError,
    RoadmapProviderError,
    RoadmapValidationError,
    generate_and_persist_roadmap_for_user,
    modify_and_persist_roadmap_for_user,
    rebuild_and_persist_roadmap_for_user,
)
from app.modules.roadmap.persistence import get_roadmap_for_user
from app.modules.roadmap.schemas import (
    RoadmapGenerateResponse,
    RoadmapModifyRequest,
    RoadmapModifyResponse,
    RoadmapPhaseResponse,
    RoadmapRebuildRequest,
    RoadmapRebuildResponse,
    RoadmapResponse,
)
from app.modules.users.models import User


logger = logging.getLogger(__name__)

router = APIRouter()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _roadmap_to_response(roadmap_orm) -> RoadmapResponse:
    """
    Build a RoadmapResponse from a Roadmap ORM object.

    Explicitly constructs the response from safe fields only. The
    internal `id`, `user_id`, and `phases_data` fields are NEVER
    serialized. The structured phase list is reconstructed from the
    `phases_data` JSONB column (the documented source of truth for
    the full ordered phase list).

    Note: We deliberately read from `phases_data` (the JSONB column)
    rather than the `phases` relationship. The persistence layer
    closes its session before returning the ORM object, so accessing
    `phases` would trigger a lazy load on a detached instance and
    raise `DetachedInstanceError`. `phases_data` is loaded as part
    of the Roadmap row itself and is always available.

    Args:
        roadmap_orm: The persisted Roadmap ORM object.

    Returns:
        A safe RoadmapResponse containing only public fields.
    """
    # Build the safe phase list from the JSONB source of truth.
    # `phases_data` is a list of dicts with keys: order, title,
    # description (see persistence._phases_to_jsonb). The list is
    # already in the correct 1-based order because the persistence
    # layer inserts phases in the exact order of the validated list.
    raw_phases = roadmap_orm.phases_data or []
    safe_phases = [
        RoadmapPhaseResponse(
            order=int(p.get("order", 0)),
            title=str(p.get("title", "")),
            description=str(p.get("description", "")),
        )
        for p in raw_phases
    ]

    return RoadmapResponse(
        id=int(roadmap_orm.id),
        goal=str(roadmap_orm.goal),
        duration_days=int(roadmap_orm.duration_days),
        summary=str(roadmap_orm.summary),
        phases=safe_phases,
        created_at=roadmap_orm.created_at,
        updated_at=roadmap_orm.updated_at,
    )


# ---------------------------------------------------------------------------
# POST /roadmap
# ---------------------------------------------------------------------------

@router.post(
    "",
    response_model=RoadmapGenerateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate and persist a personalized roadmap",
    dependencies=[Depends(rate_limit_ai)],
    description=(
        "Generates a personalized roadmap for the currently authenticated "
        "user and persists it. Requires a valid Bearer JWT in the "
        "`Authorization` header. "
        "Ownership is derived from the authenticated User — the client "
        "cannot supply a user_id. "
        "If the user already has a roadmap, the existing roadmap is "
        "updated in place (goal, duration_days, summary, phases). "
        "The response contains only safe public fields: goal, "
        "duration_days, summary, phases, created_at, updated_at. "
        "Sensitive fields such as user_id, internal DB ids, provider "
        "metadata, raw AI responses, JWTs, or any internal database "
        "information are NEVER returned."
    ),
    responses={
        status.HTTP_201_CREATED: {
            "description": "Roadmap successfully generated and persisted.",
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
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "description": "Roadmap validation failed (malformed AI output or missing profile data).",
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "description": "Roadmap generation or persistence is temporarily unavailable.",
        },
    },
)
def post_roadmap(
    current_user: User = Depends(get_current_user),
) -> RoadmapGenerateResponse:
    """
    Generate and persist a personalized roadmap for the authenticated user.

    The `current_user` is injected by the `get_current_user` dependency,
    which validates the Bearer JWT and loads the corresponding User
    from the database. If authentication fails for any reason, the
    dependency raises HTTP 401 before this function is ever called.

    The roadmap is generated and persisted via
    `generate_and_persist_roadmap_for_user`, which always scopes the
    operation to `current_user.id`. The client cannot supply a user_id
    and there is no `/roadmap/{user_id}/...` endpoint.

    The router does NOT call the AI provider directly and does NOT
    perform direct DB persistence. All generation and persistence
    logic lives in the service layer.
    """
    try:
        roadmap_orm = generate_and_persist_roadmap_for_user(current_user)
    except RoadmapValidationError as exc:
        # AI output failed validation, or required profile data is missing.
        # Safe to expose the message to the client.
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        )
    except RoadmapProviderError as exc:
        # AI provider call failed (auth, rate limit, timeout, unavailable).
        logger.warning("Roadmap provider error during generation.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Roadmap generation is temporarily unavailable.",
        )
    except RoadmapPersistenceError:
        # Database persistence failed.
        logger.warning("Failed to persist roadmap.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Roadmap persistence is temporarily unavailable.",
        )
    except ValueError as exc:
        # Defensive: programming error (e.g., None user). Should not
        # happen because get_current_user guarantees a real User.
        logger.error("Unexpected ValueError in roadmap generation.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Roadmap generation failed.",
        )

    return RoadmapGenerateResponse(
        roadmap=_roadmap_to_response(roadmap_orm),
        generated=True,
    )


# ---------------------------------------------------------------------------
# GET /roadmap
# ---------------------------------------------------------------------------

@router.get(
    "",
    response_model=RoadmapResponse,
    status_code=status.HTTP_200_OK,
    summary="Get the authenticated user's persisted roadmap",
    dependencies=[Depends(rate_limit_general)],
    description=(
        "Returns the persisted roadmap belonging to the currently "
        "authenticated user. Requires a valid Bearer JWT in the "
        "`Authorization` header. "
        "Ownership is derived from the authenticated User — the client "
        "cannot supply a user_id. "
        "If the user has no roadmap yet, returns HTTP 404 Not Found. "
        "The response contains only safe public fields: goal, "
        "duration_days, summary, phases, created_at, updated_at. "
        "Sensitive fields such as user_id, internal DB ids, provider "
        "metadata, raw AI responses, JWTs, or any internal database "
        "information are NEVER returned."
    ),
    responses={
        status.HTTP_200_OK: {
            "description": "Roadmap successfully retrieved.",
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
            "description": "No roadmap exists for the authenticated user.",
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "description": "Roadmap retrieval is temporarily unavailable.",
        },
    },
)
def get_roadmap(
    current_user: User = Depends(get_current_user),
) -> RoadmapResponse:
    """
    Return the authenticated user's persisted roadmap.

    The `current_user` is injected by the `get_current_user` dependency,
    which validates the Bearer JWT and loads the corresponding User
    from the database. If authentication fails for any reason, the
    dependency raises HTTP 401 before this function is ever called.

    The roadmap is loaded via `get_roadmap_for_user`, which always
    scopes the lookup to `current_user.id`. The client cannot supply
    a user_id and there is no `/roadmap/{user_id}` endpoint.

    The router does NOT perform direct DB queries. All read logic
    lives in the persistence service layer.
    """
    try:
        roadmap_orm = get_roadmap_for_user(current_user)
    except RoadmapPersistenceError:
        logger.warning("Failed to load roadmap.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Roadmap retrieval is temporarily unavailable.",
        )
    except ValueError:
        # Defensive: programming error (e.g., None user). Should not
        # happen because get_current_user guarantees a real User.
        logger.error("Unexpected ValueError in roadmap retrieval.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Roadmap retrieval failed.",
        )

    if roadmap_orm is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No roadmap exists for the authenticated user.",
        )

    return _roadmap_to_response(roadmap_orm)


# ---------------------------------------------------------------------------
# PATCH /roadmaps/{roadmap_id}
# ---------------------------------------------------------------------------

@router.patch(
    "/{roadmap_id}",
    response_model=RoadmapModifyResponse,
    status_code=status.HTTP_200_OK,
    summary="Modify a roadmap via natural-language request (Nova-mediated)",
    dependencies=[Depends(rate_limit_ai)],
    description=(
        "Mediates a natural-language modification request through Nova "
        "and persists a new non-destructive version of the roadmap. "
        "Requires a valid Bearer JWT in the `Authorization` header. "
        "Ownership is derived from the authenticated User — the client "
        "cannot supply a user_id. "
        "The `roadmap_id` in the path MUST belong to the authenticated "
        "user; otherwise the endpoint returns 404 without ever invoking "
        "Nova. "
        "The previous version of the roadmap is preserved (with "
        "`is_active=false`); only the new version is active. "
        "The response contains the new version's safe public fields "
        "plus a server-generated `change_explanation` summarizing the "
        "differences. "
        "Sensitive fields such as user_id, internal DB ids, provider "
        "metadata, raw AI responses, JWTs, or any internal database "
        "information are NEVER returned."
    ),
    responses={
        status.HTTP_200_OK: {
            "description": "Roadmap successfully modified; new version returned.",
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
                "Roadmap does not exist OR does not belong to the "
                "authenticated user. The two cases are intentionally "
                "indistinguishable to the client."
            ),
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "description": (
                "Modification request is invalid (empty, too short, "
                "too long) or Nova output failed validation."
            ),
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "description": "Roadmap modification or persistence is temporarily unavailable.",
        },
    },
)
def patch_roadmap(
    payload: RoadmapModifyRequest,
    roadmap_id: int = Path(
        ...,
        ge=1,
        description="The internal id of the roadmap to modify.",
    ),
    current_user: User = Depends(get_current_user),
) -> RoadmapModifyResponse:
    """
    Modify a roadmap via a natural-language request.

    The `current_user` is injected by the `get_current_user` dependency,
    which validates the Bearer JWT and loads the corresponding User
    from the database. If authentication fails for any reason, the
    dependency raises HTTP 401 before this function is ever called.

    The `roadmap_id` is validated against the authenticated user
    BEFORE the AI provider is called. If the roadmap does not exist
    OR does not belong to the user, the endpoint returns 404 without
    ever invoking Nova.

    The modification is mediated by Nova via
    `modify_and_persist_roadmap_for_user`, which:
      1. Loads the current roadmap (ownership-checked).
      2. Calls Nova with the modification request and current roadmap.
      3. Defensively validates Nova's output.
      4. Persists a new version (deactivating the previous one).
      5. Returns the new version + a server-generated change summary.

    The router does NOT call the AI provider directly and does NOT
    perform direct DB persistence. All modification and persistence
    logic lives in the service layer.
    """
    try:
        new_roadmap_orm, change_explanation = modify_and_persist_roadmap_for_user(
            user=current_user,
            roadmap_id=roadmap_id,
            modification_request=payload.modification_request,
        )
    except RoadmapNotFoundError:
        # Roadmap does not exist OR does not belong to the user.
        # The two cases are intentionally indistinguishable to the
        # client. We do NOT call the AI provider in this case.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Roadmap not found.",
        )
    except RoadmapValidationError as exc:
        # Modification request is invalid OR Nova output failed validation.
        # Safe to expose the message to the client.
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        )
    except RoadmapProviderError:
        # AI provider call failed (auth, rate limit, timeout, unavailable).
        logger.warning("Roadmap provider error during modification.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Roadmap modification is temporarily unavailable.",
        )
    except RoadmapPersistenceError:
        # Database persistence failed.
        logger.warning("Failed to persist modified roadmap.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Roadmap persistence is temporarily unavailable.",
        )
    except ValueError:
        # Defensive: programming error (e.g., None user, bad roadmap_id).
        # Should not happen because get_current_user guarantees a real
        # User and the path parameter is type-checked by FastAPI.
        logger.error("Unexpected ValueError in roadmap modification.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Roadmap modification failed.",
        )

    return RoadmapModifyResponse(
        roadmap=_roadmap_to_response(new_roadmap_orm),
        version_number=int(new_roadmap_orm.version_number),
        source=str(new_roadmap_orm.source),
        change_explanation=str(change_explanation),
    )


# ---------------------------------------------------------------------------
# POST /roadmaps/rebuild
# ---------------------------------------------------------------------------

@router.post(
    "/rebuild",
    response_model=RoadmapRebuildResponse,
    status_code=status.HTTP_200_OK,
    summary="Rebuild the authenticated user's current roadmap (Nova-mediated)",
    dependencies=[Depends(rate_limit_ai)],
    description=(
        "Rebuilds the authenticated user's current roadmap from scratch "
        "via Nova and persists a new non-destructive version. "
        "Requires a valid Bearer JWT in the `Authorization` header. "
        "Ownership is derived from the authenticated User — the client "
        "cannot supply a user_id. "
        "If the user has no active roadmap, returns 404 without ever "
        "invoking Nova. "
        "The previous version of the roadmap is preserved (with "
        "`is_active=false`); only the new version is active. "
        "The response contains the new version's safe public fields "
        "plus a server-generated `change_explanation` summarizing the "
        "differences. "
        "Sensitive fields such as user_id, internal DB ids, provider "
        "metadata, raw AI responses, JWTs, or any internal database "
        "information are NEVER returned."
    ),
    responses={
        status.HTTP_200_OK: {
            "description": "Roadmap successfully rebuilt; new version returned.",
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
                "No active roadmap exists for the authenticated user."
            ),
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "description": (
                "Nova output failed validation or required profile data "
                "is missing."
            ),
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "description": "Roadmap rebuild or persistence is temporarily unavailable.",
        },
    },
)
def post_roadmap_rebuild(
    payload: RoadmapRebuildRequest | None = None,
    current_user: User = Depends(get_current_user),
) -> RoadmapRebuildResponse:
    """
    Rebuild the authenticated user's current roadmap from scratch.

    The `current_user` is injected by the `get_current_user` dependency,
    which validates the Bearer JWT and loads the corresponding User
    from the database. If authentication fails for any reason, the
    dependency raises HTTP 401 before this function is ever called.

    The rebuild is mediated by Nova via
    `rebuild_and_persist_roadmap_for_user`, which:
      1. Loads the user's current active roadmap (ownership-checked).
      2. Calls Nova to regenerate the roadmap from scratch using the
         user's profile and onboarding context.
      3. Defensively validates Nova's output.
      4. Persists a new version (deactivating the previous one).
      5. Returns the new version + a server-generated change summary.

    The optional `reason` field in the request body is accepted for
    future audit purposes but is NOT used to influence Nova's output
    in this phase. It is intentionally ignored at the service layer.

    The router does NOT call the AI provider directly and does NOT
    perform direct DB persistence. All rebuild and persistence logic
    lives in the service layer.
    """
    try:
        new_roadmap_orm, change_explanation = rebuild_and_persist_roadmap_for_user(
            user=current_user,
        )
    except RoadmapNotFoundError:
        # User has no active roadmap. We do NOT call the AI provider
        # in this case.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Roadmap not found.",
        )
    except RoadmapValidationError as exc:
        # Nova output failed validation, or required profile data is missing.
        # Safe to expose the message to the client.
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        )
    except RoadmapProviderError:
        # AI provider call failed (auth, rate limit, timeout, unavailable).
        logger.warning("Roadmap provider error during rebuild.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Roadmap rebuild is temporarily unavailable.",
        )
    except RoadmapPersistenceError:
        # Database persistence failed.
        logger.warning("Failed to persist rebuilt roadmap.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Roadmap persistence is temporarily unavailable.",
        )
    except ValueError:
        # Defensive: programming error (e.g., None user). Should not
        # happen because get_current_user guarantees a real User.
        logger.error("Unexpected ValueError in roadmap rebuild.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Roadmap rebuild failed.",
        )

    return RoadmapRebuildResponse(
        roadmap=_roadmap_to_response(new_roadmap_orm),
        version_number=int(new_roadmap_orm.version_number),
        source=str(new_roadmap_orm.source),
        change_explanation=str(change_explanation),
    )


__all__ = ["router"]
