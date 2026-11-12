"""
User, Profile, and UserStats models

User model security design:
- password_hash uses bcrypt (via app.core.security).
- Plaintext passwords are NEVER stored, returned, or logged.
- email is normalized (strip + lowercase) for consistent lookup.
- is_verified tracks email verification state.
- verification_token / verification_token_expires_at are single-use,
  one-time tokens for email verification.
- password_reset_token / password_reset_token_expires_at are single-use
  tokens for password reset with strict expiration (60 seconds max).
- Neither token value is ever returned in API responses.
"""

from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    ForeignKey,
    Text,
    CheckConstraint,
    Boolean,
)
from sqlalchemy.orm import relationship

from app.database.base import Base


# ---------------------------------------------------------------------------
# User — the core account model
# ---------------------------------------------------------------------------

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    # Email verification
    is_verified = Column(Boolean, default=False, nullable=False)
    verification_token = Column(String(255), nullable=True)
    verification_token_expires_at = Column(DateTime, nullable=True)

    # Password reset (single-use, time-limited)
    password_reset_token = Column(String(255), nullable=True)
    password_reset_token_expires_at = Column(DateTime, nullable=True)

    profile = relationship(
        "Profile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    stats = relationship(
        "UserStats",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    progress = relationship(
        "UserProgress",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    achievements = relationship(
        "UserAchievement",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    weekly_reviews = relationship(
        "WeeklyReview",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    evidence_records = relationship(
        "Evidence",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        CheckConstraint(
            "is_verified IN (TRUE, FALSE)",
            name="ck_users_is_verified_bool",
        ),
        CheckConstraint(
            "email IS NOT NULL AND email != ''",
            name="ck_users_email_not_empty",
        ),
    )

    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email} verified={self.is_verified}>"


# ---------------------------------------------------------------------------
# Profile — display name, skills, interests
# ---------------------------------------------------------------------------

class Profile(Base):
    __tablename__ = "profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    name = Column(String(100), nullable=True)
    age = Column(Integer, nullable=True)
    skills = Column(Text, nullable=True)
    interests = Column(Text, nullable=True)
    future_goal = Column(Text, nullable=True)

    user = relationship("User", back_populates="profile")


# ---------------------------------------------------------------------------
# UserStats — XP, level, streak tracking
# ---------------------------------------------------------------------------

class UserStats(Base):
    __tablename__ = "user_stats"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    xp = Column(Integer, default=0, nullable=False)
    level = Column(Integer, default=1, nullable=False)
    streak = Column(Integer, default=0, nullable=False)

    user = relationship("User", back_populates="stats")
