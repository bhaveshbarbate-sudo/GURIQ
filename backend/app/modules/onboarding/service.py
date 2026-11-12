"""
Onboarding Service
------------------
Service-layer logic for the onboarding module.

Responsibilities:
- Look up or lazily create the OnboardingState for the authenticated user.
- Start onboarding (transition not_started -> in_progress, mint a
  conversation_id, set current_stage to the first stage).
- Advance onboarding to the next stage (with optional explicit target).
- Complete onboarding (transition in_progress -> completed).
- Enforce valid state transitions.
- Safe database transaction handling (commit / rollback / close).

This module reuses:
- app.database.session.SessionLocal
- app.modules.users.models.User
- app.modules.ai.memory.memory (for conversation_id generation)

It does NOT:
- Create new database engines or sessions.
- Implement API endpoints or FastAPI dependencies.
- Accept a user_id from the client. Ownership is ALWAYS derived
  from the authenticated User passed in by the caller.
- Implement conversational intelligence, profile extraction, or
  roadmap generation. Those belong to later phases.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.modules.ai.memory import memory as ai_memory
from app.modules.ai.persistence import create_conversation
from app.modules.onboarding.models import (
    ONBOARDING_STAGE_GOAL,
    ONBOARDING_STAGE_IDENTITY,
    ONBOARDING_STAGE_LEARNING_PROFILE,
    ONBOARDING_STAGE_ORDER,
    ONBOARDING_STAGES,
    ONBOARDING_STATUS_COMPLETED,
    ONBOARDING_STATUS_IN_PROGRESS,
    ONBOARDING_STATUS_NOT_STARTED,
    ONBOARDING_STATUSES,
    OnboardingState,
)
from app.modules.users.models import User


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Domain errors
# ---------------------------------------------------------------------------

class OnboardingError(Exception):
    """Base class for onboarding service errors."""


class InvalidOnboardingTransition(OnboardingError):
    """Raised when an onboarding state transition is not allowed."""


class OnboardingPersistenceError(OnboardingError):
    """Raised when the onboarding state cannot be persisted."""


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_session(user: Optional[User] = None):
    """Return a new database session from the existing SessionLocal factory.

    If user is provided, sets RLS context for that user.
    Returns a context manager that yields the session.
    """
    from app.database.session import get_user_scoped_session
    return get_user_scoped_session(user.id if user else None)


def _create_onboarding_conversation(session: Session, user: User) -> str:
    """
    Create a new database-backed conversation for onboarding.

    Returns the integer conversation ID as a string for storage in
    OnboardingState.conversation_id.
    """
    conversation = create_conversation(session, user, title="Onboarding Conversation")
    return str(conversation.id)


def _next_stage(current: Optional[str]) -> str:
    """
    Return the next stage in the canonical order.

    If `current` is None or the first stage, returns the first stage.
    If `current` is the last stage, returns the last stage (caller
    should treat this as "no further advancement" and complete instead).

    Args:
        current: The current stage, or None.

    Returns:
        The next stage string.
    """
    if current is None:
        return ONBOARDING_STAGE_ORDER[0]
    try:
        idx = ONBOARDING_STAGE_ORDER.index(current)
    except ValueError:
        return ONBOARDING_STAGE_ORDER[0]
    if idx + 1 >= len(ONBOARDING_STAGE_ORDER):
        return ONBOARDING_STAGE_ORDER[-1]
    return ONBOARDING_STAGE_ORDER[idx + 1]


# ---------------------------------------------------------------------------
# State lookup
# ---------------------------------------------------------------------------

def get_state_for_user(user: User) -> OnboardingState:
    """
    Return the OnboardingState for the given authenticated user.

    If the user has no OnboardingState yet, a new one is created in
    the `not_started` state and returned. The new row is persisted
    so subsequent reads do not need to create it again.

    The caller MUST pass the authenticated User. Ownership is derived
    from the User object — never from any client-supplied identifier.

    Args:
        user: The authenticated User.

    Returns:
        The OnboardingState for the user.

    Raises:
        ValueError: If user is None.
        OnboardingPersistenceError: If the database operation fails.
    """
    if user is None:
        raise ValueError("User must not be None.")

    with _get_session(user) as session:
        try:
            state = (
                session.query(OnboardingState)
                .filter(OnboardingState.user_id == user.id)
                .first()
            )
            if state is None:
                state = OnboardingState(
                    user_id=user.id,
                    status=ONBOARDING_STATUS_NOT_STARTED,
                    current_stage=None,
                    conversation_id=None,
                    started_at=None,
                    completed_at=None,
                )
                session.add(state)
                try:
                    session.commit()
                except SQLAlchemyError:
                    session.rollback()
                    raise OnboardingPersistenceError(
                        "Failed to persist onboarding state."
                    )
                session.refresh(state)
            return state
        except OnboardingPersistenceError:
            raise
        except SQLAlchemyError:
            try:
                session.rollback()
            except Exception:
                pass
            raise OnboardingPersistenceError("Failed to load onboarding state.")


# ---------------------------------------------------------------------------
# Start onboarding
# ---------------------------------------------------------------------------

def start_onboarding(user: User) -> OnboardingState:
    """
    Start onboarding for the authenticated user.

    Behavior:
    - If the user has no OnboardingState, one is created.
    - If the user is already in_progress, the existing state is
      returned unchanged (idempotent — supports partial recovery).
    - If the user is already completed, raises InvalidOnboardingTransition.
    - Otherwise, transitions to in_progress, sets current_stage to
      the first stage (identity), mints a new conversation_id, and
      sets started_at to now.

    The caller MUST pass the authenticated User. Ownership is derived
    from the User object — never from any client-supplied identifier.

    Args:
        user: The authenticated User.

    Returns:
        The updated OnboardingState.

    Raises:
        ValueError: If user is None.
        InvalidOnboardingTransition: If onboarding is already completed.
        OnboardingPersistenceError: If the database operation fails.
    """
    if user is None:
        raise ValueError("User must not be None.")

    with _get_session(user) as session:
        try:
            state = (
                session.query(OnboardingState)
                .filter(OnboardingState.user_id == user.id)
                .first()
            )
            if state is None:
                state = OnboardingState(
                    user_id=user.id,
                    status=ONBOARDING_STATUS_NOT_STARTED,
                    current_stage=None,
                    conversation_id=None,
                    started_at=None,
                    completed_at=None,
                )
                session.add(state)
                session.flush()

            if state.status == ONBOARDING_STATUS_COMPLETED:
                raise InvalidOnboardingTransition(
                    "Onboarding has already been completed."
                )

            if state.status == ONBOARDING_STATUS_IN_PROGRESS:
                # Idempotent: return existing state unchanged.
                session.commit()
                session.refresh(state)
                return state

            # Transition not_started -> in_progress.
            state.status = ONBOARDING_STATUS_IN_PROGRESS
            state.current_stage = ONBOARDING_STAGE_IDENTITY
            state.conversation_id = _create_onboarding_conversation(session, user)
            state.started_at = datetime.utcnow()
            state.completed_at = None

            try:
                session.commit()
            except Exception as e:
                session.rollback()
                print(f"ERROR: Exception in onboarding operation: {e}")
                logger.error(f"ERROR: Exception in onboarding operation: {e}")
                raise
            session.refresh(state)
            return state
        except (InvalidOnboardingTransition, OnboardingPersistenceError):
            raise
        except SQLAlchemyError:
            try:
                session.rollback()
            except Exception:
                pass
            raise OnboardingPersistenceError("Failed to start onboarding.")


# ---------------------------------------------------------------------------
# Advance onboarding
# ---------------------------------------------------------------------------

def advance_onboarding(
    user: User,
    target_stage: Optional[str] = None,
) -> OnboardingState:
    """
    Advance onboarding to the next stage for the authenticated user.

    Behavior:
    - If the user has no OnboardingState, one is created in
      not_started state, then onboarding is started (so the user
      lands on the first stage).
    - If the user is not_started, onboarding is started first.
    - If the user is completed, raises InvalidOnboardingTransition.
    - If `target_stage` is provided, it must be one of the known
      stages and must be at or after the current stage in the
      canonical order. Otherwise, InvalidOnboardingTransition is
      raised.
    - If `target_stage` is omitted, the next stage in the canonical
      order is used. If the user is already on the last stage, the
      current stage is returned unchanged (caller should call
      complete_onboarding to finish).

    The caller MUST pass the authenticated User. Ownership is derived
    from the User object — never from any client-supplied identifier.

    Args:
        user: The authenticated User.
        target_stage: Optional explicit target stage.

    Returns:
        The updated OnboardingState.

    Raises:
        ValueError: If user is None or target_stage is invalid.
        InvalidOnboardingTransition: If the transition is not allowed.
        OnboardingPersistenceError: If the database operation fails.
    """
    if user is None:
        raise ValueError("User must not be None.")

    if target_stage is not None and target_stage not in ONBOARDING_STAGES:
        raise ValueError(
            "target_stage must be one of: identity, goal, learning_profile."
        )

    with _get_session(user) as session:
        try:
            state = (
                session.query(OnboardingState)
                .filter(OnboardingState.user_id == user.id)
                .first()
            )
            if state is None:
                state = OnboardingState(
                    user_id=user.id,
                    status=ONBOARDING_STATUS_NOT_STARTED,
                    current_stage=None,
                    conversation_id=None,
                    started_at=None,
                    completed_at=None,
                )
                session.add(state)
                session.flush()

            if state.status == ONBOARDING_STATUS_COMPLETED:
                raise InvalidOnboardingTransition(
                    "Onboarding has already been completed."
                )

            # If not yet started, start it first.
            if state.status == ONBOARDING_STATUS_NOT_STARTED:
                state.status = ONBOARDING_STATUS_IN_PROGRESS
                state.current_stage = ONBOARDING_STAGE_IDENTITY
                state.conversation_id = _create_onboarding_conversation(session, user)
                state.started_at = datetime.utcnow()
                state.completed_at = None

            # Determine the next stage.
            if target_stage is None:
                next_stage = _next_stage(state.current_stage)
            else:
                # Validate that target_stage is at or after current_stage.
                current_idx = (
                    ONBOARDING_STAGE_ORDER.index(state.current_stage)
                    if state.current_stage in ONBOARDING_STAGE_ORDER
                    else -1
                )
                target_idx = ONBOARDING_STAGE_ORDER.index(target_stage)
                if target_idx < current_idx:
                    raise InvalidOnboardingTransition(
                        "Cannot move onboarding backwards."
                    )
                next_stage = target_stage

            state.current_stage = next_stage

            try:
                session.commit()
            except Exception as e:
                session.rollback()
                print(f"ERROR: Exception in onboarding operation: {e}")
                logger.error(f"ERROR: Exception in onboarding operation: {e}")
                raise
            session.refresh(state)
            return state
        except (InvalidOnboardingTransition, OnboardingPersistenceError):
            raise
        except SQLAlchemyError:
            try:
                session.rollback()
            except Exception:
                pass
            raise OnboardingPersistenceError("Failed to advance onboarding.")


# ---------------------------------------------------------------------------
# Complete onboarding
# ---------------------------------------------------------------------------

def complete_onboarding(user: User) -> OnboardingState:
    """
    Complete onboarding for the authenticated user.

    Behavior:
    - If the user has no OnboardingState, one is created in
      not_started state, then onboarding is started and immediately
      completed (so the user lands on the completed state).
    - If the user is already completed, the existing state is
      returned unchanged (idempotent).
    - Otherwise, transitions to completed, sets completed_at to now,
      and leaves current_stage as-is (it represents the last stage
      the user was on).

    The caller MUST pass the authenticated User. Ownership is derived
    from the User object — never from any client-supplied identifier.

    Args:
        user: The authenticated User.

    Returns:
        The updated OnboardingState.

    Raises:
        ValueError: If user is None.
        OnboardingPersistenceError: If the database operation fails.
    """
    print(f"DEBUG: complete_onboarding called with user {user.id if user else None}")
    if user is None:
        raise ValueError("User must not be None.")

    print("DEBUG: About to get session")
    with _get_session(user) as session:
        print(f"DEBUG: Got session: {session}")
        print(f"DEBUG: Session bind: {session.get_bind()}")
        print(f"DEBUG: Session bind engine URL: {session.get_bind().url}")
        from sqlalchemy import inspect
        bind = session.get_bind()
        inspector = inspect(bind)
        tables = inspector.get_table_names()
        print(f"DEBUG: Tables in bind: {tables}")
        try:
            state = (
                session.query(OnboardingState)
                .filter(OnboardingState.user_id == user.id)
                .first()
            )
            if state is None:
                state = OnboardingState(
                    user_id=user.id,
                    status=ONBOARDING_STATUS_NOT_STARTED,
                    current_stage=None,
                    conversation_id=None,
                    started_at=None,
                    completed_at=None,
                )
                session.add(state)
                session.flush()

            if state.status == ONBOARDING_STATUS_COMPLETED:
                # Idempotent: return existing state unchanged.
                session.commit()
                session.refresh(state)
                return state

            # Transition to completed.
            state.status = ONBOARDING_STATUS_COMPLETED
            state.completed_at = datetime.utcnow()
            # If we were not_started, also set started_at for consistency.
            if state.started_at is None:
                state.started_at = state.completed_at
            # If current_stage is None, set it to the last stage so the
            # response is well-formed.
            if state.current_stage is None:
                state.current_stage = ONBOARDING_STAGE_LEARNING_PROFILE

            try:
                session.commit()
            except Exception as e:
                session.rollback()
                print(f"ERROR: Exception in onboarding operation: {e}")
                logger.error(f"ERROR: Exception in onboarding operation: {e}")
                raise
            session.refresh(state)
            return state
        except OnboardingPersistenceError:
            raise
        except SQLAlchemyError as e:
            try:
                session.rollback()
            except Exception:
                pass
            print(f"ERROR: SQLAlchemyError in complete_onboarding: {type(e).__name__}: {e}")
            logger.error(f"ERROR: SQLAlchemyError in complete_onboarding: {type(e).__name__}: {e}")
            raise OnboardingPersistenceError("Failed to complete onboarding.") from e


# ---------------------------------------------------------------------------
# Public constants (re-exported for convenience)
# ---------------------------------------------------------------------------

__all__ = [
    "ONBOARDING_STATUS_NOT_STARTED",
    "ONBOARDING_STATUS_IN_PROGRESS",
    "ONBOARDING_STATUS_COMPLETED",
    "ONBOARDING_STATUSES",
    "ONBOARDING_STAGE_IDENTITY",
    "ONBOARDING_STAGE_GOAL",
    "ONBOARDING_STAGE_LEARNING_PROFILE",
    "ONBOARDING_STAGES",
    "ONBOARDING_STAGE_ORDER",
    "OnboardingError",
    "InvalidOnboardingTransition",
    "OnboardingPersistenceError",
    "get_state_for_user",
    "start_onboarding",
    "advance_onboarding",
    "complete_onboarding",
]
