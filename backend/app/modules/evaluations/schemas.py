"""Pydantic schemas for the evaluations module (Phase 2.9c).

Defines:
- Defensive AI output validation schemas (AttemptQualityOutput,
  ReflectionQualityOutput) with strict field constraints and semantic
  invariants.
- Safe API response schemas (EvaluationResponse, EvaluationListResponse)
  that never leak raw AI output or internal error details.

Strict invariants:
- score is always in [0, 100].
- feedback is at most 500 characters.
- strengths/concerns/suggestions are at most 3 items, each at most 100 chars.
- For AttemptQualityOutput: if evidence_strength == "insufficient",
  score MUST be 0.
"""

from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.evaluations.models import (
    EVAL_TYPE_ATTEMPT_QUALITY,
    EVAL_TYPE_REFLECTION_QUALITY,
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_PENDING,
)


# ---------------------------------------------------------------------------
# Limits
# ---------------------------------------------------------------------------

SCORE_MIN = 0
SCORE_MAX = 100

FEEDBACK_MAX_LEN = 500
LIST_ITEM_MAX_LEN = 100
LIST_MAX_ITEMS = 3


# ---------------------------------------------------------------------------
# Defensive AI output schemas
# ---------------------------------------------------------------------------


class _StrictModel(BaseModel):
    """Base for AI output schemas: forbid extra fields, coerce nothing."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        frozen=False,
    )


class AttemptQualityOutput(_StrictModel):
    """Validated AI output for an attempt-quality evaluation.

    Semantic invariant: if evidence_strength == "insufficient", score MUST be 0.
    """

    score: int = Field(..., ge=SCORE_MIN, le=SCORE_MAX)
    evidence_strength: Literal["strong", "moderate", "weak", "insufficient"]
    feedback: str = Field(..., min_length=1, max_length=FEEDBACK_MAX_LEN)
    strengths: List[str] = Field(default_factory=list)
    concerns: List[str] = Field(default_factory=list)

    @field_validator("strengths", "concerns")
    @classmethod
    def _validate_lists(cls, value: List[str]) -> List[str]:
        if len(value) > LIST_MAX_ITEMS:
            raise ValueError(
                f"list exceeds maximum of {LIST_MAX_ITEMS} items"
            )
        for item in value:
            if not isinstance(item, str):
                raise ValueError("list items must be strings")
            if len(item) == 0:
                raise ValueError("list items must be non-empty")
            if len(item) > LIST_ITEM_MAX_LEN:
                raise ValueError(
                    f"list item exceeds maximum length of {LIST_ITEM_MAX_LEN}"
                )
        return value

    @model_validator(mode="after")
    def _enforce_insufficient_evidence(self) -> "AttemptQualityOutput":
        if self.evidence_strength == "insufficient" and self.score != 0:
            raise ValueError(
                "score must be 0 when evidence_strength is 'insufficient'"
            )
        return self


class ReflectionQualityOutput(_StrictModel):
    """Validated AI output for a reflection-quality evaluation."""

    score: int = Field(..., ge=SCORE_MIN, le=SCORE_MAX)
    specificity: int = Field(..., ge=SCORE_MIN, le=SCORE_MAX)
    depth: int = Field(..., ge=SCORE_MIN, le=SCORE_MAX)
    actionable_insight: int = Field(..., ge=SCORE_MIN, le=SCORE_MAX)
    feedback: str = Field(..., min_length=1, max_length=FEEDBACK_MAX_LEN)
    strengths: List[str] = Field(default_factory=list)
    suggestions: List[str] = Field(default_factory=list)

    @field_validator("strengths", "suggestions")
    @classmethod
    def _validate_lists(cls, value: List[str]) -> List[str]:
        if len(value) > LIST_MAX_ITEMS:
            raise ValueError(
                f"list exceeds maximum of {LIST_MAX_ITEMS} items"
            )
        for item in value:
            if not isinstance(item, str):
                raise ValueError("list items must be strings")
            if len(item) == 0:
                raise ValueError("list items must be non-empty")
            if len(item) > LIST_ITEM_MAX_LEN:
                raise ValueError(
                    f"list item exceeds maximum length of {LIST_ITEM_MAX_LEN}"
                )
        return value


# ---------------------------------------------------------------------------
# Safe API response schemas
# ---------------------------------------------------------------------------


class EvaluationResponse(BaseModel):
    """Safe API representation of an AIEvaluation.

    Never exposes raw_ai_output or internal error_message.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    mission_attempt_id: int
    evaluation_type: str
    status: str
    score: Optional[int] = None
    validated_output: Optional[dict] = None
    model_version: str
    prompt_version: str
    created_at: datetime
    updated_at: datetime


class EvaluationListResponse(BaseModel):
    """List response for evaluations."""

    items: List[EvaluationResponse]
    count: int


# ---------------------------------------------------------------------------
# Re-exports for convenience
# ---------------------------------------------------------------------------

__all__ = [
    "AttemptQualityOutput",
    "ReflectionQualityOutput",
    "EvaluationResponse",
    "EvaluationListResponse",
    "EVAL_TYPE_ATTEMPT_QUALITY",
    "EVAL_TYPE_REFLECTION_QUALITY",
    "STATUS_PENDING",
    "STATUS_COMPLETED",
    "STATUS_FAILED",
]
