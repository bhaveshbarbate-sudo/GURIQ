"""
Onboarding Module
-----------------
Backend foundation for the Nova onboarding conversation.

This module provides:
- Persistent onboarding state (status, current stage, conversation ID).
- Service-layer logic for starting, advancing, and completing onboarding.
- API endpoints under /api/v1/onboarding/.
- Application-layer integration between onboarding completion and
  roadmap generation (Phase 2.6).

This phase establishes the FOUNDATION only:
- It does NOT implement conversational intelligence.
- It does NOT extract profile fields from the conversation.
- It does NOT generate roadmaps directly (it delegates to the
  roadmap module's integration helper).
- It does NOT persist conversation memory to the database.

The actual onboarding conversation is conducted via the existing
AI chat endpoint (/api/v1/ai/chat) using the conversation_id
returned by this module. This module only manages the state machine
and the conversation identity.
"""

from app.modules.onboarding.integration import (
    OnboardingIncompleteError,
    complete_onboarding_and_generate_roadmap,
)


__all__ = [
    "OnboardingIncompleteError",
    "complete_onboarding_and_generate_roadmap",
]
