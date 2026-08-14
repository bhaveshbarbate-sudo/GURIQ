"""SQLAlchemy ORM models for the evaluations module (Phase 2.9c).

Defines the AIEvaluation persistence model. This is an append-only,
read-only evaluation layer that records AI evaluations of completed
mission attempts and user reflections.

Strict invariants:
- One evaluation per (mission_attempt_id, evaluation_type) tuple.
- Status transitions: PENDING -> COMPLETED | FAILED.
- raw_ai_output is always persisted (even on failure) for auditability.
- validated_output is nullable (only set on successful validation).
- score is nullable (only set on successful validation).
- error_message is nullable (only set on failure).
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.database.base import Base


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Evaluation types
EVAL_TYPE_ATTEMPT_QUALITY = "ATTEMPT_QUALITY"
EVAL_TYPE_REFLECTION_QUALITY = "REFLECTION_QUALITY"

EVALUATION_TYPES = frozenset(
    {
        EVAL_TYPE_ATTEMPT_QUALITY,
        EVAL_TYPE_REFLECTION_QUALITY,
    }
)

# Lifecycle statuses
STATUS_PENDING = "PENDING"
STATUS_COMPLETED = "COMPLETED"
STATUS_FAILED = "FAILED"

EVALUATION_STATUSES = frozenset(
    {
        STATUS_PENDING,
        STATUS_COMPLETED,
        STATUS_FAILED,
    }
)

# Field length limits (kept in sync with DB schema)
EVAL_TYPE_MAX_LEN = 32
STATUS_MAX_LEN = 16
ERROR_MESSAGE_MAX_LEN = 500
MODEL_VERSION_MAX_LEN = 64
PROMPT_VERSION_MAX_LEN = 64


class AIEvaluation(Base):
    """An AI evaluation of a mission attempt or reflection.

    Append-only. Created in PENDING state, transitioned to COMPLETED or
    FAILED exactly once. UNIQUE(mission_attempt_id, evaluation_type)
    guarantees idempotent evaluation generation.
    """

    __tablename__ = "ai_evaluations"

    id = Column(Integer, primary_key=True, autoincrement=True)

    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    mission_attempt_id = Column(
        Integer,
        ForeignKey("mission_attempts.id", ondelete="CASCADE"),
        nullable=False,
    )

    evaluation_type = Column(
        String(EVAL_TYPE_MAX_LEN),
        nullable=False,
    )

    status = Column(
        String(STATUS_MAX_LEN),
        nullable=False,
        default=STATUS_PENDING,
    )

    # Always populated. On success: the validated JSON object.
    # On failure: the raw AI output (string or partial JSON) for audit.
    raw_ai_output = Column(JSONB, nullable=False)

    # Populated only on successful validation.
    validated_output = Column(JSONB, nullable=True)

    # Populated only on successful validation. Range 0..100.
    score = Column(Integer, nullable=True)

    # Populated only on failure. Truncated to ERROR_MESSAGE_MAX_LEN.
    error_message = Column(String(ERROR_MESSAGE_MAX_LEN), nullable=True)

    model_version = Column(String(MODEL_VERSION_MAX_LEN), nullable=False)
    prompt_version = Column(String(PROMPT_VERSION_MAX_LEN), nullable=False)

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    # Relationships (read-only convenience; not required for correctness).
    user = relationship("User", foreign_keys=[user_id])
    mission_attempt = relationship("MissionAttempt", foreign_keys=[mission_attempt_id])

    __table_args__ = (
        UniqueConstraint(
            "mission_attempt_id",
            "evaluation_type",
            name="uq_ai_evaluations_attempt_type",
        ),
        Index("idx_ai_evaluations_user_id", "user_id"),
        Index("idx_ai_evaluations_user_created", "user_id", "created_at"),
    )

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<AIEvaluation id={self.id} user_id={self.user_id} "
            f"attempt_id={self.mission_attempt_id} type={self.evaluation_type} "
            f"status={self.status} score={self.score}>"
        )
