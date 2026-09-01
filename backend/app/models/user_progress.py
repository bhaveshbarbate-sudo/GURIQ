"""
User Progress Model

Extends the existing UserStats with Growth Score and related fields.
Ownership is always derived from the authenticated User.

This module does NOT:
- Accept user_id from the client. It is always derived from the User object.
- Trust any client-provided progress values. The server calculates
  authoritative progress from actual DB rows.
"""

from datetime import datetime
import sqlalchemy as sa
from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    ForeignKey,
    Text,
    CheckConstraint,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from sqlalchemy.dialects import postgresql
from sqlalchemy.types import TypeDecorator, TEXT
import json

from app.database.base import Base


# JSON Type Decorator for cross-database compatibility (like in memory models)
class JSONType(TypeDecorator):
    """Cross-database JSON type.

    PostgreSQL: uses JSONB
    SQLite: stores as JSON TEXT
    """

    impl = TEXT
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == 'postgresql':
            return dialect.type_descriptor(postgresql.JSONB)
        else:
            # SQLite and other dialects: store as JSON TEXT
            return dialect.type_descriptor(TEXT())

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if dialect.name == 'postgresql':
            # PostgreSQL with JSONB: pass through
            return value
        else:
            # SQLite: serialize to JSON
            return json.dumps(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if dialect.name == 'postgresql':
            # PostgreSQL with JSONB: pass through
            return value
        else:
            # SQLite: deserialize from JSON
            return json.loads(value)


class UserProgress(Base):
    __tablename__ = "user_progress"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    growth_score = Column(Integer, default=0, nullable=False)
    xp = Column(Integer, default=0, nullable=False)
    level = Column(Integer, default=1, nullable=False)
    current_streak = Column(Integer, default=0, nullable=False)
    longest_streak = Column(Integer, default=0, nullable=False)
    streak_last_active_date = Column(DateTime, nullable=True)
    # v1 formula fields (versioned for changeability)
    last_calculated_at = Column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    user = relationship("User", back_populates="progress")

    __table_args__ = (
        CheckConstraint("growth_score >= 0 AND growth_score <= 100",
                        name="ck_user_progress_score_range"),
        CheckConstraint("xp >= 0", name="ck_user_progress_xp_nonneg"),
        CheckConstraint("level >= 1", name="ck_user_progress_level_nonneg"),
        CheckConstraint("current_streak >= 0 AND longest_streak >= 0", name="ck_user_progress_streaks_nonneg"),
        {'extend_existing': True},
    )

    def __repr__(self) -> str:
        return f"<UserProgress user_id={self.user_id} score={self.growth_score}>"


class UserAchievement(Base):
    __tablename__ = "user_achievements"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )

    # Map of achievement_key -> unlocked_at; stored as JSON for
    # flexibility; each key is unique and idempotent.
    unlocked = Column(
        JSONType(), nullable=False,
        default=dict,
    )
    created_at = Column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    user = relationship("User", back_populates="achievements")

    __table_args__ = ()

    def __repr__(self) -> str:
        return f"<UserAchievement user_id={self.user_id} keys={list(self.unlocked.keys()) if self.unlocked else []}>"


class WeeklyReview(Base):
    __tablename__ = "weekly_reviews"

    id = Column(Integer, primary_key=True, index=True)
    # NOTE: user_id is NOT unique on its own. The production schema
    # (alembic/versions/8a7c1d5e001_phase_2_9f_growth_progress_system.py)
    # enforces a COMPOSITE UNIQUE on (user_id, week_start_date) so a user
    # can have one WeeklyReview per week but many weeks overall.
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    week_start_date = Column(
        DateTime, nullable=False,
    )
    completed_count = Column(Integer, default=0, nullable=False)
    attempt_count = Column(Integer, default=0, nullable=False)
    mean_reflection_score = Column(
        Integer, nullable=True,
    )  # 0..100 from evaluations
    mean_attempt_score = Column(
        Integer, nullable=True,
    )  # 0..100 from AI quality evals
    xp_gained = Column(Integer, default=0, nullable=False)
    streak_current = Column(Integer, default=0, nullable=False)
    streak_longest = Column(Integer, default=0, nullable=False)
    top_mission_type = Column(
        String(32), nullable=True,
    )  # most completed mission type that week
    generated_at = Column(
        DateTime, default=datetime.utcnow, nullable=False
    )
    created_at = Column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    user = relationship("User", back_populates="weekly_reviews")

    __table_args__ = (
        # Mirror the composite UNIQUE constraint declared by the production
        # migration (alembic/versions/8a7c1d5e001_*). One WeeklyReview per
        # (user_id, week_start_date); multiple weeks per user are allowed.
        UniqueConstraint("user_id", "week_start_date",
                         name="uq_weekly_reviews_user_week"),
    )

    def __repr__(self) -> str:
        return (
            f"<WeeklyReview user_id={self.user_id} "
            f"week={self.week_start_date} "
            f"completed={self.completed_count}>"
        )