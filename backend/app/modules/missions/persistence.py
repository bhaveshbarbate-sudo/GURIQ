"""
Mission Persistence Service
---------------------------
Service-layer logic for persisting validated Phase 2.9a Missions and
Phase 2.9b MissionAttempts / Reflections to the database.

Responsibilities:
- Persist an already-validated list of `Mission` schemas for the
  authenticated User.
- Persist an already-validated `Reflection` schema for the
  authenticated User.
- Enforce server-owned ownership (the `user_id` is ALWAYS derived
  from the authenticated User; the client can NEVER supply it).
- Provide atomic, transactional persistence (no partial writes).
- Translate raw SQLAlchemy errors into safe domain errors.
- Provide read paths for the API:
    * `get_todays_missions_for_user` -> today's missions for the user
    * `get_mission_by_id_for_user`   -> a specific mission, ownership-checked
    * `get_attempt_by_id_for_user`   -> a specific attempt, ownership-checked
    * `get_reflection_by_id_for_user`-> a specific reflection, ownership-checked

This module does NOT:
- Call the AI provider. Phase 2.9a (`service.generate_missions`) is
  responsible for AI output validation. This module only persists
  already-validated data.
- Accept a user_id from the client. Ownership is ALWAYS derived
  from the authenticated User passed in by the caller.
- Trust any identifier supplied inside the Mission payload.
- Implement API endpoints, background jobs, or frontend integration.
- Modify the working Phase 2.9a generation implementation.

Failure handling:
- All SQLAlchemy errors are translated to `MissionPersistenceError`
  with a safe, client-facing message. The original exception is
  chained (for logs) but never leaked in the message.
- The transaction is rolled back on any failure, so partial mission
  data is never left behind.

Phase 2.9a — Mission System Foundation:
- `create_missions_for_user` is the canonical write path. It inserts
  a fresh set of Mission rows for the user, all sharing the same
  `mission_date` (today, UTC). It does NOT delete or modify any
  existing missions for the user.
- `get_todays_missions_for_user` returns the user's missions for the
  current UTC date, ordered by id (insertion order). It returns an
  empty list if the user has no missions for today.
- `get_mission_by_id_for_user` returns a specific mission ONLY if it
  belongs to the authenticated user. This is the ownership check
  used by future endpoints (e.g., completion, reflection).
- `get_missions_for_user_on_date` is a generic read helper used by
  the today endpoint and by future endpoints (e.g., history).

Phase 2.9b — Mission Lifecycle Foundation:
- `complete_mission_for_user` marks a mission as completed and
  creates a `MissionAttempt` row with status='completed'. It is
  idempotent: re-completing an already-completed mission returns
  the existing attempt without creating a duplicate.
- `create_reflection_for_user` persists a `Reflection` row attached
  to a `MissionAttempt`. The attempt must belong to the user.
- `get_attempt_by_id_for_user` returns a specific attempt ONLY if
  it belongs to the authenticated user.
- `get_reflection_by_id_for_user` returns a specific reflection
  ONLY if it belongs to the authenticated user.
"""

from __future__ import annotations

import logging
from datetime import date as date_cls, datetime
from typing import List, Optional

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.modules.missions.models import Mission, MissionAttempt, Reflection
from app.modules.missions.schemas import Mission as MissionSchema
from app.modules.missions.schemas import Reflection as ReflectionSchema
from app.modules.users.models import User


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Domain errors
# ---------------------------------------------------------------------------

class MissionPersistenceError(Exception):
    """
    Raised when missions cannot be persisted or loaded.

    Safe to expose to clients. The original SQLAlchemy error is
    chained (for logs) but never leaked in the message.
    """


class MissionNotFoundError(Exception):
    """
    Raised when a mission does not exist OR does not belong to the
    authenticated user.

    The two cases are intentionally indistinguishable to clients
    to avoid leaking the existence of other users' missions. This
    is the standard "ownership-or-existence" pattern.

    Safe to expose to clients. Maps to HTTP 404 Not Found.
    """


class MissionAttemptNotFoundError(Exception):
    """
    Raised when a mission attempt does not exist OR does not belong
    to the authenticated user.

    The two cases are intentionally indistinguishable to clients
    to avoid leaking the existence of other users' attempts. This
    is the standard "ownership-or-existence" pattern.

    Safe to expose to clients. Maps to HTTP 404 Not Found.
    """


class MissionLifecycleError(Exception):
    """
    Raised when a mission lifecycle transition is invalid.

    For example, attempting to complete a mission that has already
    been completed and abandoned, or attempting to reflect on an
    attempt that does not exist.

    Safe to expose to clients. Maps to HTTP 422 Unprocessable Entity.
    """


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_session(user: Optional[User] = None) -> Session:
    """Return a new database session from the existing SessionLocal factory.

    If user is provided, sets RLS context for that user.
    """
    session = SessionLocal()
    if user is not None:
        from app.database.context import set_user_context
        set_user_context(session, user.id)
    return session


def _normalize_mission_date(mission_date: Optional[date_cls]) -> date_cls:
    """
    Normalize the mission_date to a date object.

    If None, returns today's UTC date. The mission_date is the
    calendar date (UTC) the mission belongs to. It is used by
    GET /missions/today to filter missions for the current day.
    """
    if mission_date is None:
        # Use UTC date for consistency with the rest of the system.
        from datetime import datetime
        return datetime.utcnow().date()
    if not isinstance(mission_date, date_cls):
        raise ValueError("mission_date must be a date object or None.")
    return mission_date


# ---------------------------------------------------------------------------
# Public API: Write path (Phase 2.9a)
# ---------------------------------------------------------------------------

def create_missions_for_user(
    user: User,
    missions: List[MissionSchema],
    *,
    roadmap_id: Optional[int] = None,
    mission_date: Optional[date_cls] = None,
) -> List[Mission]:
    """
    Persist a validated list of Missions for the authenticated user.

    This is the canonical write path for Phase 2.9a. It is used by:
      - POST /missions (generation) -> creates a fresh set of missions

    Behavior:
    - All missions are inserted with the same `mission_date` (today,
      UTC by default). The `mission_date` is the calendar date the
      missions belong to.
    - The `user_id` is ALWAYS derived from the authenticated User.
      The client can NEVER supply it.
    - The `roadmap_id` is the FK to the user's active roadmap at the
      time of generation. It is stored for audit/lineage and is
      NEVER exposed to clients. It may be None if the caller does
      not have a roadmap id (e.g., a future background job).
    - The `milestone_index` is the 1-based index of the milestone
      within the roadmap that the mission was generated from. It is
      stored for audit/lineage and is NEVER exposed to clients.
    - The entire operation is atomic. If any step fails, the
      transaction is rolled back and no partial mission data is
      left behind.
    - Existing missions for the user are NOT modified or deleted.
      This function only inserts new rows.

    The caller MUST pass the authenticated User. Ownership is
    derived from the User object — never from any client-supplied
    identifier. The client cannot supply a user_id and there is no
    path through this function that touches another user's missions.

    Args:
        user: The authenticated User.
        missions: A validated list of `Mission` schemas (already
            validated by the service layer).
        roadmap_id: The internal DB id of the user's active roadmap
            at the time of generation. Optional. Stored for audit.
        mission_date: The calendar date (UTC) the missions belong
            to. If None, today's UTC date is used.

    Returns:
        A list of the newly created Mission ORM objects (refreshed).

    Raises:
        ValueError: If user is None or missions is empty/invalid.
        MissionPersistenceError: If the database operation fails.
    """
    if user is None:
        raise ValueError("User must not be None.")
    if not isinstance(missions, list) or not missions:
        raise ValueError("missions must be a non-empty list.")

    # Validate each mission is a MissionSchema instance.
    for m in missions:
        if not isinstance(m, MissionSchema):
            raise ValueError(
                "Each mission must be a validated Mission schema."
            )

    # Normalize the mission_date.
    normalized_date = _normalize_mission_date(mission_date)

    # Normalize the roadmap_id.
    normalized_roadmap_id: Optional[int] = None
    if roadmap_id is not None:
        if not isinstance(roadmap_id, int) or isinstance(roadmap_id, bool):
            raise ValueError("roadmap_id must be an int or None.")
        normalized_roadmap_id = int(roadmap_id)

    session: Session = _get_session()
    try:
        new_missions: List[Mission] = []
        for m in missions:
            row = Mission(
                user_id=user.id,
                roadmap_id=normalized_roadmap_id,
                milestone_index=int(m.milestone_index),
                mission_date=normalized_date,
                mission_type=str(m.mission_type),
                difficulty=str(m.difficulty),
                title=str(m.title),
                description=str(m.description),
                rationale=str(m.rationale),
                metadata_json={},
                is_completed=False,
                exercise_version_id=m.exercise_version_id,
            )
            session.add(row)
            new_missions.append(row)

        # Flush so each row gets an id.
        try:
            session.flush()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning("Failed to flush missions.")
            raise MissionPersistenceError(
                "Failed to persist missions."
            ) from exc

        # Commit the whole transaction atomically.
        try:
            session.commit()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning("Failed to commit missions.")
            raise MissionPersistenceError(
                "Failed to persist missions."
            ) from exc

        # Refresh each row so the caller has the DB-assigned fields.
        for row in new_missions:
            session.refresh(row)

        return new_missions
    except MissionPersistenceError:
        raise
    except SQLAlchemyError as exc:
        # Defensive: any unexpected SQLAlchemy error is wrapped and
        # the transaction is rolled back.
        try:
            session.rollback()
        except Exception:
            pass
        logger.warning("Unexpected database error while persisting missions.")
        raise MissionPersistenceError(
            "Failed to persist missions."
        ) from exc
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Public API: Read paths (Phase 2.9a)
# ---------------------------------------------------------------------------

def get_todays_missions_for_user(user: User) -> List[Mission]:
    """
    Return the authenticated user's missions for today (UTC).

    Returns an empty list if the user has no missions for today.
    This is a read-only helper used by GET /missions/today. It does
    NOT create missions.

    The caller MUST pass the authenticated User. Ownership is derived
    from the User object — never from any client-supplied identifier.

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

    from datetime import datetime
    today = datetime.utcnow().date()

    session: Session = _get_session()
    try:
        return (
            session.query(Mission)
            .filter(Mission.user_id == user.id, Mission.mission_date == today)
            .order_by(Mission.id.asc())
            .all()
        )
    except SQLAlchemyError as exc:
        logger.warning("Failed to load today's missions.")
        raise MissionPersistenceError(
            "Failed to load missions."
        ) from exc
    finally:
        session.close()


def get_missions_for_user_on_date(
    user: User,
    mission_date: date_cls,
) -> List[Mission]:
    """
    Return the authenticated user's missions for a specific date.

    This is a generic read helper used by the today endpoint and by
    future endpoints (e.g., history). It does NOT create missions.

    The caller MUST pass the authenticated User. Ownership is derived
    from the User object — never from any client-supplied identifier.

    Args:
        user: The authenticated User.
        mission_date: The calendar date (UTC) to filter by.

    Returns:
        A list of Mission ORM objects for the date, ordered by id
        (insertion order). Empty list if no missions exist for that
        date.

    Raises:
        ValueError: If user is None or mission_date is not a date.
        MissionPersistenceError: If the database read fails.
    """
    if user is None:
        raise ValueError("User must not be None.")
    if not isinstance(mission_date, date_cls):
        raise ValueError("mission_date must be a date object.")

    session: Session = _get_session()
    try:
        return (
            session.query(Mission)
            .filter(
                Mission.user_id == user.id,
                Mission.mission_date == mission_date,
            )
            .order_by(Mission.id.asc())
            .all()
        )
    except SQLAlchemyError as exc:
        logger.warning("Failed to load missions for date.")
        raise MissionPersistenceError(
            "Failed to load missions."
        ) from exc
    finally:
        session.close()


def get_mission_by_id_for_user(
    user: User,
    mission_id: int,
) -> Optional[Mission]:
    """
    Return a specific Mission row ONLY if it belongs to the user.

    This is the ownership check used by future endpoints (e.g.,
    completion, reflection). It enforces that the client can NEVER
    access or modify another user's mission, even if they guess or
    supply a mission id.

    The caller MUST pass the authenticated User. Ownership is derived
    from the User object — never from any client-supplied identifier.
    The mission_id is treated as an opaque identifier; it is only
    used to look up the row, and the row is only returned if its
    `user_id` matches the authenticated user's id.

    Args:
        user: The authenticated User.
        mission_id: The internal DB id of the mission row.

    Returns:
        The Mission ORM object if it belongs to the user, else None.

    Raises:
        ValueError: If user is None or mission_id is not an int.
        MissionPersistenceError: If the database read fails.
    """
    if user is None:
        raise ValueError("User must not be None.")
    if not isinstance(mission_id, int) or isinstance(mission_id, bool):
        raise ValueError("mission_id must be an int.")

    session: Session = _get_session()
    try:
        return (
            session.query(Mission)
            .filter(Mission.id == mission_id, Mission.user_id == user.id)
            .first()
        )
    except SQLAlchemyError as exc:
        logger.warning("Failed to load mission by id.")
        raise MissionPersistenceError(
            "Failed to load mission."
        ) from exc
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Public API: Lifecycle write paths (Phase 2.9b)
# ---------------------------------------------------------------------------

def complete_mission_for_user(
    user: User,
    mission_id: int,
) -> MissionAttempt:
    """
    Mark a mission as completed and create a MissionAttempt row.

    Phase 2.9b — Mission Lifecycle Foundation.

    Behavior:
    - The mission is loaded via `get_mission_by_id_for_user`. If the
      mission does not exist OR does not belong to the user, this
      function raises `MissionNotFoundError` (the standard
      ownership-or-existence pattern).
    - If the mission is already completed (is_completed=True), this
      function is IDEMPOTENT: it returns the existing completed
      attempt without creating a duplicate. The mission's
      `is_completed` flag is left as-is.
    - If the mission is not yet completed, this function:
        1. Sets `Mission.is_completed = True`.
        2. Creates a new `MissionAttempt` row with
           `status='completed'` and `completed_at=now`.
        3. Commits both changes atomically.
    - The `user_id` is ALWAYS derived from the authenticated User.
      The client can NEVER supply it.
    - The entire operation is atomic. If any step fails, the
      transaction is rolled back and no partial state is left
      behind.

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

    session: Session = _get_session()
    try:
        # Step 1: Load the mission with ownership check.
        mission = (
            session.query(Mission)
            .filter(Mission.id == mission_id, Mission.user_id == user.id)
            .first()
        )
        if mission is None:
            # Ownership-or-existence: do not distinguish between
            # nonexistent and foreign-owned.
            raise MissionNotFoundError(
                "Mission does not exist or does not belong to the user."
            )

        # Step 2: Idempotency check. If the mission is already
        # completed, return the existing completed attempt.
        if mission.is_completed:
            existing = (
                session.query(MissionAttempt)
                .filter(
                    MissionAttempt.mission_id == mission.id,
                    MissionAttempt.user_id == user.id,
                    MissionAttempt.status == "completed",
                )
                .order_by(MissionAttempt.id.desc())
                .first()
            )
            if existing is not None:
                return existing
            # Defensive: mission is marked completed but no
            # completed attempt exists. Fall through to create one.

        # Step 3: Mark the mission as completed and create the
        # attempt atomically.
        now = datetime.utcnow()
        mission.is_completed = True
        attempt = MissionAttempt(
            user_id=user.id,
            mission_id=mission.id,
            status="completed",
            started_at=now,
            completed_at=now,
            abandoned_at=None,
            metadata_json={},
        )
        session.add(attempt)

        try:
            session.flush()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning("Failed to flush mission completion.")
            raise MissionPersistenceError(
                "Failed to complete mission."
            ) from exc

        try:
            session.commit()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning("Failed to commit mission completion.")
            raise MissionPersistenceError(
                "Failed to complete mission."
            ) from exc

        session.refresh(attempt)

        # Phase 3: Create Evidence from mission completion if applicable
        try:
            if mission.exercise_version_id is not None:
                # Load the most recent reflection for this attempt (if any)
                # The relationship `attempt.reflections` is available via ORM
                # after the attempt is persisted and refreshed.
                # Note: The attempt may have zero, one, or many reflections.
                # We use the most recent by id (insertion order) as the submission.
                reflections = list(attempt.reflections)  # safe copy
                if reflections:
                    # Use the most recent reflection (highest id) as submission
                    latest_reflection = max(reflections, key=lambda r: r.id)
                    submission_text = latest_reflection.content
                else:
                    # No reflection -> skip Evidence creation (conservative approach)
                    logger.info(
                        "No reflection for mission %s; skipping Evidence creation. "
                        "Evidence will be created when reflection is submitted.",
                        mission_id,
                    )
                    return attempt

                # Load the ExerciseVersion to get its solution_data and content_json for evaluation
                from app.modules.content.models import ExerciseVersion
                exercise_version = (
                    session.query(ExerciseVersion)
                    .filter(ExerciseVersion.id == mission.exercise_version_id)
                    .first()
                )
                if exercise_version is None:
                    logger.warning(
                        "ExerciseVersion %s not found for mission %s; skipping Evidence",
                        mission.exercise_version_id,
                        mission_id,
                    )
                    return attempt

                # Evaluate using the deterministic evaluator (not AI-based)
                from app.modules.content.evaluator import evaluate_exercise
                result = evaluate_exercise(
                    exercise_type=exercise_version.content_json.get("type"),
                    user_answer=submission_text,
                    correct_answer=exercise_version.solution_data.get("correct_answer"),
                    normalization=exercise_version.solution_data.get("normalization", "trim_case_unicode"),
                    mode=exercise_version.solution_data.get("mode"),
                    keywords=exercise_version.solution_data.get("keywords"),
                )
                # result.evaluation is a dict containing "matched": bool

                # Create Evidence record
                from app.modules.content.persistence import create_evidence
                evidence = create_evidence(
                    user=user,
                    exercise_identity_id=exercise_version.exercise_identity_id,
                    exercise_version_id=mission.exercise_version_id,
                    submission_data={"type": "mission_completion", "content": submission_text},
                    evaluation_result=result.evaluation,
                )
                logger.info(
                    "Created Evidence for mission %s (exercise %s) with matched=%s",
                    mission_id,
                    mission.exercise_version_id,
                    result.evaluation.get("matched"),
                )

                # Best-effort XP recalc (separate transaction, failure-isolated)
                try:
                    from app.database.session import SessionLocal
                    xp_session = SessionLocal()
                    try:
                        from app.services.growth import recalc_xp_for_user, update_growth_score_for_user
                        recalc_xp_for_user(xp_session, user)
                        update_growth_score_for_user(xp_session, user)
                        xp_session.commit()
                    except Exception:
                        xp_session.rollback()
                        logger.warning("XP recalc failed after mission completion")
                    finally:
                        xp_session.close()
                except Exception:
                    logger.warning("XP recalc setup failed after mission completion")
        except Exception as exc:
            # Defensive: any unexpected error during Evidence creation is swallowed.
            # The persisted mission completion is preserved.
            logger.warning(
                "Unexpected error during Evidence creation for mission %s: %s",
                mission_id,
                exc,
            )

        return attempt
    except (MissionNotFoundError, MissionPersistenceError):
        raise
    except SQLAlchemyError as exc:
        try:
            session.rollback()
        except Exception:
            pass
        logger.warning("Unexpected database error while completing mission.")
        raise MissionPersistenceError(
            "Failed to complete mission."
        ) from exc
    finally:
        session.close()


def create_reflection_for_user(
    user: User,
    mission_id: int,
    reflection: ReflectionSchema,
) -> Reflection:
    """
    Persist a Reflection for the authenticated user.

    Phase 2.9b — Mission Lifecycle Foundation.

    Behavior:
    - The mission is loaded via `get_mission_by_id_for_user`. If the
      mission does not exist OR does not belong to the user, this
      function raises `MissionNotFoundError`.
    - The most recent `MissionAttempt` for the mission is loaded.
      If no attempt exists, this function raises
      `MissionLifecycleError` (the user must complete the mission
      before reflecting on it).
    - A new `Reflection` row is created and attached to the
      attempt. The `user_id` and `mission_id` are ALWAYS derived
      from the authenticated User and the loaded mission — the
      client can NEVER supply them.
    - The entire operation is atomic. If any step fails, the
      transaction is rolled back and no partial state is left
      behind.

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

    session: Session = _get_session()
    try:
        # Step 1: Load the mission with ownership check.
        mission = (
            session.query(Mission)
            .filter(Mission.id == mission_id, Mission.user_id == user.id)
            .first()
        )
        if mission is None:
            raise MissionNotFoundError(
                "Mission does not exist or does not belong to the user."
            )

        # Step 2: Load the most recent attempt for the mission.
        attempt = (
            session.query(MissionAttempt)
            .filter(
                MissionAttempt.mission_id == mission.id,
                MissionAttempt.user_id == user.id,
            )
            .order_by(MissionAttempt.id.desc())
            .first()
        )
        if attempt is None:
            raise MissionLifecycleError(
                "Cannot reflect on a mission that has not been attempted."
            )

        # Step 3: Create the reflection.
        row = Reflection(
            user_id=user.id,
            mission_id=mission.id,
            attempt_id=attempt.id,
            content=str(reflection.content),
            metadata_json={},
        )
        session.add(row)

        try:
            session.flush()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning("Failed to flush reflection.")
            raise MissionPersistenceError(
                "Failed to persist reflection."
            ) from exc

        try:
            session.commit()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning("Failed to commit reflection.")
            raise MissionPersistenceError(
                "Failed to persist reflection."
            ) from exc

        session.refresh(row)
        return row
    except (
        MissionNotFoundError,
        MissionLifecycleError,
        MissionPersistenceError,
    ):
        raise
    except SQLAlchemyError as exc:
        try:
            session.rollback()
        except Exception:
            pass
        logger.warning("Unexpected database error while persisting reflection.")
        raise MissionPersistenceError(
            "Failed to persist reflection."
        ) from exc
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Public API: Lifecycle read paths (Phase 2.9b)
# ---------------------------------------------------------------------------

def get_attempt_by_id_for_user(
    user: User,
    attempt_id: int,
) -> Optional[MissionAttempt]:
    """
    Return a specific MissionAttempt row ONLY if it belongs to the user.

    The caller MUST pass the authenticated User. Ownership is derived
    from the User object — never from any client-supplied identifier.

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

    session: Session = _get_session()
    try:
        return (
            session.query(MissionAttempt)
            .filter(
                MissionAttempt.id == attempt_id,
                MissionAttempt.user_id == user.id,
            )
            .first()
        )
    except SQLAlchemyError as exc:
        logger.warning("Failed to load attempt by id.")
        raise MissionPersistenceError(
            "Failed to load attempt."
        ) from exc
    finally:
        session.close()


def get_reflection_by_id_for_user(
    user: User,
    reflection_id: int,
) -> Optional[Reflection]:
    """
    Return a specific Reflection row ONLY if it belongs to the user.

    The caller MUST pass the authenticated User. Ownership is derived
    from the User object — never from any client-supplied identifier.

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

    session: Session = _get_session()
    try:
        return (
            session.query(Reflection)
            .filter(
                Reflection.id == reflection_id,
                Reflection.user_id == user.id,
            )
            .first()
        )
    except SQLAlchemyError as exc:
        logger.warning("Failed to load reflection by id.")
        raise MissionPersistenceError(
            "Failed to load reflection."
        ) from exc
    finally:
        session.close()


__all__ = [
    "MissionPersistenceError",
    "MissionNotFoundError",
    "MissionAttemptNotFoundError",
    "MissionLifecycleError",
    # Write path (Phase 2.9a)
    "create_missions_for_user",
    # Read paths (Phase 2.9a)
    "get_todays_missions_for_user",
    "get_missions_for_user_on_date",
    "get_mission_by_id_for_user",
    # Lifecycle write paths (Phase 2.9b)
    "complete_mission_for_user",
    "create_reflection_for_user",
    # Lifecycle read paths (Phase 2.9b)
    "get_attempt_by_id_for_user",
    "get_reflection_by_id_for_user",
]
