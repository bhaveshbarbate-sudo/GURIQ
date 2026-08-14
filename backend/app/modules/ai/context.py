"""
AI Context Engine
-----------------
Loads user context for personalized AI responses.

Currently sources:
- The authenticated User (from get_current_user).
- The user's Profile (name, skills, interests, future_goal).

Future phases will add:
- UserStats (level, XP, streak).
- Recent missions / progress.
- Roadmap state.

This module NEVER accepts a user_id from the client. Ownership is
always derived from the authenticated User object.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from app.modules.users.models import User
from app.modules.users.service import get_profile_for_user


@dataclass
class UserContext:
    """Structured user context for AI personalization."""

    user_id: int
    name: Optional[str]
    skills: Optional[str]
    interests: Optional[str]
    future_goal: Optional[str]


def load_user_context(user: User) -> UserContext:
    """
    Load the AI-relevant context for the given authenticated user.

    Args:
        user: The authenticated User.

    Returns:
        A UserContext populated from the user's profile (if any).
        Fields are None when the profile is missing or the field is unset.
    """
    if user is None:
        raise ValueError("user must not be None.")

    profile = get_profile_for_user(user)

    return UserContext(
        user_id=user.id,
        name=getattr(profile, "name", None) if profile else None,
        skills=getattr(profile, "skills", None) if profile else None,
        interests=getattr(profile, "interests", None) if profile else None,
        future_goal=getattr(profile, "future_goal", None) if profile else None,
    )

