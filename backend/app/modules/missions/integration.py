"""
Mission Integration Service
---------------------------
Service-layer integration between mission generation (Phase 2.9a
service), mission persistence (Phase 2.9a persistence), and the
active roadmap (Phase 2.8).

Responsibilities:
- Provide the smallest clean service-level integration that allows:
    Authenticated User
        -> get_roadmap_for_user(user)  (current active roadmap)
        -> generate_missions(user, active_roadmap)
        -> validated MissionGenerationResult
        -> create_missions_for_user(user, result.missions, roadmap_id=...)
        -> persisted List[Mission]
- Provide the read integration that allows:
    Authenticated User
        -> get_todays_missions_for_user(user)
        -> List[Mission]
- Provide the lifecycle integration that allows:
    Authenticated User
        -> complete_mission_for_user(user, mission_id)
        -> MissionAttempt (idempotent)
    Authenticated User
        -> create_reflection_for_user(user, mission_id, reflection)
        -> Reflection
- Preserve existing boundaries:
    * Router -> Service -> AI generation -> Provider
    * Service -> Persistence
- Do NOT create a second AI pipeline.
- Do NOT duplicate provider logic.
- Do NOT move persistence logic into the AI generation service.
- Do NOT modify the working generation or persistence implementations.

Failure handling:
- If generation fails, persistence is NEVER called. The original
  domain error (MissionError subclass or ValueError) is re-raised
  unchanged so callers can distinguish generation vs persistence
  failures.
- If persistence fails, the original MissionPersistenceError is
  re-raised unchanged. No partial mission data is left behind
  because the persistence layer is already transactional.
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
  `generate_missions` (Pydantic) before being passed to persistence.
- No API keys, JWTs, passwords, provider raw responses, or
  unnecessary personal information are logged.

Phase 2.9a — Mission System Foundation:
- `generate_and_persist_missions_for_user` enforces ownership via
  `get_roadmap_for_user` BEFORE calling the AI. If the user has no
  active roadmap, it raises `MissionNotFoundError` (a safe domain
  error) without ever calling the AI provider.
- `generate_and_persist_missions_for_user` returns a tuple
  `(persisted_missions, provider, model)` so the router can build
  the API response without re-querying the DB.
- `get_todays_missions_for_user` is a thin wrapper around the
  persistence read path. It exists so the router can import a
  single integration module.

Phase 2.9b — Mission Lifecycle Foundation:
- `complete_mission_for_user` is a thin wrapper around the
  persistence write path. It exists so the router can import a
  single integration module.
- `create_reflection_for_user` is a thin wrapper around the
  persistence write path. It exists so the router can import a
  single integration module.
- `get_attempt_by_id_for_user` is a thin wrapper around the
  persistence read path. It exists so the router can import a
  single integration module.
- `get_reflection_by_id_for_user` is a thin wrapper around the
  persistence read path. It exists so the router can import a
  single integration module.

Phase 2.9c — Nova AI Evaluation Foundation:
- `complete_mission_for_user` triggers an attempt-quality
  evaluation AFTER the mission completion is successfully
  persisted. The trigger is fire-and-forget with failure
  isolation: an AI evaluation failure NEVER rolls back the
  persisted mission completion.
- `create_reflection_for_user` triggers a reflection-quality
  evaluation AFTER the reflection is successfully persisted.
  The trigger is fire-and-forget with failure isolation: an AI
  evaluation failure NEVER rolls back the persisted reflection.
"""

from __future__ import annotations

import logging
from typing import List, Optional, Tuple
from uuid import UUID

from app.database.session import SessionLocal
from app.modules.content.models import (
    ExerciseIdentity,
    ExercisePublication,
    ExerciseSkill,
    ExerciseVersion,
)
from app.modules.evaluations.integration import (
    trigger_attempt_evaluation_for_user,
    trigger_reflection_evaluation_for_user,
)
from app.modules.missions.models import Mission, MissionAttempt, Reflection
from app.modules.missions.persistence import (
    MissionAttemptNotFoundError,
    MissionLifecycleError,
    MissionNotFoundError,
    MissionPersistenceError,
    complete_mission_for_user as _persistence_complete,
    create_missions_for_user,
    create_reflection_for_user as _persistence_create_reflection,
    get_attempt_by_id_for_user as _persistence_get_attempt,
    get_mission_by_id_for_user as _persistence_get_mission,
    get_reflection_by_id_for_user as _persistence_get_reflection,
    get_todays_missions_for_user as _persistence_get_todays,
)
from app.modules.missions.schemas import Mission as MissionSchema
from app.modules.missions.schemas import Reflection as ReflectionSchema
from app.modules.missions.selector import (
    ExerciseResult,
    SelectionResult,
    select_next,
)
from app.modules.missions.service import (
    MissionError,
    MissionProviderError,
    MissionValidationError,
    generate_missions,
)
from app.modules.roadmap.persistence import (
    RoadmapPersistenceError,
    get_roadmap_for_user,
)
from app.modules.roadmap.schemas import Roadmap as RoadmapSchema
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
#   - MissionValidationError (MissionError)
#       Raised when the AI output is malformed or fails Pydantic
#       validation, or when required user profile data is missing.
#       Safe to expose to clients.
#
#   - MissionProviderError (MissionError)
#       Raised when the AI provider call fails (auth, rate limit,
#       timeout, unavailable, response error). Safe to expose.
#
#   - MissionPersistenceError
#       Raised when the validated missions cannot be persisted to
#       the database. Safe to expose.
#
# This module DOES introduce one new domain error for ownership
# failures (Phase 2.9a):
#
#   - MissionNotFoundError (MissionError)
#       Raised when the user has no active roadmap. The two cases
#       (no roadmap at all, no active roadmap) are intentionally
#       indistinguishable to clients to avoid leaking the existence
#       of other users' roadmaps.
#
# Phase 2.9b introduces two additional domain errors (re-exported
# from persistence):
#
#   - MissionAttemptNotFoundError
#       Raised when an attempt does not exist OR does not belong to
#       the user. Maps to HTTP 404.
#
#   - MissionLifecycleError
#       Raised when a lifecycle transition is invalid (e.g.,
#       reflecting on a mission that has not been attempted).
#       Maps to HTTP 422.
#
# Callers can catch `MissionError` to handle all generation-side
# failures, `MissionPersistenceError` to handle persistence
# failures, `MissionNotFoundError` to handle ownership failures
# (which map to HTTP 404), `MissionAttemptNotFoundError` to handle
# attempt ownership failures (which map to HTTP 404), and
# `MissionLifecycleError` to handle invalid lifecycle transitions
# (which map to HTTP 422).


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _roadmap_orm_to_schema(roadmap_orm) -> RoadmapSchema:
    """
    Convert a Roadmap ORM object to a validated RoadmapSchema.

    The ORM row's `phases_data` JSONB column is the source of truth
    for the full ordered phase list. We reconstruct the validated
    RoadmapSchema from it so the schema can be passed into
    `generate_missions` (which expects a RoadmapSchema, not an ORM
    object).

    This helper is intentionally defensive: it never trusts the
    JSONB column blindly. It re-validates the structure via the
    Pydantic RoadmapSchema, which re-runs the phase-ordering
    validator. If the JSONB column is somehow corrupted, this
    raises MissionValidationError.

    Args:
        roadmap_orm: The persisted Roadmap ORM object.

    Returns:
        A validated RoadmapSchema.

    Raises:
        MissionValidationError: If the JSONB column is corrupted.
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
        raise MissionValidationError(
            "Failed to load current roadmap."
        ) from exc


# ---------------------------------------------------------------------------
# Public API: Generation (Phase 2.9a)
# ---------------------------------------------------------------------------


def generate_and_persist_missions_for_user(
    user: User,
) -> Tuple[List[Mission], str, str]:
    """
    Generate a daily mission set for the authenticated user and
    persist it to the database.

    Flow:
        1. Enforce ownership: load the user's CURRENT active
           roadmap via `get_roadmap_for_user`. If the user has no
           active roadmap, raise `MissionNotFoundError` WITHOUT
           calling the AI provider. This is the ownership boundary.
        2. Convert the ORM row to a validated RoadmapSchema.
        3. Call the selector to obtain the canonical ExerciseVersion
           and target skill. If no eligible target/exercise exists,
           return an empty mission set (generated=False).
        4. Call `generate_missions(user, active_roadmap)` to produce
           a validated `MissionGenerationResult` (presentation only).
        5. Enrich the generated missions with server-assigned
           exercise_version_id and canonical difficulty from the
           selector result. Validate the selected version before
           persistence.
        6. If generation fails for any reason, re-raise the original
           domain error. Persistence is NEVER called.
        7. If generation succeeds, call `create_missions_for_user`
           with the enriched missions and the active roadmap id.
           This step is fully transactional (no partial writes).
        8. Return a tuple of (persisted_missions, provider, model)
           so the router can build the API response without
           re-querying the DB.

    The caller MUST pass the authenticated User. Ownership is
    ALWAYS derived from the User object — never from any
    client-supplied identifier.

    Args:
        user: The authenticated User.

    Returns:
        A tuple of (persisted_missions, provider, model):
          - persisted_missions: The newly created Mission ORM
            objects (refreshed).
          - provider: The provider name that produced the result.
          - model: The model name that produced the result.

    Raises:
        ValueError: If user is None.
        MissionNotFoundError: If the user has no active roadmap.
        MissionValidationError: If the profile is missing/
            insufficient or the AI output is malformed.
        MissionProviderError: If the AI provider call fails.
        MissionPersistenceError: If the validated missions cannot
            be persisted to the database.
    """
    if user is None:
        raise ValueError("User must not be None.")

    # Step 1: Enforce ownership BEFORE calling the AI.
    # If the user has no active roadmap, we raise
    # MissionNotFoundError without ever calling the AI provider.
    # This is the ownership boundary.
    try:
        current_orm = get_roadmap_for_user(user)
    except RoadmapPersistenceError as exc:
        # Translate roadmap persistence errors to mission persistence
        # errors so the router can handle them uniformly.
        logger.warning("Failed to load active roadmap for mission generation.")
        raise MissionPersistenceError(
            "Failed to load active roadmap."
        ) from exc

    if current_orm is None:
        raise MissionNotFoundError(
            "No active roadmap exists for the authenticated user."
        )

    # Step 2: Convert the ORM row to a validated RoadmapSchema.
    active_roadmap = _roadmap_orm_to_schema(current_orm)

    # Step 3: Call the selector to obtain canonical ExerciseVersion.
    # This runs in a new session scoped to the authenticated user.
    selector_session = SessionLocal()
    try:
        from app.database.context import set_user_context
        set_user_context(selector_session, user.id)

        selection: SelectionResult = select_next(
            user=user,
            session=selector_session,
            preferred_difficulty=None,  # let selector choose based on proficiency
        )

        # If no eligible target or exercise, return controlled empty result
        if selection.target_skill.is_no_target or selection.exercise.is_no_exercise:
            logger.info(
                "No eligible target skill or exercise for user %s: %s / %s",
                user.id,
                selection.target_skill.reason,
                selection.exercise.reason,
            )
            return [], str(None), str(None)

        selected_version_id = selection.exercise.exercise_version_id
        selected_difficulty = selection.difficulty_chosen
        target_skill_id = selection.target_skill.skill_identity_id
    finally:
        selector_session.close()

    # Step 4: Validate the selected ExerciseVersion before LLM generation.
    # Use a fresh session for validation to avoid transaction contamination.
    validation_session = SessionLocal()
    try:
        from app.database.context import set_user_context
        set_user_context(validation_session, user.id)

        selected_version = validation_session.query(ExerciseVersion).filter(
            ExerciseVersion.id == selected_version_id
        ).first()

        if selected_version is None:
            raise MissionValidationError("Selected exercise version not found.")

        # Check publication status
        publication = validation_session.query(ExercisePublication).filter(
            ExercisePublication.exercise_identity_id == selected_version.exercise_identity_id,
            ExercisePublication.status == "ACTIVE",
            ExercisePublication.exercise_version_id == selected_version.id,
        ).first()
        if publication is None:
            raise MissionValidationError("Selected exercise version is not published.")

        # Check explicit difficulty provenance
        if not selected_version.difficulty_explicitly_set:
            raise MissionValidationError("Selected exercise version lacks explicit difficulty provenance.")

        # Check difficulty is valid
        if selected_version.difficulty not in ("beginner", "intermediate", "advanced"):
            raise MissionValidationError("Selected exercise version has invalid difficulty.")

        # Check target skill mapping
        skill_mapping = validation_session.query(ExerciseSkill).filter(
            ExerciseSkill.exercise_identity_id == selected_version.exercise_identity_id,
            ExerciseSkill.skill_identity_id == target_skill_id,
        ).first()
        if skill_mapping is None:
            raise MissionValidationError("Selected exercise does not map to the target skill.")

        # Verify difficulty matches selector's chosen difficulty
        if selected_version.difficulty != selected_difficulty:
            logger.warning(
                "Selector difficulty %s does not match version difficulty %s; "
                "using version's canonical difficulty",
                selected_difficulty, selected_version.difficulty
            )
            # Use the version's actual difficulty as canonical
            selected_difficulty = selected_version.difficulty

    finally:
        validation_session.close()

    # Step 5: Generate mission presentation via LLM.
    # If this raises, persistence is NEVER called.
    result = generate_missions(
        user=user,
        active_roadmap=active_roadmap,
    )

    # Step 6: Enrich missions with server-assigned exercise_version_id and
    # canonical difficulty. Only exercise-type missions get pinned.
    EXERCISE_MISSION_TYPES = {"learn", "practice", "build"}
    for mission in result.missions:
        if mission.mission_type in EXERCISE_MISSION_TYPES:
            mission.exercise_version_id = selected_version_id
            # Override any LLM-generated difficulty with canonical difficulty
            mission.difficulty = selected_difficulty
        else:
            # Non-exercise missions remain unpinned
            mission.exercise_version_id = None

    # Step 7: Persist the validated missions.
    # The persistence layer is already transactional. Any failure is
    # translated to MissionPersistenceError with a safe message.
    persisted = create_missions_for_user(
        user=user,
        missions=result.missions,
        roadmap_id=int(current_orm.id),
        mission_date=None,  # defaults to today (UTC)
    )

    # Step 8: Return the persisted missions and provider metadata.
    return persisted, str(result.provider), str(result.model)


# ---------------------------------------------------------------------------
# Public API: Read (Phase 2.9a)
# ---------------------------------------------------------------------------


def get_todays_missions_for_user(user: User) -> List[Mission]:
    """
    Return the authenticated user's missions for today (UTC).

    This is a thin wrapper around the persistence read path. It
    exists so the router can import a single integration module.

    The caller MUST pass the authenticated User. Ownership is
    derived from the User object — never from any client-supplied
    identifier.

    Args:
        user: The authenticated User.

    Returns:
        A list of Mission ORM objects for today, ordered by id
        (insertion order). Empty list if no missions exist for today.

    Raises:
        ValueError: If user is None.
        MissionPersistenceError: If the database read fails.
    """
    if user is None:
        raise ValueError("User must not be None.")

    return _persistence_get_todays(user)


# ---------------------------------------------------------------------------
# Public API: Lifecycle (Phase 2.9b)
# ---------------------------------------------------------------------------


def complete_mission_for_user(
    user: User,
    mission_id: int,
) -> MissionAttempt:
    """
    Mark a mission as completed and create a MissionAttempt row.

    Phase 2.9b — Mission Lifecycle Foundation.
    Phase 2.9c — Nova AI Evaluation Foundation.

    This is a thin wrapper around the persistence write path. It
    exists so the router can import a single integration module.

    Behavior:
    - The mission is loaded with an ownership check. If the mission
      does not exist OR does not belong to the user, this function
      raises `MissionNotFoundError` (the standard
      ownership-or-existence pattern).
    - If the mission is already completed, this function is
      IDEMPOTENT: it returns the existing completed attempt without
      creating a duplicate.
    - If the mission is not yet completed, this function:
        1. Sets `Mission.is_completed = True`.
        2. Creates a new `MissionAttempt` row with
           `status='completed'` and `completed_at=now`.
        3. Commits both changes atomically.
    - AFTER successful persistence, this function triggers an
      attempt-quality AI evaluation via
      `trigger_attempt_evaluation_for_user`. The trigger is
      fire-and-forget with failure isolation: an AI evaluation
      failure NEVER rolls back the persisted mission completion.
      The trigger is a no-op if the mission is already completed
      (idempotency: we don't re-evaluate an already-evaluated
      attempt).

    The caller MUST pass the authenticated User. Ownership is
    derived from the User object — never from any client-supplied
    identifier.

    Args:
        user: The authenticated User.
        mission_id: The internal DB id of the mission row.

    Returns:
        The MissionAttempt ORM object (refreshed). If the mission
        was already completed, the existing completed attempt is
        returned.

    Raises:
        ValueError: If user is None or mission_id is not an int.
        MissionNotFoundError: If the mission does not exist OR
            does not belong to the user.
        MissionPersistenceError: If the database operation fails.
    """
    if user is None:
        raise ValueError("User must not be None.")
    if not isinstance(mission_id, int) or isinstance(mission_id, bool):
        raise ValueError("mission_id must be an int.")

    # Step 1: Persist the mission completion.
    attempt_orm = _persistence_complete(user, mission_id)

    # Step 2: Trigger attempt-quality evaluation (Phase 2.9c).
    # This is fire-and-forget with failure isolation. The trigger
    # function catches all exceptions internally and returns None
    # on failure. The persisted mission completion is NEVER rolled
    # back by an evaluation failure.
    #
    # We load the Mission ORM object separately for the evaluation
    # prompt. If the load fails (e.g., race condition), we skip the
    # evaluation rather than failing the whole operation.
    try:
        mission_orm = _persistence_get_mission(user, mission_id)
        if mission_orm is not None:
            trigger_attempt_evaluation_for_user(
                user=user,
                mission=mission_orm,
                attempt=attempt_orm,
            )
    except Exception:
        # Defensive: any unexpected error during the trigger is
        # swallowed. The persisted mission completion is preserved.
        logger.warning(
            "Unexpected error during attempt evaluation trigger; "
            "mission completion preserved."
        )

    return attempt_orm


def create_reflection_for_user(
    user: User,
    mission_id: int,
    reflection: ReflectionSchema,
) -> Reflection:
    """
    Persist a Reflection for the authenticated user.

    Phase 2.9b — Mission Lifecycle Foundation.
    Phase 2.9c — Nova AI Evaluation Foundation.

    This is a thin wrapper around the persistence write path. It
    exists so the router can import a single integration module.

    Behavior:
    - The mission is loaded with an ownership check. If the mission
      does not exist OR does not belong to the user, this function
      raises `MissionNotFoundError`.
    - The most recent `MissionAttempt` for the mission is loaded.
      If no attempt exists, this function raises
      `MissionLifecycleError` (the user must complete the mission
      before reflecting on it).
    - A new `Reflection` row is created and attached to the
      attempt. The `user_id` and `mission_id` are ALWAYS derived
      from the authenticated User and the loaded mission — the
      client can NEVER supply them.
    - AFTER successful persistence, this function triggers a
      reflection-quality AI evaluation via
      `trigger_reflection_evaluation_for_user`. The trigger is
      fire-and-forget with failure isolation: an AI evaluation
      failure NEVER rolls back the persisted reflection.

    The caller MUST pass the authenticated User. Ownership is
    derived from the User object — never from any client-supplied
    identifier.

    Args:
        user: The authenticated User.
        mission_id: The internal DB id of the mission row.
        reflection: A validated `Reflection` schema.

    Returns:
        The newly created Reflection ORM object (refreshed).

    Raises:
        ValueError: If user is None, mission_id is not an int, or
            reflection is not a ReflectionSchema.
        MissionNotFoundError: If the mission does not exist OR
            does not belong to the user.
        MissionLifecycleError: If no MissionAttempt exists for the
            mission (the user must complete the mission before
            reflecting on it).
        MissionPersistenceError: If the database operation fails.
    """
    if user is None:
        raise ValueError("User must not be None.")
    if not isinstance(mission_id, int) or isinstance(mission_id, bool):
        raise ValueError("mission_id must be an int.")
    if not isinstance(reflection, ReflectionSchema):
        raise ValueError("reflection must be a validated Reflection schema.")

    # Step 1: Persist the reflection.
    reflection_orm = _persistence_create_reflection(user, mission_id, reflection)

    # Step 2: Trigger reflection-quality evaluation (Phase 2.9c).
    # This is fire-and-forget with failure isolation. The trigger
    # function catches all exceptions internally and returns None
    # on failure. The persisted reflection is NEVER rolled back by
    # an evaluation failure.
    #
    # We load the Mission and the most recent Attempt ORM objects
    # separately for the evaluation prompt. If the load fails
    # (e.g., race condition), we skip the evaluation rather than
    # failing the whole operation.
    try:
        mission_orm = _persistence_get_mission(user, mission_id)
        if mission_orm is not None:
            attempt_orm = _persistence_get_attempt(
                user, int(reflection_orm.attempt_id)
            )
            if attempt_orm is not None:
                trigger_reflection_evaluation_for_user(
                    user=user,
                    mission=mission_orm,
                    attempt=attempt_orm,
                    reflection=reflection_orm,
                )
    except Exception:
        # Defensive: any unexpected error during the trigger is
        # swallowed. The persisted reflection is preserved.
        logger.warning(
            "Unexpected error during reflection evaluation trigger; "
            "reflection preserved."
        )

    # Step 3: Recalculate XP and growth score (best-effort).
    # Mirrors the pattern used in submit_exercise to ensure
    # UserProgress.xp reflects the new reflection.
    try:
        from app.database.session import SessionLocal
        xp_session = SessionLocal()
        try:
            from app.services.growth import recalc_xp_for_user, update_growth_score_for_user
            recalc_xp_for_user(xp_session, user)
            update_growth_score_for_user(xp_session, user)
            xp_session.commit()
        except Exception as recalc_exc:
            xp_session.rollback()
            logger.warning(
                "Failed to recalc XP/growth after reflection for user %s: %s",
                user.id, recalc_exc
            )
        finally:
            xp_session.close()
    except Exception as outer_exc:
        logger.warning(
            "Unexpected error during XP recalc for user %s: %s",
            user.id, outer_exc
        )

    return reflection_orm


def get_attempt_by_id_for_user(
    user: User,
    attempt_id: int,
) -> Optional[MissionAttempt]:
    """
    Return a specific MissionAttempt row ONLY if it belongs to the user.

    Phase 2.9b — Mission Lifecycle Foundation.

    This is a thin wrapper around the persistence read path. It
    exists so the router can import a single integration module.

    The caller MUST pass the authenticated User. Ownership is
    derived from the User object — never from any client-supplied
    identifier.

    Args:
        user: The authenticated User.
        attempt_id: The internal DB id of the attempt row.

    Returns:
        The MissionAttempt ORM object if it belongs to the user,
        else None.

    Raises:
        ValueError: If user is None or attempt_id is not an int.
        MissionPersistenceError: If the database read fails.
    """
    if user is None:
        raise ValueError("User must not be None.")
    if not isinstance(attempt_id, int) or isinstance(attempt_id, bool):
        raise ValueError("attempt_id must be an int.")

    return _persistence_get_attempt(user, attempt_id)


def get_reflection_by_id_for_user(
    user: User,
    reflection_id: int,
) -> Optional[Reflection]:
    """
    Return a specific Reflection row ONLY if it belongs to the user.

    Phase 2.9b — Mission Lifecycle Foundation.

    This is a thin wrapper around the persistence read path. It
    exists so the router can import a single integration module.

    The caller MUST pass the authenticated User. Ownership is
    derived from the User object — never from any client-supplied
    identifier.

    Args:
        user: The authenticated User.
        reflection_id: The internal DB id of the reflection row.

    Returns:
        The Reflection ORM object if it belongs to the user,
        else None.

    Raises:
        ValueError: If user is None or reflection_id is not an int.
        MissionPersistenceError: If the database read fails.
    """
    if user is None:
        raise ValueError("User must not be None.")
    if not isinstance(reflection_id, int) or isinstance(reflection_id, bool):
        raise ValueError("reflection_id must be an int.")

    return _persistence_get_reflection(user, reflection_id)


__all__ = [
    # Generation (Phase 2.9a)
    "generate_and_persist_missions_for_user",
    # Read (Phase 2.9a)
    "get_todays_missions_for_user",
    # Lifecycle (Phase 2.9b)
    "complete_mission_for_user",
    "create_reflection_for_user",
    "get_attempt_by_id_for_user",
    "get_reflection_by_id_for_user",
    # Re-exported for convenience so callers can catch them from
    # the integration module without importing the sub-modules.
    "MissionError",
    "MissionValidationError",
    "MissionProviderError",
    "MissionPersistenceError",
    "MissionNotFoundError",
    "MissionAttemptNotFoundError",
    "MissionLifecycleError",
]
