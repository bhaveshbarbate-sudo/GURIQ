"""
Introduction Pydantic Schemas
-----------------------------
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Valid values for focus_area and challenge
VALID_FOCUS_AREAS = frozenset({
    "Studies",
    "Career/Skills",
    "Building something",
    "Financial growth",
    "Personal growth",
    "Mix",
})

VALID_CHALLENGES = frozenset({
    "I don't know where to start",
    "Consistency",
    "Lack of time",
    "Not knowing what to learn",
    "Motivation",
    "Something else",
})

VALID_TIME_RANGES = frozenset({
    "Under 30 minutes",
    "30-60 minutes",
    "1-2 hours",
    "2-4 hours",
    "4+ hours",
})


class IntroductionSubmitRequest(BaseModel):
    """
    Request schema for submitting introduction answers.

    All fields are optional on the request side — the server will
    merge partial updates. However, the frontend sends all 5 fields
    in a single submission.
    """

    model_config = ConfigDict(from_attributes=True)

    name: Optional[str] = Field(
        default=None,
        max_length=100,
        description="What Nova should call the user.",
    )
    focus_area: Optional[str] = Field(
        default=None,
        description="Primary focus area.",
    )
    goal: Optional[str] = Field(
        default=None,
        max_length=500,
        description="What the user is trying to achieve.",
    )
    challenge: Optional[str] = Field(
        default=None,
        description="Biggest current challenge.",
    )
    daily_time: Optional[str] = Field(
        default=None,
        description="Realistic daily time investment.",
    )

    @field_validator("focus_area")
    @classmethod
    def _validate_focus_area(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        if v not in VALID_FOCUS_AREAS:
            raise ValueError(f"focus_area must be one of: {', '.join(sorted(VALID_FOCUS_AREAS))}")
        return v

    @field_validator("challenge")
    @classmethod
    def _validate_challenge(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        if v not in VALID_CHALLENGES:
            raise ValueError(f"challenge must be one of: {', '.join(sorted(VALID_CHALLENGES))}")
        return v

    @field_validator("daily_time")
    @classmethod
    def _validate_daily_time(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        if v not in VALID_TIME_RANGES:
            raise ValueError(f"daily_time must be one of: {', '.join(sorted(VALID_TIME_RANGES))}")
        return v


class IntroductionStateResponse(BaseModel):
    """
    Safe public representation of introduction state.

    Fields:
    - completed       : Whether the introduction has been submitted.
    - name            : User's display name (nullable).
    - focus_area      : Primary focus area (nullable).
    - goal            : User's goal (nullable).
    - challenge       : Biggest challenge (nullable).
    - daily_time      : Daily time investment (nullable).
    """

    model_config = ConfigDict(from_attributes=True)

    completed: bool = Field(..., description="Whether intro is complete.")
    name: Optional[str] = Field(default=None, description="User's name.")
    focus_area: Optional[str] = Field(default=None, description="Focus area.")
    goal: Optional[str] = Field(default=None, description="User's goal.")
    challenge: Optional[str] = Field(default=None, description="Biggest challenge.")
    daily_time: Optional[str] = Field(default=None, description="Daily time range.")
