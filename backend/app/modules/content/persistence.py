"""Content Foundation Persistence Layer

Phase 1: Repository layer for curriculum content with identity/version/publication model.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from sqlalchemy import func, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.modules.content.models import (
    Concept,
    Evidence,
    ExerciseIdentity,
    ExercisePublication,
    ExerciseSkill,
    ExerciseVersion,
    LessonConcept,
    LessonIdentity,
    LessonPublication,
    LessonSkill,
    LessonVersion,
    SkillIdentity,
    SkillPrerequisite,
    SkillPublication,
    SkillVersion,
    Topic,
)
from app.modules.content.schemas import (
    ExerciseContent,
    LessonContent,
    SkillContent,
)
from app.modules.content.service import (
    calculate_canonical_hash_from_model,
    calculate_lesson_dependency_hashes,
    calculate_exercise_dependency_hashes,
    generate_identity_id,
    generate_version_id,
    compute_lock_key,
    retire_active_publication,
    create_active_publication,
)
from app.modules.users.models import User


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Domain Errors
# ---------------------------------------------------------------------------

class ContentPersistenceError(Exception):
    """Raised when content cannot be persisted or loaded. Safe to expose to clients."""
    pass


class SkillNotFoundError(Exception):
    """Raised when a skill does not exist OR does not belong to the user (ownership-or-existence)."""
    pass


class LessonNotFoundError(Exception):
    """Raised when a lesson does not exist OR does not belong to the user."""
    pass


class ExerciseNotFoundError(Exception):
    """Raised when an exercise does not exist OR does not belong to the user."""
    pass


# ---------------------------------------------------------------------------
# Internal Helpers
# ---------------------------------------------------------------------------

def _get_session(user: Optional[User] = None) -> Session:
    """Return a new database session from SessionLocal factory.

    If user is provided, sets RLS context for that user.
    """
    session = SessionLocal()
    if user is not None:
        from app.database.context import set_user_context
        set_user_context(session, user.id)
    return session


def _normalize_slug(slug: str) -> str:
    """Normalize slug for consistent lookups."""
    return slug.strip().lower()


def _uuid5_from_canonical_key(canonical_key: str) -> UUID:
    """Generate a deterministic UUIDv5 from a canonical key."""
    import uuid
    return uuid.uuid5(uuid.NAMESPACE_DNS, f"guriq.content.{canonical_key}")


# ---------------------------------------------------------------------------
# Skill Version Creation (with canonical hashing)
# ---------------------------------------------------------------------------

def create_skill_version(
    user: User,
    skill_content: SkillContent,
    *,
    prerequisite_canonical_keys: Optional[List[str]] = None,
    concept_canonical_keys: Optional[List[str]] = None,
) -> SkillVersion:
    """Create a new skill version if content has changed.

    Idempotent: if canonical_hash matches latest version, returns existing version.
    Uses advisory lock for concurrency safety.
    """
    if user is None:
        raise ValueError("User must not be None.")

    session: Session = _get_session()
    try:
        # Resolve or create identity
        canonical_key = skill_content.canonical_key if hasattr(skill_content, 'canonical_key') else f"skill:{skill_content.title.lower().replace(" ", "-")}"
        identity = session.query(SkillIdentity).filter(SkillIdentity.canonical_key == canonical_key).first()

        if identity is None:
            identity = SkillIdentity(
                id=_uuid5_from_canonical_key(canonical_key),
                canonical_key=canonical_key,
                slug=_normalize_slug(skill_content.title),
            )
            session.add(identity)
            session.flush()

        # Calculate dependency hashes — fall back to content model fields
        _prereq_keys = prerequisite_canonical_keys or getattr(skill_content, "prerequisites", [])
        _concept_keys = concept_canonical_keys or getattr(skill_content, "concepts", [])
        dependency_hashes = {}
        if _prereq_keys:
            prereq_versions = session.query(SkillVersion).join(SkillIdentity).filter(
                SkillIdentity.canonical_key.in_(_prereq_keys)
            ).all()
            dependency_hashes["prerequisites"] = {
                str(v.skill_identity_id): v.canonical_hash for v in prereq_versions
            }

        if _concept_keys:
            concepts = session.query(Concept).filter(Concept.canonical_key.in_(_concept_keys)).all()
            dependency_hashes["concepts"] = {c.canonical_key: str(c.id) for c in concepts}

        # Calculate canonical hash
        import hashlib, json
        hash_input = json.dumps({
            "content": skill_content.model_dump(),
            "dependencies": dependency_hashes,
        }, sort_keys=True)
        canonical_hash = hashlib.sha256(hash_input.encode()).hexdigest()

        # Check if this hash already exists as latest version
        latest = session.query(SkillVersion).filter(
            SkillVersion.skill_identity_id == identity.id
        ).order_by(SkillVersion.version_number.desc()).first()

        if latest and latest.canonical_hash == canonical_hash:
            return latest

        # Acquire advisory lock for this identity
        lock_key = abs(hash(str(identity.id))) % (2**31)
        try:
            session.execute(text(f"SELECT pg_advisory_xact_lock({lock_key})"))
        except Exception:
            # SQLite doesn't support advisory locks; skip (idempotency via hash)
            pass

        # Double-check after lock
        latest = session.query(SkillVersion).filter(
            SkillVersion.skill_identity_id == identity.id
        ).order_by(SkillVersion.version_number.desc()).first()

        if latest and latest.canonical_hash == canonical_hash:
            return latest

        # Create new version
        version_number = (latest.version_number + 1) if latest else 1
        new_version = SkillVersion(
            id=_uuid5_from_canonical_key(f"{canonical_key}:v{version_number}"),
            skill_identity_id=identity.id,
            version_number=version_number,
            canonical_hash=canonical_hash,
            content_json=skill_content.model_dump(),
            dependency_hashes=dependency_hashes,
        )
        session.add(new_version)

        # Create prerequisite relationships
        for prereq_key in _prereq_keys:
            prereq_identity = session.query(SkillIdentity).filter(
                SkillIdentity.canonical_key == prereq_key
            ).first()
            if prereq_identity:
                session.add(SkillPrerequisite(
                    skill_identity_id=identity.id,
                    prerequisite_identity_id=prereq_identity.id,
                ))

        # Create concept relationships
        for concept_key in _concept_keys:
            for concept_key in concept_canonical_keys:
                concept = session.query(Concept).filter(
                    Concept.canonical_key == concept_key
                ).first()
                if concept:
                    session.add(LessonConcept(
                        lesson_identity_id=identity.id,
                        concept_id=concept.id,
                    ))

        try:
            session.flush()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning("Failed to flush skill version.")
            raise ContentPersistenceError("Failed to persist skill version.") from exc

        try:
            session.commit()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning("Failed to commit skill version.")
            raise ContentPersistenceError("Failed to persist skill version.") from exc

        session.refresh(new_version)
        return new_version
    except ContentPersistenceError:
        raise
    except SQLAlchemyError as exc:
        try:
            session.rollback()
        except Exception:
            pass
        logger.warning("Unexpected database error while creating skill version.")
        raise ContentPersistenceError("Failed to create skill version.") from exc
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Publication Switching (Atomic)
# ---------------------------------------------------------------------------

def publish_skill_version(user: User, skill_identity_id: UUID, skill_version_id: UUID) -> SkillPublication:
    """Atomically switch active publication for a skill.

    Single transaction: retire current ACTIVE -> insert new ACTIVE.
    Validates that version belongs to the same identity.
    """
    if user is None:
        raise ValueError("User must not be None.")

    session: Session = _get_session()
    try:
        # Verify version belongs to identity
        version = session.query(SkillVersion).filter(
            SkillVersion.id == skill_version_id,
            SkillVersion.skill_identity_id == skill_identity_id,
        ).first()
        if version is None:
            raise SkillNotFoundError("Skill version does not belong to this identity.")

        # Retire current active
        current_active = session.query(SkillPublication).filter(
            SkillPublication.skill_identity_id == skill_identity_id,
            SkillPublication.status == "ACTIVE",
        ).first()

        if current_active:
            current_active.status = "RETIRED"
            current_active.retired_at = datetime.utcnow()

        # Create new active publication
        new_pub = SkillPublication(
            skill_identity_id=skill_identity_id,
            skill_version_id=skill_version_id,
            status="ACTIVE",
            activated_at=datetime.utcnow(),
        )
        session.add(new_pub)

        try:
            session.flush()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning("Failed to flush skill publication.")
            raise ContentPersistenceError("Failed to publish skill version.") from exc

        try:
            session.commit()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning("Failed to commit skill publication.")
            raise ContentPersistenceError("Failed to publish skill version.") from exc

        session.refresh(new_pub)
        return new_pub
    except (SkillNotFoundError, ContentPersistenceError):
        raise
    except SQLAlchemyError as exc:
        try:
            session.rollback()
        except Exception:
            pass
        logger.warning("Unexpected database error while publishing skill.")
        raise ContentPersistenceError("Failed to publish skill.") from exc
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Get Published Content
# ---------------------------------------------------------------------------

def get_published_skill(identity_id: UUID) -> Optional[SkillVersion]:
    """Get the currently published (ACTIVE) skill version for an identity."""
    session: Session = _get_session()
    try:
        pub = session.query(SkillPublication).filter(
            SkillPublication.skill_identity_id == identity_id,
            SkillPublication.status == "ACTIVE",
        ).first()
        if pub is None:
            return None
        return session.query(SkillVersion).filter(SkillVersion.id == pub.skill_version_id).first()
    finally:
        session.close()


def get_published_lesson(identity_id: UUID) -> Optional[LessonVersion]:
    """Get the currently published (ACTIVE) lesson version for an identity."""
    session: Session = _get_session()
    try:
        pub = session.query(LessonPublication).filter(
            LessonPublication.lesson_identity_id == identity_id,
            LessonPublication.status == "ACTIVE",
        ).first()
        if pub is None:
            return None
        return session.query(LessonVersion).filter(LessonVersion.id == pub.lesson_version_id).first()
    finally:
        session.close()


def get_published_exercise(identity_id: UUID, session: Optional[Session] = None) -> Optional[ExerciseVersion]:
    """Get the currently published (ACTIVE) exercise version for an identity."""
    owns_session = session is None
    if owns_session:
        session = _get_session()
    try:
        pub = session.query(ExercisePublication).filter(
            ExercisePublication.exercise_identity_id == identity_id,
            ExercisePublication.status == "ACTIVE",
        ).first()
        if pub is None:
            return None
        return session.query(ExerciseVersion).filter(ExerciseVersion.id == pub.exercise_version_id).first()
    finally:
        if owns_session:
            session.close()


# ---------------------------------------------------------------------------
# Evidence Persistence
# ---------------------------------------------------------------------------

def create_evidence(
    user: User,
    exercise_identity_id: UUID,
    exercise_version_id: UUID,
    submission_data: dict,
    evaluation_result: dict,
    session: Optional[Session] = None,
) -> Evidence:
    """
    Create an evidence record for a user's exercise submission.

    The evaluation_result is stored as-is (not modified). Evidence XP calculation
    queries evaluation_result->>'matched' = 'true' to determine if evidence
    counts toward XP.

    Validates that the exercise_version_id belongs to the exercise_identity_id.

    Args:
        session: Optional SQLAlchemy Session. If provided, the caller owns
                 the transaction (no commit/close). If None, a new session
                 is created and managed internally (backward compatible).
    """
    if user is None:
        raise ValueError("User must not be None.")

    owns_session = session is None
    if owns_session:
        session = _get_session()

    try:
        # Verify version belongs to identity
        version = session.query(ExerciseVersion).filter(
            ExerciseVersion.id == exercise_version_id,
            ExerciseVersion.exercise_identity_id == exercise_identity_id,
        ).first()
        if version is None:
            raise ExerciseNotFoundError("Exercise version does not belong to this identity.")

        evidence = Evidence(
            user_id=user.id,
            exercise_identity_id=exercise_identity_id,
            exercise_version_id=exercise_version_id,
            submission_data=submission_data,
            evaluation_result=evaluation_result,
        )
        session.add(evidence)

        try:
            session.flush()
        except SQLAlchemyError as exc:
            if owns_session:
                session.rollback()
            logger.warning("Failed to flush evidence.")
            raise ContentPersistenceError("Failed to persist evidence.") from exc

        if owns_session:
            try:
                session.commit()
            except SQLAlchemyError as exc:
                session.rollback()
                logger.warning("Failed to commit evidence.")
                raise ContentPersistenceError("Failed to persist evidence.") from exc

        session.refresh(evidence)
        return evidence
    except (ExerciseNotFoundError, ContentPersistenceError):
        raise
    except SQLAlchemyError as exc:
        if owns_session:
            try:
                session.rollback()
            except Exception:
                pass
        logger.warning("Unexpected database error while creating evidence.")
        raise ContentPersistenceError("Failed to create evidence.") from exc
    finally:
        if owns_session:
            session.close()


def get_user_evidence(user: User, exercise_identity_id: Optional[UUID] = None) -> List[Evidence]:
    """Get evidence records for a user, optionally filtered by exercise."""
    if user is None:
        raise ValueError("User must not be None.")

    session: Session = _get_session()
    try:
        query = session.query(Evidence).filter(Evidence.user_id == user.id)
        if exercise_identity_id:
            query = query.filter(Evidence.exercise_identity_id == exercise_identity_id)
        return query.order_by(Evidence.created_at.desc()).all()
    finally:
        session.close()


def get_evidence_by_version(user: User, exercise_version_id: UUID) -> Optional[Evidence]:
    """Get evidence for a specific exercise version by a user."""
    if user is None:
        raise ValueError("User must not be None.")

    session: Session = _get_session()
    try:
        return session.query(Evidence).filter(
            Evidence.user_id == user.id,
            Evidence.exercise_version_id == exercise_version_id,
        ).first()
    finally:
        session.close()


# ---------------------------------------------------------------------------
# List Published Content
# ---------------------------------------------------------------------------

def list_published_skills(page: int = 1, page_size: int = 20) -> tuple[List[SkillIdentity], int]:
    """List all skills with active publications."""
    session: Session = _get_session()
    try:
        subq = session.query(SkillPublication.skill_identity_id).filter(
            SkillPublication.status == "ACTIVE"
        ).subquery()

        query = session.query(SkillIdentity).filter(SkillIdentity.id.in_(subq))
        total = query.count()

        items = query.order_by(SkillIdentity.created_at.desc()).offset(
            (page - 1) * page_size
        ).limit(page_size).all()

        return items, total
    finally:
        session.close()


def list_published_lessons(page: int = 1, page_size: int = 20) -> tuple[List[LessonIdentity], int]:
    """List all lessons with active publications."""
    session: Session = _get_session()
    try:
        subq = session.query(LessonPublication.lesson_identity_id).filter(
            LessonPublication.status == "ACTIVE"
        ).subquery()

        query = session.query(LessonIdentity).filter(LessonIdentity.id.in_(subq))
        total = query.count()

        items = query.order_by(LessonIdentity.created_at.desc()).offset(
            (page - 1) * page_size
        ).limit(page_size).all()

        return items, total
    finally:
        session.close()


def list_published_exercises(
    page: int = 1,
    page_size: int = 20,
    skill_identity_id: Optional[UUID] = None,
    lesson_identity_id: Optional[UUID] = None,
) -> tuple[List[ExerciseIdentity], int]:
    """List all exercises with active publications, optionally filtered."""
    session: Session = _get_session()
    try:
        subq = session.query(ExercisePublication.exercise_identity_id).filter(
            ExercisePublication.status == "ACTIVE"
        ).subquery()

        query = session.query(ExerciseIdentity).filter(ExerciseIdentity.id.in_(subq))

        if skill_identity_id:
            # Join through exercise_skill
            query = query.join(ExerciseSkill, ExerciseIdentity.id == ExerciseSkill.exercise_identity_id).filter(
                ExerciseSkill.skill_identity_id == skill_identity_id
            )

        if lesson_identity_id:
            query = query.filter(ExerciseIdentity.lesson_identity_id == lesson_identity_id)

        total = query.count()

        items = query.order_by(ExerciseIdentity.created_at.desc()).offset(
            (page - 1) * page_size
        ).limit(page_size).all()

        return items, total
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Lesson Version Creation (with canonical hashing)
# ---------------------------------------------------------------------------

def create_lesson_version(
    user: User,
    lesson_content: LessonContent,
    *,
    skill_canonical_keys: Optional[List[str]] = None,
    concept_canonical_keys: Optional[List[str]] = None,
) -> LessonVersion:
    """Create a new lesson version if content has changed.

    Idempotent: if canonical_hash matches latest version, returns existing version.
    Uses advisory lock for concurrency safety.
    Dependency hashes include: referenced skill versions, referenced concept IDs
    """
    if user is None:
        raise ValueError("User must not be None.")

    session: Session = _get_session()
    try:
        # Resolve or create identity
        canonical_key = lesson_content.title.lower().replace(" ", "-")
        if not canonical_key.startswith("lesson:"):
            canonical_key = f"lesson:{canonical_key}"

        identity = session.query(LessonIdentity).filter(LessonIdentity.canonical_key == canonical_key).first()

        if identity is None:
            identity = LessonIdentity(
                id=generate_identity_id(canonical_key),
                canonical_key=canonical_key,
                slug=_normalize_slug(lesson_content.title),
            )
            session.add(identity)
            session.flush()

        # Calculate dependency hashes — fall back to content model fields
        _skill_keys = skill_canonical_keys or getattr(lesson_content, "skills", [])
        _concept_keys = concept_canonical_keys or getattr(lesson_content, "concepts", [])
        dependency_hashes = calculate_lesson_dependency_hashes(
            session,
            skill_canonical_keys=_skill_keys,
            concept_canonical_keys=_concept_keys,
        )

        # Calculate canonical hash
        canonical_hash = calculate_canonical_hash_from_model(lesson_content, dependency_hashes)

        # Check if this hash already exists as latest version
        latest = session.query(LessonVersion).filter(
            LessonVersion.lesson_identity_id == identity.id
        ).order_by(LessonVersion.version_number.desc()).first()

        if latest and latest.canonical_hash == canonical_hash:
            return latest

        # Acquire advisory lock for this identity
        lock_key = compute_lock_key(identity.id)
        try:
            session.execute(text(f"SELECT pg_advisory_xact_lock({lock_key})"))
        except Exception:
            # SQLite doesn't support advisory locks; skip (idempotency via hash)
            pass

        # Double-check after lock
        latest = session.query(LessonVersion).filter(
            LessonVersion.lesson_identity_id == identity.id
        ).order_by(LessonVersion.version_number.desc()).first()

        if latest and latest.canonical_hash == canonical_hash:
            return latest

        # Build skill version refs (latest published for each skill)
        skill_version_refs = []
        if _skill_keys:
            for skill_key in _skill_keys:
                from app.modules.content.models import SkillPublication, SkillIdentity
                skill_identity = session.query(SkillIdentity).filter(
                    SkillIdentity.canonical_key == skill_key
                ).first()
                if skill_identity:
                    pub = session.query(SkillPublication).filter(
                        SkillPublication.skill_identity_id == skill_identity.id,
                        SkillPublication.status == "ACTIVE",
                    ).first()
                    if pub and pub.version:
                        skill_version_refs.append({
                            "skill_identity_id": str(skill_identity.id),
                            "skill_version_id": str(pub.version.id),
                            "canonical_hash": pub.version.canonical_hash,
                        })

        # Build concept refs
        concept_refs = []
        if concept_canonical_keys:
            concepts = session.query(Concept).filter(
                Concept.canonical_key.in_(concept_canonical_keys)
            ).all()
            for concept in concepts:
                concept_refs.append({
                    "concept_id": str(concept.id),
                    "canonical_key": concept.canonical_key,
                })

        # Create new version
        version_number = (latest.version_number + 1) if latest else 1
        new_version = LessonVersion(
            id=generate_version_id(canonical_key, version_number),
            lesson_identity_id=identity.id,
            version_number=version_number,
            canonical_hash=canonical_hash,
            content_json=lesson_content.model_dump(mode="json"),
            skill_version_refs=skill_version_refs,
            concept_refs=concept_refs,
            dependency_hashes=dependency_hashes,
        )
        session.add(new_version)

        # Create skill relationships (LessonSkill junction)
        if skill_canonical_keys:
            for skill_key in skill_canonical_keys:
                skill_identity = session.query(SkillIdentity).filter(
                    SkillIdentity.canonical_key == skill_key
                ).first()
                if skill_identity:
                    # Check if relationship already exists
                    existing = session.query(LessonSkill).filter(
                        LessonSkill.lesson_identity_id == identity.id,
                        LessonSkill.skill_identity_id == skill_identity.id,
                    ).first()
                    if not existing:
                        session.add(LessonSkill(
                            lesson_identity_id=identity.id,
                            skill_identity_id=skill_identity.id,
                            role="PRIMARY",
                        ))

        # Create concept relationships (LessonConcept junction)
        if concept_canonical_keys:
            for concept_key in concept_canonical_keys:
                concept = session.query(Concept).filter(
                    Concept.canonical_key == concept_key
                ).first()
                if concept:
                    # Check if relationship already exists
                    existing = session.query(LessonConcept).filter(
                        LessonConcept.lesson_identity_id == identity.id,
                        LessonConcept.concept_id == concept.id,
                    ).first()
                    if not existing:
                        session.add(LessonConcept(
                            lesson_identity_id=identity.id,
                            concept_id=concept.id,
                        ))

        try:
            session.flush()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning("Failed to flush lesson version.")
            raise ContentPersistenceError("Failed to persist lesson version.") from exc

        try:
            session.commit()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning("Failed to commit lesson version.")
            raise ContentPersistenceError("Failed to persist lesson version.") from exc

        session.refresh(new_version)
        return new_version
    except ContentPersistenceError:
        raise
    except SQLAlchemyError as exc:
        try:
            session.rollback()
        except Exception:
            pass
        logger.warning("Unexpected database error while creating lesson version.")
        raise ContentPersistenceError("Failed to create lesson version.") from exc
    finally:
        session.close()


def create_exercise_version(
    user: User,
    exercise_content: ExerciseContent,
    *,
    skill_canonical_keys: Optional[List[str]] = None,
    lesson_canonical_key: Optional[str] = None,
) -> ExerciseVersion:
    """Create a new exercise version if content has changed.

    Idempotent: if canonical_hash matches latest version, returns existing version.
    Uses advisory lock for concurrency safety.
    Dependency hashes include: referenced skill versions, linked lesson version hash
    """
    if user is None:
        raise ValueError("User must not be None.")

    session: Session = _get_session()
    try:
        # Resolve or create identity
        canonical_key = f"exercise:{exercise_content.prompt.lower().replace(" ", "-")[:100]}"

        identity = session.query(ExerciseIdentity).filter(
            ExerciseIdentity.canonical_key == canonical_key
        ).first()

        if identity is None:
            # Extract lesson identity if provided
            lesson_identity_id = None
            if lesson_canonical_key:
                lesson_identity = session.query(LessonIdentity).filter(
                    LessonIdentity.canonical_key == lesson_canonical_key
                ).first()
                if lesson_identity:
                    lesson_identity_id = lesson_identity.id

            identity = ExerciseIdentity(
                id=generate_identity_id(canonical_key),
                canonical_key=canonical_key,
                slug=_normalize_slug(exercise_content.prompt[:100]),
                exercise_type=exercise_content.type,
                lesson_identity_id=lesson_identity_id,
            )
            session.add(identity)
            session.flush()
        elif lesson_canonical_key and identity.lesson_identity_id is None:
            # Update lesson link if not set
            lesson_identity = session.query(LessonIdentity).filter(
                LessonIdentity.canonical_key == lesson_canonical_key
            ).first()
            if lesson_identity:
                identity.lesson_identity_id = lesson_identity.id

        # Calculate dependency hashes — fall back to content model fields
        _skill_keys = skill_canonical_keys or getattr(exercise_content, "skills", [])
        _lesson_key = lesson_canonical_key or (
            getattr(exercise_content, "lesson", None)
            if hasattr(exercise_content, "lesson")
            else None
        )
        dependency_hashes = calculate_exercise_dependency_hashes(
            session,
            skill_canonical_keys=_skill_keys,
            lesson_canonical_key=_lesson_key,
        )

        # Calculate canonical hash
        canonical_hash = calculate_canonical_hash_from_model(exercise_content, dependency_hashes, content_type="exercise")

        # Check if this hash already exists as latest version
        latest = session.query(ExerciseVersion).filter(
            ExerciseVersion.exercise_identity_id == identity.id
        ).order_by(ExerciseVersion.version_number.desc()).first()

        if latest and latest.canonical_hash == canonical_hash:
            return latest

        # Acquire advisory lock for this identity
        lock_key = compute_lock_key(identity.id)
        try:
            session.execute(text(f"SELECT pg_advisory_xact_lock({lock_key})"))
        except Exception:
            # SQLite doesn't support advisory locks; skip (idempotency via hash)
            pass

        # Double-check after lock
        latest = session.query(ExerciseVersion).filter(
            ExerciseVersion.exercise_identity_id == identity.id
        ).order_by(ExerciseVersion.version_number.desc()).first()

        if latest and latest.canonical_hash == canonical_hash:
            return latest

        # Build skill version refs (latest published for each skill)
        skill_version_refs = []
        if _skill_keys:
            for skill_key in _skill_keys:
                from app.modules.content.models import SkillPublication, SkillIdentity
                skill_identity = session.query(SkillIdentity).filter(
                    SkillIdentity.canonical_key == skill_key
                ).first()
                if skill_identity:
                    pub = session.query(SkillPublication).filter(
                        SkillPublication.skill_identity_id == skill_identity.id,
                        SkillPublication.status == "ACTIVE",
                    ).first()
                    if pub and pub.version:
                        skill_version_refs.append({
                            "skill_identity_id": str(skill_identity.id),
                            "skill_version_id": str(pub.version.id),
                            "canonical_hash": pub.version.canonical_hash,
                        })

        # Determine lesson version ref
        lesson_version_ref = None
        if _lesson_key:
            from app.modules.content.models import LessonPublication, LessonIdentity
            lesson_identity = session.query(LessonIdentity).filter(
                LessonIdentity.canonical_key == _lesson_key
            ).first()
            if lesson_identity:
                pub = session.query(LessonPublication).filter(
                    LessonPublication.lesson_identity_id == lesson_identity.id,
                    LessonPublication.status == "ACTIVE",
                ).first()
                if pub and pub.version:
                    lesson_version_ref = pub.version.id

        # Create new version
        version_number = (latest.version_number + 1) if latest else 1
        # Exclude sensitive fields from content_json — they go to solution_data only
        content_for_public = exercise_content.model_dump(mode="json")
        content_for_public.pop("correct_answer", None)
        content_for_public.pop("normalization", None)
        content_for_public.pop("mode", None)
        content_for_public.pop("keywords", None)
        new_version = ExerciseVersion(
            id=generate_version_id(canonical_key, version_number),
            exercise_identity_id=identity.id,
            version_number=version_number,
            canonical_hash=canonical_hash,
            content_json=content_for_public,
            solution_data={
                "correct_answer": exercise_content.correct_answer,
                "normalization": exercise_content.normalization,
                "mode": exercise_content.mode,
                "keywords": exercise_content.keywords,
            },
            skill_version_refs=skill_version_refs,
            lesson_version_ref=lesson_version_ref,
            dependency_hashes=dependency_hashes,
            difficulty=exercise_content.difficulty,
            difficulty_explicitly_set=True,
            difficulty_set_at=datetime.utcnow(),
        )
        session.add(new_version)

        # Create skill relationships (ExerciseSkill junction)
        if _skill_keys:
            for skill_key in _skill_keys:
                skill_identity = session.query(SkillIdentity).filter(
                    SkillIdentity.canonical_key == skill_key
                ).first()
                if skill_identity:
                    # Check if relationship already exists
                    existing = session.query(ExerciseSkill).filter(
                        ExerciseSkill.exercise_identity_id == identity.id,
                        ExerciseSkill.skill_identity_id == skill_identity.id,
                    ).first()
                    if not existing:
                        session.add(ExerciseSkill(
                            exercise_identity_id=identity.id,
                            skill_identity_id=skill_identity.id,
                        ))

        try:
            session.flush()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning("Failed to flush exercise version.")
            raise ContentPersistenceError("Failed to persist exercise version.") from exc

        try:
            session.commit()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning("Failed to commit exercise version.")
            raise ContentPersistenceError("Failed to persist exercise version.") from exc

        session.refresh(new_version)
        return new_version
    except ContentPersistenceError:
        raise
    except SQLAlchemyError as exc:
        try:
            session.rollback()
        except Exception:
            pass
        logger.warning("Unexpected database error while creating exercise version.")
        raise ContentPersistenceError("Failed to create exercise version.") from exc
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Publication Switching (Atomic) - Lesson and Exercise
# ---------------------------------------------------------------------------

def publish_lesson_version(user: User, lesson_identity_id: UUID, lesson_version_id: UUID) -> LessonPublication:
    """Atomically switch active publication for a lesson.

    Single transaction: retire current ACTIVE -> insert new ACTIVE.
    Validates that version belongs to the same identity.
    """
    if user is None:
        raise ValueError("User must not be None.")

    session: Session = _get_session()
    try:
        # Verify version belongs to identity
        version = session.query(LessonVersion).filter(
            LessonVersion.id == lesson_version_id,
            LessonVersion.lesson_identity_id == lesson_identity_id,
        ).first()
        if version is None:
            raise LessonNotFoundError("Lesson version does not belong to this identity.")

        # Retire current active
        retire_active_publication(session, lesson_identity_id, LessonPublication)

        # Create new active publication
        new_pub = create_active_publication(session, lesson_identity_id, lesson_version_id, LessonPublication)

        try:
            session.flush()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning("Failed to flush lesson publication.")
            raise ContentPersistenceError("Failed to publish lesson version.") from exc

        try:
            session.commit()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning("Failed to commit lesson publication.")
            raise ContentPersistenceError("Failed to publish lesson version.") from exc

        session.refresh(new_pub)
        return new_pub
    except (LessonNotFoundError, ContentPersistenceError):
        raise
    except SQLAlchemyError as exc:
        try:
            session.rollback()
        except Exception:
            pass
        logger.warning("Unexpected database error while publishing lesson.")
        raise ContentPersistenceError("Failed to publish lesson.") from exc
    finally:
        session.close()


def publish_exercise_version(user: User, exercise_identity_id: UUID, exercise_version_id: UUID) -> ExercisePublication:
    """Atomically switch active publication for an exercise.

    Single transaction: retire current ACTIVE -> insert new ACTIVE.
    Validates that version belongs to the same identity.
    """
    if user is None:
        raise ValueError("User must not be None.")

    session: Session = _get_session()
    try:
        # Verify version belongs to identity
        version = session.query(ExerciseVersion).filter(
            ExerciseVersion.id == exercise_version_id,
            ExerciseVersion.exercise_identity_id == exercise_identity_id,
        ).first()
        if version is None:
            raise ExerciseNotFoundError("Exercise version does not belong to this identity.")

        # Retire current active
        retire_active_publication(session, exercise_identity_id, ExercisePublication)

        # Create new active publication
        new_pub = create_active_publication(session, exercise_identity_id, exercise_version_id, ExercisePublication)

        try:
            session.flush()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning("Failed to flush exercise publication.")
            raise ContentPersistenceError("Failed to publish exercise version.") from exc

        try:
            session.commit()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning("Failed to commit exercise publication.")
            raise ContentPersistenceError("Failed to publish exercise version.") from exc

        session.refresh(new_pub)
        return new_pub
    except (ExerciseNotFoundError, ContentPersistenceError):
        raise
    except SQLAlchemyError as exc:
        try:
            session.rollback()
        except Exception:
            pass
        logger.warning("Unexpected database error while publishing exercise.")
        raise ContentPersistenceError("Failed to publish exercise.") from exc
    finally:
        session.close()


__all__ = [
    "ContentPersistenceError",
    "SkillNotFoundError",
    "LessonNotFoundError",
    "ExerciseNotFoundError",
    "create_skill_version",
    "create_lesson_version",
    "create_exercise_version",
    "get_published_skill",
    "get_published_lesson",
    "get_published_exercise",
    "publish_skill_version",
    "publish_lesson_version",
    "publish_exercise_version",
    "create_evidence",
    "get_user_evidence",
    "get_evidence_by_version",
    "list_published_skills",
    "list_published_lessons",
    "list_published_exercises",
]