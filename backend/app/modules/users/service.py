"""
Users Service
-------------
Service-layer logic for the users module.

Responsibilities:
- Profile lookup for the authenticated user.
- Profile creation / update for the authenticated user.
- Safe database transaction handling (commit / rollback / close).

This module reuses:
- app.database.session.SessionLocal
- app.modules.users.models.Profile

It does NOT:
- Create new database engines or sessions.
- Implement API endpoints or FastAPI dependencies.
- Accept a user_id from the client. Ownership is ALWAYS derived
  from the authenticated User passed in by the caller.
"""

from typing import Optional

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.modules.users.models import Profile, User


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_session() -> Session:
    """Return a new database session from the existing SessionLocal factory."""
    return SessionLocal()


# ---------------------------------------------------------------------------
# Profile lookup
# ---------------------------------------------------------------------------

def get_profile_for_user(user: User) -> Optional[Profile]:
    """
    Return the Profile belonging to the given authenticated User.

    The caller MUST pass the authenticated User (typically obtained
    from `get_current_user`). Ownership is derived from the User
    object — never from any client-supplied identifier.

    Args:
        user: The authenticated User whose profile should be loaded.

    Returns:
        The Profile object if one exists, otherwise None.
    """
    if user is None:
        raise ValueError("User must not be None.")

    session: Session = _get_session()
    try:
        return (
            session.query(Profile)
            .filter(Profile.user_id == user.id)
            .first()
        )
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Profile create / update
# ---------------------------------------------------------------------------

def upsert_profile_for_user(
    user: User,
    name: Optional[str] = None,
    age: Optional[int] = None,
    skills: Optional[str] = None,
    interests: Optional[str] = None,
    future_goal: Optional[str] = None,
    apply_name: bool = False,
    apply_age: bool = False,
    apply_skills: bool = False,
    apply_interests: bool = False,
    apply_future_goal: bool = False,
) -> Profile:
    """
    Create or update the Profile belonging to the given authenticated User.

    Behavior:
    - If the user has no Profile, a new one is created and linked to
      the user via the server-owned `user_id` field. On creation, any
      field whose corresponding `apply_*` flag is True is set from the
      supplied value; fields whose flag is False are left as None.
    - If the user already has a Profile, only the fields whose
      corresponding `apply_*` flag is True are written. Fields whose
      flag is False are left unchanged. This lets the caller
      distinguish "field omitted" (apply_* = False) from "field set
      to null" (apply_* = True with value None), so that explicit
      clears are honored.

    The caller MUST pass the authenticated User. Ownership is derived
    from the User object — never from any client-supplied identifier.
    The client cannot set profile.id or profile.user_id.

    Args:
        user:               The authenticated User.
        name:               Display name (optional).
        age:                Age in years (optional).
        skills:             Free-text skills (optional).
        interests:          Free-text interests (optional).
        future_goal:        Free-text future goal (optional).
        apply_name:         If True, write `name` (including None).
        apply_age:          If True, write `age` (including None).
        apply_skills:       If True, write `skills` (including None).
        apply_interests:    If True, write `interests` (including None).
        apply_future_goal:  If True, write `future_goal` (including None).

    Returns:
        The persisted Profile object.

    Raises:
        ValueError: If the user is None.
        RuntimeError: If the database operation fails. The original
            SQLAlchemy error is NOT leaked to the caller.
    """
    if user is None:
        raise ValueError("User must not be None.")

    session: Session = _get_session()
    try:
        profile = (
            session.query(Profile)
            .filter(Profile.user_id == user.id)
            .first()
        )

        if profile is None:
            profile = Profile(
                user_id=user.id,
                name=name if apply_name else None,
                age=age if apply_age else None,
                skills=skills if apply_skills else None,
                interests=interests if apply_interests else None,
                future_goal=future_goal if apply_future_goal else None,
            )
            session.add(profile)
        else:
            if apply_name:
                profile.name = name
            if apply_age:
                profile.age = age
            if apply_skills:
                profile.skills = skills
            if apply_interests:
                profile.interests = interests
            if apply_future_goal:
                profile.future_goal = future_goal

        try:
            session.commit()
        except SQLAlchemyError:
            session.rollback()
            raise RuntimeError("Failed to persist profile.")

        session.refresh(profile)
        return profile
    except RuntimeError:
        raise
    except SQLAlchemyError:
        # Defensive: any unexpected SQLAlchemy error is wrapped.
        try:
            session.rollback()
        except Exception:
            pass
        raise RuntimeError("Failed to persist profile.")
    finally:
        session.close()
