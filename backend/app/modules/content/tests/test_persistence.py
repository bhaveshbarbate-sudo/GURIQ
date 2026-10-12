"""Tests for content persistence layer.

Tests version creation, idempotency, publication switching, and evidence persistence.
NOTE: These tests require PostgreSQL for CHECK constraints with subqueries.
Run with: pytest app/modules/content/tests/test_persistence.py -v --db=postgresql
"""

import pytest
from uuid import UUID
from sqlalchemy.orm import Session

from app.modules.content.models import (
    Concept,
    Evidence,
    ExerciseIdentity,
    ExercisePublication,
    ExerciseVersion,
    LessonIdentity,
    LessonPublication,
    LessonVersion,
    SkillIdentity,
    SkillPublication,
    SkillVersion,
)
from app.modules.content.persistence import (
    ContentPersistenceError,
    ExerciseNotFoundError,
    LessonNotFoundError,
    SkillNotFoundError,
    create_evidence,
    create_exercise_version,
    create_lesson_version,
    create_skill_version,
    get_evidence_by_version,
    get_published_exercise,
    get_published_lesson,
    get_published_skill,
    get_user_evidence,
    publish_exercise_version,
    publish_lesson_version,
    publish_skill_version,
)
from app.modules.content.schemas import (
    ExerciseContent,
    LessonContent,
    SkillContent,
)
from app.modules.users.models import User


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def skill_content() -> SkillContent:
    return SkillContent(
        title="Test Skill",
        description="A skill for testing",
        prerequisites=[],
        concepts=[],
    )


@pytest.fixture
def lesson_content() -> LessonContent:
    return LessonContent(
        title="Test Lesson",
        description="A lesson for testing",
        skills=[],
        concepts=[],
    )


@pytest.fixture
def exercise_content() -> ExerciseContent:
    return ExerciseContent(
        prompt="What is 2 + 2?",
        type="exact_short_answer",
        correct_answer={"value": "4"},
        normalization="trim_case_unicode",
        skills=[],
        lesson=None,
        difficulty="beginner",
    )


@pytest.fixture
def mc_exercise_content() -> ExerciseContent:
    return ExerciseContent(
        prompt="Which is even?",
        type="multiple_choice",
        options=[
            {"index": 0, "label": "1"},
            {"index": 1, "label": "2"},
            {"index": 2, "label": "3"},
        ],
        correct_answer={"indices": [1]},
        skills=[],
        lesson=None,
        difficulty="beginner",
    )


@pytest.fixture
def keyword_exercise_content() -> ExerciseContent:
    return ExerciseContent(
        prompt="Why use functions?",
        type="keyword_criteria",
        keywords=["reuse", "test", "readable"],
        mode="weighted",
        normalization="trim_case_unicode",
        skills=[],
        lesson=None,
        difficulty="advanced",
    )


# ---------------------------------------------------------------------------
# Skill Version Tests
# ---------------------------------------------------------------------------


class TestSkillVersion:
    def test_create_skill_version_first_time(self, db_session: Session, system_user: User, skill_content: SkillContent):
        """First creation returns version 1."""
        version = create_skill_version(system_user, skill_content)
        assert version.version_number == 1
        assert version.canonical_hash is not None
        assert len(version.canonical_hash) == 64

    def test_create_skill_version_idempotent(self, db_session: Session, system_user: User, skill_content: SkillContent):
        """Second call with same content returns same version (no duplicate)."""
        v1 = create_skill_version(system_user, skill_content)
        v2 = create_skill_version(system_user, skill_content)
        assert v1.id == v2.id
        assert v1.version_number == 1

    def test_create_skill_version_new_version_on_change(self, db_session: Session, system_user: User, skill_content: SkillContent):
        """Changing content creates version 2."""
        v1 = create_skill_version(system_user, skill_content)
        updated_content = skill_content.model_copy(update={"description": "Modified description"})
        v2 = create_skill_version(system_user, updated_content)
        assert v2.version_number == 2
        assert v2.canonical_hash != v1.canonical_hash

    def test_create_skill_version_dependency_hash_propagation(self, db_session: Session, system_user: User):
        """Prerequisite hashes are captured in dependency_hashes."""
        from app.modules.content.models import SkillIdentity, SkillPublication
        import uuid

        # Create prerequisite skill first
        prereq = SkillContent(title="Prereq", description="Pre", prerequisites=[], concepts=[])
        prereq_version = create_skill_version(system_user, prereq)
        publish_skill_version(system_user, prereq_version.skill_identity_id, prereq_version.id)

        # Create skill with prerequisite
        skill = SkillContent(
            title="Dependent",
            description="Depends on prereq",
            prerequisites=["skill:prereq"],
            concepts=[],
        )
        version = create_skill_version(system_user, skill)
        assert "prerequisites" in version.dependency_hashes
        dep = version.dependency_hashes["prerequisites"]
        assert str(prereq_version.skill_identity_id) in dep

    def test_get_published_skill_none(self, db_session: Session):
        """No publication returns None."""
        result = get_published_skill(UUID(int=0))
        assert result is None

    def test_get_published_skill_active(self, db_session: Session, system_user: User, skill_content: SkillContent):
        """Returns the ACTIVE version."""
        version = create_skill_version(system_user, skill_content)
        publish_skill_version(system_user, version.skill_identity_id, version.id)

        result = get_published_skill(version.skill_identity_id)
        assert result is not None
        assert result.id == version.id

    def test_publish_skill_version_switches_active(self, db_session: Session, system_user: User, skill_content: SkillContent):
        """Publishing v2 retires v1."""
        v1 = create_skill_version(system_user, skill_content)
        publish_skill_version(system_user, v1.skill_identity_id, v1.id)

        updated_content = skill_content.model_copy(update={"description": "Updated"})
        v2 = create_skill_version(system_user, updated_content)
        publish_skill_version(system_user, v2.skill_identity_id, v2.id)

        published = get_published_skill(v1.skill_identity_id)
        assert published.id == v2.id
        assert published.version_number == 2

        # Verify v1 is retired
        from sqlalchemy import select
        pubs = db_session.query(SkillPublication).filter(
            SkillPublication.skill_identity_id == v1.skill_identity_id
        ).all()
        active = [p for p in pubs if p.status == "ACTIVE"]
        assert len(active) == 1
        assert active[0].skill_version_id == v2.id

    def test_publish_skill_version_wrong_identity_raises(self, db_session: Session, system_user: User, skill_content: SkillContent):
        """Publishing version from different identity raises SkillNotFoundError."""
        v1 = create_skill_version(system_user, skill_content)
        other_content = skill_content.model_copy(update={"title": "Other"})
        v2 = create_skill_version(system_user, other_content)

        with pytest.raises(SkillNotFoundError):
            publish_skill_version(system_user, v1.skill_identity_id, v2.id)


# ---------------------------------------------------------------------------
# Lesson Version Tests
# ---------------------------------------------------------------------------


class TestLessonVersion:
    def test_create_lesson_version_first_time(self, db_session: Session, system_user: User, lesson_content: LessonContent):
        """First creation returns version 1."""
        version = create_lesson_version(system_user, lesson_content)
        assert version.version_number == 1
        assert version.canonical_hash is not None

    def test_create_lesson_version_idempotent(self, db_session: Session, system_user: User, lesson_content: LessonContent):
        """Second call with same content returns same version."""
        v1 = create_lesson_version(system_user, lesson_content)
        v2 = create_lesson_version(system_user, lesson_content)
        assert v1.id == v2.id

    def test_create_lesson_version_skill_hashes_propagated(self, db_session: Session, system_user: User):
        """Published skill version hashes are in skill_version_refs."""
        from app.modules.content.models import SkillIdentity, SkillPublication
        import uuid

        # Create and publish skill
        skill = SkillContent(title="Ref Skill", description="Ref", prerequisites=[], concepts=[])
        skill_version = create_skill_version(system_user, skill)
        publish_skill_version(system_user, skill_version.skill_identity_id, skill_version.id)

        # Create lesson referencing that skill
        lesson = LessonContent(
            title="Using Skill",
            description="Lesson uses skill",
            skills=["skill:ref-skill"],
            concepts=[],
        )
        version = create_lesson_version(system_user, lesson)
        assert len(version.skill_version_refs) == 1
        ref = version.skill_version_refs[0]
        assert "canonical_hash" in ref
        assert ref["canonical_hash"] == skill_version.canonical_hash

    def test_get_published_lesson(self, db_session: Session, system_user: User, lesson_content: LessonContent):
        """Returns ACTIVE lesson version."""
        version = create_lesson_version(system_user, lesson_content)
        publish_lesson_version(system_user, version.lesson_identity_id, version.id)

        result = get_published_lesson(version.lesson_identity_id)
        assert result is not None
        assert result.id == version.id

    def test_publish_lesson_version_switches(self, db_session: Session, system_user: User, lesson_content: LessonContent):
        """Publishing new version retires old."""
        v1 = create_lesson_version(system_user, lesson_content)
        publish_lesson_version(system_user, v1.lesson_identity_id, v1.id)

        updated_content = lesson_content.model_copy(update={"description": "Updated"})
        v2 = create_lesson_version(system_user, updated_content)
        publish_lesson_version(system_user, v2.lesson_identity_id, v2.id)

        published = get_published_lesson(v1.lesson_identity_id)
        assert published.id == v2.id

    def test_publish_lesson_version_wrong_identity_raises(self, db_session: Session, system_user: User, lesson_content: LessonContent):
        """Wrong identity raises LessonNotFoundError."""
        v1 = create_lesson_version(system_user, lesson_content)
        other_content = lesson_content.model_copy(update={"title": "Other"})
        v2 = create_lesson_version(system_user, other_content)

        with pytest.raises(LessonNotFoundError):
            publish_lesson_version(system_user, v1.lesson_identity_id, v2.id)


# ---------------------------------------------------------------------------
# Exercise Version Tests
# ---------------------------------------------------------------------------


class TestExerciseVersion:
    def test_create_exercise_version_first_time(self, db_session: Session, system_user: User, exercise_content: ExerciseContent):
        """First creation returns version 1 with solution_data."""
        version = create_exercise_version(system_user, exercise_content)
        assert version.version_number == 1
        assert version.canonical_hash is not None
        assert version.solution_data is not None

    def test_create_exercise_version_idempotent(self, db_session: Session, system_user: User, exercise_content: ExerciseContent):
        """Second call with same content returns same version."""
        v1 = create_exercise_version(system_user, exercise_content)
        v2 = create_exercise_version(system_user, exercise_content)
        assert v1.id == v2.id

    def test_create_exercise_version_skill_hashes_propagated(self, db_session: Session, system_user: User):
        """Skill hashes propagate to exercise."""
        from app.modules.content.models import SkillIdentity, SkillPublication

        skill = SkillContent(title="Ref Skill", description="Ref", prerequisites=[], concepts=[])
        skill_version = create_skill_version(system_user, skill)
        publish_skill_version(system_user, skill_version.skill_identity_id, skill_version.id)

        exercise = ExerciseContent(
            prompt="Test",
            type="exact_short_answer",
            correct_answer={"value": "x"},
            skills=["skill:ref-skill"],
            lesson=None,
        )
        version = create_exercise_version(system_user, exercise)
        assert len(version.skill_version_refs) == 1
        assert version.skill_version_refs[0]["canonical_hash"] == skill_version.canonical_hash

    def test_create_exercise_version_lesson_ref_propagated(self, db_session: Session, system_user: User):
        """Lesson version hash propagates to exercise."""
        from app.modules.content.models import LessonIdentity, LessonPublication, SkillIdentity, SkillPublication

        skill = SkillContent(title="Ref Skill", description="Ref", prerequisites=[], concepts=[])
        skill_version = create_skill_version(system_user, skill)
        publish_skill_version(system_user, skill_version.skill_identity_id, skill_version.id)

        lesson = LessonContent(
            title="Ref Lesson",
            description="Ref",
            skills=["skill:ref-skill"],
            concepts=[],
        )
        lesson_version = create_lesson_version(system_user, lesson)
        publish_lesson_version(system_user, lesson_version.lesson_identity_id, lesson_version.id)

        exercise = ExerciseContent(
            prompt="Test",
            type="exact_short_answer",
            correct_answer={"value": "x"},
            skills=["skill:ref-skill"],
            lesson="lesson:ref-lesson",
        )
        version = create_exercise_version(system_user, exercise)
        assert version.lesson_version_ref is not None
        assert str(version.lesson_version_ref) == str(lesson_version.id)
        assert "lesson_version" in version.dependency_hashes

    def test_get_published_exercise(self, db_session: Session, system_user: User, exercise_content: ExerciseContent):
        """Returns ACTIVE exercise version."""
        version = create_exercise_version(system_user, exercise_content)
        publish_exercise_version(system_user, version.exercise_identity_id, version.id)

        result = get_published_exercise(version.exercise_identity_id)
        assert result is not None
        assert result.id == version.id

    def test_publish_exercise_version_switches(self, db_session: Session, system_user: User, exercise_content: ExerciseContent):
        """Publishing new version retires old."""
        v1 = create_exercise_version(system_user, exercise_content)
        publish_exercise_version(system_user, v1.exercise_identity_id, v1.id)

        updated_content = exercise_content.model_copy(update={"prompt": "Updated"})
        v2 = create_exercise_version(system_user, updated_content)
        publish_exercise_version(system_user, v2.exercise_identity_id, v2.id)

        published = get_published_exercise(v1.exercise_identity_id)
        assert published.id == v2.id

    def test_publish_exercise_version_wrong_identity_raises(self, db_session: Session, system_user: User, exercise_content: ExerciseContent):
        """Wrong identity raises ExerciseNotFoundError."""
        v1 = create_exercise_version(system_user, exercise_content)
        other_content = exercise_content.model_copy(update={"prompt": "Other"})
        v2 = create_exercise_version(system_user, other_content)

        with pytest.raises(ExerciseNotFoundError):
            publish_exercise_version(system_user, v1.exercise_identity_id, v2.id)


# ---------------------------------------------------------------------------
# Evidence Tests
# ---------------------------------------------------------------------------


class TestEvidence:
    def test_create_evidence(self, db_session: Session, system_user: User, exercise_content: ExerciseContent):
        """Evidence record created with exact version reference."""
        version = create_exercise_version(system_user, exercise_content)
        publish_exercise_version(system_user, version.exercise_identity_id, version.id)

        evidence = create_evidence(
            user=system_user,
            exercise_identity_id=version.exercise_identity_id,
            exercise_version_id=version.id,
            submission_data={"answer": "4"},
            evaluation_result={"correct": True, "score": 1.0},
        )

        assert evidence.user_id == system_user.id
        assert evidence.exercise_identity_id == version.exercise_identity_id
        assert evidence.exercise_version_id == version.id
        assert evidence.submission_data["answer"] == "4"

    def test_create_evidence_wrong_version_raises(self, db_session: Session, system_user: User, exercise_content: ExerciseContent):
        """Version not matching identity raises ExerciseNotFoundError."""
        v1 = create_exercise_version(system_user, exercise_content)
        other_content = exercise_content.model_copy(update={"prompt": "Other"})
        v2 = create_exercise_version(system_user, other_content)

        with pytest.raises(ExerciseNotFoundError):
            create_evidence(
                user=system_user,
                exercise_identity_id=v1.exercise_identity_id,
                exercise_version_id=v2.id,
                submission_data={},
                evaluation_result={},
            )

    def test_get_user_evidence(self, db_session: Session, system_user: User, exercise_content: ExerciseContent):
        """Returns user's evidence records."""
        version = create_exercise_version(system_user, exercise_content)
        publish_exercise_version(system_user, version.exercise_identity_id, version.id)

        create_evidence(
            user=system_user,
            exercise_identity_id=version.exercise_identity_id,
            exercise_version_id=version.id,
            submission_data={"answer": "4"},
            evaluation_result={"correct": True},
        )

        records = get_user_evidence(system_user)
        assert len(records) == 1
        assert records[0].exercise_identity_id == version.exercise_identity_id

    def test_get_user_evidence_filtered(self, db_session: Session, system_user: User, exercise_content: ExerciseContent):
        """Can filter evidence by exercise identity."""
        version = create_exercise_version(system_user, exercise_content)
        publish_exercise_version(system_user, version.exercise_identity_id, version.id)

        create_evidence(
            user=system_user,
            exercise_identity_id=version.exercise_identity_id,
            exercise_version_id=version.id,
            submission_data={},
            evaluation_result={},
        )

        # Create another exercise
        other = ExerciseContent(prompt="Other", type="exact_short_answer", correct_answer={"value": "x"})
        other_version = create_exercise_version(system_user, other)
        publish_exercise_version(system_user, other_version.exercise_identity_id, other_version.id)
        create_evidence(
            user=system_user,
            exercise_identity_id=other_version.exercise_identity_id,
            exercise_version_id=other_version.id,
            submission_data={},
            evaluation_result={},
        )

        filtered = get_user_evidence(system_user, exercise_identity_id=version.exercise_identity_id)
        assert len(filtered) == 1
        assert filtered[0].exercise_identity_id == version.exercise_identity_id

    def test_get_evidence_by_version(self, db_session: Session, system_user: User, exercise_content: ExerciseContent):
        """Returns evidence for specific version."""
        version = create_exercise_version(system_user, exercise_content)
        publish_exercise_version(system_user, version.exercise_identity_id, version.id)

        create_evidence(
            user=system_user,
            exercise_identity_id=version.exercise_identity_id,
            exercise_version_id=version.id,
            submission_data={"answer": "4"},
            evaluation_result={"correct": True},
        )

        evidence = get_evidence_by_version(system_user, version.id)
        assert evidence is not None
        assert evidence.exercise_version_id == version.id

    def test_get_evidence_by_version_none(self, db_session: Session, system_user: User, exercise_content: ExerciseContent):
        """Returns None if no evidence for that version."""
        version = create_exercise_version(system_user, exercise_content)
        result = get_evidence_by_version(system_user, version.id)
        assert result is None


# ---------------------------------------------------------------------------
# Solution Data Security Tests
# ---------------------------------------------------------------------------

class TestSolutionDataSecurity:
    """Regression tests proving solution data is never exposed via API responses."""

    def test_exercise_version_response_excludes_solution_data(self, db_session: Session, system_user: User, exercise_content: ExerciseContent):
        """ExerciseVersionResponse schema must NOT serialize solution_data."""
        from app.modules.content.schemas import ExerciseVersionResponse

        version = create_exercise_version(system_user, exercise_content)
        publish_exercise_version(system_user, version.exercise_identity_id, version.id)

        response = ExerciseVersionResponse.model_validate(version)
        serialized = response.model_dump(mode="json")

        assert "solution_data" not in serialized, (
            "CRITICAL: ExerciseVersionResponse leaked solution_data in API response"
        )
        assert "correct_answer" not in serialized, (
            "CRITICAL: ExerciseVersionResponse leaked correct_answer in API response"
        )
        # Public fields must still be present
        assert "content_json" in serialized
        assert "canonical_hash" in serialized

    def test_get_published_exercise_does_not_expose_solution_data(self, db_session: Session, system_user: User, exercise_content: ExerciseContent):
        """get_published_exercise returns ExerciseVersion whose solution_data is server-only."""
        version = create_exercise_version(system_user, exercise_content)
        publish_exercise_version(system_user, version.exercise_identity_id, version.id)

        published = get_published_exercise(version.exercise_identity_id, session=db_session)
        assert published is not None
        assert published.id == version.id

        # The version object has solution_data internally (server-side)
        assert published.solution_data is not None
        assert "correct_answer" in published.solution_data

        # But content_json must NOT contain correct_answer
        assert "correct_answer" not in published.content_json, (
            "content_json must not duplicate correct_answer — use solution_data instead"
        )

    def test_router_evaluates_from_solution_data_not_content_json(self, db_session: Session, system_user: User, exercise_content: ExerciseContent):
        """The submit endpoint must read evaluation params from solution_data, not content_json."""
        from app.modules.content.evaluator import evaluate_exercise

        version = create_exercise_version(system_user, exercise_content)
        publish_exercise_version(system_user, version.exercise_identity_id, version.id)

        # Simulate what the router now does: read from solution_data
        solution_data = version.solution_data or {}
        correct_answer = solution_data.get("correct_answer")
        normalization = solution_data.get("normalization", "trim_case_unicode")

        assert correct_answer is not None, "solution_data must contain correct_answer"

        # Verify content_json does NOT contain correct_answer
        assert "correct_answer" not in version.content_json, (
            "content_json must not contain correct_answer — server-only data lives in solution_data"
        )

        # Verify evaluation still works with server-side data
        result = evaluate_exercise(
            exercise_type=version.content_json.get("type"),
            user_answer={"value": "4"},
            correct_answer=correct_answer,
            normalization=normalization,
        )
        assert result.correct is True

    def test_solution_data_not_in_public_api_envelope(self, db_session: Session, system_user: User, exercise_content: ExerciseContent):
        """Regression: solution_data must not appear in any public API response schema."""
        from app.modules.content.schemas import (
            ExerciseSubmitResponse,
            ExerciseVersionResponse,
        )

        version = create_exercise_version(system_user, exercise_content)
        publish_exercise_version(system_user, version.exercise_identity_id, version.id)

        # Validate all public schemas against the version
        version_resp = ExerciseVersionResponse.model_validate(version)
        version_dump = version_resp.model_dump(mode="json")
        assert "solution_data" not in version_dump
        assert "correct_answer" not in version_dump

        # Submit response must not expose solution data
        submit_resp = ExerciseSubmitResponse(
            correct=True,
            score=1.0,
            evaluation={"type": "exact_short_answer", "matched": True},
            evidence_id=version.id,
        )
        submit_dump = submit_resp.model_dump(mode="json")
        assert "solution_data" not in submit_dump
        assert "correct_answer" not in submit_dump