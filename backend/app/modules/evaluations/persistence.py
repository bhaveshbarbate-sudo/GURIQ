"""
Evaluation Persistence Service
------------------------------
Service-layer logic for persisting Phase 2.9c AI evaluations to the
database.

Responsibilities:
- Create a PENDING AIEvaluation row for a given (mission_attempt_id,
  evaluation_type) tuple. Idempotent: if a row already exists, return
  the existing row without creating a duplicate.
- Transition a PENDING row to COMPLETED or FAILED exactly once.
- Read evaluations for a given attempt, scoped to the authenticated
  user (ownership check).
- Read a specific evaluation by (attempt_id, evaluation_type), scoped
  to the authenticated user.
- Translate raw SQLAlchemy errors into safe domain errors.
- Provide atomic, transactional persistence (no partial writes).

This module does NOT:
- Call the AI provider. Phase 2.9c (`service.evaluate_*`) is
  responsible for AI output validation. This module only persists
  already-validated data.
- Accept a user_id from the client. Ownership is ALWAYS derived
  from the authenticated User passed in by the caller.
- Implement API endpoints, background jobs, or frontend integration.
- Implement retry logic. A FAILED row remains FAILED.

Failure handling:
- All SQLAlchemy errors are translated to `EvaluationPersistenceError`
  with a safe, client-facing message. The original exception is
  chained (for logs) but never leaked in the message.
- The transaction is rolled back on any failure, so partial state is
  never left behind.
- IntegrityError on UNIQUE(mission_attempt_id, evaluation_type) is
  handled by returning the existing row (idempotency).
"""

from __future__ import annotations

import logging
from typing import List, Optional

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.modules.evaluations.models import (
    AIEvaluation,
    EVALUATION_STATUSES,
    EVALUATION_TYPES,
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_PENDING,
)
from app.modules.users.models import User


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Domain errors
# ---------------------------------------------------------------------------

class EvaluationPersistenceError(Exception):
    """
    Raised when an evaluation cannot be persisted or loaded.

    Safe to expose to clients. The original SQLAlchemy error is
    chained (for logs) but never leaked in the message.
    """


class EvaluationNotFoundError(Exception):
    """
    Raised when an evaluation does not exist OR does not belong to
    the authenticated user.

    The two cases are intentionally indistinguishable to clients to
    avoid leaking the existence of other users' evaluations. This is
    the standard "ownership-or-existence" pattern.

    Safe to expose to clients. Maps to HTTP 404 Not Found.
    """


class EvaluationLifecycleError(Exception):
    """
    Raised when an evaluation lifecycle transition is invalid.

    For example, attempting to transition a row that is not in
    PENDING state, or attempting to use an unknown status.

    Safe to expose to clients. Maps to HTTP 422 Unprocessable Entity.
    """


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_session() -> Session:
    """Return a new database session from the existing SessionLocal factory."""
    return SessionLocal()


def _truncate_error_message(message: str, max_len: int = 500) -> str:
    """Truncate an error message to fit the DB column."""
    if not isinstance(message, str):
        message = str(message)
    if len(message) <= max_len:
        return message
    return message[: max_len - 3] + "..."


# ---------------------------------------------------------------------------
# Public API: Write path
# ---------------------------------------------------------------------------

def create_pending_evaluation(
    user: User,
    mission_attempt_id: int,
    evaluation_type: str,
    model_version: str,
    prompt_version: str,
) -> AIEvaluation:
    """
    Create a PENDING AIEvaluation row for the given attempt.

    Idempotent: if a row already exists for the
    (mission_attempt_id, evaluation_type) tuple, return the existing
    row without creating a duplicate. The existing row's status is
    preserved (PENDING, COMPLETED, or FAILED).

    The caller MUST pass the authenticated User. Ownership is derived
    from the User object — never from any client-supplied identifier.

    Args:
        user: The authenticated User.
        mission_attempt_id: The internal DB id of the MissionAttempt.
        evaluation_type: One of EVALUATION_TYPES.
        model_version: The model identifier (e.g., "gpt-4o-mini").
        prompt_version: The prompt version identifier.

    Returns:
        The AIEvaluation ORM object (refreshed). If a row already
        existed, the existing row is returned.

    Raises:
        ValueError: If user is None, mission_attempt_id is not an int,
            evaluation_type is unknown, or model_version/prompt_version
            are empty.
        EvaluationPersistenceError: If the database operation fails
            for any reason other than a UNIQUE constraint violation.
    """
    if user is None:
        raise ValueError("User must not be None.")
    if not isinstance(mission_attempt_id, int) or isinstance(mission_attempt_id, bool):
        raise ValueError("mission_attempt_id must be an int.")
    if evaluation_type not in EVALUATION_TYPES:
        raise ValueError(
            f"evaluation_type must be one of {sorted(EVALUATION_TYPES)}."
        )
    if not isinstance(model_version, str) or not model_version.strip():
        raise ValueError("model_version must be a non-empty string.")
    if not isinstance(prompt_version, str) or not prompt_version.strip():
        raise ValueError("prompt_version must be a non-empty string.")

    session: Session = _get_session()
    try:
        # Idempotency check: if a row already exists, return it.
        existing = (
            session.query(AIEvaluation)
            .filter(
                AIEvaluation.mission_attempt_id == mission_attempt_id,
                AIEvaluation.evaluation_type == evaluation_type,
            )
            .first()
        )
        if existing is not None:
            return existing

        # Create a new PENDING row. raw_ai_output is initialized to an
        # empty dict; it will be populated by update_evaluation_status.
        row = AIEvaluation(
            user_id=user.id,
            mission_attempt_id=mission_attempt_id,
            evaluation_type=evaluation_type,
            status=STATUS_PENDING,
            raw_ai_output={},
            validated_output=None,
            score=None,
            error_message=None,
            model_version=str(model_version),
            prompt_version=str(prompt_version),
        )
        session.add(row)

        try:
            session.flush()
        except IntegrityError:
            # Race condition: another request created the row between
            # our check and our insert. Roll back and re-read.
            session.rollback()
            existing = (
                session.query(AIEvaluation)
                .filter(
                    AIEvaluation.mission_attempt_id == mission_attempt_id,
                    AIEvaluation.evaluation_type == evaluation_type,
                )
                .first()
            )
            if existing is not None:
                return existing
            # If still not found, something is very wrong.
            logger.warning(
                "IntegrityError on evaluation insert but no existing row found."
            )
            raise EvaluationPersistenceError(
                "Failed to create evaluation."
            )
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning("Failed to flush evaluation.")
            raise EvaluationPersistenceError(
                "Failed to create evaluation."
            ) from exc

        try:
            session.commit()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning("Failed to commit evaluation.")
            raise EvaluationPersistenceError(
                "Failed to create evaluation."
            ) from exc

        session.refresh(row)
        return row
    except EvaluationPersistenceError:
        raise
    except SQLAlchemyError as exc:
        try:
            session.rollback()
        except Exception:
            pass
        logger.warning("Unexpected database error while creating evaluation.")
        raise EvaluationPersistenceError(
            "Failed to create evaluation."
        ) from exc
    finally:
        session.close()


def update_evaluation_status(
    user: User,
    evaluation_id: int,
    new_status: str,
    *,
    raw_ai_output: Optional[dict] = None,
    validated_output: Optional[dict] = None,
    score: Optional[int] = None,
    error_message: Optional[str] = None,
) -> AIEvaluation:
    """
    Transition an AIEvaluation row to COMPLETED or FAILED.

    The row MUST be in PENDING state. If the row is already in
    COMPLETED or FAILED state, this function is a no-op and returns
    the existing row unchanged (no retry, no overwrite).

    The caller MUST pass the authenticated User. Ownership is derived
    from the User object — never from any client-supplied identifier.

    Args:
        user: The authenticated User.
        evaluation_id: The internal DB id of the AIEvaluation row.
        new_status: One of STATUS_COMPLETED or STATUS_FAILED.
        raw_ai_output: The raw AI output (always persisted, even on
            failure, for auditability).
        validated_output: The validated AI output (only on success).
        score: The evaluation score 0..100 (only on success).
        error_message: A safe error message (only on failure).

    Returns:
        The AIEvaluation ORM object (refreshed).

    Raises:
        ValueError: If user is None, evaluation_id is not an int,
            new_status is unknown, or the field combinations are
            invalid.
        EvaluationNotFoundError: If the evaluation does not exist OR
            does not belong to the user.
        EvaluationLifecycleError: If the row is not in PENDING state.
        EvaluationPersistenceError: If the database operation fails.
    """
    if user is None:
        raise ValueError("User must not be None.")
    if not isinstance(evaluation_id, int) or isinstance(evaluation_id, bool):
        raise ValueError("evaluation_id must be an int.")
    if new_status not in (STATUS_COMPLETED, STATUS_FAILED):
        raise ValueError(
            f"new_status must be one of ({STATUS_COMPLETED}, {STATUS_FAILED})."
        )
    if new_status == STATUS_COMPLETED:
        if validated_output is None:
            raise ValueError("validated_output is required for COMPLETED status.")
        if score is None:
            raise ValueError("score is required for COMPLETED status.")
        if not isinstance(score, int) or isinstance(score, bool):
            raise ValueError("score must be an int.")
        if score < 0 or score > 100:
            raise ValueError("score must be in [0, 100].")
    if new_status == STATUS_FAILED:
        if error_message is None:
            raise ValueError("error_message is required for FAILED status.")
    if raw_ai_output is None:
        raise ValueError("raw_ai_output is required.")

    session: Session = _get_session()
    try:
        row = (
            session.query(AIEvaluation)
            .filter(
                AIEvaluation.id == evaluation_id,
                AIEvaluation.user_id == user.id,
            )
            .first()
        )
        if row is None:
            raise EvaluationNotFoundError(
                "Evaluation does not exist or does not belong to the user."
            )

        # No-op if the row is not in PENDING state. This enforces the
        # "no retry" invariant: a FAILED row remains FAILED, a
        # COMPLETED row remains COMPLETED.
        if row.status != STATUS_PENDING:
            return row

        row.status = new_status
        row.raw_ai_output = raw_ai_output
        if new_status == STATUS_COMPLETED:
            row.validated_output = validated_output
            row.score = score
            row.error_message = None
        else:
            row.validated_output = None
            row.score = None
            row.error_message = _truncate_error_message(error_message)

        try:
            session.flush()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning("Failed to flush evaluation status update.")
            raise EvaluationPersistenceError(
                "Failed to update evaluation."
            ) from exc

        try:
            session.commit()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning("Failed to commit evaluation status update.")
            raise EvaluationPersistenceError(
                "Failed to update evaluation."
            ) from exc

        session.refresh(row)
        return row
    except (EvaluationNotFoundError, EvaluationLifecycleError, EvaluationPersistenceError):
        raise
    except SQLAlchemyError as exc:
        try:
            session.rollback()
        except Exception:
            pass
        logger.warning("Unexpected database error while updating evaluation.")
        raise EvaluationPersistenceError(
            "Failed to update evaluation."
        ) from exc
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Public API: Read paths
# ---------------------------------------------------------------------------

def get_evaluations_for_attempt(
    user: User,
    mission_attempt_id: int,
) -> List[AIEvaluation]:
    """
    Return all AIEvaluation rows for the given attempt, scoped to the user.

    The caller MUST pass the authenticated User. Ownership is derived
    from the User object — never from any client-supplied identifier.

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
    if user is None:
        raise ValueError("User must not be None.")
    if not isinstance(mission_attempt_id, int) or isinstance(mission_attempt_id, bool):
        raise ValueError("mission_attempt_id must be an int.")

    session: Session = _get_session()
    try:
        return (
            session.query(AIEvaluation)
            .filter(
                AIEvaluation.mission_attempt_id == mission_attempt_id,
                AIEvaluation.user_id == user.id,
            )
            .order_by(AIEvaluation.id.asc())
            .all()
        )
    except SQLAlchemyError as exc:
        logger.warning("Failed to load evaluations for attempt.")
        raise EvaluationPersistenceError(
            "Failed to load evaluations."
        ) from exc
    finally:
        session.close()


def get_evaluation_by_type(
    user: User,
    mission_attempt_id: int,
    evaluation_type: str,
) -> Optional[AIEvaluation]:
    """
    Return a specific AIEvaluation row ONLY if it belongs to the user.

    The caller MUST pass the authenticated User. Ownership is derived
    from the User object — never from any client-supplied identifier.

    Args:
        user: The authenticated User.
        mission_attempt_id: The internal DB id of the MissionAttempt.
        evaluation_type: One of EVALUATION_TYPES.

    Returns:
        The AIEvaluation ORM object if it belongs to the user,
        else None.

    Raises:
        ValueError: If user is None, mission_attempt_id is not an int,
            or evaluation_type is unknown.
        EvaluationPersistenceError: If the database read fails.
    """
    if user is None:
        raise ValueError("User must not be None.")
    if not isinstance(mission_attempt_id, int) or isinstance(mission_attempt_id, bool):
        raise ValueError("mission_attempt_id must be an int.")
    if evaluation_type not in EVALUATION_TYPES:
        raise ValueError(
            f"evaluation_type must be one of {sorted(EVALUATION_TYPES)}."
        )

    session: Session = _get_session()
    try:
        return (
            session.query(AIEvaluation)
            .filter(
                AIEvaluation.mission_attempt_id == mission_attempt_id,
                AIEvaluation.evaluation_type == evaluation_type,
                AIEvaluation.user_id == user.id,
            )
            .first()
        )
    except SQLAlchemyError as exc:
        logger.warning("Failed to load evaluation by type.")
        raise EvaluationPersistenceError(
            "Failed to load evaluation."
        ) from exc
    finally:
        session.close()


__all__ = [
    "EvaluationPersistenceError",
    "EvaluationNotFoundError",
    "EvaluationLifecycleError",
    "create_pending_evaluation",
    "update_evaluation_status",
    "get_evaluations_for_attempt",
    "get_evaluation_by_type",
]
