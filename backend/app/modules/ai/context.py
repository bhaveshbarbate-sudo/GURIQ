"""
AI Context Engine
-----------------
Loads user context for personalized AI responses.

Currently sources:
- The authenticated User (from get_current_user).
- The user's Profile (name, skills, interests, future_goal).
- UserProgress (growth_score, level).
- Evidence records via canonical skill relationships (skills_practiced).

This module NEVER accepts a user_id from the client. Ownership is
always derived from the authenticated User object.

NOTE: `get_db` is imported lazily inside `load_user_context` so that
test-time monkeypatches to `app.core.dependencies.get_db` are visible
even when this module was imported before the patch.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, List, Dict

from app.modules.users.models import User
from app.modules.users.service import get_profile_for_user
from app.models.user_progress import UserProgress
from app.modules.content.models import Evidence, ExerciseSkill, SkillIdentity, SkillVersion, SkillPublication
from sqlalchemy import cast
from sqlalchemy.types import Boolean, Text, Integer


@dataclass
class SkillPracticeEntry:
    """Structured skill practice entry from user's evidence."""

    canonical_key: str
    title: str
    attempt_count: int
    latest_correct: bool


@dataclass
class UserContext:
    """Structured user context for AI personalization."""

    user_id: int
    name: Optional[str]
    skills: Optional[str]
    interests: Optional[str]
    future_goal: Optional[str]
    skills_practiced: Optional[List[Dict]] = None
    growth_score: Optional[int] = None
    level: Optional[int] = None


def _load_skills_practiced(session, user_id: int) -> List[Dict]:
    """
    Load the user's practiced skills from evidence records.

    Derived from real Evidence joined through canonical content relationships.
    Returns up to 10 entries ordered by attempt_count DESC, then canonical_key.
    """
    from sqlalchemy import func, desc
    from sqlalchemy.orm import aliased

    SkillPub = aliased(SkillPublication)
    SkillVer = aliased(SkillVersion)

    # Get titles from published skills - portable for SQLite/PostgreSQL
    published_skills_titles = (
        session.query(
            SkillIdentity.canonical_key,
            cast(func.json_extract(SkillVer.content_json, '$.title'), Text).label("title"),
        )
        .join(SkillPub, SkillPub.skill_identity_id == SkillIdentity.id)
        .join(SkillVer, SkillVer.id == SkillPub.skill_version_id)
        .filter(SkillPub.status == "ACTIVE")
        .subquery()
    )

    # For SQLite compatibility, we'll collect the data in Python
    # instead of using complex subqueries in the SQL
    results = (
        session.query(
            SkillIdentity.canonical_key,
            cast(func.json_extract(SkillVer.content_json, '$.title'), Text).label("title"),
            func.count(Evidence.id).label("attempt_count"),
            func.sum(cast(func.json_extract(Evidence.evaluation_result, '$.matched'), Integer)).label("correct_count"),
            func.max(cast(func.json_extract(Evidence.evaluation_result, '$.matched'), Boolean)).label("latest_correct"),
        )
        .join(ExerciseSkill, ExerciseSkill.exercise_identity_id == Evidence.exercise_identity_id)
        .join(SkillIdentity, SkillIdentity.id == ExerciseSkill.skill_identity_id)
        .join(SkillPub, SkillPub.skill_identity_id == SkillIdentity.id)
        .join(SkillVer, SkillVer.id == SkillPub.skill_version_id)
        .filter(Evidence.user_id == user_id)
        .filter(SkillPub.status == "ACTIVE")
        .group_by(SkillIdentity.canonical_key, cast(func.json_extract(SkillVer.content_json, '$.title'), Text))
        .order_by(desc("attempt_count"), SkillIdentity.canonical_key)
        .limit(10)
        .all()
    )

    skills_practiced = []
    for row in results:
        attempt_count = row.attempt_count
        correct_count = row.correct_count or 0
        if attempt_count >= 3:
            proficiency = correct_count / attempt_count
        else:
            proficiency = None
        skills_practiced.append({
            "canonical_key": row.canonical_key,
            "title": row.title,
            "attempt_count": attempt_count,
            "correct_count": correct_count,
            "proficiency": proficiency,
            "latest_correct": bool(row.latest_correct),
        })

    return skills_practiced


def _load_user_progress(session, user_id: int) -> tuple:
    """
    Load user's growth_score and level from UserProgress.

    Returns tuple of (growth_score, level).
    """
    progress = (
        session.query(UserProgress)
        .filter(UserProgress.user_id == user_id)
        .first()
    )
    if progress:
        return progress.growth_score, progress.level
    return 0, 1


def load_user_context(user: User) -> UserContext:
    """
    Load the AI-relevant context for the given authenticated user.

    Args:
        user: The authenticated User.

    Returns:
        A UserContext populated from the user's profile, progress, and evidence.
        Fields are None/empty when the data is missing.
    """
    if user is None:
        raise ValueError("user must not be None.")

    # Lazy import of get_db so that test-time monkeypatches to
    # app.core.dependencies.get_db (or other dependency overrides)
    # are visible even when this module was imported before the patch.
    from app.core.dependencies import get_db

    db = next(get_db())
    try:
        profile = get_profile_for_user(user)
        skills_practiced = _load_skills_practiced(db, user.id)
        growth_score, level = _load_user_progress(db, user.id)

        return UserContext(
            user_id=user.id,
            name=getattr(profile, "name", None) if profile else None,
            skills=getattr(profile, "skills", None) if profile else None,
            interests=getattr(profile, "interests", None) if profile else None,
            future_goal=getattr(profile, "future_goal", None) if profile else None,
            skills_practiced=skills_practiced,
            growth_score=growth_score,
            level=level,
        )
    finally:
        db.close()
