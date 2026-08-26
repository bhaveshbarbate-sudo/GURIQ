"""
Roadmap Schemas
---------------
Strict Pydantic schemas describing the roadmap data structure.

These schemas are the contract between the AI provider output and the
rest of the system. AI output is treated as UNTRUSTED data: every
field is validated, length-capped, and type-checked before being
accepted.

Design:
- `RoadmapPhase` describes a single phase of the roadmap.
- `Roadmap` is the full roadmap: a goal, a duration, an ordered list
  of phases, and a short summary.
- `RoadmapGenerationResult` is the service-layer return type that
  bundles the validated Roadmap with provider metadata.
- `RoadmapPhaseResponse`, `RoadmapResponse`, and `RoadmapGenerateResponse`
  are the SAFE HTTP boundary schemas (Phase 2.5). They are
  intentionally separate from the internal schemas above so that
  internal evolution does not leak to clients.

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

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ---------------------------------------------------------------------------
# Limits
# ---------------------------------------------------------------------------

# Phase limits
MIN_PHASE_TITLE_LEN = 3
MAX_PHASE_TITLE_LEN = 120
MIN_PHASE_DESCRIPTION_LEN = 10
MAX_PHASE_DESCRIPTION_LEN = 600

# Roadmap limits
MIN_GOAL_LEN = 3
MAX_GOAL_LEN = 200
MIN_SUMMARY_LEN = 10
MAX_SUMMARY_LEN = 500

# Duration limits (in days). The roadmap is a short-to-medium term
# learning plan; we cap at ~18 months to keep the structure realistic.
MIN_DURATION_DAYS = 7
MAX_DURATION_DAYS = 540

# Phase count limits. A roadmap must have at least 2 phases (foundation
# + something else) and at most 8 phases (keeps the plan focused).
MIN_PHASES = 2
MAX_PHASES = 8


# ---------------------------------------------------------------------------
# RoadmapPhase
# ---------------------------------------------------------------------------

class RoadmapPhase(BaseModel):
    """
    A single phase of the roadmap.

    Fields:
    - order:       1-based ordinal position within the roadmap.
    - title:       Short, human-readable phase title.
    - description: Short paragraph describing what the phase covers
                   and what the user should achieve by the end of it.
    """

    order: int = Field(
        ...,
        ge=1,
        le=MAX_PHASES,
        description="1-based ordinal position of this phase within the roadmap.",
    )
    title: str = Field(
        ...,
        min_length=MIN_PHASE_TITLE_LEN,
        max_length=MAX_PHASE_TITLE_LEN,
        description="Short, human-readable phase title.",
    )
    description: str = Field(
        ...,
        min_length=MIN_PHASE_DESCRIPTION_LEN,
        max_length=MAX_PHASE_DESCRIPTION_LEN,
        description="Short paragraph describing the phase.",
    )

    @field_validator("title", "description")
    @classmethod
    def _strip_and_require_nonempty(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("must be a string.")
        s = v.strip()
        if not s:
            raise ValueError("must not be empty or whitespace-only.")
        return s


# ---------------------------------------------------------------------------
# Roadmap
# ---------------------------------------------------------------------------

class Roadmap(BaseModel):
    """
    A validated, personalized roadmap for a single user.

    Fields:
    - goal:         The user's primary goal (echoed back for clarity).
    - duration_days: Total intended duration of the roadmap in days.
    - phases:       Ordered list of phases (order field is 1-based).
    - summary:      A short, motivating summary of the overall plan.
    """

    goal: str = Field(
        ...,
        min_length=MIN_GOAL_LEN,
        max_length=MAX_GOAL_LEN,
        description="The user's primary goal.",
    )
    duration_days: int = Field(
        ...,
        ge=MIN_DURATION_DAYS,
        le=MAX_DURATION_DAYS,
        description="Total intended duration of the roadmap in days.",
    )
    phases: List[RoadmapPhase] = Field(
        ...,
        min_length=MIN_PHASES,
        max_length=MAX_PHASES,
        description="Ordered list of roadmap phases.",
    )
    summary: str = Field(
        ...,
        min_length=MIN_SUMMARY_LEN,
        max_length=MAX_SUMMARY_LEN,
        description="Short, motivating summary of the overall plan.",
    )

    @field_validator("goal", "summary")
    @classmethod
    def _strip_and_require_nonempty(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("must be a string.")
        s = v.strip()
        if not s:
            raise ValueError("must not be empty or whitespace-only.")
        return s

    @field_validator("phases")
    @classmethod
    def _validate_phase_ordering(cls, phases: List[RoadmapPhase]) -> List[RoadmapPhase]:
        """
        Ensure phases are 1-based, contiguous, and in ascending order.

        This catches AI outputs that emit duplicate or out-of-range
        order values, which would otherwise produce a confusing
        roadmap for the user.
        """
        if not isinstance(phases, list) or not phases:
            raise ValueError("phases must be a non-empty list.")
        orders = [p.order for p in phases]
        expected = list(range(1, len(phases) + 1))
        if sorted(orders) != expected:
            raise ValueError(
                "phase order values must be 1-based and contiguous."
            )
        return phases


# ---------------------------------------------------------------------------
# RoadmapGenerationResult
# ---------------------------------------------------------------------------

class RoadmapGenerationResult(BaseModel):
    """
    Service-layer result returned by `generate_roadmap`.

    Bundles the validated Roadmap with provider metadata so callers
    (future router, future background job, future onboarding
    completion trigger) can log / audit / display the result without
    re-querying the provider.

    Fields:
    - roadmap:  The validated Roadmap.
    - provider: The provider name that produced the result
                (e.g., "mock", "openai").
    - model:    The model name that produced the result.
    """

    roadmap: Roadmap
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
# API Response Schemas (Phase 2.5)
# ---------------------------------------------------------------------------
#
# These schemas are the SAFE HTTP boundary for roadmap data. They are
# intentionally separate from the internal `Roadmap` / `RoadmapPhase`
# schemas above so that:
#
#   - The internal schemas can evolve (e.g., add provider metadata,
#     internal flags) without leaking those changes to clients.
#   - The HTTP boundary is explicit about what is safe to expose.
#   - The router can construct responses from ORM objects without
#     accidentally serializing internal fields like `user_id`.
#
# Security guarantees:
#   - NEVER expose `user_id`, internal DB ids, provider metadata,
#     raw AI responses, JWTs, secrets, or any internal database
#     information.
#   - The client can NEVER supply a user_id. Ownership is ALWAYS
#     derived from the authenticated User injected by the router's
#     `get_current_user` dependency.
#   - These schemas are framework-agnostic (no FastAPI, no SQLAlchemy
#     imports). They can be reused by future endpoints, background
#     jobs, or other consumers.


class RoadmapPhaseResponse(BaseModel):
    """
    Safe public representation of a single roadmap phase.

    Fields:
    - order       : 1-based ordinal position within the roadmap.
    - title       : Short, human-readable phase title.
    - description : Short paragraph describing the phase.

    Explicitly excluded:
    - id          : Internal DB primary key.
    - roadmap_id  : Internal FK to the parent Roadmap row.
    - created_at  : Internal bookkeeping.
    - updated_at  : Internal bookkeeping.
    """

    order: int = Field(
        ...,
        ge=1,
        description="1-based ordinal position of this phase within the roadmap.",
    )
    title: str = Field(
        ...,
        min_length=MIN_PHASE_TITLE_LEN,
        max_length=MAX_PHASE_TITLE_LEN,
        description="Short, human-readable phase title.",
    )
    description: str = Field(
        ...,
        min_length=MIN_PHASE_DESCRIPTION_LEN,
        max_length=MAX_PHASE_DESCRIPTION_LEN,
        description="Short paragraph describing the phase.",
    )

    model_config = ConfigDict(from_attributes=True)


class RoadmapResponse(BaseModel):
    """
    Safe public representation of a persisted Roadmap.

    Fields:
    - id            : Internal DB primary key.
    - goal          : The user's primary goal.
    - duration_days : Total intended duration of the roadmap in days.
    - summary       : Short, motivating summary of the overall plan.
    - phases        : Ordered list of phases (order field is 1-based).
    - created_at    : When the roadmap was first created (UTC).
    - updated_at    : When the roadmap was last updated (UTC).

    Explicitly excluded:
    - user_id       : Internal ownership field. The client must NEVER
                      receive or supply this. Ownership is always derived
                      from the authenticated User.
    - phases_data   : Internal JSONB column. The structured phase list
                      is exposed via the `phases` field instead.
    """

    id: int = Field(
        ...,
        description="Internal DB primary key.",
    )
    goal: str = Field(
        ...,
        min_length=MIN_GOAL_LEN,
        max_length=MAX_GOAL_LEN,
        description="The user's primary goal.",
    )
    duration_days: int = Field(
        ...,
        ge=MIN_DURATION_DAYS,
        le=MAX_DURATION_DAYS,
        description="Total intended duration of the roadmap in days.",
    )
    summary: str = Field(
        ...,
        min_length=MIN_SUMMARY_LEN,
        max_length=MAX_SUMMARY_LEN,
        description="Short, motivating summary of the overall plan.",
    )
    phases: List[RoadmapPhaseResponse] = Field(
        ...,
        min_length=MIN_PHASES,
        max_length=MAX_PHASES,
        description="Ordered list of roadmap phases.",
    )
    created_at: datetime = Field(
        ...,
        description="When the roadmap was first created (UTC).",
    )
    updated_at: datetime = Field(
        ...,
        description="When the roadmap was last updated (UTC).",
    )

    model_config = ConfigDict(from_attributes=True)


class RoadmapGenerateResponse(BaseModel):
    """
    Response payload for POST /roadmap.

    Wraps the persisted Roadmap with a small `generated` flag so the
    client can distinguish a freshly generated roadmap from a
    retrieved one. The flag is intentionally a boolean (not a
    timestamp or provider name) so it does not leak provider metadata.

    Fields:
    - roadmap   : The persisted Roadmap (safe public representation).
    - generated : True if the roadmap was just generated and persisted
                  by this request. False if an existing roadmap was
                  returned unchanged (future use; currently always
                  True for POST /roadmap).
    """

    roadmap: RoadmapResponse = Field(
        ...,
        description="The persisted Roadmap.",
    )
    generated: bool = Field(
        ...,
        description="True if the roadmap was just generated by this request.",
    )


# ---------------------------------------------------------------------------
# API Request/Response Schemas (Phase 2.8)
# ---------------------------------------------------------------------------
#
# These schemas are the SAFE HTTP boundary for roadmap modification
# and rebuild. They are intentionally separate from the internal
# schemas above so that:
#
#   - The internal schemas can evolve without leaking those changes
#     to clients.
#   - The HTTP boundary is explicit about what is safe to expose.
#   - The router can construct responses from ORM objects without
#     accidentally serializing internal fields like `user_id`.
#
# Security guarantees:
#   - NEVER expose `user_id`, internal DB ids, provider metadata,
#     raw AI responses, JWTs, secrets, or any internal database
#     information.
#   - The client can NEVER supply a user_id. Ownership is ALWAYS
#     derived from the authenticated User injected by the router's
#     `get_current_user` dependency.
#   - The modification request is treated as UNTRUSTED input. It is
#     length-capped and type-checked at the HTTP boundary so an
#     oversized or malformed payload is rejected before it reaches
#     the AI provider.
#   - These schemas are framework-agnostic (no FastAPI, no SQLAlchemy
#     imports). They can be reused by future endpoints, background
#     jobs, or other consumers.


# Modification request limits (Phase 2.8). These mirror the limits
# enforced by the service layer (`MIN_MODIFICATION_REQUEST_LEN` and
# `MAX_MODIFICATION_REQUEST_LEN` in `service.py`). We duplicate them
# here so the HTTP boundary can reject oversized payloads BEFORE
# they reach the service layer.
MIN_MODIFICATION_REQUEST_LEN = 3
MAX_MODIFICATION_REQUEST_LEN = 1000


class RoadmapModifyRequest(BaseModel):
    """
    Request payload for PATCH /api/v1/roadmaps/{id}.

    The client submits a natural-language modification request.
    Nova evaluates the request and produces an updated roadmap
    that honors the request while preserving the parts of the
    current roadmap that the user did NOT ask to change.

    Fields:
    - modification_request: The user's natural-language
      modification request (e.g., "Make phase 2 focus on
      TypeScript instead of JavaScript"). Length-capped and
      type-checked at the HTTP boundary.

    Explicitly excluded:
    - user_id: The client can NEVER supply a user_id. Ownership
      is ALWAYS derived from the authenticated User injected by
      the router's `get_current_user` dependency.
    - roadmap_id: The roadmap id is supplied via the URL path,
      not the request body.

    Extra fields are FORBIDDEN. If the client sends any field
    other than `modification_request`, Pydantic returns a 422
    validation error. This is a defense-in-depth boundary: it
    prevents a client from smuggling fields like `user_id`,
    `is_active`, `version_number`, or `source` into the request
    body in an attempt to override server-side ownership or
    versioning logic.
    """

    model_config = ConfigDict(extra="forbid")

    modification_request: str = Field(
        ...,
        min_length=MIN_MODIFICATION_REQUEST_LEN,
        max_length=MAX_MODIFICATION_REQUEST_LEN,
        description=(
            "Natural-language modification request. Nova will "
            "produce an updated roadmap that honors this request "
            "while preserving the parts of the current roadmap "
            "that the user did NOT ask to change."
        ),
    )

    @field_validator("modification_request")
    @classmethod
    def _strip_and_require_nonempty(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("must be a string.")
        s = v.strip()
        if not s:
            raise ValueError("must not be empty or whitespace-only.")
        return s


class RoadmapRebuildRequest(BaseModel):
    """
    Request payload for POST /api/v1/roadmaps/rebuild.

    The rebuild endpoint takes an optional `reason` field so the
    client can record WHY the user is rebuilding (e.g., "profile
    updated", "starting over"). The reason is stored for audit
    purposes but is NOT passed to the AI provider — the rebuild
    is a fresh generation from the profile, not from the reason.

    The request body is intentionally optional. A client may
    submit an empty body `{}` to trigger a rebuild with no
    recorded reason.

    Fields:
    - reason: Optional short string explaining why the user is
      rebuilding. Length-capped and type-checked at the HTTP
      boundary. NOT passed to the AI provider.

    Explicitly excluded:
    - user_id: The client can NEVER supply a user_id. Ownership
      is ALWAYS derived from the authenticated User injected by
      the router's `get_current_user` dependency.

    Extra fields are FORBIDDEN. If the client sends any field
    other than `reason`, Pydantic returns a 422 validation error.
    This is a defense-in-depth boundary: it prevents a client from
    smuggling fields like `user_id`, `is_active`, `version_number`,
    or `source` into the request body in an attempt to override
    server-side ownership or versioning logic.
    """

    model_config = ConfigDict(extra="forbid")

    reason: Optional[str] = Field(
        default=None,
        max_length=500,
        description=(
            "Optional short string explaining why the user is "
            "rebuilding. Stored for audit purposes only; NOT "
            "passed to the AI provider."
        ),
    )

    @field_validator("reason")
    @classmethod
    def _strip_optional(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        if not isinstance(v, str):
            raise ValueError("must be a string.")
        s = v.strip()
        if not s:
            return None
        return s


class RoadmapVersionResponse(BaseModel):
    """
    Safe public representation of a roadmap version (Phase 2.8).

    Wraps the persisted Roadmap with version metadata so the
    client can see which version it just received.

    Fields:
    - roadmap            : The persisted Roadmap (safe public
                           representation).
    - version_number     : The 1-based version number of this
                           roadmap (monotonic per user).
    - source             : The source of this version. One of
                           'initial', 'modification', 'rebuild'.
    - change_explanation : Short, server-generated explanation of
                           what changed in this version. Always
                           present for 'modification' and
                           'rebuild'; may be None for 'initial'.

    Explicitly excluded:
    - id                 : Internal DB primary key.
    - user_id            : Internal ownership field.
    - parent_version_id  : Internal lineage field.
    - is_active          : Internal flag (the API only ever
                           returns the active version).
    - modification_request: Internal audit field (the user already
                           knows what they asked for).
    """

    roadmap: RoadmapResponse = Field(
        ...,
        description="The persisted Roadmap.",
    )
    version_number: int = Field(
        ...,
        ge=1,
        description="The 1-based version number of this roadmap.",
    )
    source: str = Field(
        ...,
        min_length=1,
        max_length=32,
        description=(
            "The source of this version. One of 'initial', "
            "'modification', 'rebuild'."
        ),
    )
    change_explanation: Optional[str] = Field(
        default=None,
        max_length=500,
        description=(
            "Short, server-generated explanation of what changed "
            "in this version."
        ),
    )

    @field_validator("source")
    @classmethod
    def _strip_and_require_nonempty(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("must be a string.")
        s = v.strip()
        if not s:
            raise ValueError("must not be empty or whitespace-only.")
        return s


class RoadmapModifyResponse(BaseModel):
    """
    Response payload for PATCH /api/v1/roadmaps/{id}.

    Wraps the persisted (new version) Roadmap with version
    metadata and a change explanation so the client can see
    what their modification request produced.

    Fields:
    - roadmap            : The persisted Roadmap (safe public
                           representation).
    - version_number     : The 1-based version number of the
                           NEW version.
    - source             : Always 'modification' for this
                           endpoint.
    - change_explanation : Short, server-generated explanation
                           of what changed.
    """

    roadmap: RoadmapResponse = Field(
        ...,
        description="The persisted Roadmap (new version).",
    )
    version_number: int = Field(
        ...,
        ge=1,
        description="The 1-based version number of the new version.",
    )
    source: str = Field(
        ...,
        min_length=1,
        max_length=32,
        description="Always 'modification' for this endpoint.",
    )
    change_explanation: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description="Short, server-generated explanation of what changed.",
    )

    @field_validator("source", "change_explanation")
    @classmethod
    def _strip_and_require_nonempty(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("must be a string.")
        s = v.strip()
        if not s:
            raise ValueError("must not be empty or whitespace-only.")
        return s


class RoadmapRebuildResponse(BaseModel):
    """
    Response payload for POST /api/v1/roadmaps/rebuild.

    Wraps the persisted (new version) Roadmap with version
    metadata and a change explanation so the client can see
    what the rebuild produced.

    Fields:
    - roadmap            : The persisted Roadmap (safe public
                           representation).
    - version_number     : The 1-based version number of the
                           NEW version.
    - source             : Always 'rebuild' for this endpoint.
    - change_explanation : Short, server-generated explanation
                           of what changed.
    """

    roadmap: RoadmapResponse = Field(
        ...,
        description="The persisted Roadmap (new version).",
    )
    version_number: int = Field(
        ...,
        ge=1,
        description="The 1-based version number of the new version.",
    )
    source: str = Field(
        ...,
        min_length=1,
        max_length=32,
        description="Always 'rebuild' for this endpoint.",
    )
    change_explanation: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description="Short, server-generated explanation of what changed.",
    )

    @field_validator("source", "change_explanation")
    @classmethod
    def _strip_and_require_nonempty(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("must be a string.")
        s = v.strip()
        if not s:
            raise ValueError("must not be empty or whitespace-only.")
        return s


__all__ = [
    "Roadmap",
    "RoadmapPhase",
    "RoadmapGenerationResult",
    # API response schemas (Phase 2.5)
    "RoadmapPhaseResponse",
    "RoadmapResponse",
    "RoadmapGenerateResponse",
    # API request/response schemas (Phase 2.8)
    "RoadmapModifyRequest",
    "RoadmapRebuildRequest",
    "RoadmapVersionResponse",
    "RoadmapModifyResponse",
    "RoadmapRebuildResponse",
    # Limits (re-exported for tests / future consumers)
    "MIN_PHASE_TITLE_LEN",
    "MAX_PHASE_TITLE_LEN",
    "MIN_PHASE_DESCRIPTION_LEN",
    "MAX_PHASE_DESCRIPTION_LEN",
    "MIN_GOAL_LEN",
    "MAX_GOAL_LEN",
    "MIN_SUMMARY_LEN",
    "MAX_SUMMARY_LEN",
    "MIN_DURATION_DAYS",
    "MAX_DURATION_DAYS",
    "MIN_PHASES",
    "MAX_PHASES",
    "MIN_MODIFICATION_REQUEST_LEN",
    "MAX_MODIFICATION_REQUEST_LEN",
]
