"""
Missions Module
---------------
Phase 2.9a — Mission System Foundation.

This module provides the data model, persistence, generation, and
HTTP boundary for the Daily Mission System.

Scope (Phase 2.9a):
- Mission data model and persistence.
- Mission generation from the user's active roadmap milestones.
- HTTP API boundary: POST /missions and GET /missions/today.

Out of scope (deferred to later phases):
- Mission completion, attempts, reflections.
- Nova reflection evaluation.
- Growth score, streaks, XP, achievements.
- Weekly reviews.
- Frontend UI.
"""

from app.modules.missions.models import Mission
from app.modules.missions.schemas import (
    MissionCreateResponse,
    MissionResponse,
    MissionsTodayResponse,
)
from app.modules.missions.integration import (
    MissionError,
    MissionNotFoundError,
    MissionPersistenceError,
    MissionProviderError,
    MissionValidationError,
    generate_and_persist_missions_for_user,
    get_todays_missions_for_user,
)

__all__ = [
    # Models
    "Mission",
    # Schemas
    "MissionResponse",
    "MissionCreateResponse",
    "MissionsTodayResponse",
    # Integration
    "generate_and_persist_missions_for_user",
    "get_todays_missions_for_user",
    # Errors
    "MissionError",
    "MissionValidationError",
    "MissionProviderError",
    "MissionPersistenceError",
    "MissionNotFoundError",
]
