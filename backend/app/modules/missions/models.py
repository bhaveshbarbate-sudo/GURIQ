"""
Mission Models
--------------
SQLAlchemy ORM models for the missions module.

Phase 2.9a — Mission System Foundation:
- Mission -> A single daily mission belonging to a user. Many rows
             per user (1:N with User). Each mission is generated
             from a milestone of the user's active roadmap.

Phase 2.9b — Mission Lifecycle Foundation:
- MissionAttempt -> A single attempt by the user to complete a
                    Mission. Tracks lifecycle state (started,
                    completed, abandoned). 1:N with Mission.
- Reflection     -> A user-authored reflection attached to a
                    MissionAttempt. 1:N with MissionAttempt.

Design notes:
- The models are intentionally minimal. They persist ONLY the
  validated mission structure produced by the service layer
  (`app.modules.missions.service.generate_missions`) and the
  validated lifecycle state produced by the lifecycle service
  layer. They do NOT store provider metadata, raw AI responses,
  or any other untrusted data.
- `user_id` is the server-owned ownership field. The client can
  NEVER supply or modify it. It is always derived from the
  authenticated User.
- `roadmap_id` is the FK to the user's active roadmap at the time
  of generation. It is stored for audit/lineage and is NEVER
  exposed to clients.
- `milestone_index` is the 1-based index of the milestone within
  the roadmap that this mission was generated from. It is stored
  for audit/lineage and is NEVER exposed to clients.
- `mission_date` is the calendar date (UTC) the mission belongs
  to. It is used by GET /missions/today to filter missions for
  the current day. It is exposed to clients as `date`.
- `mission_type` is one of: 'learn', 'practice', 'build',
  'reflect', 'progress_update'. It is exposed to clients.
- `difficulty` is one of: 'beginner', 'intermediate', 'advanced'.
  It is exposed to clients.
- `title`, `description`, and `rationale` are the user-facing
  mission content. They are exposed to clients.
- `is_completed` is a boolean flag indicating whether the mission
  has been completed. In Phase 2.9b it is set to True by the
  completion endpoint when the user marks the mission complete.
- `MissionAttempt.status` is one of: 'started', 'completed',
  'abandoned'. It is exposed to clients.
- `Reflection.content` is the user-authored reflection text. It
  is exposed to clients.
- No migrations are created in this phase. The repository does
  not yet have an established migration workflow that this phase
  requires.
"""

from __future__ import annotations

from datetime import date as date_cls, datetime

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from app.database.base import Base


# ---------------------------------------------------------------------------
# Mission type constants
# ---------------------------------------------------------------------------

MISSION_TYPE_LEARN = "learn"
MISSION_TYPE_PRACTICE = "practice"
MISSION_TYPE_BUILD = "build"
MISSION_TYPE_REFLECT = "reflect"
MISSION_TYPE_PROGRESS_UPDATE = "progress_update"

_VALID_MISSION_TYPES = frozenset({
    MISSION_TYPE_LEARN,
    MISSION_TYPE_PRACTICE,
    MISSION_TYPE_BUILD,
    MISSION_TYPE_REFLECT,
    MISSION_TYPE_PROGRESS_UPDATE,
})


# ---------------------------------------------------------------------------
# Difficulty constants
# ---------------------------------------------------------------------------

DIFFICULTY_BEGINNER = "beginner"
DIFFICULTY_INTERMEDIATE = "intermediate"
DIFFICULTY_ADVANCED = "advanced"

_VALID_DIFFICULTIES = frozenset({
    DIFFICULTY_BEGINNER,
    DIFFICULTY_INTERMEDIATE,
    DIFFICULTY_ADVANCED,
})


# ---------------------------------------------------------------------------
# Attempt status constants (Phase 2.9b)
# ---------------------------------------------------------------------------

ATTEMPT_STATUS_STARTED = "started"
ATTEMPT_STATUS_COMPLETED = "completed"
ATTEMPT_STATUS_ABANDONED = "abandoned"

_VALID_ATTEMPT_STATUSES = frozenset({
    ATTEMPT_STATUS_STARTED,
    ATTEMPT_STATUS_COMPLETED,
    ATTEMPT_STATUS_ABANDONED,
})


# ---------------------------------------------------------------------------
# Model: Mission
# ---------------------------------------------------------------------------

class Mission(Base):
    """
    A single daily mission belonging to a user.

    Many rows per user (1:N with User). Each mission is generated
    from a milestone of the user's active roadmap at the time of
    generation.

    Fields:
    - id              : Primary key.
    - user_id         : FK to users.id. NOT unique (1:N with User).
                        Server-owned. NEVER exposed to clients.
    - roadmap_id      : FK to roadmaps.id. The user's active roadmap
                        at the time of generation. Stored for audit
                        and lineage. NEVER exposed to clients.
    - milestone_index : 1-based index of the milestone within the
                        roadmap that this mission was generated
                        from. Stored for audit and lineage. NEVER
                        exposed to clients.
    - mission_date    : The calendar date (UTC) the mission belongs
                        to. Used by GET /missions/today to filter
                        missions for the current day. Exposed to
                        clients as `date`.
    - mission_type    : One of 'learn', 'practice', 'build',
                        'reflect', 'progress_update'. Exposed to
                        clients.
    - difficulty      : One of 'beginner', 'intermediate',
                        'advanced'. Exposed to clients.
    - title           : Short, human-readable mission title.
                        Exposed to clients.
    - description     : Short paragraph describing what the user
                        should do. Exposed to clients.
    - rationale       : Short explanation of WHY this mission was
                        generated (which milestone it advances).
                        Exposed to clients.
    - metadata_json   : JSONB column for future extensibility
                        (e.g., estimated_minutes, tags). Currently
                        always an empty dict. NEVER exposed to
                        clients.
    - exercise_version_id : FK to exercise_version.id. The exact,
                        immutable exercise version this mission
                        references. NULL for non-exercise missions
                        (reflect, progress_update). It is the
                        execution reference for the mission: later
                        publication changes must NOT change existing
                        mission semantics, so this column is set once
                        at generation time and never updated.
    - is_completed    : Whether the mission has been completed.
                        Set to True by the completion endpoint in
                        Phase 2.9b. Exposed to clients.
    - created_at      : When the mission was created (UTC).
                        Exposed to clients.
    - updated_at      : When the mission was last updated (UTC).
                        Exposed to clients.
    """

    __tablename__ = "missions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    roadmap_id = Column(
        Integer,
        ForeignKey("roadmaps.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    milestone_index = Column(Integer, nullable=True)
    mission_date = Column(Date, nullable=False, index=True)
    mission_type = Column(String(32), nullable=False)
    difficulty = Column(String(32), nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    rationale = Column(Text, nullable=True)
    metadata_json = Column(JSONB, nullable=False, default=dict)
    exercise_version_id = Column(
        UUID(as_uuid=True),
        ForeignKey("exercise_version.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    is_completed = Column(Boolean, nullable=False, default=False)
    created_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    user = relationship("User")
    roadmap = relationship("Roadmap", foreign_keys=[roadmap_id])
    exercise_version = relationship("ExerciseVersion", foreign_keys=[exercise_version_id])
    attempts = relationship(
        "MissionAttempt",
        back_populates="mission",
        cascade="all, delete-orphan",
    )


# ---------------------------------------------------------------------------
# Model: MissionAttempt (Phase 2.9b)
# ---------------------------------------------------------------------------

class MissionAttempt(Base):
    """
    A single attempt by the user to complete a Mission.

    Tracks the lifecycle state of a mission for the user. Many
    attempts per mission (1:N with Mission). The lifecycle is:

        started -> completed
        started -> abandoned

    Phase 2.9b is responsible for tracking user action and
    lifecycle state. It is NOT responsible for evaluating the
    quality of the user's work.

    Fields:
    - id           : Primary key.
    - user_id      : FK to users.id. Server-owned. NEVER exposed
                     to clients.
    - mission_id   : FK to missions.id. The mission this attempt
                     belongs to. Server-owned. NEVER exposed to
                     clients.
    - status       : One of 'started', 'completed', 'abandoned'.
                     Exposed to clients.
    - started_at   : When the attempt was started (UTC). Exposed
                     to clients.
    - completed_at : When the attempt was completed (UTC). NULL
                     while the attempt is still in progress.
                     Exposed to clients.
    - abandoned_at : When the attempt was abandoned (UTC). NULL
                     while the attempt is still in progress.
                     Exposed to clients.
    - metadata_json: JSONB column for future extensibility.
                     Currently always an empty dict. NEVER
                     exposed to clients.
    - created_at   : When the attempt row was created (UTC).
                     Exposed to clients.
    - updated_at   : When the attempt row was last updated (UTC).
                     Exposed to clients.
    """

    __tablename__ = "mission_attempts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    mission_id = Column(
        Integer,
        ForeignKey("missions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status = Column(String(32), nullable=False, default=ATTEMPT_STATUS_STARTED)
    started_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )
    completed_at = Column(DateTime, nullable=True)
    abandoned_at = Column(DateTime, nullable=True)
    metadata_json = Column(JSONB, nullable=False, default=dict)
    created_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    mission = relationship("Mission", back_populates="attempts")
    user = relationship("User")
    reflections = relationship(
        "Reflection",
        back_populates="attempt",
        cascade="all, delete-orphan",
    )


# ---------------------------------------------------------------------------
# Model: Reflection (Phase 2.9b)
# ---------------------------------------------------------------------------

class Reflection(Base):
    """
    A user-authored reflection attached to a MissionAttempt.

    Many reflections per attempt (1:N with MissionAttempt). The
    reflection is the user's free-text response to the mission.

    Phase 2.9b is responsible for PERSISTING the reflection. It is
    NOT responsible for evaluating the quality of the reflection.
    Nova reflection evaluation is deferred to a later phase.

    Fields:
    - id          : Primary key.
    - user_id     : FK to users.id. Server-owned. NEVER exposed
                    to clients.
    - mission_id  : FK to missions.id. The mission this reflection
                    belongs to. Server-owned. NEVER exposed to
                    clients.
    - attempt_id  : FK to mission_attempts.id. The attempt this
                    reflection belongs to. Server-owned. NEVER
                    exposed to clients.
    - content     : The user-authored reflection text. Exposed to
                    clients.
    - metadata_json: JSONB column for future extensibility.
                     Currently always an empty dict. NEVER
                     exposed to clients.
    - created_at  : When the reflection was created (UTC).
                    Exposed to clients.
    - updated_at  : When the reflection was last updated (UTC).
                    Exposed to clients.
    """

    __tablename__ = "reflections"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    mission_id = Column(
        Integer,
        ForeignKey("missions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    attempt_id = Column(
        Integer,
        ForeignKey("mission_attempts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    content = Column(Text, nullable=False)
    metadata_json = Column(JSONB, nullable=False, default=dict)
    created_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    attempt = relationship("MissionAttempt", back_populates="reflections")
    mission = relationship("Mission")
    user = relationship("User")


__all__ = [
    "Mission",
    "MissionAttempt",
    "Reflection",
    # Mission type constants
    "MISSION_TYPE_LEARN",
    "MISSION_TYPE_PRACTICE",
    "MISSION_TYPE_BUILD",
    "MISSION_TYPE_REFLECT",
    "MISSION_TYPE_PROGRESS_UPDATE",
    "_VALID_MISSION_TYPES",
    # Difficulty constants
    "DIFFICULTY_BEGINNER",
    "DIFFICULTY_INTERMEDIATE",
    "DIFFICULTY_ADVANCED",
    "_VALID_DIFFICULTIES",
    # Attempt status constants (Phase 2.9b)
    "ATTEMPT_STATUS_STARTED",
    "ATTEMPT_STATUS_COMPLETED",
    "ATTEMPT_STATUS_ABANDONED",
    "_VALID_ATTEMPT_STATUSES",
]
