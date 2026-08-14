"""
Onboarding Pydantic Schemas
---------------------------
Request and response schemas for the onboarding module.

Currently exposes:
- OnboardingStateResponse  ->  Safe public representation of an
                                OnboardingState. Contains ONLY
                                non-sensitive fields: status,
                                current_stage, conversation_id,
                                started_at, completed_at, updated_at.
- OnboardingAdvanceRequest  ->  Request schema for advancing to the
                                next stage. Optional `stage` field
                                lets the caller request a specific
                                stage; if omitted, the next stage in
                                the canonical order is used.
- OnboardingCompleteRequest ->  Request schema for completing
                                onboarding. No fields required.

Security notes:
- NEVER expose user_id, password_hash, JWT, secret key, or any
  internal database information through these schemas.
- The client must NEVER be able to set user_id, status, or
  conversation_id directly. Those fields are owned by the server.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.onboarding.models import (
    ONBOARDING_STAGES,
    ONBOARDING_STATUSES,
)


# ---------------------------------------------------------------------------
# Response schemas
# ---------------------------------------------------------------------------

class OnboardingStateResponse(BaseModel):
    """
    Safe public representation of an OnboardingState.

    Fields:
    - status          : Lifecycle status (not_started / in_progress / completed).
    - current_stage   : Current discovery stage (nullable).
    - conversation_id : Opaque server-generated ID for the AI conversation
                        (nullable when status is not_started).
    - started_at      : When onboarding was first started (UTC, nullable).
    - completed_at    : When onboarding was completed (UTC, nullable).
    - updated_at      : Last update timestamp (UTC).

    Explicitly excluded:
    - id              : Internal primary key.
    - user_id         : Internal ownership field. The client must NEVER
                        receive or supply this. Ownership is always
                        derived from the authenticated User.
    """

    status: str = Field(..., description="Onboarding lifecycle status.")
    current_stage: Optional[str] = Field(
        default=None,
        description="Current discovery stage (nullable).",
    )
    conversation_id: Optional[str] = Field(
        default=None,
        description="Opaque server-generated conversation ID (nullable).",
    )
    started_at: Optional[datetime] = Field(
        default=None,
        description="When onboarding was first started (UTC).",
    )
    completed_at: Optional[datetime] = Field(
        default=None,
        description="When onboarding was completed (UTC).",
    )
    updated_at: datetime = Field(..., description="Last update timestamp (UTC).")

    model_config = ConfigDict(from_attributes=True)

    @field_validator("status")
    @classmethod
    def _validate_status(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("status must be a string.")
        if v not in ONBOARDING_STATUSES:
            raise ValueError(
                "status must be one of: not_started, in_progress, completed."
            )
        return v

    @field_validator("current_stage")
    @classmethod
    def _validate_current_stage(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        if not isinstance(v, str):
            raise ValueError("current_stage must be a string or null.")
        if v not in ONBOARDING_STAGES:
            raise ValueError(
                "current_stage must be one of: identity, goal, learning_profile."
            )
        return v


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------

class OnboardingAdvanceRequest(BaseModel):
    """
    Request schema for advancing onboarding to the next stage.

    Fields:
    - stage : Optional. The stage to advance to. If omitted, the next
              stage in the canonical order is used. Must be one of:
              identity, goal, learning_profile.

    The client cannot set status, conversation_id, or user_id.
    """

    stage: Optional[str] = Field(
        default=None,
        description=(
            "Optional target stage. If omitted, the next stage in the "
            "canonical order is used."
        ),
    )

    @field_validator("stage")
    @classmethod
    def _validate_stage(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        if not isinstance(v, str):
            raise ValueError("stage must be a string or null.")
        if v not in ONBOARDING_STAGES:
            raise ValueError(
                "stage must be one of: identity, goal, learning_profile."
            )
        return v


class OnboardingCompleteRequest(BaseModel):
    """
    Request schema for completing onboarding.

    No fields are required. The body may be empty.
    """

    model_config = ConfigDict(from_attributes=True)
