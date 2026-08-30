"""
Progress Module

Phase 2.9f — Growth & Progress System (Task 9).

Provides:
- Growth Score calculation and persistence
- XP progression system
- Streak tracking
- Achievements / badges
- Weekly reviews

All progress is server-authoritative. Client-provided values are ignored.
"""

from app.models.user_progress import UserProgress, UserAchievement, WeeklyReview
from app.schemas.user_progress import (
    UserProgressResponse,
    UserAchievementResponse,
    WeeklyReviewResponse,
)

__all__ = [
    # Models
    "UserProgress",
    "UserAchievement",
    "WeeklyReview",
    # Schemas
    "UserProgressResponse",
    "UserAchievementResponse",
    "WeeklyReviewResponse",
]