"""
Roadmap Integration Service
---------------------------
Service-layer integration between roadmap generation (Phase 2.4.1),
roadmap persistence (Phase 2.4.2 Part 2), and roadmap modification /
rebuild (Phase 2.8).

Responsibilities:
- Provide the smallest clean service-level integration that allows:
    Authenticated User
        -> generate_roadmap(user)
        -> validated RoadmapGenerationResult
        -> save_roadmap_for_user(user, result)
        -> persisted Roadmap
- Provide the modification integration that allows:
    Authenticated User
        -> get_roadmap_by_id_for_user(user, roadmap_id)  (ownership check)
        -> modify_roadmap(user, current_roadmap, modification_request)
        -> validated RoadmapGenerationResult
        -> create_new_roadmap_version(user, result, source='modification', ...)
        -> persisted Roadmap (new version, old preserved)
- Provide the rebuild integration that allows:
    Authenticated User
        -> get_roadmap_for_user(user)  (current active roadmap)
        -> generate_roadmap(user)  (fresh generation from profile)
        -> create_new_roadmap_version(user, result, source='rebuild', ...)
        -> persisted Roadmap (new version, old preserved)
- Preserve existing boundaries:
    * Router -> Service -> AI generation -> Provider
    * Service -> Persistence
- Do NOT create a second AI pipeline.
- Do NOT duplicate provider logic.
- Do NOT move persistence logic into the AI generation service.
- Do NOT modify the working generation or persistence implementations.

Failure handling:
- If generation fails, persistence is NEVER called. The original
  domain error (RoadmapError subclass or ValueError) is re-raised
  unchanged so callers can distinguish generation vs persistence
  failures.
- If persistence fails, the original RoadmapPersistenceError is
  re-raised unchanged. No partial roadmap is left behind because
  the persistence layer is already transactional.
- No raw provider exception, no SQLAlchemy traceback, no internal
  details are ever exposed. All errors are safe domain errors
  produced by the underlying services.

Security:
- The caller MUST pass the authenticated User. Ownership is ALWAYS
  derived from the User object — never from any client-supplied
  identifier (no user_id, no email, no client-owned ownership
  identifier).
- The integration helper does NOT accept user_id, email, or any
  client-owned ownership identifier.
- AI output is treated as untrusted: it is validated by
  `generate_roadmap` / `modify_roadmap` (Pydantic) before being
  passed to persistence.
- No API keys, JWTs, passwords, provider raw responses, or
  unnecessary personal information are logged.

Phase 2.8 — Modification & Rebuild:
- `modify_and_persist_roadmap_for_user` enforces ownership via
  `get_roadmap_by_id_for_user` BEFORE calling the AI. If the
  roadmap does not belong to the user, it raises
  `RoadmapNotFoundError` (a safe domain error) without ever
  calling the AI provider.
- `rebuild_and_persist_roadmap_for_user` enforces ownership via
  `get_roadmap_for_user` BEFORE calling the AI. If the user has
  no active roadmap, it raises `RoadmapNotFoundError` without
  ever calling the AI provider.
- Both functions use `create_new_roadmap_version` with the
  appropriate `source` so the old version is preserved
  (is_active=False) and the new version is the active one.
- Both functions return a tuple `(persisted_roadmap,
  change_explanation)` so the router can build the API response
  without re-querying the DB.
"""

from __future__ import annotations

import logging
from typing import Optional, Tuple

from app.modules.roadmap.models import Roadmap
from app.modules.roadmap.persistence import (
    RoadmapPersistenceError,
    SOURCE_MODIFICATION,
    SOURCE_REBUILD,
    create_new_roadmap_version,
    get_roadmap_by_id_for_user,
    get_roadmap_for_user,
)
from app.modules.roadmap.schemas import Roadmap as RoadmapSchema
from app.modules.roadmap.service import (
    RoadmapError,
    RoadmapProviderError,
    RoadmapValidationError,
    build_change_explanation,
    generate_roadmap,
    modify_roadmap,
)
from app.modules.users.models import User


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Domain errors
# ---------------------------------------------------------------------------
#
# This module does NOT introduce new error types for generation or
# persistence failures. It re-raises the existing domain errors from
# the generation and persistence layers:
#
#   - ValueError
#       Raised when the caller passes a None user. This is a
#       programming error and is safe to expose.
#
#   - RoadmapValidationError (RoadmapError)
#       Raised when the AI output is malformed or fails Pydantic
#       validation, or when required user profile data is missing.
#       Safe to expose to clients.
#
#   - RoadmapProviderError (RoadmapError)
#       Raised when the AI provider call fails (auth, rate limit,
#       timeout, unavailable, response error). Safe to expose.
#
#   - RoadmapPersistenceError
#       Raised when the validated roadmap cannot be persisted to
#       the database. Safe to expose.
#
# This module DOES introduce one new domain error for ownership
# failures (Phase 2.8):
#
#   - RoadmapNotFoundError (RoadmapError)
#       Raised when the requested roadmap does not exist OR does
#       not belong to the authenticated user. The two cases are
#       intentionally indistinguishable to clients to avoid
#       leaking the existence of other users' roadmaps.
#
# Callers can catch `RoadmapError` to handle all generation-side
# failures, `RoadmapPersistenceError` to handle persistence
# failures, and `RoadmapNotFoundError` to handle ownership
# failures (which map to HTTP 404).


class RoadmapNotFoundError(RoadmapError):
    """
    Raised when a roadmap does not exist OR does not belong to the
    authenticated user.

    The two cases are intentionally indistinguishable to clients
    to avoid leaking the existence of other users' roadmaps. This
    is the standard "ownership-or-existence" pattern.

    Safe to expose to clients. Maps to HTTP 404 Not Found.
    """


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _roadmap_orm_to_schema(roadmap_orm: Roadmap) -> RoadmapSchema:
    """
    Convert a Roadmap ORM object to a validated RoadmapSchema.

    The ORM row's `phases_data` JSONB column is the source of truth
    for the full ordered phase list. We reconstruct the validated
    RoadmapSchema from it so the schema can be passed back into
    `modify_roadmap` (which expects a RoadmapSchema, not an ORM
    object).

    This helper is intentionally defensive: it never trusts the
    JSONB column blindly. It re-validates the structure via the
    Pydantic RoadmapSchema, which re-runs the phase-ordering
    validator. If the JSONB column is somehow corrupted, this
    raises RoadmapValidationError.

    Args:
        roadmap_orm: The persisted Roadmap ORM object.

    Returns:
        A validated RoadmapSchema.

    Raises:
        RoadmapValidationError: If the JSONB column is corrupted.
    """
    raw_phases = roadmap_orm.phases_data or []
    phases = []
    for p in raw_phases:
        phases.append(
            {
                "order": int(p.get("order", 0)),
                "title": str(p.get("title", "")),
                "description": str(p.get("description", "")),
            }
        )
    try:
        return RoadmapSchema(
            goal=str(roadmap_orm.goal),
            duration_days=int(roadmap_orm.duration_days),
            summary=str(roadmap_orm.summary),
            phases=phases,
        )
    except Exception as exc:
        # Defensive: the JSONB column should always be valid because
        # it was written by the persistence layer. If it is not, we
        # raise a safe domain error.
        logger.warning("Failed to reconstruct RoadmapSchema from ORM row.")
        raise RoadmapValidationError(
            "Failed to load current roadmap."
        ) from exc


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def generate_and_persist_roadmap_for_user(user: User) -> Roadmap:
    """
    Generate a personalized roadmap for the authenticated user and
    persist it to the database.

    Flow:
        1. Call `generate_roadmap(user)` to produce a validated
           `RoadmapGenerationResult`. This step loads the user's
           Profile, optionally enriches with onboarding context,
           calls the AI provider, and validates the AI output
           defensively (Pydantic).
        2. If generation fails for any reason, re-raise the original
           domain error. Persistence is NEVER called.
        3. If generation succeeds, call `create_new_roadmap_version`
           with source='initial' to persist the validated roadmap.
           This step enforces 1:N User -> Roadmap ownership (with
           exactly one active version) and is fully transactional
           (no partial writes).
        4. Return the persisted `Roadmap` ORM object.

    The caller MUST pass the authenticated User. Ownership is
    ALWAYS derived from the User object — never from any
    client-supplied identifier.

    Args:
        user: The authenticated User.

    Returns:
        The persisted `Roadmap` ORM object.

    Raises:
        ValueError: If user is None.
        RoadmapValidationError: If the AI output is malformed or
            required profile data is missing.
        RoadmapProviderError: If the AI provider call fails.
        RoadmapPersistenceError: If the validated roadmap cannot
            be persisted to the database.
    """
    if user is None:
        raise ValueError("User must not be None.")

    # Step 1: Generate the validated roadmap.
    # If this raises, persistence is NEVER called.
    result = generate_roadmap(user)

    # Step 2: Persist the validated roadmap.
    # The persistence layer is already transactional and enforces
    # 1:N User -> Roadmap ownership (with exactly one active
    # version). Any failure is translated to RoadmapPersistenceError
    # with a safe message.
    persisted = create_new_roadmap_version(
        user=user,
        roadmap_or_result=result,
        source="initial",
        modification_request=None,
        change_explanation=None,
    )

    return persisted


def modify_and_persist_roadmap_for_user(
    user: User,
    roadmap_id: int,
    modification_request: str,
) -> Tuple[Roadmap, str]:
    """
    Modify the authenticated user's roadmap and persist the result
    as a NEW version (Phase 2.8).

    Flow:
        1. Enforce ownership: load the roadmap by id via
           `get_roadmap_by_id_for_user`. If the roadmap does not
           exist OR does not belong to the user, raise
           `RoadmapNotFoundError` WITHOUT calling the AI provider.
           This is the ownership boundary.
        2. Convert the ORM row to a validated RoadmapSchema (so the
           schema can be passed to `modify_roadmap`).
        3. Call `modify_roadmap(user, current_roadmap,
           modification_request)` to produce a validated UPDATED
           `RoadmapGenerationResult`. This step loads the user's
           Profile, calls the AI provider with the current roadmap
           + modification request, and validates the AI output
           defensively (Pydantic).
        4. If modification fails for any reason, re-raise the
           original domain error. Persistence is NEVER called.
        5. If modification succeeds, build a deterministic
           server-side change explanation and call
           `create_new_roadmap_version` with source='modification'
           to persist the updated roadmap as a NEW version. The
           old version is preserved (is_active=False) for history.
        6. Return a tuple of (persisted_roadmap, change_explanation)
           so the router can build the API response without
           re-querying the DB.

    The caller MUST pass the authenticated User. Ownership is
    ALWAYS derived from the User object — never from any
    client-supplied identifier. The `roadmap_id` is treated as an
    opaque identifier; it is only used to look up the row, and the
    row is only returned if its `user_id` matches the authenticated
    user's id.

    The modification request is treated as UNTRUSTED input. It is
    passed to Nova as part of the user message, but the AI output
    is validated by the same defensive parser used for generation.
    A misbehaving model cannot bypass the parser.

    Args:
        user: The authenticated User.
        roadmap_id: The internal DB id of the roadmap row to
            modify. The client can supply this, but it is only
            used to look up the row; the row is only returned if
            it belongs to the authenticated user.
        modification_request: The user's natural-language
            modification request (string).

    Returns:
        A tuple of (persisted_roadmap, change_explanation):
          - persisted_roadmap: The newly created (active) Roadmap
            ORM object.
          - change_explanation: A short, server-generated
            explanation of what changed.

    Raises:
        ValueError: If user is None or roadmap_id is not an int.
        RoadmapNotFoundError: If the roadmap does not exist or
            does not belong to the authenticated user.
        RoadmapValidationError: If the modification request is
            invalid, the profile is missing/insufficient, or the
            AI output is malformed.
        RoadmapProviderError: If the AI provider call fails.
        RoadmapPersistenceError: If the validated roadmap cannot
            be persisted to the database.
    """
    if user is None:
        raise ValueError("User must not be None.")
    if not isinstance(roadmap_id, int) or isinstance(roadmap_id, bool):
        raise ValueError("roadmap_id must be an int.")

    # Step 1: Enforce ownership BEFORE calling the AI.
    # If the roadmap does not exist OR does not belong to the user,
    # we raise RoadmapNotFoundError without ever calling the AI
    # provider. This is the ownership boundary.
    current_orm = get_roadmap_by_id_for_user(user, roadmap_id)
    if current_orm is None:
        raise RoadmapNotFoundError(
            "Roadmap not found."
        )

    # Step 2: Convert the ORM row to a validated RoadmapSchema.
    current_schema = _roadmap_orm_to_schema(current_orm)

    # Step 3: Produce the validated UPDATED roadmap.
    # If this raises, persistence is NEVER called.
    result = modify_roadmap(
        user=user,
        current_roadmap=current_schema,
        modification_request=modification_request,
    )

    # Step 4: Build a deterministic server-side change explanation.
    change_explanation = build_change_explanation(
        current=current_schema,
        updated=result.roadmap,
    )

    # Step 5: Persist the updated roadmap as a NEW version.
    # The old version is preserved (is_active=False) for history.
    persisted = create_new_roadmap_version(
        user=user,
        roadmap_or_result=result,
        source=SOURCE_MODIFICATION,
        modification_request=modification_request,
        change_explanation=change_explanation,
    )

    # Step 6: Return the persisted roadmap and the change explanation.
    return persisted, change_explanation


def rebuild_and_persist_roadmap_for_user(
    user: User,
) -> Tuple[Roadmap, str]:
    """
    Rebuild the authenticated user's roadmap from scratch and
    persist the result as a NEW version (Phase 2.8).

    Flow:
        1. Enforce ownership: load the user's CURRENT active
           roadmap via `get_roadmap_for_user`. If the user has no
           active roadmap, raise `RoadmapNotFoundError` WITHOUT
           calling the AI provider. This is the ownership
           boundary.
        2. Call `generate_roadmap(user)` to produce a validated
           FRESH `RoadmapGenerationResult`. This step loads the
           user's Profile, calls the AI provider, and validates
           the AI output defensively (Pydantic). The current
           roadmap is NOT passed to the AI — the rebuild is a
           fresh generation from the profile.
        3. If generation fails for any reason, re-raise the
           original domain error. Persistence is NEVER called.
        4. If generation succeeds, build a deterministic
           server-side change explanation and call
           `create_new_roadmap_version` with source='rebuild' to
           persist the fresh roadmap as a NEW version. The old
           version is preserved (is_active=False) for history.
        5. Return a tuple of (persisted_roadmap, change_explanation)
           so the router can build the API response without
           re-querying the DB.

    The caller MUST pass the authenticated User. Ownership is
    ALWAYS derived from the User object — never from any
    client-supplied identifier.

    Args:
        user: The authenticated User.

    Returns:
        A tuple of (persisted_roadmap, change_explanation):
          - persisted_roadmap: The newly created (active) Roadmap
            ORM object.
          - change_explanation: A short, server-generated
            explanation of what changed.

    Raises:
        ValueError: If user is None.
        RoadmapNotFoundError: If the user has no active roadmap.
        RoadmapValidationError: If the profile is missing/
            insufficient or the AI output is malformed.
        RoadmapProviderError: If the AI provider call fails.
        RoadmapPersistenceError: If the validated roadmap cannot
            be persisted to the database.
    """
    if user is None:
        raise ValueError("User must not be None.")

    # Step 1: Enforce ownership BEFORE calling the AI.
    # If the user has no active roadmap, we raise
    # RoadmapNotFoundError without ever calling the AI provider.
    # This is the ownership boundary.
    current_orm = get_roadmap_for_user(user)
    if current_orm is None:
        raise RoadmapNotFoundError(
            "Roadmap not found."
        )

    # Step 2: Produce a validated FRESH roadmap.
    # The current roadmap is NOT passed to the AI — the rebuild is
    # a fresh generation from the profile. If this raises,
    # persistence is NEVER called.
    result = generate_roadmap(user)

    # Step 3: Build a deterministic server-side change explanation.
    current_schema = _roadmap_orm_to_schema(current_orm)
    change_explanation = build_change_explanation(
        current=current_schema,
        updated=result.roadmap,
    )

    # Step 4: Persist the fresh roadmap as a NEW version.
    # The old version is preserved (is_active=False) for history.
    persisted = create_new_roadmap_version(
        user=user,
        roadmap_or_result=result,
        source=SOURCE_REBUILD,
        modification_request=None,
        change_explanation=change_explanation,
    )

    # Step 5: Return the persisted roadmap and the change explanation.
    return persisted, change_explanation


__all__ = [
    "generate_and_persist_roadmap_for_user",
    "modify_and_persist_roadmap_for_user",
    "rebuild_and_persist_roadmap_for_user",
    # Re-exported for convenience so callers can catch them from
    # the integration module without importing the sub-modules.
    "RoadmapError",
    "RoadmapValidationError",
    "RoadmapProviderError",
    "RoadmapPersistenceError",
    "RoadmapNotFoundError",
]
