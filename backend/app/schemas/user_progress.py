"""
User Progress Schemas

Safe public representations of user progress data.
Ownership is always derived from the authenticated User.
No client-provided progress values are trusted.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class UserProgressResponse(BaseModel):
    """
    Safe public representation of user progress.

    Fields:
    - id                 : Internal DB primary key (None when no progress
                            row has been persisted yet for the user).
    - growth_score       : Computed growth score (0-100).
    - xp                 : Total experience points.
    - level              : Current level derived from XP.
    - current_streak     : Current consecutive days with mission completion.
    - longest_streak     : Longest streak historically.

    Explicitly excluded:
    - user_id            : Internal ownership field.
    - last_calculated_at : Internal timestamp.
    """

    model_config = ConfigDict(from_attributes=True)

    id: Optional[int] = Field(
        None,
        ge=1,
        description="Internal DB primary key (None when no progress row exists yet).",
    )
    growth_score: int = Field(
        ..., ge=0, le=100, description="Growth score (0-100)."
    )
    xp: int = Field(..., ge=0, description="Total experience points.")
    level: int = Field(..., ge=1, description="Current level.")
    current_streak: int = Field(
        ..., ge=0, description="Current consecutive completion streak."
    )
    longest_streak: int = Field(
        ..., ge=0, description="Historical longest streak."
    )


class UserAchievementResponse(BaseModel):
    """
    Safe public representation of user achievements.

    Fields:
    - id           : Internal DB primary key (None when no achievements
                     row has been persisted yet for the user).
    - unlocked     : Map of achievement_key -> unlocked timestamp (ISO string).
    - created_at   : When the achievement record was created (None when no
                     achievements row exists yet).

    Explicitly excluded:
    - user_id      : Internal ownership field.
    """

    model_config = ConfigDict(from_attributes=True)

    id: Optional[int] = Field(
        None,
        ge=1,
        description="Internal DB primary key (None when no achievements row exists yet).",
    )
    unlocked: dict = Field(
        ..., description="Map of achievement_key -> unlocked timestamp."
    )
    created_at: Optional[datetime] = Field(
        None,
        description="When the achievement record was created (None when no row exists yet).",
    )


class WeeklyReviewResponse(BaseModel):
    """
    Safe public representation of a weekly review.

    Fields:
    - id               : Internal DB primary key.
    - week_start_date  : Start of the week (Monday 00:00 UTC).
    - completed_count  : Number of missions completed that week.
    - attempt_count    : Total mission attempts that week.
    - mean_reflection_score : Mean AI evaluation score for reflections (0-100).
    - mean_attempt_score    : Mean AI evaluation score for attempts (0-100).
    - xp_gained        : XP gained during the week.
    - streak_current   : Current streak at end of week.
    - streak_longest   : Longest streak during the week.
    - top_mission_type : Most frequently completed mission type.
    - generated_at     : When the review was generated.

    Explicitly excluded:
    - user_id      : Internal ownership field.
    - created_at   : Internal timestamp.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., ge=1, description="Internal DB primary key.")
    week_start_date: datetime = Field(
        ..., description="Start of the week (Monday 00:00 UTC)."
    )
    completed_count: int = Field(
        ..., ge=0, description="Missions completed that week."
    )
    attempt_count: int = Field(
        ..., ge=0, description="Total mission attempts that week."
    )
    mean_reflection_score: Optional[int] = Field(
        None, ge=0, le=100, description="Mean reflection quality score (0-100)."
    )
    mean_attempt_score: Optional[int] = Field(
        None, ge=0, le=100, description="Mean attempt quality score (0-100)."
    )
    xp_gained: int = Field(
        ..., ge=0, description="XP gained during the week."
    )
    streak_current: int = Field(
        ..., ge=0, description="Current streak at end of week."
    )
    streak_longest: int = Field(
        ..., ge=0, description="Longest streak during the week."
    )
    top_mission_type: Optional[str] = Field(
        None, max_length=32, description="Most completed mission type."
    )
    generated_at: datetime = Field(
        ..., description="When the review was generated."
    )


class WeeklyReviewGenerateRequest(BaseModel):
    """
    Request to generate a weekly review for a specific week.

    If week_start_date is omitted, generates the review for the most
    recent completed week (most recent Monday 00:00 UTC).
    """
    week_start_date: Optional[date] = Field(
        None, description="Start of the week (Monday 00:00 UTC)."
    )


__all__ = [
    "UserProgressResponse",
    "UserAchievementResponse",
    "WeeklyReviewResponse",
    "WeeklyReviewGenerateRequest",
]