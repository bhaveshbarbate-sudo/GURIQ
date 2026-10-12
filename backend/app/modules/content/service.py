"""Content Foundation Service Layer

Phase 1: Shared versioning logic for canonical hashing and dependency resolution.
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.modules.content.models import (
    Concept,
    ExerciseVersion,
    LessonConcept,
    LessonSkill,
    LessonVersion,
    SkillVersion,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Canonical Hash Calculation
# ---------------------------------------------------------------------------


def calculate_canonical_hash(content: dict[str, Any], dependency_hashes: dict[str, Any], content_type: Optional[str] = None) -> str:
    """Calculate SHA256 canonical hash from content and dependency hashes.

    Args:
        content: The canonical content dictionary (already model_dump()'d)
        dependency_hashes: Dictionary of dependency hashes (prerequisites, concepts, etc.)
        content_type: Optional content type ("exercise", "skill", "lesson")

    Returns:
        Hex-encoded SHA256 hash string
    """
    # Ensure deterministic JSON serialization with sorted keys
    hash_input = json.dumps(
        {
            "content": content,
            "dependencies": dependency_hashes,
            **({"content_type": content_type} if content_type else {}),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(hash_input.encode("utf-8")).hexdigest()


def calculate_canonical_hash_from_model(
    content_model: Any,
    dependency_hashes: dict[str, Any],
    content_type: Optional[str] = None,
) -> str:
    """Calculate canonical hash from a Pydantic model and dependency hashes.

    Args:
        content_model: Pydantic model instance (SkillContent, LessonContent, or ExerciseContent)
        dependency_hashes: Dictionary of dependency hashes
        content_type: Optional content type ("exercise", "skill", "lesson")

    Returns:
        Hex-encoded SHA256 hash string
    """
    # Use model_dump with mode='json' to ensure proper serialization
    content_dict = content_model.model_dump(mode="json")
    return calculate_canonical_hash(content_dict, dependency_hashes, content_type)


# ---------------------------------------------------------------------------
# Dependency Hash Resolution
# ---------------------------------------------------------------------------


def calculate_skill_dependency_hashes(
    session: Session,
    prerequisite_canonical_keys: Optional[list[str]] = None,
    concept_canonical_keys: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Calculate dependency hashes for a skill version.

    Includes:
    - Prerequisite skill version hashes (latest published versions)
    - Concept identifiers

    Args:
        session: Database session
        prerequisite_canonical_keys: List of prerequisite skill canonical keys
        concept_canonical_keys: List of concept canonical keys

    Returns:
        Dictionary with 'prerequisites' and 'concepts' keys
    """
    dependency_hashes: dict[str, Any] = {}

    if prerequisite_canonical_keys:
        # Get latest published versions of prerequisites
        from app.modules.content.models import SkillPublication, SkillIdentity

        prereq_map = {}
        for prereq_key in prerequisite_canonical_keys:
            skill_identity = session.query(SkillIdentity).filter(
                SkillIdentity.canonical_key == prereq_key
            ).first()
            if skill_identity:
                pub = session.query(SkillPublication).filter(
                    SkillPublication.skill_identity_id == skill_identity.id,
                    SkillPublication.status == "ACTIVE",
                ).first()
                if pub and pub.version:
                    prereq_map[str(skill_identity.id)] = pub.version.canonical_hash

        if prereq_map:
            dependency_hashes["prerequisites"] = prereq_map

    if concept_canonical_keys:
        concepts = session.query(Concept).filter(Concept.canonical_key.in_(concept_canonical_keys)).all()
        dependency_hashes["concepts"] = {c.canonical_key: str(c.id) for c in concepts}

    return dependency_hashes


def calculate_lesson_dependency_hashes(
    session: Session,
    skill_canonical_keys: Optional[list[str]] = None,
    concept_canonical_keys: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Calculate dependency hashes for a lesson version.

    Includes:
    - Referenced skill version hashes (latest published versions)
    - Referenced concept identifiers

    Args:
        session: Database session
        skill_canonical_keys: List of skill canonical keys referenced by lesson
        concept_canonical_keys: List of concept canonical keys referenced by lesson

    Returns:
        Dictionary with 'skills' and 'concepts' keys
    """
    dependency_hashes: dict[str, Any] = {}

    if skill_canonical_keys:
        skill_map = {}
        for skill_key in skill_canonical_keys:
            from app.modules.content.models import SkillPublication, SkillIdentity

            skill_identity = session.query(SkillIdentity).filter(SkillIdentity.canonical_key == skill_key).first()
            if skill_identity:
                pub = session.query(SkillPublication).filter(
                    SkillPublication.skill_identity_id == skill_identity.id,
                    SkillPublication.status == "ACTIVE",
                ).first()
                if pub and pub.version:
                    skill_map[skill_key] = pub.version.canonical_hash

        if skill_map:
            dependency_hashes["skills"] = skill_map

    if concept_canonical_keys:
        concepts = session.query(Concept).filter(Concept.canonical_key.in_(concept_canonical_keys)).all()
        dependency_hashes["concepts"] = {c.canonical_key: str(c.id) for c in concepts}

    return dependency_hashes


def calculate_exercise_dependency_hashes(
    session: Session,
    skill_canonical_keys: Optional[list[str]] = None,
    lesson_canonical_key: Optional[str] = None,
) -> dict[str, Any]:
    """Calculate dependency hashes for an exercise version.

    Includes:
    - Referenced skill version hashes (latest published versions)
    - Linked lesson version hash (if applicable)

    Args:
        session: Database session
        skill_canonical_keys: List of skill canonical keys referenced by exercise
        lesson_canonical_key: Canonical key of the lesson this exercise belongs to

    Returns:
        Dictionary with 'skills' and optionally 'lesson' keys
    """
    dependency_hashes: dict[str, Any] = {}

    if skill_canonical_keys:
        skill_map = {}
        for skill_key in skill_canonical_keys:
            from app.modules.content.models import SkillPublication, SkillIdentity

            skill_identity = session.query(SkillIdentity).filter(SkillIdentity.canonical_key == skill_key).first()
            if skill_identity:
                pub = session.query(SkillPublication).filter(
                    SkillPublication.skill_identity_id == skill_identity.id,
                    SkillPublication.status == "ACTIVE",
                ).first()
                if pub and pub.version:
                    skill_map[skill_key] = pub.version.canonical_hash

        if skill_map:
            dependency_hashes["skills"] = skill_map

    if lesson_canonical_key:
        from app.modules.content.models import LessonPublication, LessonIdentity

        lesson_identity = session.query(LessonIdentity).filter(
            LessonIdentity.canonical_key == lesson_canonical_key
        ).first()
        if lesson_identity:
            pub = session.query(LessonPublication).filter(
                LessonPublication.lesson_identity_id == lesson_identity.id,
                LessonPublication.status == "ACTIVE",
            ).first()
            if pub and pub.version:
                dependency_hashes["lesson_version"] = pub.version.canonical_hash

    return dependency_hashes


# ---------------------------------------------------------------------------
# Version ID Generation (Deterministic UUIDv5)
# ---------------------------------------------------------------------------


def generate_version_id(canonical_key: str, version_number: int) -> UUID:
    """Generate a deterministic UUIDv5 for a version.

    Args:
        canonical_key: The canonical key of the identity (e.g., "skill:algebra_basics")
        version_number: The version number

    Returns:
        Deterministic UUIDv5
    """
    import uuid

    return uuid.uuid5(uuid.NAMESPACE_DNS, f"guriq.content.{canonical_key}:v{version_number}")


def generate_identity_id(canonical_key: str) -> UUID:
    """Generate a deterministic UUIDv5 for an identity.

    Args:
        canonical_key: The canonical key

    Returns:
        Deterministic UUIDv5
    """
    import uuid

    return uuid.uuid5(uuid.NAMESPACE_DNS, f"guriq.content.{canonical_key}")


# ---------------------------------------------------------------------------
# Advisory Lock Helpers
# ---------------------------------------------------------------------------


def acquire_advisory_lock(session: Session, lock_key: int) -> None:
    """Acquire a PostgreSQL advisory transaction lock.

    Args:
        session: Database session
        lock_key: Integer lock key (must be within 32-bit signed int range)
    """
    session.execute(text(f"SELECT pg_advisory_xact_lock({lock_key})"))


def release_advisory_lock(session: Session, lock_key: int) -> None:
    """Release a PostgreSQL advisory transaction lock.

    Note: Transaction-level locks are automatically released at transaction end.
    This is provided for completeness.

    Args:
        session: Database session
        lock_key: Integer lock key
    """
    session.execute(text(f"SELECT pg_advisory_xact_unlock({lock_key})"))


def compute_lock_key(*components: Any) -> int:
    """Compute a 32-bit signed integer lock key from components.

    Args:
        *components: Hashable components to derive the lock key from

    Returns:
        Integer within 32-bit signed range
    """
    combined = hash(str(tuple(components)))
    return abs(combined) % (2**31)


# ---------------------------------------------------------------------------
# Publication Helpers
# ---------------------------------------------------------------------------


def get_active_publication_version_id(
    session: Session,
    identity_id: UUID,
    publication_model: Any,
    version_id_column: str,
) -> Optional[UUID]:
    """Get the currently active version ID for an identity.

    Args:
        session: Database session
        identity_id: The identity UUID
        publication_model: The publication model class (SkillPublication, etc.)
        version_id_column: Name of the version ID column

    Returns:
        Active version UUID or None
    """
    from app.modules.content.models import SkillPublication, LessonPublication, ExercisePublication

    # Determine status column and active value
    if publication_model == SkillPublication:
        from app.modules.content.models import PUBLICATION_STATUS_ACTIVE

        pub = (
            session.query(SkillPublication)
            .filter(
                SkillPublication.skill_identity_id == identity_id,
                SkillPublication.status == PUBLICATION_STATUS_ACTIVE,
            )
            .first()
        )
        return pub.skill_version_id if pub else None

    elif publication_model == LessonPublication:
        from app.modules.content.models import PUBLICATION_STATUS_ACTIVE

        pub = (
            session.query(LessonPublication)
            .filter(
                LessonPublication.lesson_identity_id == identity_id,
                LessonPublication.status == PUBLICATION_STATUS_ACTIVE,
            )
            .first()
        )
        return pub.lesson_version_id if pub else None

    elif publication_model == ExercisePublication:
        from app.modules.content.models import PUBLICATION_STATUS_ACTIVE

        pub = (
            session.query(ExercisePublication)
            .filter(
                ExercisePublication.exercise_identity_id == identity_id,
                ExercisePublication.status == PUBLICATION_STATUS_ACTIVE,
            )
            .first()
        )
        return pub.exercise_version_id if pub else None

    return None


def retire_active_publication(
    session: Session,
    identity_id: UUID,
    publication_model: Any,
) -> None:
    """Retire the currently active publication for an identity.

    Args:
        session: Database session
        identity_id: The identity UUID
        publication_model: The publication model class
    """
    from app.modules.content.models import (
        SkillPublication,
        LessonPublication,
        ExercisePublication,
        PUBLICATION_STATUS_ACTIVE,
        PUBLICATION_STATUS_RETIRED,
    )

    if publication_model == SkillPublication:
        current_active = (
            session.query(SkillPublication)
            .filter(
                SkillPublication.skill_identity_id == identity_id,
                SkillPublication.status == PUBLICATION_STATUS_ACTIVE,
            )
            .first()
        )
        if current_active:
            current_active.status = PUBLICATION_STATUS_RETIRED
            current_active.retired_at = datetime.utcnow()

    elif publication_model == LessonPublication:
        current_active = (
            session.query(LessonPublication)
            .filter(
                LessonPublication.lesson_identity_id == identity_id,
                LessonPublication.status == PUBLICATION_STATUS_ACTIVE,
            )
            .first()
        )
        if current_active:
            current_active.status = PUBLICATION_STATUS_RETIRED
            current_active.retired_at = datetime.utcnow()

    elif publication_model == ExercisePublication:
        current_active = (
            session.query(ExercisePublication)
            .filter(
                ExercisePublication.exercise_identity_id == identity_id,
                ExercisePublication.status == PUBLICATION_STATUS_ACTIVE,
            )
            .first()
        )
        if current_active:
            current_active.status = PUBLICATION_STATUS_RETIRED
            current_active.retired_at = datetime.utcnow()


def create_active_publication(
    session: Session,
    identity_id: UUID,
    version_id: UUID,
    publication_model: Any,
) -> Any:
    """Create a new active publication.

    Args:
        session: Database session
        identity_id: The identity UUID
        version_id: The version UUID to publish
        publication_model: The publication model class

    Returns:
        New publication instance
    """
    from app.modules.content.models import (
        SkillPublication,
        LessonPublication,
        ExercisePublication,
        PUBLICATION_STATUS_ACTIVE,
    )

    if publication_model == SkillPublication:
        pub = SkillPublication(
            skill_identity_id=identity_id,
            skill_version_id=version_id,
            status=PUBLICATION_STATUS_ACTIVE,
            activated_at=datetime.utcnow(),
        )
    elif publication_model == LessonPublication:
        pub = LessonPublication(
            lesson_identity_id=identity_id,
            lesson_version_id=version_id,
            status=PUBLICATION_STATUS_ACTIVE,
            activated_at=datetime.utcnow(),
        )
    elif publication_model == ExercisePublication:
        pub = ExercisePublication(
            exercise_identity_id=identity_id,
            exercise_version_id=version_id,
            status=PUBLICATION_STATUS_ACTIVE,
            activated_at=datetime.utcnow(),
        )
    else:
        raise ValueError(f"Unknown publication model: {publication_model}")

    session.add(pub)
    return pub


__all__ = [
    "calculate_canonical_hash",
    "calculate_canonical_hash_from_model",
    "calculate_skill_dependency_hashes",
    "calculate_lesson_dependency_hashes",
    "calculate_exercise_dependency_hashes",
    "generate_version_id",
    "generate_identity_id",
    "acquire_advisory_lock",
    "release_advisory_lock",
    "compute_lock_key",
    "get_active_publication_version_id",
    "retire_active_publication",
    "create_active_publication",
]