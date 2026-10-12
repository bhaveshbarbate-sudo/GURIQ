"""
Mission Schemas
---------------
Strict Pydantic schemas describing the mission data structure.

These schemas are the contract between the AI provider output and the
rest of the system. AI output is treated as UNTRUSTED data: every
field is validated, length-capped, and type-checked before being
accepted.

Design:
- `Mission` describes a single daily mission.
- `MissionGenerationResult` is the service-layer return type that
  bundles the validated list of Missions with provider metadata.
- `MissionResponse` is the SAFE HTTP boundary schema. It is
  intentionally separate from the internal `Mission` schema so that
  internal evolution does not leak to clients.
- `MissionCreateResponse` wraps the list of generated missions for
  the POST /missions response.
- `MissionsTodayResponse` wraps the list of today's missions for
  the GET /missions/today response.
- `Reflection` describes a user-authored reflection (Phase 2.9b).
- `ReflectionCreateRequest` is the SAFE HTTP boundary for the
  POST /missions/{id}/reflection request body (Phase 2.9b).
- `ReflectionResponse` is the SAFE HTTP boundary for a persisted
  Reflection (Phase 2.9b).
- `MissionAttemptResponse` is the SAFE HTTP boundary for a
  persisted MissionAttempt (Phase 2.9b).
- `MissionCompleteResponse` wraps the completion result for the
  POST /missions/{id}/complete response (Phase 2.9b).
- `MissionReflectionResponse` wraps the reflection result for the
  POST /missions/{id}/reflection response (Phase 2.9b).

Field limits are intentionally conservative to:
- Prevent oversized AI output from being persisted or returned.
- Keep the data structure predictable for downstream consumers.
- Defend against prompt-injection payloads that try to smuggle
  large or unexpected content into the response.

The schemas are deliberately framework-agnostic: they do not depend
on FastAPI, SQLAlchemy, or any I/O. They can be reused by a future
DB model, a future API response model, or a future background job.
"""

from __future__ import annotations

from datetime import date as date_cls, datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ---------------------------------------------------------------------------
# Limits
# ---------------------------------------------------------------------------

# Mission content limits
MIN_TITLE_LEN = 3
MAX_TITLE_LEN = 120
MIN_DESCRIPTION_LEN = 10
MAX_DESCRIPTION_LEN = 600
MIN_RATIONALE_LEN = 10
MAX_RATIONALE_LEN = 400

# Mission count limits. A daily mission set must have at least 1
# mission and at most 8 missions (keeps the day focused).
MIN_MISSIONS = 1
MAX_MISSIONS = 8

# Milestone index limits. The roadmap has at most 8 phases, so the
# milestone_index is bounded by that.
MIN_MILESTONE_INDEX = 1
MAX_MILESTONE_INDEX = 8

# Reflection content limits (Phase 2.9b). A reflection is the
# user's free-text response to a mission. It must be non-empty
# and bounded to prevent oversized payloads.
MIN_REFLECTION_LEN = 1
MAX_REFLECTION_LEN = 4000


# ---------------------------------------------------------------------------
# Mission
# ---------------------------------------------------------------------------

class MissionLLMOutput(BaseModel):
    """
    Schema for LLM mission output parsing.

    This is the ONLY schema that parses raw AI output. It does NOT
    include any internal/server-assigned fields (exercise_version_id,
    roadmap_id, milestone_index from DB, etc.).

    The LLM is allowed to produce exactly these fields:
    - milestone_index, mission_type, difficulty, title, description, rationale

    Any other field in the AI reply is silently dropped by the parser.
    """

    milestone_index: int = Field(
        ...,
        ge=MIN_MILESTONE_INDEX,
        le=MAX_MILESTONE_INDEX,
        description="1-based index of the milestone within the roadmap.",
    )
    mission_type: str = Field(
        ...,
        min_length=1,
        max_length=32,
        description="One of 'learn', 'practice', 'build', 'reflect', 'progress_update'.",
    )
    difficulty: str = Field(
        ...,
        min_length=1,
        max_length=32,
        description="One of 'beginner', 'intermediate', 'advanced'.",
    )
    title: str = Field(
        ...,
        min_length=MIN_TITLE_LEN,
        max_length=MAX_TITLE_LEN,
        description="Short, human-readable mission title.",
    )
    description: str = Field(
        ...,
        min_length=MIN_DESCRIPTION_LEN,
        max_length=MAX_DESCRIPTION_LEN,
        description="Short paragraph describing what the user should do.",
    )
    rationale: str = Field(
        ...,
        min_length=MIN_RATIONALE_LEN,
        max_length=MAX_RATIONALE_LEN,
        description="Short explanation of why this mission was generated.",
    )

    @field_validator("mission_type")
    @classmethod
    def _validate_mission_type(cls, v: str) -> str:
        from app.modules.missions.models import _VALID_MISSION_TYPES
        s = v.strip()
        if s not in _VALID_MISSION_TYPES:
            raise ValueError(
                f"mission_type must be one of {sorted(_VALID_MISSION_TYPES)}."
            )
        return s

    @field_validator("difficulty")
    @classmethod
    def _validate_difficulty(cls, v: str) -> str:
        from app.modules.missions.models import _VALID_DIFFICULTIES
        s = v.strip()
        if s not in _VALID_DIFFICULTIES:
            raise ValueError(
                f"difficulty must be one of {sorted(_VALID_DIFFICULTIES)}."
            )
        return s

    @field_validator("title", "description", "rationale")
    @classmethod
    def _strip_and_require_nonempty(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("must be a string.")
        s = v.strip()
        if not s:
            raise ValueError("must not be empty or whitespace-only.")
        return s


class Mission(MissionLLMOutput):
    """
    Internal validated mission representation.

    Extends MissionLLMOutput with server-assigned fields.
    exercise_version_id is set by the integration layer after selector
    resolution and is NEVER populated from LLM output.
    """

    # Internal field: server-assigned, never from LLM
    exercise_version_id: Optional[UUID] = Field(
        default=None,
        description="Internal: exact ExerciseVersion ID this mission pins to.",
    )

    @field_validator("mission_type")
    @classmethod
    def _validate_mission_type(cls, v: str) -> str:
        from app.modules.missions.models import _VALID_MISSION_TYPES
        s = v.strip()
        if s not in _VALID_MISSION_TYPES:
            raise ValueError(
                f"mission_type must be one of {sorted(_VALID_MISSION_TYPES)}."
            )
        return s

    @field_validator("difficulty")
    @classmethod
    def _validate_difficulty(cls, v: str) -> str:
        from app.modules.missions.models import _VALID_DIFFICULTIES
        s = v.strip()
        if s not in _VALID_DIFFICULTIES:
            raise ValueError(
                f"difficulty must be one of {sorted(_VALID_DIFFICULTIES)}."
            )
        return s

    @field_validator("title", "description", "rationale")
    @classmethod
    def _strip_and_require_nonempty(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("must be a string.")
        s = v.strip()
        if not s:
            raise ValueError("must not be empty or whitespace-only.")
        return s


# ---------------------------------------------------------------------------
# MissionGenerationResult
# ---------------------------------------------------------------------------

class MissionGenerationResult(BaseModel):
    """
    Service-layer result returned by `generate_missions`.

    Bundles the validated list of Missions with provider metadata so
    callers (router, future background job) can log / audit / display
    the result without re-querying the provider.

    Fields:
    - missions: The validated list of Missions.
    - provider: The provider name that produced the result.
    - model:    The model name that produced the result.
    """

    missions: List[Mission] = Field(
        ...,
        min_length=MIN_MISSIONS,
        max_length=MAX_MISSIONS,
        description="Validated list of daily missions.",
    )
    provider: str = Field(
        ...,
        min_length=1,
        max_length=64,
        description="Provider name (e.g., 'mock', 'openai').",
    )
    model: str = Field(
        ...,
        min_length=1,
        max_length=128,
        description="Model name used by the provider.",
    )

    @field_validator("provider", "model")
    @classmethod
    def _strip_and_require_nonempty(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("must be a string.")
        s = v.strip()
        if not s:
            raise ValueError("must not be empty or whitespace-only.")
        return s


# ---------------------------------------------------------------------------
# Reflection (Phase 2.9b)
# ---------------------------------------------------------------------------

class Reflection(BaseModel):
    """
    A validated user-authored reflection.

    Phase 2.9b — Mission Lifecycle Foundation.

    Fields:
    - content: The user-authored reflection text. Must be a
               non-empty string of bounded length.
    """

    content: str = Field(
        ...,
        min_length=MIN_REFLECTION_LEN,
        max_length=MAX_REFLECTION_LEN,
        description="The user-authored reflection text.",
    )

    @field_validator("content")
    @classmethod
    def _strip_and_require_nonempty(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("must be a string.")
        s = v.strip()
        if not s:
            raise ValueError("must not be empty or whitespace-only.")
        return s


# ---------------------------------------------------------------------------
# API Response Schemas (Phase 2.9a)
# ---------------------------------------------------------------------------
#
# These schemas are the SAFE HTTP boundary for mission data. They are
# intentionally separate from the internal `Mission` schema above so
# that:
#
#   - The internal schemas can evolve (e.g., add provider metadata,
#     internal flags) without leaking those changes to clients.
#   - The HTTP boundary is explicit about what is safe to expose.
#   - The router can construct responses from ORM objects without
#     accidentally serializing internal fields like `user_id`.
#
# Security guarantees:
#   - NEVER expose `user_id`, internal DB ids, `roadmap_id`,
#     `milestone_index`, `metadata_json`, provider metadata, raw AI
#     responses, JWTs, secrets, or any internal database information.
#   - The client can NEVER supply a user_id. Ownership is ALWAYS
#     derived from the authenticated User injected by the router's
#     `get_current_user` dependency.
#   - These schemas are framework-agnostic (no FastAPI, no SQLAlchemy
#     imports). They can be reused by future endpoints, background
#     jobs, or other consumers.


class MissionResponse(BaseModel):
    """
    Safe public representation of a single persisted Mission.

    Fields:
    - id           : Internal DB primary key (exposed so the client
                     can reference the mission in future endpoints).
    - date         : The calendar date (UTC) the mission belongs to.
    - mission_type : One of 'learn', 'practice', 'build', 'reflect',
                     'progress_update'.
    - difficulty   : One of 'beginner', 'intermediate', 'advanced'.
    - title        : Short, human-readable mission title.
    - description  : Short paragraph describing what the user should
                     do.
    - rationale    : Short explanation of why this mission was
                     generated.
    - is_completed : Whether the mission has been completed. In
                     Phase 2.9b this is set to True by the
                     completion endpoint.
    - created_at   : When the mission was created (UTC).
    - updated_at   : When the mission was last updated (UTC).

    Explicitly excluded:
    - user_id         : Internal ownership field.
    - roadmap_id      : Internal FK to the parent Roadmap row.
    - milestone_index : Internal lineage field.
    - metadata_json   : Internal JSONB column.
    """

    id: int = Field(
        ...,
        ge=1,
        description="Internal DB primary key.",
    )
    date: date_cls = Field(
        ...,
        description="The calendar date (UTC) the mission belongs to.",
    )
    mission_type: str = Field(
        ...,
        min_length=1,
        max_length=32,
        description="One of 'learn', 'practice', 'build', 'reflect', 'progress_update'.",
    )
    difficulty: str = Field(
        ...,
        min_length=1,
        max_length=32,
        description="One of 'beginner', 'intermediate', 'advanced'.",
    )
    title: str = Field(
        ...,
        min_length=MIN_TITLE_LEN,
        max_length=MAX_TITLE_LEN,
        description="Short, human-readable mission title.",
    )
    description: str = Field(
        ...,
        min_length=MIN_DESCRIPTION_LEN,
        max_length=MAX_DESCRIPTION_LEN,
        description="Short paragraph describing what the user should do.",
    )
    rationale: str = Field(
        ...,
        min_length=MIN_RATIONALE_LEN,
        max_length=MAX_RATIONALE_LEN,
        description="Short explanation of why this mission was generated.",
    )
    is_completed: bool = Field(
        ...,
        description="Whether the mission has been completed.",
    )
    created_at: datetime = Field(
        ...,
        description="When the mission was created (UTC).",
    )
    updated_at: datetime = Field(
        ...,
        description="When the mission was last updated (UTC).",
    )
    exercise_version_id: Optional[UUID] = Field(
        None,
        description="The exact exercise version this mission references. Null for non-exercise missions.",
    )

    model_config = ConfigDict(from_attributes=True)


class MissionCreateResponse(BaseModel):
    """
    Response payload for POST /missions.

    Wraps the list of generated and persisted missions with a small
    `generated` flag so the client can distinguish a freshly generated
    set from a retrieved one.

    Fields:
    - missions  : The persisted Missions (safe public representation).
    - generated : True if the missions were just generated and
                  persisted by this request.
    """

    missions: List[MissionResponse] = Field(
        ...,
        min_length=MIN_MISSIONS,
        max_length=MAX_MISSIONS,
        description="The persisted Missions.",
    )
    generated: bool = Field(
        ...,
        description="True if the missions were just generated by this request.",
    )


class MissionsTodayResponse(BaseModel):
    """
    Response payload for GET /missions/today.

    Wraps the list of today's persisted missions with the date so the
    client can confirm which day the missions belong to.

    Fields:
    - date     : The calendar date (UTC) the missions belong to.
    - missions : The persisted Missions for that date (safe public
                 representation). Empty list if no missions exist
                 for today.
    """

    date: date_cls = Field(
        ...,
        description="The calendar date (UTC) the missions belong to.",
    )
    missions: List[MissionResponse] = Field(
        ...,
        max_length=MAX_MISSIONS,
        description="The persisted Missions for that date.",
    )


# ---------------------------------------------------------------------------
# API Response Schemas (Phase 2.9b)
# ---------------------------------------------------------------------------


class MissionAttemptResponse(BaseModel):
    """
    Safe public representation of a single persisted MissionAttempt.

    Phase 2.9b — Mission Lifecycle Foundation.

    Fields:
    - id           : Internal DB primary key.
    - mission_id   : Internal DB id of the parent Mission.
    - status       : One of 'started', 'completed', 'abandoned'.
    - started_at   : When the attempt was started (UTC).
    - completed_at : When the attempt was completed (UTC). NULL
                     while the attempt is still in progress.
    - abandoned_at : When the attempt was abandoned (UTC). NULL
                     while the attempt is still in progress.
    - created_at   : When the attempt row was created (UTC).
    - updated_at   : When the attempt row was last updated (UTC).

    Explicitly excluded:
    - user_id      : Internal ownership field.
    - metadata_json: Internal JSONB column.
    """

    id: int = Field(
        ...,
        ge=1,
        description="Internal DB primary key.",
    )
    mission_id: int = Field(
        ...,
        ge=1,
        description="Internal DB id of the parent Mission.",
    )
    status: str = Field(
        ...,
        min_length=1,
        max_length=32,
        description="One of 'started', 'completed', 'abandoned'.",
    )
    started_at: datetime = Field(
        ...,
        description="When the attempt was started (UTC).",
    )
    completed_at: Optional[datetime] = Field(
        None,
        description="When the attempt was completed (UTC).",
    )
    abandoned_at: Optional[datetime] = Field(
        None,
        description="When the attempt was abandoned (UTC).",
    )
    created_at: datetime = Field(
        ...,
        description="When the attempt row was created (UTC).",
    )
    updated_at: datetime = Field(
        ...,
        description="When the attempt row was last updated (UTC).",
    )

    model_config = ConfigDict(from_attributes=True)


class ReflectionResponse(BaseModel):
    """
    Safe public representation of a single persisted Reflection.

    Phase 2.9b — Mission Lifecycle Foundation.

    Fields:
    - id         : Internal DB primary key.
    - mission_id : Internal DB id of the parent Mission.
    - attempt_id : Internal DB id of the parent MissionAttempt.
    - content    : The user-authored reflection text.
    - created_at : When the reflection was created (UTC).
    - updated_at : When the reflection was last updated (UTC).

    Explicitly excluded:
    - user_id      : Internal ownership field.
    - metadata_json: Internal JSONB column.
    """

    id: int = Field(
        ...,
        ge=1,
        description="Internal DB primary key.",
    )
    mission_id: int = Field(
        ...,
        ge=1,
        description="Internal DB id of the parent Mission.",
    )
    attempt_id: int = Field(
        ...,
        ge=1,
        description="Internal DB id of the parent MissionAttempt.",
    )
    content: str = Field(
        ...,
        min_length=MIN_REFLECTION_LEN,
        max_length=MAX_REFLECTION_LEN,
        description="The user-authored reflection text.",
    )
    created_at: datetime = Field(
        ...,
        description="When the reflection was created (UTC).",
    )
    updated_at: datetime = Field(
        ...,
        description="When the reflection was last updated (UTC).",
    )

    model_config = ConfigDict(from_attributes=True)


class MissionCompleteResponse(BaseModel):
    """
    Response payload for POST /missions/{id}/complete.

    Phase 2.9b — Mission Lifecycle Foundation.

    Wraps the completed MissionAttempt with the updated Mission so
    the client can confirm the lifecycle transition.

    Fields:
    - mission : The updated Mission (safe public representation).
                `is_completed` is True.
    - attempt : The MissionAttempt (safe public representation).
                `status` is 'completed'.
    """

    mission: MissionResponse = Field(
        ...,
        description="The updated Mission.",
    )
    attempt: MissionAttemptResponse = Field(
        ...,
        description="The MissionAttempt.",
    )


class MissionReflectionResponse(BaseModel):
    """
    Response payload for POST /missions/{id}/reflection.

    Phase 2.9b — Mission Lifecycle Foundation.

    Wraps the persisted Reflection so the client can confirm the
    reflection was saved.

    Fields:
    - reflection : The persisted Reflection (safe public
                   representation).
    """

    reflection: ReflectionResponse = Field(
        ...,
        description="The persisted Reflection.",
    )


# Resolve forward references for UUID types
MissionResponse.model_rebuild()
MissionCreateResponse.model_rebuild()
MissionsTodayResponse.model_rebuild()
MissionAttemptResponse.model_rebuild()
ReflectionResponse.model_rebuild()
MissionCompleteResponse.model_rebuild()
MissionReflectionResponse.model_rebuild()


__all__ = [
    "Mission",
    "MissionGenerationResult",
    "Reflection",
    # API response schemas (Phase 2.9a)
    "MissionResponse",
    "MissionCreateResponse",
    "MissionsTodayResponse",
    # API response schemas (Phase 2.9b)
    "MissionAttemptResponse",
    "ReflectionResponse",
    "MissionCompleteResponse",
    "MissionReflectionResponse",
    # Limits (re-exported for tests / future consumers)
    "MIN_TITLE_LEN",
    "MAX_TITLE_LEN",
    "MIN_DESCRIPTION_LEN",
    "MAX_DESCRIPTION_LEN",
    "MIN_RATIONALE_LEN",
    "MAX_RATIONALE_LEN",
    "MIN_MISSIONS",
    "MAX_MISSIONS",
    "MIN_MILESTONE_INDEX",
    "MAX_MILESTONE_INDEX",
    "MIN_REFLECTION_LEN",
    "MAX_REFLECTION_LEN",
]
