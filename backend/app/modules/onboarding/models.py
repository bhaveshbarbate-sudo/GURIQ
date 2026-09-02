"""
Onboarding Models
-----------------
SQLAlchemy ORM models for the onboarding module.

Currently exposes:
- OnboardingState  ->  Persistent onboarding state for a single user.
                       One row per user (1:1 with User).

Design notes:
- The model is intentionally minimal. It tracks ONLY the state machine
  and the conversation identity needed to resume an onboarding
  conversation. It does NOT store conversation messages, extracted
  profile fields, or roadmap data — those belong to later phases.
- `conversation_id` is a server-generated string (UUID hex) that
  identifies the in-memory conversation in the AI memory module.
  It is opaque to the client and is used to continue the same
  conversation across requests via /api/v1/ai/chat.
- `user_id` is the server-owned ownership field. The client can
  NEVER supply or modify it. It is always derived from the
  authenticated User.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.database.base import Base


# ---------------------------------------------------------------------------
# Enumerations (string-valued, stored as VARCHAR for forward compatibility)
# ---------------------------------------------------------------------------

# Onboarding lifecycle status.
ONBOARDING_STATUS_NOT_STARTED = "not_started"
ONBOARDING_STATUS_IN_PROGRESS = "in_progress"
ONBOARDING_STATUS_COMPLETED = "completed"

ONBOARDING_STATUSES = frozenset({
    ONBOARDING_STATUS_NOT_STARTED,
    ONBOARDING_STATUS_IN_PROGRESS,
    ONBOARDING_STATUS_COMPLETED,
})

# Onboarding discovery stages (per GURIQ documentation).
ONBOARDING_STAGE_IDENTITY = "identity"
ONBOARDING_STAGE_GOAL = "goal"
ONBOARDING_STAGE_LEARNING_PROFILE = "learning_profile"

ONBOARDING_STAGES = frozenset({
    ONBOARDING_STAGE_IDENTITY,
    ONBOARDING_STAGE_GOAL,
    ONBOARDING_STAGE_LEARNING_PROFILE,
})

# Ordered list of stages (used for advancement validation).
ONBOARDING_STAGE_ORDER = (
    ONBOARDING_STAGE_IDENTITY,
    ONBOARDING_STAGE_GOAL,
    ONBOARDING_STAGE_LEARNING_PROFILE,
)


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------

class OnboardingState(Base):
    """
    Persistent onboarding state for a single user.

    One row per user. Created lazily on first access (start or state read
    for a user who has never started onboarding).

    Fields:
    - id              : Primary key.
    - user_id         : FK to users.id. Unique. Server-owned.
    - status          : Lifecycle status (not_started / in_progress / completed).
    - current_stage   : Current discovery stage (identity / goal / learning_profile).
                        Nullable when status is not_started or completed.
    - conversation_id : Opaque server-generated ID for the AI conversation.
                        Nullable when status is not_started.
    - started_at      : When onboarding was first started (UTC).
    - completed_at    : When onboarding was completed (UTC). Nullable.
    - updated_at      : Last update timestamp (UTC).
    """

    __tablename__ = "onboarding_states"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    status = Column(
        String(32),
        nullable=False,
        default=ONBOARDING_STATUS_NOT_STARTED,
    )
    current_stage = Column(
        String(32),
        nullable=True,
    )
    conversation_id = Column(
        String(128),
        nullable=True,
        index=True,
    )
    started_at = Column(
        DateTime,
        nullable=True,
    )
    completed_at = Column(
        DateTime,
        nullable=True,
    )
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    # Introduction setup fields (added by migration 9d8c7f1a2b3f).
    # Persisted at the DB level; declared here so the introduction
    # service can read/write these attributes without raising
    # AttributeError / TypeError on construction.
    intro_completed = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    intro_data = Column(
        JSONB,
        nullable=True,
    )

    user = relationship("User")
