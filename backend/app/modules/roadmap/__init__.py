"""
Roadmap Module
--------------
Backend foundation for personalized roadmap generation.

This module establishes the contract and service boundary for
generating a personalized learning roadmap for an authenticated user
based on their Profile (and, when available, their onboarding
conversation context).

Phase 2.4.1 — Roadmap Generation Foundation.
Phase 2.4.2 — Roadmap Persistence Foundation (Parts 1, 2, 3).
Phase 2.5   — Roadmap API / Application Boundary.
Phase 2.6   — Roadmap Nova Persona Integration.
Phase 2.7   — Roadmap Provider Boundary Hardening.
Phase 2.8   — Roadmap Modification & Rebuild Boundary Hardening.

Scope (this phase):
- Strict Pydantic schemas describing the roadmap data structure.
- A defensive prompt that instructs Nova to emit a fenced JSON block.
- A service-layer function `generate_roadmap(user)` that:
    * Loads the authenticated user's Profile.
    * Optionally loads onboarding conversation context.
    * Assembles messages using the existing Nova system prompt +
      roadmap prompt.
    * Calls the existing AI provider layer (no duplication).
    * Parses and validates the AI output defensively.
    * Returns a validated Roadmap object.
- A persistence service `save_roadmap_for_user(user, roadmap_or_result)`
  that persists a validated roadmap with 1:1 User -> Roadmap
  ownership and atomic transactions.
- A service-layer integration helper
  `generate_and_persist_roadmap_for_user(user)` that composes
  generation + persistence at the service layer (no router, no
  background job, no onboarding trigger).
- A service-layer integration helper
  `modify_and_persist_roadmap_for_user(user, roadmap_id, request)`
  that mediates a natural-language modification request through
  Nova and persists a new non-destructive version.
- A service-layer integration helper
  `rebuild_and_persist_roadmap_for_user(user)` that rebuilds the
  user's current roadmap from scratch via Nova and persists a new
  non-destructive version.

Out of scope (this phase):
- HTTP router / endpoints.
- Automatic triggering on onboarding completion.
- Frontend integration.
- Background / async generation.
- Job integrations, analytics, voice, or unrelated features.

This module does NOT:
- Accept a user_id from the client. Ownership is ALWAYS derived
  from the authenticated User passed in by the caller.
- Duplicate LiteLLM / provider logic. It reuses
  `app.modules.ai.providers.complete`.
- Create a second AI chat system. It reuses the existing Nova
  system prompt builder.
- Modify the onboarding state machine.
- Expose raw AI responses as API output.
- Destroy historical roadmap versions. Modifications and rebuilds
  always create a new version; the previous version is preserved
  with `is_active=False`.
"""

from app.modules.roadmap.integration import (
    RoadmapNotFoundError,
    generate_and_persist_roadmap_for_user,
    modify_and_persist_roadmap_for_user,
    rebuild_and_persist_roadmap_for_user,
)
from app.modules.roadmap.persistence import (
    RoadmapPersistenceError,
    get_roadmap_for_user,
    save_roadmap_for_user,
)
from app.modules.roadmap.schemas import (
    Roadmap,
    RoadmapGenerationResult,
    RoadmapModifyRequest,
    RoadmapModifyResponse,
    RoadmapPhase,
    RoadmapPhaseResponse,
    RoadmapRebuildRequest,
    RoadmapRebuildResponse,
    RoadmapResponse,
    RoadmapGenerateResponse,
    RoadmapVersionResponse,
)
from app.modules.roadmap.service import (
    RoadmapError,
    RoadmapProviderError,
    RoadmapValidationError,
    generate_roadmap,
)

__all__ = [
    # Schemas (internal)
    "Roadmap",
    "RoadmapPhase",
    "RoadmapGenerationResult",
    # API response schemas (Phase 2.5)
    "RoadmapPhaseResponse",
    "RoadmapResponse",
    "RoadmapGenerateResponse",
    # API request/response schemas (Phase 2.8)
    "RoadmapModifyRequest",
    "RoadmapModifyResponse",
    "RoadmapRebuildRequest",
    "RoadmapRebuildResponse",
    "RoadmapVersionResponse",
    # Service (generation)
    "generate_roadmap",
    # Persistence
    "save_roadmap_for_user",
    "get_roadmap_for_user",
    # Integration (generation + persistence)
    "generate_and_persist_roadmap_for_user",
    "modify_and_persist_roadmap_for_user",
    "rebuild_and_persist_roadmap_for_user",
    # Errors
    "RoadmapError",
    "RoadmapProviderError",
    "RoadmapValidationError",
    "RoadmapPersistenceError",
    "RoadmapNotFoundError",
]
