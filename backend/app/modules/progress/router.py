"""
Progress Router

API boundary for the Growth & Progress System (Task 9).

Endpoints:
- GET /api/v1/progress - Get current user's progress summary
- GET /api/v1/progress/achievements - Get user's achievements
- GET /api/v1/progress/weekly_reviews - Get weekly reviews
"""

from __future__ import annotations

from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, get_db
from app.models.user_progress import UserProgress, UserAchievement, WeeklyReview
from app.modules.evaluations.models import AIEvaluation
from app.modules.missions.models import Mission, MissionAttempt
from app.modules.users.models import User
from app.schemas.user_progress import (
    UserProgressResponse,
    UserAchievementResponse,
    WeeklyReviewResponse,
    WeeklyReviewGenerateRequest,
)

router = APIRouter(tags=["progress"])


def _progress_to_response(progress: Optional[UserProgress]) -> UserProgressResponse:
    """Convert UserProgress ORM to response.

    When ``progress`` is None the user has no progress row yet, so we
    return safe defaults with ``id=None`` to reflect the absence of a
    persisted row (the response schema requires id >= 1 when present).
    """
    if progress is None:
        return UserProgressResponse(
            id=None,
            growth_score=0,
            xp=0,
            level=1,
            current_streak=0,
            longest_streak=0,
        )
    return UserProgressResponse(
        id=progress.id,
        growth_score=progress.growth_score,
        xp=progress.xp,
        level=progress.level,
        current_streak=progress.current_streak,
        longest_streak=progress.longest_streak,
    )


def _achievement_to_response(a: Optional[UserAchievement]) -> UserAchievementResponse:
    """Convert UserAchievement ORM to response.

    When ``a`` is None the user has no achievements row yet, so we
    return an empty map with ``id=None`` and ``created_at=None`` to
    reflect the absence of a persisted row.
    """
    if a is None:
        return UserAchievementResponse(
            id=None,
            unlocked={},
            created_at=None,
        )
    return UserAchievementResponse(
        id=a.id,
        unlocked=a.unlocked or {},
        created_at=a.created_at,
    )


def _weekly_review_to_response(r: WeeklyReview) -> WeeklyReviewResponse:
    """Convert WeeklyReview ORM to response."""
    return WeeklyReviewResponse(
        id=r.id,
        week_start_date=r.week_start_date,
        completed_count=r.completed_count,
        attempt_count=r.attempt_count,
        mean_reflection_score=r.mean_reflection_score,
        mean_attempt_score=r.mean_attempt_score,
        xp_gained=r.xp_gained,
        streak_current=r.streak_current,
        streak_longest=r.streak_longest,
        top_mission_type=r.top_mission_type,
        generated_at=r.generated_at,
    )


@router.get(
    "/",
    response_model=UserProgressResponse,
    status_code=status.HTTP_200_OK,
    responses={
        401: {"description": "Unauthorized - valid JWT required"},
        403: {"description": "Forbidden - cannot access other users' progress"},
    },
)
def get_user_progress(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProgressResponse:
    """
    Get the authenticated user's current progress summary.

    Includes:
    - Growth score (0-100)
    - Total XP
    - Current level
    - Current streak and longest streak

    Response excludes internal fields (user_id, timestamps).
    """
    progress = db.query(UserProgress).filter(UserProgress.user_id == current_user.id).first()
    return _progress_to_response(progress)


@router.get(
    "/achievements",
    response_model=UserAchievementResponse,
    status_code=status.HTTP_200_OK,
    responses={
        401: {"description": "Unauthorized - valid JWT required"},
    },
)
def get_user_achievements(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserAchievementResponse:
    """
    Get the authenticated user's achievements.

    Returns a map of achievement_key -> unlocked timestamp (ISO string)
    for all unlocked achievements.
    """
    achievements = (
        db.query(UserAchievement).filter(UserAchievement.user_id == current_user.id).first()
    )
    return _achievement_to_response(achievements)


@router.get(
    "/weekly_reviews",
    response_model=List[WeeklyReviewResponse],
    status_code=status.HTTP_200_OK,
    responses={
        401: {"description": "Unauthorized - valid JWT required"},
    },
)
def get_weekly_reviews(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    limit: int = 10,
) -> List[WeeklyReviewResponse]:
    """
    Get the authenticated user's weekly reviews.

    Returns up to `limit` most recent weekly reviews, ordered by
    week_start_date descending.
    """
    reviews = (
        db.query(WeeklyReview)
        .filter(WeeklyReview.user_id == current_user.id)
        .order_by(WeeklyReview.week_start_date.desc())
        .limit(limit)
        .all()
    )
    return [_weekly_review_to_response(r) for r in reviews]


@router.get(
    "/weekly_reviews/{year}_{week}",
    response_model=WeeklyReviewResponse,
    status_code=status.HTTP_200_OK,
    responses={
        401: {"description": "Unauthorized - valid JWT required"},
        404: {"description": "Weekly review not found"},
    },
)
def get_weekly_review_by_week(
    year: int,
    week: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WeeklyReviewResponse:
    """
    Get a specific weekly review by ISO week year and week number.
    """
    # Calculate week_start_date from year and week
    # ISO week date: Monday of the given week
    from datetime import timedelta

    # January 4th is always in week 1 of its year
    jan4 = date(year, 1, 4)
    jan4_weekday = jan4.weekday()  # Monday = 0
    week1_monday = jan4 - timedelta(days=jan4_weekday)
    target_week_start = week1_monday + timedelta(weeks=week - 1)

    review = (
        db.query(WeeklyReview)
        .filter(
            WeeklyReview.user_id == current_user.id,
            WeeklyReview.week_start_date >= target_week_start,
            WeeklyReview.week_start_date < target_week_start + timedelta(days=7),
        )
        .first()
    )
    if review is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Weekly review not found.",
        )
    return _weekly_review_to_response(review)


@router.post(
    "/weekly_reviews/generate",
    response_model=WeeklyReviewResponse,
    status_code=status.HTTP_200_OK,
    responses={
        401: {"description": "Unauthorized - valid JWT required"},
        422: {"description": "Invalid week_start_date"},
    },
)
def generate_weekly_review(
    request: WeeklyReviewGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WeeklyReviewResponse:
    """
    Generate (or update) a weekly review for the authenticated user.

    If week_start_date is provided, generates the review for that specific
    week. If omitted, generates the review for the most recent completed
    week (most recent Monday 00:00 UTC).

    Idempotent: re-running for the same week updates the existing review
    rather than creating a duplicate.

    Requires a valid Bearer JWT in the Authorization header.
    Ownership is derived from the authenticated User — the client cannot
    supply a user_id.
    """
    from app.services.growth import generate_weekly_review_for_user

    week_start_date = request.week_start_date

    try:
        review = generate_weekly_review_for_user(db, current_user, week_start_date)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        )

    return _weekly_review_to_response(review)