"""
Introduction Service
--------------------
Service-layer logic for the introduction setup flow.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.modules.onboarding.models import OnboardingState
from app.modules.users.models import User


logger = logging.getLogger(__name__)


class IntroductionError(Exception):
    """Base class for introduction service errors."""


class IntroductionPersistenceError(IntroductionError):
    """Raised when introduction data cannot be persisted."""


def get_intro_state(user: User) -> dict[str, Any]:
    """
    Return the introduction state for the authenticated user.

    Args:
        user: The authenticated User.

    Returns:
        Dict with 'completed', 'name', 'focus_area', 'goal', 'challenge', 'daily_time'.
    """
    if user is None:
        raise ValueError("User must not be None.")

    session: Session = SessionLocal()
    try:
        state = (
            session.query(OnboardingState)
            .filter(OnboardingState.user_id == user.id)
            .first()
        )

        if state is None:
            # No onboarding state yet — intro is definitely not completed
            return {
                "completed": False,
                "name": None,
                "focus_area": None,
                "goal": None,
                "challenge": None,
                "daily_time": None,
            }

        intro_data = state.intro_data or {}
        return {
            "completed": bool(state.intro_completed),
            "name": intro_data.get("name"),
            "focus_area": intro_data.get("focus_area"),
            "goal": intro_data.get("goal"),
            "challenge": intro_data.get("challenge"),
            "daily_time": intro_data.get("daily_time"),
        }
    except SQLAlchemyError as exc:
        logger.error("Failed to load introduction state: %s", exc)
        raise IntroductionPersistenceError("Could not load introduction state.")
    finally:
        session.close()


def submit_intro_data(user: User, data: dict[str, Any]) -> None:
    """
    Persist introduction data for the authenticated user.

    Creates or updates the onboarding state's intro_data JSON and
    sets intro_completed=True.

    Args:
        user: The authenticated User.
        data: Dict with keys: name, focus_area, goal, challenge, daily_time.
    """
    if user is None:
        raise ValueError("User must not be None.")

    session: Session = SessionLocal()
    try:
        state = (
            session.query(OnboardingState)
            .filter(OnboardingState.user_id == user.id)
            .first()
        )

        if state is None:
            # Create onboarding state if it doesn't exist
            state = OnboardingState(
                user_id=user.id,
                intro_completed=True,
                intro_data=data,
            )
            session.add(state)
        else:
            # Update existing state
            current_data = state.intro_data or {}
            current_data.update(data)
            state.intro_data = current_data
            state.intro_completed = True

        session.commit()
    except SQLAlchemyError:
        session.rollback()
        raise IntroductionPersistenceError("Could not persist introduction data.")
    finally:
        session.close()
