"""
Onboarding -> Roadmap Integration
---------------------------------
Application-layer integration between onboarding completion and
roadmap generation.

Responsibilities:
- Provide the smallest clean service-level integration that allows:
    Authenticated User
        -> complete_onboarding(user)
        -> generate_and_persist_roadmap_for_user(user)
        -> (OnboardingState, Roadmap)
- Preserve existing boundaries:
    * Onboarding router -> Onboarding service -> OnboardingState
    * Onboarding integration -> Roadmap integration -> Roadmap service
      -> Roadmap persistence
- Do NOT create a second AI pipeline.
- Do NOT duplicate provider logic.
- Do NOT duplicate roadmap generation or persistence logic.
- Do NOT move onboarding logic into the roadmap module.
- Do NOT modify the working onboarding or roadmap implementations.

Failure handling:
- If onboarding is not yet completed, raise OnboardingIncompleteError
  (a domain-level error). The roadmap is NEVER generated.
- If onboarding completion fails, the original
  OnboardingPersistenceError is re-raised unchanged. The roadmap is
  NEVER generated.
- If roadmap generation fails, the original domain error
  (RoadmapValidationError, RoadmapProviderError, or ValueError) is
  re-raised unchanged. The onboarding state is already persisted.
- If roadmap persistence fails, the original RoadmapPersistenceError
  is re-raised unchanged. The onboarding state is already persisted.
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
  `generate_and_persist_roadmap_for_user` (Pydantic) before being
  passed to persistence.
- No API keys, JWTs, passwords, provider raw responses, or
  unnecessary personal information are logged.

Idempotency / 1:1 ownership:
- The roadmap integration helper enforces 1:1 User -> Roadmap
  ownership at the persistence layer. Calling this integration
  multiple times for the same user will REPLACE the existing
  roadmap in place (preserving id and created_at), not create
  duplicates. This is the correct behavior for re-completing
  onboarding.
- This integration does NOT introduce any new persistence logic.
"""

from __future__ import annotations

import logging
from typing import Tuple

from app.modules.onboarding.models import (
    ONBOARDING_STATUS_COMPLETED,
    OnboardingState,
)
from app.modules.onboarding.service import (
    OnboardingError,
    OnboardingPersistenceError,
    complete_onboarding,
)
from app.modules.roadmap.integration import (
    RoadmapError,
    RoadmapPersistenceError,
    RoadmapProviderError,
    RoadmapValidationError,
    generate_and_persist_roadmap_for_user,
)
from app.modules.roadmap.models import Roadmap
from app.modules.users.models import User


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Domain errors
# ---------------------------------------------------------------------------
#
# This module introduces ONE new domain error:
#
#   - OnboardingIncompleteError (OnboardingError)
#       Raised when the integration is invoked but the user's
#       onboarding state is not yet in the "completed" status.
#       This is a domain-level error (not an HTTP error). The
#       router is responsible for translating it to an appropriate
#       HTTP status code (409 Conflict).
#
# All other errors are re-raised unchanged from the underlying
# services:
#
#   - OnboardingPersistenceError (OnboardingError)
#       Raised when the onboarding state cannot be persisted.
#
#   - ValueError
#       Raised when the caller passes a None user. This is a
#       programming error and is safe to expose.
#
#   - RoadmapValidationError (RoadmapError)
#       Raised when the AI output is malformed or fails Pydantic
#       validation, or when required user profile data is missing.
#
#   - RoadmapProviderError (RoadmapError)
#       Raised when the AI provider call fails (auth, rate limit,
#       timeout, unavailable, response error).
#
#   - RoadmapPersistenceError
#       Raised when the validated roadmap cannot be persisted to
#       the database.


class OnboardingIncompleteError(OnboardingError):
    """
    Raised when the onboarding -> roadmap integration is invoked
    but the user's onboarding state is not yet in the "completed"
    status.

    This is a domain-level error. The router is responsible for
    translating it to an appropriate HTTP status code (409 Conflict).
    """


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def complete_onboarding_and_generate_roadmap(
    user: User,
) -> Tuple[OnboardingState, Roadmap]:
    """
    Complete onboarding for the authenticated user and then
    generate + persist a personalized roadmap.

    Flow:
        1. Call `complete_onboarding(user)` to transition the
           OnboardingState to "completed". This step is idempotent:
           if onboarding is already completed, the existing state
           is returned unchanged.
        2. If onboarding completion fails for any reason, re-raise
           the original domain error. The roadmap is NEVER generated.
        3. After successful completion, call
           `generate_and_persist_roadmap_for_user(user)` to produce
           and persist the roadmap. This step enforces 1:1 User ->
           Roadmap ownership and is fully transactional.
        4. Return a tuple of (OnboardingState, Roadmap).

    The caller MUST pass the authenticated User. Ownership is
    ALWAYS derived from the User object — never from any
    client-supplied identifier.

    Args:
        user: The authenticated User.

    Returns:
        A tuple of (OnboardingState, Roadmap) where:
          - OnboardingState is the user's onboarding state after
            completion (status == "completed").
          - Roadmap is the persisted roadmap ORM object.

    Raises:
        ValueError: If user is None.
        OnboardingPersistenceError: If the onboarding state cannot
            be persisted.
        RoadmapValidationError: If the AI output is malformed or
            required profile data is missing.
        RoadmapProviderError: If the AI provider call fails.
        RoadmapPersistenceError: If the validated roadmap cannot
            be persisted to the database.
    """
    logger.debug(f"Integration: Starting for user {user.id if user else None}")
    if user is None:
        raise ValueError("User must not be None.")

    # Step 1: Complete onboarding.
    # If this raises, the roadmap is NEVER generated.
    logger.debug("Integration: Step 1 - Calling complete_onboarding")
    try:
        state = complete_onboarding(user)
        logger.debug(f"Integration: Step 1 - Onboarding state after completion: status={state.status}")
    except Exception as e:
        logger.error(f"Integration: Step 1 - Exception in complete_onboarding: {e}", exc_info=True)
        raise

    # Step 2: Defensive check — the onboarding state must be
    # "completed" before we generate a roadmap. complete_onboarding
    # is idempotent and always returns a state with status ==
    # "completed" (either freshly transitioned or already completed),
    # but we verify defensively to make the contract explicit and
    # to protect against future changes to complete_onboarding.
    if state.status != ONBOARDING_STATUS_COMPLETED:
        raise OnboardingIncompleteError(
            "Onboarding must be completed before a roadmap can be "
            "generated."
        )

    # Step 3: Generate and persist the roadmap.
    # The roadmap integration helper enforces 1:1 User -> Roadmap
    # ownership at the persistence layer. Any failure is translated
    # to a safe domain error.
    logger.debug("Integration: Step 3 - Calling generate_and_persist_roadmap_for_user")
    try:
        roadmap = generate_and_persist_roadmap_for_user(user)
        logger.debug(f"Integration: Step 3 - Roadmap generated: id={roadmap.id if roadmap else None}")
    except Exception as e:
        logger.error(f"Integration: Step 3 - Exception in generate_and_persist_roadmap_for_user: {e}", exc_info=True)
        raise

    return state, roadmap


__all__ = [
    "complete_onboarding_and_generate_roadmap",
    # Re-exported for convenience so callers can catch them from
    # the integration module without importing the sub-modules.
    "OnboardingError",
    "OnboardingIncompleteError",
    "OnboardingPersistenceError",
    "RoadmapError",
    "RoadmapValidationError",
    "RoadmapProviderError",
    "RoadmapPersistenceError",
]
