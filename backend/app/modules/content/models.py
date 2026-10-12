"""Content Foundation Models

Phase 1: Curriculum content foundation with identity/version/publication model.

Core model:
- Stable identities: skill_identity, lesson_identity, exercise_identity
- Immutable versions: skill_version, lesson_version, exercise_version
- Typed publication: skill_publication, lesson_publication, exercise_publication
- Unversioned taxonomy: topic, concept
- Normalized relationships: skill_prerequisite, lesson_skill, lesson_concept, exercise_skill
- Evidence: append-oriented evidence records with exact version references
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB as PG_JSONB, UUID as PG_UUID
from sqlalchemy.orm import relationship

from app.database.base import Base


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Exercise types (Phase 1 only)
EXERCISE_TYPE_MULTIPLE_CHOICE = "multiple_choice"
EXERCISE_TYPE_EXACT_SHORT_ANSWER = "exact_short_answer"
EXERCISE_TYPE_KEYWORD_CRITERIA = "keyword_criteria"

VALID_EXERCISE_TYPES = frozenset({
    EXERCISE_TYPE_MULTIPLE_CHOICE,
    EXERCISE_TYPE_EXACT_SHORT_ANSWER,
    EXERCISE_TYPE_KEYWORD_CRITERIA,
})

# Publication statuses
PUBLICATION_STATUS_ACTIVE = "ACTIVE"
PUBLICATION_STATUS_RETIRED = "RETIRED"

VALID_PUBLICATION_STATUSES = frozenset({
    PUBLICATION_STATUS_ACTIVE,
    PUBLICATION_STATUS_RETIRED,
})

# Relationship roles
LESSON_SKILL_ROLE_PRIMARY = "PRIMARY"
LESSON_SKILL_ROLE_SUPPORTING = "SUPPORTING"

VALID_LESSON_SKILL_ROLES = frozenset({
    LESSON_SKILL_ROLE_PRIMARY,
    LESSON_SKILL_ROLE_SUPPORTING,
})

# Field length limits
CANONICAL_KEY_MAX_LEN = 256
SLUG_MAX_LEN = 256
TITLE_MAX_LEN = 256
DESCRIPTION_MAX_LEN = 1024
STATUS_MAX_LEN = 16
ROLE_MAX_LEN = 16
EXERCISE_TYPE_MAX_LEN = 32


# ---------------------------------------------------------------------------
# Helper: UUIDv5 from canonical_key
# ---------------------------------------------------------------------------

def _uuid5_from_canonical_key(canonical_key: str) -> uuid.UUID:
    """Generate a deterministic UUIDv5 from a canonical key.

    Uses DNS namespace with 'guriq.content.' prefix for uniqueness.
    """
    return uuid.uuid5(uuid.NAMESPACE_DNS, f"guriq.content.{canonical_key}")


# ---------------------------------------------------------------------------
# Identity Models (Stable, never change)
# ---------------------------------------------------------------------------

class SkillIdentity(Base):
    """Stable identity for a skill. Never mutated after creation.

    The canonical_key is the immutable identifier. Slug is for display only
    and may change without affecting identity.
    """
    __tablename__ = "skill_identity"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=lambda: uuid.uuid4())
    canonical_key = Column(String(CANONICAL_KEY_MAX_LEN), unique=True, nullable=False, index=True)
    slug = Column(String(SLUG_MAX_LEN), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    versions = relationship(
        "SkillVersion",
        back_populates="identity",
        cascade="all, delete-orphan",
        order_by="SkillVersion.version_number",
    )
    publication = relationship(
        "SkillPublication",
        back_populates="identity",
        uselist=False,
        cascade="all, delete-orphan",
    )
    prerequisites = relationship(
        "SkillPrerequisite",
        foreign_keys="SkillPrerequisite.skill_identity_id",
        back_populates="skill",
        cascade="all, delete-orphan",
    )
    prerequisite_of = relationship(
        "SkillPrerequisite",
        foreign_keys="SkillPrerequisite.prerequisite_identity_id",
        back_populates="prerequisite",
        cascade="all, delete-orphan",
    )
    lesson_links = relationship(
        "LessonSkill",
        back_populates="skill",
        cascade="all, delete-orphan",
    )
    exercise_links = relationship(
        "ExerciseSkill",
        back_populates="skill",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<SkillIdentity canonical_key={self.canonical_key} slug={self.slug}>"


class LessonIdentity(Base):
    """Stable identity for a lesson. Never mutated after creation."""
    __tablename__ = "lesson_identity"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=lambda: uuid.uuid4())
    canonical_key = Column(String(CANONICAL_KEY_MAX_LEN), unique=True, nullable=False, index=True)
    slug = Column(String(SLUG_MAX_LEN), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    versions = relationship(
        "LessonVersion",
        back_populates="identity",
        cascade="all, delete-orphan",
        order_by="LessonVersion.version_number",
    )
    publication = relationship(
        "LessonPublication",
        back_populates="identity",
        uselist=False,
        cascade="all, delete-orphan",
    )
    skill_links = relationship(
        "LessonSkill",
        back_populates="lesson",
        cascade="all, delete-orphan",
    )
    concept_links = relationship(
        "LessonConcept",
        back_populates="lesson",
        cascade="all, delete-orphan",
    )
    exercises = relationship(
        "ExerciseIdentity",
        back_populates="lesson",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<LessonIdentity canonical_key={self.canonical_key} slug={self.slug}>"


class ExerciseIdentity(Base):
    """Stable identity for an exercise. Never mutated after creation."""
    __tablename__ = "exercise_identity"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=lambda: uuid.uuid4())
    canonical_key = Column(String(CANONICAL_KEY_MAX_LEN), unique=True, nullable=False, index=True)
    slug = Column(String(SLUG_MAX_LEN), nullable=False)
    exercise_type = Column(String(EXERCISE_TYPE_MAX_LEN), nullable=False, index=True)
    lesson_identity_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("lesson_identity.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    lesson = relationship("LessonIdentity", back_populates="exercises")
    versions = relationship(
        "ExerciseVersion",
        back_populates="identity",
        cascade="all, delete-orphan",
        order_by="ExerciseVersion.version_number",
    )
    publication = relationship(
        "ExercisePublication",
        back_populates="identity",
        uselist=False,
        cascade="all, delete-orphan",
    )
    skill_links = relationship(
        "ExerciseSkill",
        back_populates="exercise",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        CheckConstraint(
            f"exercise_type IN ('{EXERCISE_TYPE_MULTIPLE_CHOICE}', "
            f"'{EXERCISE_TYPE_EXACT_SHORT_ANSWER}', "
            f"'{EXERCISE_TYPE_KEYWORD_CRITERIA}')",
            name="ck_exercise_identity_valid_type",
        ),
    )

    def __repr__(self) -> str:
        return f"<ExerciseIdentity canonical_key={self.canonical_key} type={self.exercise_type}>"


# ---------------------------------------------------------------------------
# Version Models (Immutable content)
# ---------------------------------------------------------------------------

class SkillVersion(Base):
    """Immutable version of a skill. Never mutated after creation.

    Content changes create a new version. canonical_hash includes:
    - canonical skill content
    - prerequisite dependency version hashes
    """
    __tablename__ = "skill_version"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=lambda: uuid.uuid4())
    skill_identity_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("skill_identity.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_number = Column(Integer, nullable=False)
    canonical_hash = Column(String(64), nullable=False, index=True)
    content_json = Column(PG_JSONB, nullable=False)
    dependency_hashes = Column(PG_JSONB, nullable=False, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    identity = relationship("SkillIdentity", back_populates="versions")
    publication = relationship(
        "SkillPublication",
        back_populates="version",
        uselist=False,
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        UniqueConstraint(
            "skill_identity_id", "version_number", name="uq_skill_version_identity_number"
        ),
        Index("ix_skill_version_identity_created", "skill_identity_id", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<SkillVersion identity_id={self.skill_identity_id} v={self.version_number}>"


class LessonVersion(Base):
    """Immutable version of a lesson. Never mutated after creation.

    Content changes create a new version. canonical_hash includes:
    - canonical lesson content
    - referenced skill version hashes
    - referenced concept identifiers
    """
    __tablename__ = "lesson_version"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=lambda: uuid.uuid4())
    lesson_identity_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("lesson_identity.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_number = Column(Integer, nullable=False)
    canonical_hash = Column(String(64), nullable=False, index=True)
    content_json = Column(PG_JSONB, nullable=False)
    skill_version_refs = Column(PG_JSONB, nullable=False, default=list)
    concept_refs = Column(PG_JSONB, nullable=False, default=list)
    dependency_hashes = Column(PG_JSONB, nullable=False, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    identity = relationship("LessonIdentity", back_populates="versions")
    publication = relationship(
        "LessonPublication",
        back_populates="version",
        uselist=False,
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        UniqueConstraint(
            "lesson_identity_id", "version_number", name="uq_lesson_version_identity_number"
        ),
        Index("ix_lesson_version_identity_created", "lesson_identity_id", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<LessonVersion identity_id={self.lesson_identity_id} v={self.version_number}>"


class ExerciseVersion(Base):
    """Immutable version of an exercise. Never mutated after creation.

    Content changes create a new version. canonical_hash includes:
    - canonical exercise content
    - referenced skill version hashes
    - linked lesson version hash (if applicable)

    solution_data is server-only and NEVER exposed via API responses.
    """
    __tablename__ = "exercise_version"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=lambda: uuid.uuid4())
    exercise_identity_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("exercise_identity.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_number = Column(Integer, nullable=False)
    canonical_hash = Column(String(64), nullable=False, index=True)
    content_json = Column(PG_JSONB, nullable=False)
    solution_data = Column(PG_JSONB, nullable=False)
    skill_version_refs = Column(PG_JSONB, nullable=False, default=list)
    lesson_version_ref = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("lesson_version.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    dependency_hashes = Column(PG_JSONB, nullable=False, default=dict)
    difficulty = Column(
        String(32),
        nullable=False,
        default="beginner",
    )
    difficulty_explicitly_set = Column(
        Boolean,
        nullable=False,
        default=False,
    )
    difficulty_set_at = Column(
        DateTime,
        nullable=True,
    )
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    identity = relationship("ExerciseIdentity", back_populates="versions")
    publication = relationship(
        "ExercisePublication",
        back_populates="version",
        uselist=False,
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        UniqueConstraint(
            "exercise_identity_id", "version_number", name="uq_exercise_version_identity_number"
        ),
        Index("ix_exercise_version_identity_created", "exercise_identity_id", "created_at"),
        Index("ix_exercise_version_difficulty", "difficulty"),
        CheckConstraint(
            "difficulty IN ('beginner', 'intermediate', 'advanced')",
            name="ck_exercise_version_difficulty",
        ),
    )

    def __repr__(self) -> str:
        return f"<ExerciseVersion identity_id={self.exercise_identity_id} v={self.version_number}>"


# ---------------------------------------------------------------------------
# Publication Models (Typed, atomic switching)
# ---------------------------------------------------------------------------

class SkillPublication(Base):
    """Publication pointer for a skill. Exactly one ACTIVE per identity.

    Atomic switching: retire current ACTIVE -> insert new ACTIVE in single transaction.
    """
    __tablename__ = "skill_publication"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=lambda: uuid.uuid4())
    skill_identity_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("skill_identity.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    skill_version_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("skill_version.id", ondelete="CASCADE"),
        nullable=False,
    )
    status = Column(String(STATUS_MAX_LEN), nullable=False, default=PUBLICATION_STATUS_ACTIVE)
    activated_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    retired_at = Column(DateTime, nullable=True)

    identity = relationship("SkillIdentity", back_populates="publication")
    version = relationship("SkillVersion", back_populates="publication")

    __table_args__ = (
        CheckConstraint(
            f"status IN ('{PUBLICATION_STATUS_ACTIVE}', '{PUBLICATION_STATUS_RETIRED}')",
            name="ck_skill_publication_valid_status",
        ),
        # Ensure published version belongs to same identity
        CheckConstraint(
            "skill_version_id IN (SELECT id FROM skill_version WHERE skill_identity_id = skill_publication.skill_identity_id)",
            name="ck_skill_publication_version_matches_identity",
        ),
        # Only one ACTIVE per identity
        Index(
            "ux_skill_publication_identity_active",
            "skill_identity_id",
            unique=True,
            postgresql_where=f"status = '{PUBLICATION_STATUS_ACTIVE}'",
        ),
    )

    def __repr__(self) -> str:
        return f"<SkillPublication identity_id={self.skill_identity_id} status={self.status}>"


class LessonPublication(Base):
    """Publication pointer for a lesson. Exactly one ACTIVE per identity."""
    __tablename__ = "lesson_publication"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=lambda: uuid.uuid4())
    lesson_identity_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("lesson_identity.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    lesson_version_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("lesson_version.id", ondelete="CASCADE"),
        nullable=False,
    )
    status = Column(String(STATUS_MAX_LEN), nullable=False, default=PUBLICATION_STATUS_ACTIVE)
    activated_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    retired_at = Column(DateTime, nullable=True)

    identity = relationship("LessonIdentity", back_populates="publication")
    version = relationship("LessonVersion", back_populates="publication")

    __table_args__ = (
        CheckConstraint(
            f"status IN ('{PUBLICATION_STATUS_ACTIVE}', '{PUBLICATION_STATUS_RETIRED}')",
            name="ck_lesson_publication_valid_status",
        ),
        CheckConstraint(
            "lesson_version_id IN (SELECT id FROM lesson_version WHERE lesson_identity_id = lesson_publication.lesson_identity_id)",
            name="ck_lesson_publication_version_matches_identity",
        ),
        Index(
            "ux_lesson_publication_identity_active",
            "lesson_identity_id",
            unique=True,
            postgresql_where=f"status = '{PUBLICATION_STATUS_ACTIVE}'",
        ),
    )

    def __repr__(self) -> str:
        return f"<LessonPublication identity_id={self.lesson_identity_id} status={self.status}>"


class ExercisePublication(Base):
    """Publication pointer for an exercise. Exactly one ACTIVE per identity."""
    __tablename__ = "exercise_publication"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=lambda: uuid.uuid4())
    exercise_identity_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("exercise_identity.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    exercise_version_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("exercise_version.id", ondelete="CASCADE"),
        nullable=False,
    )
    status = Column(String(STATUS_MAX_LEN), nullable=False, default=PUBLICATION_STATUS_ACTIVE)
    activated_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    retired_at = Column(DateTime, nullable=True)

    identity = relationship("ExerciseIdentity", back_populates="publication")
    version = relationship("ExerciseVersion", back_populates="publication")

    __table_args__ = (
        CheckConstraint(
            f"status IN ('{PUBLICATION_STATUS_ACTIVE}', '{PUBLICATION_STATUS_RETIRED}')",
            name="ck_exercise_publication_valid_status",
        ),
        CheckConstraint(
            "exercise_version_id IN (SELECT id FROM exercise_version WHERE exercise_identity_id = exercise_publication.exercise_identity_id)",
            name="ck_exercise_publication_version_matches_identity",
        ),
        Index(
            "ux_exercise_publication_identity_active",
            "exercise_identity_id",
            unique=True,
            postgresql_where=f"status = '{PUBLICATION_STATUS_ACTIVE}'",
        ),
    )

    def __repr__(self) -> str:
        return f"<ExercisePublication identity_id={self.exercise_identity_id} status={self.status}>"


# ---------------------------------------------------------------------------
# Unversioned Taxonomy
# ---------------------------------------------------------------------------

class Topic(Base):
    """Unversioned topic taxonomy node."""
    __tablename__ = "topic"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=lambda: uuid.uuid4())
    canonical_key = Column(String(CANONICAL_KEY_MAX_LEN), unique=True, nullable=False, index=True)
    slug = Column(String(SLUG_MAX_LEN), nullable=False)
    title = Column(String(TITLE_MAX_LEN), nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    concepts = relationship(
        "Concept",
        back_populates="topic",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Topic canonical_key={self.canonical_key} title={self.title}>"


class Concept(Base):
    """Unversioned concept. Semantic content (explanation) is IMMUTABLE.

    Do not allow old lesson versions to silently change meaning because
    an unversioned concept was edited. Explanation should be treated as
    immutable after creation.
    """
    __tablename__ = "concept"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=lambda: uuid.uuid4())
    canonical_key = Column(String(CANONICAL_KEY_MAX_LEN), unique=True, nullable=False, index=True)
    slug = Column(String(SLUG_MAX_LEN), nullable=False)
    title = Column(String(TITLE_MAX_LEN), nullable=False)
    explanation = Column(Text, nullable=False)
    topic_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("topic.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    topic = relationship("Topic", back_populates="concepts")
    lesson_links = relationship(
        "LessonConcept",
        back_populates="concept",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Concept canonical_key={self.canonical_key} title={self.title}>"


# ---------------------------------------------------------------------------
# Normalized Relationship Models (Junction tables only - no duplicate arrays)
# ---------------------------------------------------------------------------

class SkillPrerequisite(Base):
    """Skill prerequisite relationship. Normalized junction (no prerequisite_ids[] array)."""
    __tablename__ = "skill_prerequisite"

    skill_identity_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("skill_identity.id", ondelete="CASCADE"),
        nullable=False,
        primary_key=True,
    )
    prerequisite_identity_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("skill_identity.id", ondelete="CASCADE"),
        nullable=False,
        primary_key=True,
    )
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    skill = relationship(
        "SkillIdentity",
        foreign_keys=[skill_identity_id],
        back_populates="prerequisites",
    )
    prerequisite = relationship(
        "SkillIdentity",
        foreign_keys=[prerequisite_identity_id],
        back_populates="prerequisite_of",
    )

    __table_args__ = (
        CheckConstraint(
            "skill_identity_id != prerequisite_identity_id",
            name="ck_skill_prerequisite_no_self",
        ),
    )

    def __repr__(self) -> str:
        return f"<SkillPrerequisite skill={self.skill_identity_id} prereq={self.prerequisite_identity_id}>"


class LessonSkill(Base):
    """Lesson-Skill junction. Normalized (no skill_ids[] array on version)."""
    __tablename__ = "lesson_skill"

    lesson_identity_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("lesson_identity.id", ondelete="CASCADE"),
        nullable=False,
        primary_key=True,
    )
    skill_identity_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("skill_identity.id", ondelete="CASCADE"),
        nullable=False,
        primary_key=True,
    )
    role = Column(String(ROLE_MAX_LEN), nullable=False, default=LESSON_SKILL_ROLE_PRIMARY)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    lesson = relationship("LessonIdentity", back_populates="skill_links")
    skill = relationship("SkillIdentity", back_populates="lesson_links")

    __table_args__ = (
        CheckConstraint(
            f"role IN ('{LESSON_SKILL_ROLE_PRIMARY}', '{LESSON_SKILL_ROLE_SUPPORTING}')",
            name="ck_lesson_skill_valid_role",
        ),
    )

    def __repr__(self) -> str:
        return f"<LessonSkill lesson={self.lesson_identity_id} skill={self.skill_identity_id} role={self.role}>"


class LessonConcept(Base):
    """Lesson-Concept junction. Normalized (no concept_ids[] array on version)."""
    __tablename__ = "lesson_concept"

    lesson_identity_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("lesson_identity.id", ondelete="CASCADE"),
        nullable=False,
        primary_key=True,
    )
    concept_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("concept.id", ondelete="CASCADE"),
        nullable=False,
        primary_key=True,
    )
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    lesson = relationship("LessonIdentity", back_populates="concept_links")
    concept = relationship("Concept", back_populates="lesson_links")

    def __repr__(self) -> str:
        return f"<LessonConcept lesson={self.lesson_identity_id} concept={self.concept_id}>"


class ExerciseSkill(Base):
    """Exercise-Skill junction. Normalized (no skill_ids[] array on version)."""
    __tablename__ = "exercise_skill"

    exercise_identity_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("exercise_identity.id", ondelete="CASCADE"),
        nullable=False,
        primary_key=True,
    )
    skill_identity_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("skill_identity.id", ondelete="CASCADE"),
        nullable=False,
        primary_key=True,
    )
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    exercise = relationship("ExerciseIdentity", back_populates="skill_links")
    skill = relationship("SkillIdentity", back_populates="exercise_links")

    def __repr__(self) -> str:
        return f"<ExerciseSkill exercise={self.exercise_identity_id} skill={self.skill_identity_id}>"


# ---------------------------------------------------------------------------
# Evidence Model (Append-only, exact version references)
# ---------------------------------------------------------------------------

class Evidence(Base):
    """Append-only evidence record for a user's exercise submission.

    Exact version references ensure historical correctness.
    Controlled anonymization semantics distinct from ordinary mutation.
    """
    __tablename__ = "evidence"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=lambda: uuid.uuid4())
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    exercise_identity_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("exercise_identity.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    exercise_version_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("exercise_version.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    submission_data = Column(PG_JSONB, nullable=False)
    evaluation_result = Column(PG_JSONB, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    anonymized_at = Column(DateTime, nullable=True)

    user = relationship("User", back_populates="evidence_records")
    exercise_identity = relationship("ExerciseIdentity")
    exercise_version = relationship("ExerciseVersion")

    __table_args__ = (
        # Ensure version belongs to identity
        CheckConstraint(
            "exercise_version_id IN (SELECT id FROM exercise_version WHERE exercise_identity_id = evidence.exercise_identity_id)",
            name="ck_evidence_version_matches_identity",
        ),
        Index("ix_evidence_user_exercise", "user_id", "exercise_identity_id"),
        Index("ix_evidence_user_created", "user_id", "created_at"),
        Index("ix_evidence_version", "exercise_version_id"),
    )

    def __repr__(self) -> str:
        return f"<Evidence user={self.user_id} exercise={self.exercise_identity_id} version={self.exercise_version_id}>"