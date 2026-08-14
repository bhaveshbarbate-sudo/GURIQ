"""
Evaluation Integration Service
------------------------------
Service-layer integration between the evaluations module
(Phase 2.9c) and the missions module (Phase 2.9a/2.9b).

This module is the THIN integration layer that the missions
integration layer calls after a mission is completed or a
reflection is persisted. It exists so the missions module does
NOT need to import the evaluations service directly.

Responsibilities:
- Provide `trigger_attempt_evaluation_for_user` that the missions
  integration layer calls after `complete_mission_for_user`.
- Provide `trigger_reflection_evaluation_for_user` that the
  missions integration layer calls after `create_reflection_for_user`.
- Provide read helpers that the router can use to fetch
  evaluations for an attempt.
- Enforce FAILURE ISOLATION: an AI evaluation failure must NEVER
  roll back the persisted mission completion or reflection. All
  exceptions from the evaluation service are caught and logged;
  the integration layer returns None on failure.

This module does NOT:
- Call the AI provider directly. That is the responsibility of
  `app.modules.evaluations.service`.
- Persist anything directly. That is the responsibility of
  `app.modules.evaluations.persistence`.
- Implement API endpoints. That is the responsibility of
  `app.modules.evaluations.router`.
- Accept a user_id from the client. Ownership is ALWAYS derived
  from the authenticated User passed in by the caller.

Failure handling:
- All EvaluationServiceError exceptions are caught and logged.
  The integration layer returns None on failure. The caller
  (missions integration) MUST treat None as "evaluation not
  available" and continue normally.
- All unexpected exceptions are caught and logged. The integration
  layer returns None on failure.
- The persisted mission completion / reflection is NEVER rolled
  back by an evaluation failure.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, List, Optional

from app.modules.evaluations.models import (
    AIEvaluation,
    EVAL_TYPE_ATTEMPT_QUALITY,
    EVAL_TYPE_REFLECTION_QUALITY,
    STATUS_COMPLETED,
)
from app.modules.evaluations.persistence import (
    EvaluationPersistenceError,
    get_evaluations_for_attempt,
)
from app.modules.evaluations.service import (
    EvaluationServiceError,
    evaluate_attempt_quality,
    evaluate_reflection_quality,
)
from app.modules.users.models import User

if TYPE_CHECKING:
    # Imported only for type hints to avoid circular imports at runtime.
    from app.modules.missions.models import Mission, MissionAttempt, Reflection


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Public API: Triggers (called by missions integration layer)
# ---------------------------------------------------------------------------


def trigger_attempt_evaluation_for_user(
    user: "User",
    mission: "Mission",
    attempt: "MissionAttempt",
) -> Optional[AIEvaluation]:
    """
    Trigger an attempt-quality evaluation for a completed mission.

    This is called by the missions integration layer AFTER
    `complete_mission_for_user` has successfully persisted the
    mission completion. It is a fire-and-forget trigger from the
    caller's perspective: any failure is logged and swallowed.

    Failure isolation:
    - If the evaluation service raises EvaluationServiceError, the
      exception is caught and logged. The persisted mission
      completion is NOT rolled back.
    - If any unexpected exception is raised, it is caught and
      logged. The persisted mission completion is NOT rolled back.
    - The function returns the AIEvaluation ORM object on success
      (status COMPLETED), or None on any failure (including a
      FAILED evaluation row).

    The caller MUST pass the authenticated User. Ownership is
    derived from the User object — never from any client-supplied
    identifier.

    Args:
        user: The authenticated User.
        mission: The Mission ORM object (already persisted).
        attempt: The MissionAttempt ORM object (already persisted).

    Returns:
        The AIEvaluation ORM object on success (status COMPLETED),
        or None on failure. The caller MUST treat None as
        "evaluation not available" and continue normally.
    """
    if user is None:
        logger.warning("trigger_attempt_evaluation_for_user: user is None.")
        return None
    if mission is None:
        logger.warning("trigger_attempt_evaluation_for_user: mission is None.")
        return None
    if attempt is None:
        logger.warning("trigger_attempt_evaluation_for_user: attempt is None.")
        return None

    try:
        result = evaluate_attempt_quality(
            user=user, mission=mission, attempt=attempt
        )
        # Only return the row on successful completion. A FAILED
        # row is treated as "evaluation not available" from the
        # caller's perspective.
        if result is not None and result.status == STATUS_COMPLETED:
            return result
        return None
    except EvaluationServiceError as exc:
        # Failure isolation: log and swallow. The persisted mission
        # completion is NOT rolled back.
        logger.warning(
            "Attempt-quality evaluation failed; mission completion preserved."
        )
        return None
    except Exception as exc:
        # Defensive: any unexpected exception is caught and logged.
        # The persisted mission completion is NOT rolled back.
        logger.warning(
            "Unexpected error during attempt-quality evaluation; "
            "mission completion preserved."
        )
        return None


def trigger_reflection_evaluation_for_user(
    user: "User",
    mission: "Mission",
    attempt: "MissionAttempt",
    reflection: "Reflection",
) -> Optional[AIEvaluation]:
    """
    Trigger a reflection-quality evaluation for a persisted reflection.

    This is called by the missions integration layer AFTER
    `create_reflection_for_user` has successfully persisted the
    reflection. It is a fire-and-forget trigger from the caller's
    perspective: any failure is logged and swallowed.

    Failure isolation:
    - If the evaluation service raises EvaluationServiceError, the
      exception is caught and logged. The persisted reflection is
      NOT rolled back.
    - If any unexpected exception is raised, it is caught and
      logged. The persisted reflection is NOT rolled back.
    - The function returns the AIEvaluation ORM object on success
      (status COMPLETED), or None on any failure (including a
      FAILED evaluation row).

    The caller MUST pass the authenticated User. Ownership is
    derived from the User object — never from any client-supplied
    identifier.

    Args:
        user: The authenticated User.
        mission: The Mission ORM object (already persisted).
        attempt: The MissionAttempt ORM object (already persisted).
        reflection: The Reflection ORM object (already persisted).

    Returns:
        The AIEvaluation ORM object on success (status COMPLETED),
        or None on failure. The caller MUST treat None as
        "evaluation not available" and continue normally.
    """
    if user is None:
        logger.warning("trigger_reflection_evaluation_for_user: user is None.")
        return None
    if mission is None:
        logger.warning("trigger_reflection_evaluation_for_user: mission is None.")
        return None
    if attempt is None:
        logger.warning("trigger_reflection_evaluation_for_user: attempt is None.")
        return None
    if reflection is None:
        logger.warning("trigger_reflection_evaluation_for_user: reflection is None.")
        return None

    try:
        result = evaluate_reflection_quality(
            user=user,
            mission=mission,
            attempt=attempt,
            reflection=reflection,
        )
        # Only return the row on successful completion. A FAILED
        # row is treated as "evaluation not available" from the
        # caller's perspective.
        if result is not None and result.status == STATUS_COMPLETED:
            return result
        return None
    except EvaluationServiceError as exc:
        # Failure isolation: log and swallow. The persisted
        # reflection is NOT rolled back.
        logger.warning(
            "Reflection-quality evaluation failed; reflection preserved."
        )
        return None
    except Exception as exc:
        # Defensive: any unexpected exception is caught and logged.
        # The persisted reflection is NOT rolled back.
        logger.warning(
            "Unexpected error during reflection-quality evaluation; "
            "reflection preserved."
        )
        return None


# ---------------------------------------------------------------------------
# Public API: Read helpers (called by router)
# ---------------------------------------------------------------------------


def get_evaluations_for_attempt_for_user(
    user: User,
    mission_attempt_id: int,
) -> List[AIEvaluation]:
    """
    Return all AIEvaluation rows for the given attempt, scoped to the user.

    Thin wrapper around `persistence.get_evaluations_for_attempt`.
    This exists so the router can import a single integration
    module.

    The caller MUST pass the authenticated User. Ownership is
    derived from the User object — never from any client-supplied
    identifier.

    Args:
        user: The authenticated User.
        mission_attempt_id: The internal DB id of the MissionAttempt.

    Returns:
        A list of AIEvaluation ORM objects for the attempt, ordered
        by id (insertion order). Empty list if no evaluations exist.

    Raises:
        ValueError: If user is None or mission_attempt_id is not an int.
        EvaluationPersistenceError: If the database read fails.
    """
    all_rows = get_evaluations_for_attempt(user, mission_attempt_id)
    # Filter to only COMPLETED evaluations. PENDING and FAILED
    # rows are internal state and are not exposed via the read API.
    return [row for row in all_rows if row.status == STATUS_COMPLETED]


__all__ = [
    "trigger_attempt_evaluation_for_user",
    "trigger_reflection_evaluation_for_user",
    "get_evaluations_for_attempt_for_user",
    # Re-exported for convenience
    "EVAL_TYPE_ATTEMPT_QUALITY",
    "EVAL_TYPE_REFLECTION_QUALITY",
]
