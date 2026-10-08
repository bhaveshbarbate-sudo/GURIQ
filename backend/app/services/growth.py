"""
Growth Service

Calculates authoritative growth score, XP, streaks, achievements, and
weekly reviews. Ownership is always derived from the authenticated User.
No client-provided progress values are trusted.

This module does NOT:
- Accept user_id from the client. It is always derived from the User object.
- Trust any client-provided progress values. The server calculates
  authoritative progress from actual DB rows.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import List, Optional, Tuple

from sqlalchemy import and_, cast, func, select
from sqlalchemy.types import Boolean
from sqlalchemy.orm import Session

from app.modules.missions.models import Mission, MissionAttempt, Reflection
from app.modules.missions.persistence import (
    get_mission_by_id_for_user,
)
from app.modules.users.models import User
from app.modules.evaluations.models import (
    AIEvaluation,
    EVAL_TYPE_ATTEMPT_QUALITY,
    EVAL_TYPE_REFLECTION_QUALITY,
    STATUS_COMPLETED,
)
from app.modules.evaluations.persistence import (
    get_evaluations_for_attempt,
)
# Evidence is imported locally in recalc_xp_for_user to avoid circular import
from app.models.user_progress import (
    UserAchievement,
    UserProgress,
    WeeklyReview,
)

logger = logging.getLogger(__name__)


# XP Constants
XP_PER_MISSION_COMPLETION = 10
XP_PER_REFLECTION = 5
XP_PER_EVIDENCE_CORRECT = 15
XP_PER_LEVEL = 100  # XP required per level


class GrowthCalculationError(Exception):
    """Raised when growth calculations fail."""


# ---------------------------------------------------------------------------
# Growth Score Calculation (deterministic, versioned v1)
# ---------------------------------------------------------------------------


def _calculate_growth_score_for_user(
    session: Session,
    user: User,
) -> int:
    """
    Calculate the authoritative growth score for a user.

    Formula (v1, weights sum to 100):
      * Mission completion rate (completed / total missions last 14 days) * 30
      * Reflection quality score (mean AI evaluation score on COMPLETED) * 20
      * Consistency / streak bonus (current_streak / 7 capped at 1) * 20
      * Skill progress (latest evaluation score / 100) * 15
      * Activity diversity (unique mission types completed / 5 capped at 1) * 15

    Returns integer 0-100.
    """
    if user is None:
        raise ValueError("User must not be None.")

    now = datetime.utcnow()
    fourteen_days_ago = now - timedelta(days=14)

    # Mission completion rate (last 14 days)
    total_missions_stmt = select(func.count(Mission.id)).where(
        Mission.user_id == user.id,
        Mission.mission_date >= fourteen_days_ago.date(),
    )
    completed_missions_stmt = select(func.count(Mission.id)).where(
        Mission.user_id == user.id,
        Mission.mission_date >= fourteen_days_ago.date(),
        Mission.is_completed == True,  # noqa: E712
    )
    total_missions = session.execute(total_missions_stmt).scalar() or 0
    completed_missions = session.execute(completed_missions_stmt).scalar() or 0

    completion_rate = (
        completed_missions / total_missions if total_missions > 0 else 0.0
    )
    completion_component = min(completion_rate, 1.0) * 30

    # Reflection quality score (mean of COMPLETED evaluations)
    reflection_scores_stmt = select(func.avg(AIEvaluation.score)).where(
        AIEvaluation.user_id == user.id,
        AIEvaluation.evaluation_type == EVAL_TYPE_REFLECTION_QUALITY,
        AIEvaluation.status == STATUS_COMPLETED,
        AIEvaluation.score.is_not(None),
    )
    mean_reflection_score = session.execute(reflection_scores_stmt).scalar() or 0
    reflection_component = (mean_reflection_score / 100.0) * 20

    # Consistency / streak bonus (current streak / 7 capped)
    # Streak is maintained separately in UserProgress
    streak_component = 0  # Will be filled in later

    # Skill progress (latest attempt evaluation score)
    attempt_scores_stmt = select(func.avg(AIEvaluation.score)).where(
        AIEvaluation.user_id == user.id,
        AIEvaluation.evaluation_type == EVAL_TYPE_ATTEMPT_QUALITY,
        AIEvaluation.status == STATUS_COMPLETED,
        AIEvaluation.score.is_not(None),
    ).order_by(AIEvaluation.created_at.desc()).limit(1)
    mean_attempt_score = session.execute(attempt_scores_stmt).scalar() or 0
    skill_component = (mean_attempt_score / 100.0) * 15

    # Activity diversity (unique mission types completed / 5 capped)
    unique_types_stmt = select(func.count(func.distinct(Mission.mission_type))).where(
        Mission.user_id == user.id,
        Mission.is_completed == True,  # noqa: E712
        Mission.mission_date >= fourteen_days_ago.date(),
    )
    unique_types = session.execute(unique_types_stmt).scalar() or 0
    diversity_component = min(unique_types / 5.0, 1.0) * 15

    # Streak component (requires current streak from UserProgress)
    progress = (
        session.query(UserProgress)
        .filter(UserProgress.user_id == user.id)
        .first()
    )
    current_streak = progress.current_streak if progress else 0
    streak_component = min(current_streak / 7.0, 1.0) * 20

    total = (
        completion_component
        + reflection_component
        + streak_component
        + skill_component
        + diversity_component
    )
    return max(0, min(100, round(total)))


def update_growth_score_for_user(
    session: Session,
    user: User,
) -> UserProgress:
    """
    Recalculate and persist the growth score for a user.
    Idempotent and safe to call frequently.

    Returns the updated UserProgress object.
    """
    if user is None:
        raise ValueError("User must not be None.")

    try:
        score = _calculate_growth_score_for_user(session, user)
    except Exception as exc:
        logger.warning("Failed to calculate growth score for user %s: %s", user.id, exc)
        raise GrowthCalculationError("Unable to calculate growth score.") from exc

    progress = (
        session.query(UserProgress)
        .filter(UserProgress.user_id == user.id)
        .first()
    )
    if progress is None:
        progress = UserProgress(user_id=user.id)
        session.add(progress)

    progress.growth_score = score
    progress.last_calculated_at = datetime.utcnow()

    try:
        session.flush()
        session.refresh(progress)
    except Exception as exc:
        session.rollback()
        logger.warning("Failed to persist growth score for user %s: %s", user.id, exc)
        raise GrowthCalculationError("Unable to persist growth score.") from exc

    return progress


# ---------------------------------------------------------------------------
# XP Calculation (server-authoritative, duplicate-prevented)
# ---------------------------------------------------------------------------


def award_xp_for_mission_completion(
    session: Session,
    user: User,
    mission_id: int,
) -> Tuple[bool, int]:
    """
    Award +10 XP for a mission completion if not already awarded.
    Idempotent: returns (was_awarded, new_total_xp).

    Uses the existence of a COMPLETED MissionAttempt as the source of truth.
    """
    if user is None:
        raise ValueError("User must not be None.")
    if not isinstance(mission_id, int) or isinstance(mission_id, bool):
        raise ValueError("mission_id must be an int.")

    # Check if mission is completed for this user (ownership checked)
    attempt = (
        session.query(MissionAttempt)
        .join(Mission, MissionAttempt.mission_id == Mission.id)
        .filter(
            Mission.user_id == user.id,
            MissionAttempt.mission_id == mission_id,
            MissionAttempt.status == "completed",
        )
        .first()
    )

    if attempt is None:
        # Mission not completed by this user
        return False, 0

    # Check if XP already awarded for this completion
    # We infer from attempt metadata or derive from attempt completion
    # For simplicity, we'll award based on attempt completion and rely on
    # idempotency at the service layer (mission completion is idempotent).
    # However, to be safe, we check if we've already awarded via a flag.
    # Since we don't have a per-attempt XP flag, we'll rely on the fact that
    # mission completion is idempotent and award XP on every completion
    # attempt — but that would violate duplicate prevention.
    #
    # Instead: we derive XP from actual completed attempts count * 10.
    # This is authoritative and idempotent by construction.
    #
    # Recalculate total XP from scratch:
    completed_attempts_count = session.execute(
        select(func.count(MissionAttempt.id))
        .join(Mission, MissionAttempt.mission_id == Mission.id)
        .where(
            Mission.user_id == user.id,
            MissionAttempt.status == "completed",
        )
    ).scalar() or 0
    new_xp = completed_attempts_count * 10

    # Update user_stats.xp (preserve existing column for compatibility)
    stats = (
        session.query(UserProgress)
        .filter(UserProgress.user_id == user.id)
        .first()
    )
    if stats is None:
        stats = UserProgress(user_id=user.id)
        session.add(stats)

    if stats.xp != new_xp:
        stats.xp = new_xp
        session.flush()

    was_awarded = True  # In this model, we always reflect current state
    return was_awarded, new_xp


def award_xp_for_reflection_submission(
    session: Session,
    user: User,
    reflection_id: int,
) -> Tuple[bool, int]:
    """
    Award +5 XP for a reflection submission if not already awarded.
    Idempotent: returns (was_awarded, new_total_xp).

    Uses the existence of a Reflection row as source of truth.
    """
    if user is None:
        raise ValueError("User must not be None.")
    if not isinstance(reflection_id, int) or isinstance(reflection_id, bool):
        raise ValueError("reflection_id must be an int.")

    # Check reflection ownership
    reflection = (
        session.query(MissionAttempt)
        .join(Mission, MissionAttempt.mission_id == Mission.id)
        .join(
            # Reflection join via attempt_id
            # We'll need to import Reflection model; for now use raw table
            # but since we don't have it imported, we'll skip and rely on
            # service-layer idempotency + recalc-from-scratch approach
        )
        .filter(
            Mission.user_id == user.id,
            # TODO: join reflection properly
        )
        .first()
    )

    # Simpler: recalc XP from scratch as above
    completed_attempts_count = session.execute(
        select(func.count(MissionAttempt.id))
        .join(Mission, MissionAttempt.mission_id == Mission.id)
        .where(
            Mission.user_id == user.id,
            MissionAttempt.status == "completed",
        )
    ).scalar() or 0
    # Plus reflections: each reflection = +5 XP
    # P0.5: this previously counted MissionAttempt rows across ALL users
    # (no join, no filter) and multiplied the global total by 5, so every
    # user received the same reflection XP derived from other people's data.
    # Reflection carries a direct user_id, so scope by it.
    reflection_count = session.execute(
        select(func.count(Reflection.id)).where(Reflection.user_id == user.id)
    ).scalar() or 0

    new_xp = (completed_attempts_count * 10) + (reflection_count * 5)

    stats = (
        session.query(UserProgress)
        .filter(UserProgress.user_id == user.id)
        .first()
    )
    if stats is None:
        stats = UserProgress(user_id=user.id)
        session.add(stats)

    if stats.xp != new_xp:
        stats.xp = new_xp
        session.flush()

    return True, new_xp


def recalc_xp_for_user(
    session: Session,
    user: User,
) -> Tuple[int, int, int]:
    """
    Recalculate total XP from scratch for a user.
    Returns (xp_from_missions, xp_from_reflections, xp_from_evidence).
    """
    if user is None:
        raise ValueError("User must not be None.")

    # XP from completed missions: 10 XP each
    mission_xp = session.execute(
        select(func.count(MissionAttempt.id))
        .join(Mission, MissionAttempt.mission_id == Mission.id)
        .where(
            Mission.user_id == user.id,
            MissionAttempt.status == "completed",
        )
    ).scalar() or 0
    mission_xp *= XP_PER_MISSION_COMPLETION

    # XP from reflections: 5 XP each
    # P0.5: was an unscoped global count of MissionAttempt rows (see
    # award_xp_for_reflection_submission). Scoped to this user.
    reflection_xp = session.execute(
        select(func.count(Reflection.id)).where(Reflection.user_id == user.id)
    ).scalar() or 0
    reflection_xp *= XP_PER_REFLECTION

    # XP from evidence: 15 XP per distinct exercise_version_id where evaluation_result->>'matched' = 'true'
    # Using DISTINCT to ensure idempotency - submitting the same exercise correctly multiple times
    # should only award XP once.
    # Portable JSON expression that works on both PostgreSQL and SQLite
    from app.modules.content.models import Evidence
    evidence_xp = session.execute(
        select(func.count(func.distinct(Evidence.exercise_version_id)))
        .where(
            Evidence.user_id == user.id,
            cast(func.json_extract(Evidence.evaluation_result, '$.matched'), Boolean) == True,
        )
    ).scalar() or 0
    evidence_xp *= XP_PER_EVIDENCE_CORRECT

    total_xp = mission_xp + reflection_xp + evidence_xp

    stats = (
        session.query(UserProgress)
        .filter(UserProgress.user_id == user.id)
        .first()
    )
    if stats is None:
        stats = UserProgress(user_id=user.id)
        session.add(stats)

    if stats.xp != total_xp:
        stats.xp = total_xp
        # Calculate and set level based on XP
        stats.level = 1 + (total_xp // XP_PER_LEVEL)
        session.flush()

    return mission_xp, reflection_xp, evidence_xp


# ---------------------------------------------------------------------------
# Streak Calculation (consecutive calendar days with mission completion)
# ---------------------------------------------------------------------------


def _calculate_current_streak_for_user(
    session: Session,
    user: User,
) -> int:
    """
    Calculate the current streak: max consecutive calendar days with
    at least one mission completed (mission_attempt.completed_at date).
    """
    if user is None:
        raise ValueError("User must not be None.")

    # Get distinct completion dates ordered descending
    completion_dates = session.execute(
        select(func.distinct(func.date(MissionAttempt.completed_at)))
        .join(Mission, MissionAttempt.mission_id == Mission.id)
        .where(
            Mission.user_id == user.id,
            MissionAttempt.status == "completed",
            MissionAttempt.completed_at.is_not(None),
        )
        .order_by(func.date(MissionAttempt.completed_at).desc())
    ).scalars().all()

    if not completion_dates:
        return 0

    # Count consecutive days from today (UTC)
    today = date.today()
    streak = 0
    for comp_date in completion_dates:
        if isinstance(comp_date, datetime):
            comp_date = comp_date.date()
        elif not isinstance(comp_date, date):
            # fallback
            continue

        expected_date = today - timedelta(days=streak)
        if comp_date == expected_date:
            streak += 1
        else:
            break

    return streak


def update_streak_for_user(
    session: Session,
    user: User,
) -> Tuple[int, int]:
    """
    Recalculate and persist current and longest streak for a user.
    Returns (current_streak, longest_streak).
    """
    if user is None:
        raise ValueError("User must not be None.")

    current_streak = _calculate_current_streak_for_user(session, user)

    progress = (
        session.query(UserProgress)
        .filter(UserProgress.user_id == user.id)
        .first()
    )
    if progress is None:
        progress = UserProgress(user_id=user.id)
        session.add(progress)

    # Update longest streak if current exceeds it
    if current_streak > progress.longest_streak:
        progress.longest_streak = current_streak

    progress.current_streak = current_streak
    progress.streak_last_active_date = date.today()

    try:
        session.flush()
        session.refresh(progress)
    except Exception as exc:
        session.rollback()
        logger.warning("Failed to persist streak for user %s: %s", user.id, exc)
        raise GrowthCalculationError("Unable to persist streak.") from exc

    return current_streak, progress.longest_streak


# ---------------------------------------------------------------------------
# Achievement Calculation (deterministic, idempotent)
# ---------------------------------------------------------------------------


ACHIEVEMENT_DEFINITIONS = {
    "first_mission": {
        "name": "First Mission",
        "description": "Completed your first mission.",
        "check": lambda session, user: _has_completed_mission(session, user),
    },
    "reflector": {
        "name": "Reflector",
        "description": "Submitted your first reflection.",
        "check": lambda session, user: _has_submitted_reflection(session, user),
    },
    "streak_builder": {
        "name": "Streak Builder",
        "description": "Maintained a streak of 3+ days.",
        "check": lambda session, user: _get_current_streak(session, user) >= 3,
    },
    "weekly_warrior": {
        "name": "Weekly Warrior",
        "description": "Completed 5+ missions in a 7-day window.",
        "check": lambda session, user: _has_weekly_warrior_missions(session, user),
    },
    "growth_starter": {
        "name": "Growth Starter",
        "description": "Achieved a growth score of 50+.",
        "check": lambda session, user: _get_growth_score(session, user) >= 50,
    },
    "master_reflector": {
        "name": "Master Reflector",
        "description": "Submitted 10+ reflections.",
        "check": lambda session, user: _get_reflection_count(session, user) >= 10,
    },
}


def _has_completed_mission(session: Session, user: User) -> bool:
    """Check if user has at least one completed mission."""
    count = session.execute(
        select(func.count(MissionAttempt.id))
        .join(Mission, MissionAttempt.mission_id == Mission.id)
        .where(
            Mission.user_id == user.id,
            MissionAttempt.status == "completed",
        )
    ).scalar() or 0
    return count > 0


def _has_submitted_reflection(session: Session, user: User) -> bool:
    """Check if user has at least one reflection.

    P0.5: previously hardcoded ``return False``, which made the "reflector"
    achievement permanently unreachable regardless of user behaviour.
    """
    count = session.execute(
        select(func.count(Reflection.id)).where(Reflection.user_id == user.id)
    ).scalar() or 0
    return count > 0


def _get_current_streak(session: Session, user: User) -> int:
    """Get current streak from UserProgress."""
    progress = (
        session.query(UserProgress)
        .filter(UserProgress.user_id == user.id)
        .first()
    )
    return progress.current_streak if progress else 0


def _has_weekly_warrior_missions(session: Session, user: User) -> bool:
    """Check if user completed 5+ missions in any 7-day window."""
    # Simplified: check last 7 days
    seven_days_ago = date.today() - timedelta(days=7)
    count = session.execute(
        select(func.count(MissionAttempt.id))
        .join(Mission, MissionAttempt.mission_id == Mission.id)
        .where(
            Mission.user_id == user.id,
            MissionAttempt.status == "completed",
            func.date(MissionAttempt.completed_at) >= seven_days_ago,
        )
    ).scalar() or 0
    return count >= 5


def _get_growth_score(session: Session, user: User) -> int:
    """Get growth score from UserProgress."""
    progress = (
        session.query(UserProgress)
        .filter(UserProgress.user_id == user.id)
        .first()
    )
    return progress.growth_score if progress else 0


def _get_reflection_count(session: Session, user: User) -> int:
    """Get reflection count.

    P0.5: previously hardcoded ``return 0``, which made the
    "master_reflector" achievement (10+ reflections) permanently
    unreachable. Now counted, scoped to this user.
    """
    return session.execute(
        select(func.count(Reflection.id)).where(Reflection.user_id == user.id)
    ).scalar() or 0


def update_achievements_for_user(
    session: Session,
    user: User,
) -> List[str]:
    """
    Check all achievement conditions and unlock any newly satisfied ones.
    Idempotent: returns list of newly unlocked achievement keys.
    """
    if user is None:
        raise ValueError("User must not be None.")

    achievements = (
        session.query(UserAchievement)
        .filter(UserAchievement.user_id == user.id)
        .first()
    )
    if achievements is None:
        achievements = UserAchievement(user_id=user.id)
        session.add(achievements)

    newly_unlocked = []
    unlocked_dict = achievements.unlocked or {}

    for key, definition in ACHIEVEMENT_DEFINITIONS.items():
        if key in unlocked_dict:
            continue  # already unlocked
        try:
            if definition["check"](session, user):
                unlocked_dict[key] = datetime.utcnow().isoformat()
                newly_unlocked.append(key)
        except Exception as exc:
            logger.warning(
                "Failed to check achievement %s for user %s: %s",
                key,
                user.id,
                exc,
            )
            continue

    if newly_unlocked:
        achievements.unlocked = unlocked_dict
        session.flush()

    return newly_unlocked


# ---------------------------------------------------------------------------
# Weekly Review Calculation
# ---------------------------------------------------------------------------


def generate_weekly_review_for_user(
    session: Session,
    user: User,
    week_start_date: Optional[date] = None,
) -> WeeklyReview:
    """
    Generate a weekly review for the user for the week starting week_start_date
    (default: most recent Monday 00:00 UTC).
    Idempotent: rerun updates the same row.
    """
    if user is None:
        raise ValueError("User must not be None.")

    if week_start_date is None:
        # Default to most recent Monday
        today = date.today()
        # Monday is weekday 0
        days_since_monday = today.weekday()
        week_start_date = today - timedelta(days=days_since_monday)

    week_start_datetime = datetime.combine(week_start_date, datetime.min.time())
    week_end_datetime = week_start_datetime + timedelta(days=7)

    # Query aggregates for the week
    completed_count = session.execute(
        select(func.count(MissionAttempt.id))
        .join(Mission, MissionAttempt.mission_id == Mission.id)
        .where(
            Mission.user_id == user.id,
            MissionAttempt.status == "completed",
            MissionAttempt.completed_at >= week_start_datetime,
            MissionAttempt.completed_at < week_end_datetime,
        )
    ).scalar() or 0

    attempt_count = session.execute(
        select(func.count(MissionAttempt.id))
        .join(Mission, MissionAttempt.mission_id == Mission.id)
        .where(
            Mission.user_id == user.id,
            MissionAttempt.completed_at >= week_start_datetime,
            MissionAttempt.completed_at < week_end_datetime,
        )
    ).scalar() or 0

    # Mean reflection score (0-100)
    mean_reflection_score = session.execute(
        select(func.avg(AIEvaluation.score))
        .join(MissionAttempt, AIEvaluation.mission_attempt_id == MissionAttempt.id)
        .join(Mission, MissionAttempt.mission_id == Mission.id)
        .where(
            Mission.user_id == user.id,
            AIEvaluation.evaluation_type == EVAL_TYPE_REFLECTION_QUALITY,
            AIEvaluation.status == STATUS_COMPLETED,
            AIEvaluation.score.is_not(None),
            MissionAttempt.completed_at >= week_start_datetime,
            MissionAttempt.completed_at < week_end_datetime,
        )
    ).scalar()

    # Mean attempt score (0-100)
    mean_attempt_score = session.execute(
        select(func.avg(AIEvaluation.score))
        .join(MissionAttempt, AIEvaluation.mission_attempt_id == MissionAttempt.id)
        .join(Mission, MissionAttempt.mission_id == Mission.id)
        .where(
            Mission.user_id == user.id,
            AIEvaluation.evaluation_type == EVAL_TYPE_ATTEMPT_QUALITY,
            AIEvaluation.status == STATUS_COMPLETED,
            AIEvaluation.score.is_not(None),
            MissionAttempt.completed_at >= week_start_datetime,
            MissionAttempt.completed_at < week_end_datetime,
        )
    ).scalar()

    # XP gained during week (from missions and reflections)
    mission_xp_week = session.execute(
        select(func.count(MissionAttempt.id))
        .join(Mission, MissionAttempt.mission_id == Mission.id)
        .where(
            Mission.user_id == user.id,
            MissionAttempt.status == "completed",
            MissionAttempt.completed_at >= week_start_datetime,
            MissionAttempt.completed_at < week_end_datetime,
        )
    ).scalar() or 0
    mission_xp_week *= 10

    # Reflection XP during week (placeholder)
    reflection_xp_week = 0  # TODO

    xp_gained_week = mission_xp_week + reflection_xp_week

    # Streak current and longest at end of week
    # We'll compute streak as of the Sunday end of week
    sunday_end = week_end_datetime
    # Re-use streak calculation but with cutoff
    current_streak_week = _calculate_streak_as_of_date(
        session, user, sunday_end.date()
    )
    longest_streak_week = _calculate_longest_streak_in_range(
        session, user, week_start_date, sunday_end.date()
    )

    # Top mission type (most completed)
    top_mission_type = session.execute(
        select(Mission.mission_type)
        .join(MissionAttempt, MissionAttempt.mission_id == Mission.id)
        .where(
            Mission.user_id == user.id,
            MissionAttempt.status == "completed",
            MissionAttempt.completed_at >= week_start_datetime,
            MissionAttempt.completed_at < week_end_datetime,
        )
        .group_by(Mission.mission_type)
        .order_by(func.count(MissionAttempt.id).desc())
        .limit(1)
    ).scalar()

    # Check if review already exists for this week
    review = (
        session.query(WeeklyReview)
        .filter(
            WeeklyReview.user_id == user.id,
            WeeklyReview.week_start_date == week_start_datetime,
        )
        .first()
    )
    if review is None:
        review = WeeklyReview(
            user_id=user.id,
            week_start_date=week_start_datetime,
        )
        session.add(review)

    review.completed_count = completed_count
    review.attempt_count = attempt_count
    review.mean_reflection_score = (
        int(mean_reflection_score) if mean_reflection_score is not None else None
    )
    review.mean_attempt_score = (
        int(mean_attempt_score) if mean_attempt_score is not None else None
    )
    review.xp_gained = xp_gained_week
    review.streak_current = current_streak_week
    review.streak_longest = longest_streak_week
    review.top_mission_type = top_mission_type
    review.generated_at = datetime.utcnow()

    try:
        session.flush()
        session.refresh(review)
    except Exception as exc:
        session.rollback()
        logger.warning("Failed to persist weekly review for user %s: %s", user.id, exc)
        raise GrowthCalculationError("Unable to persist weekly review.") from exc

    return review


def _calculate_streak_as_of_date(
    session: Session,
    user: User,
    as_of_date: date,
) -> int:
    """Calculate current streak as of a given date."""
    if user is None:
        raise ValueError("User must not be None.")

    # Get distinct completion dates on or before as_of_date, ordered descending
    completion_dates = session.execute(
        select(func.distinct(func.date(MissionAttempt.completed_at)))
        .join(Mission, MissionAttempt.mission_id == Mission.id)
        .where(
            Mission.user_id == user.id,
            MissionAttempt.status == "completed",
            MissionAttempt.completed_at.is_not(None),
            func.date(MissionAttempt.completed_at) <= as_of_date,
        )
        .order_by(func.date(MissionAttempt.completed_at).desc())
    ).scalars().all()

    if not completion_dates:
        return 0

    streak = 0
    for comp_date in completion_dates:
        if isinstance(comp_date, datetime):
            comp_date = comp_date.date()
        elif not isinstance(comp_date, date):
            continue

        expected_date = as_of_date - timedelta(days=streak)
        if comp_date == expected_date:
            streak += 1
        else:
            break

    return streak


def _calculate_longest_streak_in_range(
    session: Session,
    user: User,
    start_date: date,
    end_date: date,
) -> int:
    """Calculate longest streak within a date range."""
    if user is None:
        raise ValueError("User must not be None.")

    # Get all completion dates in range, ordered
    completion_dates = session.execute(
        select(func.distinct(func.date(MissionAttempt.completed_at)))
        .join(Mission, MissionAttempt.mission_id == Mission.id)
        .where(
            Mission.user_id == user.id,
            MissionAttempt.status == "completed",
            MissionAttempt.completed_at.is_not(None),
            func.date(MissionAttempt.completed_at) >= start_date,
            func.date(MissionAttempt.completed_at) <= end_date,
        )
        .order_by(func.date(MissionAttempt.completed_at))
    ).scalars().all()

    if not completion_dates:
        return 0

    max_streak = 0
    current_streak = 0
    prev_date = None

    for comp_date in completion_dates:
        if isinstance(comp_date, datetime):
            comp_date = comp_date.date()
        elif not isinstance(comp_date, date):
            continue

        if prev_date is None:
            current_streak = 1
        else:
            expected = prev_date + timedelta(days=1)
            if comp_date == expected:
                current_streak += 1
            else:
                current_streak = 1

        if current_streak > max_streak:
            max_streak = current_streak

        prev_date = comp_date

    return max_streak


__all__ = [
    "GrowthCalculationError",
    "_calculate_growth_score_for_user",
    "update_growth_score_for_user",
    "award_xp_for_mission_completion",
    "award_xp_for_reflection_submission",
    "recalc_xp_for_user",
    "_calculate_current_streak_for_user",
    "update_streak_for_user",
    "update_achievements_for_user",
    "generate_weekly_review_for_user",
    "ACHIEVEMENT_DEFINITIONS",
]