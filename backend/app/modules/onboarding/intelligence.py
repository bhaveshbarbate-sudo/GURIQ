"""
Onboarding Intelligence
-----------------------
Server-side, defensive evaluation of onboarding stage completion and
safe advancement of the existing onboarding state machine.

Design:
- The user's Profile (populated by Phase 2.2 signal extraction) is the
  single source of truth for "what we know about the user".
- This module reads the Profile, evaluates whether the CURRENT stage
  has gathered sufficient information, and (if so) advances the
  existing OnboardingState via the existing onboarding service.
- All operations are ownership-scoped: the authenticated User is the
  only identity used. The client cannot supply a user_id.
- All operations are defensive: any error is caught and logged. The
  chat flow and onboarding state are never corrupted by an
  intelligence failure.

Stage-completion criteria (intentionally minimal — Nova should be
conversational, not interrogative):

  identity:
    - name is present (non-empty string)

  goal:
    - future_goal is present (non-empty string)

  learning_profile:
    - skills OR interests is present (non-empty string)

After `learning_profile` is complete, onboarding transitions to
`completed` and the existing completion timestamp is set. The
existing conversation is preserved. No roadmap is generated here.

This module does NOT:
- Create a second state machine.
- Create a second conversation/memory system.
- Accept a user_id from the client.
- Generate a roadmap.
- Modify the Profile directly (that is the extraction layer's job).
- Implement API endpoints.
"""

from __future__ import annotations

import logging
from typing import Optional

from app.modules.onboarding.models import (
    ONBOARDING_STAGE_GOAL,
    ONBOARDING_STAGE_IDENTITY,
    ONBOARDING_STAGE_LEARNING_PROFILE,
    ONBOARDING_STAGE_ORDER,
    ONBOARDING_STATUS_COMPLETED,
    ONBOARDING_STATUS_IN_PROGRESS,
    OnboardingState,
)
from app.modules.onboarding.service import (
    advance_onboarding,
    complete_onboarding,
    get_state_for_user,
)
from app.modules.users.models import Profile, User
from app.modules.users.service import get_profile_for_user


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Stage-completion criteria
# ---------------------------------------------------------------------------

def _has_text(value: Optional[str]) -> bool:
    """Return True if value is a non-empty, non-whitespace string."""
    return isinstance(value, str) and value.strip() != ""


def is_identity_complete(profile: Optional[Profile]) -> bool:
    """
    The identity stage is complete when the user's name is known.

    Args:
        profile: The user's Profile (may be None).

    Returns:
        True if profile.name is a non-empty string.
    """
    if profile is None:
        return False
    return _has_text(getattr(profile, "name", None))


def is_goal_complete(profile: Optional[Profile]) -> bool:
    """
    The goal stage is complete when the user's future goal is known.

    Args:
        profile: The user's Profile (may be None).

    Returns:
        True if profile.future_goal is a non-empty string.
    """
    if profile is None:
        return False
    return _has_text(getattr(profile, "future_goal", None))


def is_learning_profile_complete(profile: Optional[Profile]) -> bool:
    """
    The learning_profile stage is complete when the user has shared
    at least one of: skills, interests.

    We intentionally accept EITHER skills OR interests (not both) so
    Nova can be conversational rather than interrogative. A user who
    only mentions what they're learning is enough; a user who only
    mentions what they're interested in is also enough.

    Args:
        profile: The user's Profile (may be None).

    Returns:
        True if profile.skills or profile.interests is a non-empty string.
    """
    if profile is None:
        return False
    return _has_text(getattr(profile, "skills", None)) or _has_text(
        getattr(profile, "interests", None)
    )


_STAGE_COMPLETENESS = {
    ONBOARDING_STAGE_IDENTITY: is_identity_complete,
    ONBOARDING_STAGE_GOAL: is_goal_complete,
    ONBOARDING_STAGE_LEARNING_PROFILE: is_learning_profile_complete,
}


def evaluate_stage_completion(
    profile: Optional[Profile],
    stage: Optional[str],
) -> bool:
    """
    Return True if the given stage has gathered sufficient information.

    Args:
        profile: The user's Profile (may be None).
        stage: The current stage (one of identity / goal / learning_profile).

    Returns:
        True if the stage is complete, False otherwise (including when
        stage is None or unknown).
    """
    if not stage or not isinstance(stage, str):
        return False
    fn = _STAGE_COMPLETENESS.get(stage)
    if fn is None:
        return False
    try:
        return bool(fn(profile))
    except Exception:
        # Defensive: a buggy evaluator must never break the chat flow.
        logger.warning("Stage evaluator raised; treating as incomplete.")
        return False


# ---------------------------------------------------------------------------
# Advancement
# ---------------------------------------------------------------------------

def _next_stage_name(current: Optional[str]) -> Optional[str]:
    """
    Return the next stage in the canonical order, or None if current
    is the last stage.
    """
    if current is None:
        return ONBOARDING_STAGE_ORDER[0]
    try:
        idx = ONBOARDING_STAGE_ORDER.index(current)
    except ValueError:
        return ONBOARDING_STAGE_ORDER[0]
    if idx + 1 >= len(ONBOARDING_STAGE_ORDER):
        return None
    return ONBOARDING_STAGE_ORDER[idx + 1]


def _load_state(user: User) -> Optional[OnboardingState]:
    """
    Load the OnboardingState for the authenticated user.

    Returns None on any error (defensive — never break the chat flow).
    """
    if user is None:
        return None
    try:
        return get_state_for_user(user)
    except Exception:
        logger.warning("Failed to load onboarding state for intelligence.")
        return None


def _load_profile(user: User) -> Optional[Profile]:
    """
    Load the Profile for the authenticated user.

    Returns None on any error or if no profile exists yet.
    """
    if user is None:
        return None
    try:
        return get_profile_for_user(user)
    except Exception:
        logger.warning("Failed to load profile for intelligence.")
        return None


def evaluate_and_advance(user: User) -> Optional[OnboardingState]:
    """
    Evaluate the current onboarding stage and advance the state machine
    if the stage is complete.

    Behavior:
    - If the user is None, returns None (no-op).
    - If the user has no onboarding state, returns None (no-op).
    - If onboarding is already completed, returns the existing state
      (idempotent — never re-completes).
    - If onboarding is not_started, returns None (no-op — the user
      must explicitly start onboarding).
    - Loads the user's Profile (the source of truth for "what we know").
    - If the current stage is complete:
        - If the current stage is the LAST stage, calls
          `complete_onboarding(user)` (idempotent).
        - Otherwise, calls `advance_onboarding(user)` to move to the
          next stage (forward-only).
    - If the current stage is NOT complete, returns the existing state
      unchanged (Nova should continue the conversation).
    - Any exception is caught and logged; the chat flow is never broken.

    Args:
        user: The authenticated User.

    Returns:
        The (possibly updated) OnboardingState, or None on no-op / error.
    """
    if user is None:
        return None

    state = _load_state(user)
    if state is None:
        return None

    # Idempotency: never re-complete.
    if state.status == ONBOARDING_STATUS_COMPLETED:
        return state

    # Only act on in_progress onboarding.
    if state.status != ONBOARDING_STATUS_IN_PROGRESS:
        return state

    current_stage = state.current_stage
    if current_stage is None:
        # Defensive: in_progress should always have a current_stage.
        # If it doesn't, treat as no-op rather than guessing.
        return state

    profile = _load_profile(user)

    is_complete = evaluate_stage_completion(profile, current_stage)
    if not is_complete:
        # Stage not yet complete — Nova should continue the conversation.
        return state

    # Stage is complete. Decide: advance or complete.
    next_stage = _next_stage_name(current_stage)

    try:
        if next_stage is None:
            # Last stage complete -> complete onboarding.
            new_state = complete_onboarding(user)
            logger.info(
                "Onboarding auto-completed for user_id=%s after stage=%s.",
                getattr(user, "id", None),
                current_stage,
            )
            return new_state
        else:
            # Advance to next stage.
            new_state = advance_onboarding(user, target_stage=next_stage)
            logger.info(
                "Onboarding auto-advanced for user_id=%s: %s -> %s.",
                getattr(user, "id", None),
                current_stage,
                next_stage,
            )
            return new_state
    except Exception:
        # Defensive: a failed advancement must never break the chat flow
        # or corrupt the existing state. The state machine is unchanged.
        logger.warning(
            "Failed to auto-advance onboarding for user_id=%s at stage=%s.",
            getattr(user, "id", None),
            current_stage,
        )
        return state


__all__ = [
    "is_identity_complete",
    "is_goal_complete",
    "is_learning_profile_complete",
    "evaluate_stage_completion",
    "evaluate_and_advance",
]
