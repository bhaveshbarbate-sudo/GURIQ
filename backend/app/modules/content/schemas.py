"""Content Foundation Schemas

Pydantic schemas for request/response validation and serialization.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ---------------------------------------------------------------------------
# Base Config
# ---------------------------------------------------------------------------

class _BaseSchema(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        extra="forbid",
        str_strip_whitespace=True,
    )


# ---------------------------------------------------------------------------
# Identity Responses (Stable metadata)
# ---------------------------------------------------------------------------

class SkillIdentityResponse(_BaseSchema):
    id: UUID
    canonical_key: str
    slug: str
    created_at: datetime


class LessonIdentityResponse(_BaseSchema):
    id: UUID
    canonical_key: str
    slug: str
    created_at: datetime


class ExerciseIdentityResponse(_BaseSchema):
    id: UUID
    canonical_key: str
    slug: str
    exercise_type: str
    lesson_identity_id: Optional[UUID]
    created_at: datetime


# ---------------------------------------------------------------------------
# Version Responses (Immutable content - no solution_data for exercises)
# ---------------------------------------------------------------------------

class SkillVersionResponse(_BaseSchema):
    id: UUID
    skill_identity_id: UUID
    version_number: int
    canonical_hash: str
    content_json: dict[str, Any]
    dependency_hashes: dict[str, Any]
    created_at: datetime


class LessonVersionResponse(_BaseSchema):
    id: UUID
    lesson_identity_id: UUID
    version_number: int
    canonical_hash: str
    content_json: dict[str, Any]
    skill_version_refs: list[dict[str, Any]]
    concept_refs: list[dict[str, Any]]
    dependency_hashes: dict[str, Any]
    created_at: datetime


class ExerciseVersionResponse(_BaseSchema):
    """Exercise version response - NEVER includes solution_data."""
    id: UUID
    exercise_identity_id: UUID
    version_number: int
    canonical_hash: str
    content_json: dict[str, Any]
    skill_version_refs: list[dict[str, Any]]
    lesson_version_ref: Optional[UUID]
    dependency_hashes: dict[str, Any]
    created_at: datetime


# ---------------------------------------------------------------------------
# Publication Responses (Active version pointers)
# ---------------------------------------------------------------------------

class SkillPublicationResponse(_BaseSchema):
    id: UUID
    skill_identity_id: UUID
    skill_version_id: UUID
    status: str
    activated_at: datetime
    retired_at: Optional[datetime]


class LessonPublicationResponse(_BaseSchema):
    id: UUID
    lesson_identity_id: UUID
    lesson_version_id: UUID
    status: str
    activated_at: datetime
    retired_at: Optional[datetime]


class ExercisePublicationResponse(_BaseSchema):
    id: UUID
    exercise_identity_id: UUID
    exercise_version_id: UUID
    status: str
    activated_at: datetime
    retired_at: Optional[datetime]


# ---------------------------------------------------------------------------
# Taxonomy Responses
# ---------------------------------------------------------------------------

class TopicResponse(_BaseSchema):
    id: UUID
    canonical_key: str
    slug: str
    title: str
    description: Optional[str]
    created_at: datetime


class ConceptResponse(_BaseSchema):
    id: UUID
    canonical_key: str
    slug: str
    title: str
    explanation: str
    topic_id: Optional[UUID]
    created_at: datetime


# ---------------------------------------------------------------------------
# Evidence Responses
# ---------------------------------------------------------------------------

class EvidenceResponse(_BaseSchema):
    id: UUID
    user_id: int
    exercise_identity_id: UUID
    exercise_version_id: UUID
    submission_data: dict[str, Any]
    evaluation_result: dict[str, Any]
    created_at: datetime
    anonymized_at: Optional[datetime]


# ---------------------------------------------------------------------------
# List Responses (with pagination)
# ---------------------------------------------------------------------------

class SkillListResponse(_BaseSchema):
    items: list[SkillIdentityResponse]
    total: int
    page: int
    page_size: int


class LessonListResponse(_BaseSchema):
    items: list[LessonIdentityResponse]
    total: int
    page: int
    page_size: int


class ExerciseListResponse(_BaseSchema):
    items: list[ExerciseIdentityResponse]
    total: int
    page: int
    page_size: int


# ---------------------------------------------------------------------------
# Exercise Submit Request/Response
# ---------------------------------------------------------------------------

class ExerciseSubmitRequest(_BaseSchema):
    """Request to submit an exercise answer against an EXACT version."""
    exercise_identity_id: UUID
    exercise_version_id: UUID
    answer: dict[str, Any]


class ExerciseSubmitResponse(_BaseSchema):
    """Response from exercise submission with evaluation result."""
    correct: bool
    score: float
    evaluation: dict[str, Any]
    evidence_id: UUID


# ---------------------------------------------------------------------------
# Internal Schemas (for service layer)
# ---------------------------------------------------------------------------

class SkillContent(_BaseSchema):
    """Canonical skill content for hashing/versioning."""
    title: str = Field(..., min_length=1, max_length=256)
    description: str = Field(..., min_length=1)
    prerequisites: list[str] = Field(default_factory=list)  # canonical_keys of prerequisites
    concepts: list[str] = Field(default_factory=list)  # canonical_keys of concepts


class LessonContent(_BaseSchema):
    """Canonical lesson content for hashing/versioning."""
    title: str = Field(..., min_length=1, max_length=256)
    description: str = Field(..., min_length=1)
    skills: list[str] = Field(default_factory=list)  # canonical_keys of skills
    concepts: list[str] = Field(default_factory=list)  # canonical_keys of concepts


class ExerciseContent(_BaseSchema):
    """Canonical exercise content for hashing/versioning."""
    prompt: str = Field(..., min_length=1)
    type: str  # validated against VALID_EXERCISE_TYPES
    # type-specific fields
    options: Optional[list[dict[str, Any]]] = None  # for multiple_choice
    correct_answer: Optional[dict[str, Any]] = None  # server-only, not in response
    normalization: Optional[str] = None  # for exact_short_answer/keyword_criteria
    keywords: Optional[list[str]] = None  # for keyword_criteria
    mode: Optional[str] = None  # for keyword_criteria: "all" | "any" | "weighted"
    skills: list[str] = Field(default_factory=list)  # canonical_keys of skills
    lesson: Optional[str] = None  # canonical_key of lesson
    difficulty: str = Field(..., description="difficulty tier for adaptive selection")

    @field_validator("difficulty")
    @classmethod
    def _validate_difficulty(cls, v: str) -> str:
        s = v.strip().lower()
        if s not in ("beginner", "intermediate", "advanced"):
            raise ValueError(f"difficulty must be one of beginner, intermediate, advanced; got {v}")
        return s


# ---------------------------------------------------------------------------
# Constants for validation
# ---------------------------------------------------------------------------

CANONICAL_KEY_MAX_LEN = 256
SLUG_MAX_LEN = 256
TITLE_MAX_LEN = 256
DESCRIPTION_MAX_LEN = 1024
STATUS_MAX_LEN = 16
ROLE_MAX_LEN = 16
EXERCISE_TYPE_MAX_LEN = 32

EXERCISE_TYPE_MULTIPLE_CHOICE = "multiple_choice"
EXERCISE_TYPE_EXACT_SHORT_ANSWER = "exact_short_answer"
EXERCISE_TYPE_KEYWORD_CRITERIA = "keyword_criteria"

VALID_EXERCISE_TYPES = frozenset({
    EXERCISE_TYPE_MULTIPLE_CHOICE,
    EXERCISE_TYPE_EXACT_SHORT_ANSWER,
    EXERCISE_TYPE_KEYWORD_CRITERIA,
})

PUBLICATION_STATUS_ACTIVE = "ACTIVE"
PUBLICATION_STATUS_RETIRED = "RETIRED"

VALID_PUBLICATION_STATUSES = frozenset({
    PUBLICATION_STATUS_ACTIVE,
    PUBLICATION_STATUS_RETIRED,
})