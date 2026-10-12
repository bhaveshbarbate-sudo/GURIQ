"""Tests for Phase 4B Stage 2: Core Selector.

This module tests the mission selector logic including:
- Prerequisite graph validation and cycle detection
- Evidence-backed skill calculation
- Proficiency-driven target-skill selection
- Deterministic exercise version selection
- Difficulty fallback
- Controlled no-target and no-exercise results
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Dict, Set
from uuid import UUID

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.modules.content.models import (
    Evidence,
    ExerciseIdentity,
    ExerciseSkill,
    ExerciseVersion,
    SkillIdentity,
    SkillPrerequisite,
    SkillVersion,
)
from app.modules.missions.selector import (
    ExerciseResult,
    SelectionResult,
    TargetSkillResult,
    _compute_proficiency,
    _difficulty_fallback_order,
    _evidence_matched_expr,
    _get_evidence_backed_skills,
    _get_prerequisite_eligible_skills,
    _has_cycle,
    select_exercise,
    select_next,
    select_target_skill,
)
from app.modules.users.models import User


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def system_user(db_session: Session) -> User:
    """Create a system user for seeding operations (idempotent)."""
    from app.core.security import get_password_hash

    existing = db_session.query(User).filter(User.email == "system@seed.test").first()
    if existing:
        return existing

    user = User(
        email="system@seed.test",
        password_hash=get_password_hash("test"),
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def seeded_db(db_session: Session, system_user: User) -> Dict[str, any]:
    """Seed the database with canonical content."""
    from app.modules.content.seed.structure import seed_structure
    return seed_structure(db_session)


# ---------------------------------------------------------------------------
# Helper: create minimal test data
# ---------------------------------------------------------------------------

def _create_skill(session: Session, canonical_key: str, prerequisites: list[str] | None = None) -> UUID:
    """Create a skill identity, version, and publication."""
    skill_id = uuid.uuid5(uuid.NAMESPACE_DNS, f"guriq.content.{canonical_key}")

    # Create identity
    identity = SkillIdentity(id=skill_id, canonical_key=canonical_key, slug=canonical_key.split(":")[-1])
    session.add(identity)
    session.flush()

    # Create version
    version = SkillVersion(
        id=uuid.uuid5(uuid.NAMESPACE_DNS, f"guriq.content.{canonical_key}:v1"),
        skill_identity_id=skill_id,
        version_number=1,
        canonical_hash="testhash",
        content_json={"title": canonical_key, "prerequisites": prerequisites or []},
        dependency_hashes={},
    )
    session.add(version)

    # Create publication
    from app.modules.content.models import SkillPublication
    pub = SkillPublication(
        id=uuid.uuid4(),
        skill_identity_id=skill_id,
        skill_version_id=version.id,
        status="ACTIVE",
    )
    session.add(pub)
    session.flush()

    # Create prerequisites
    if prerequisites:
        for prereq_key in prerequisites:
            prereq_id = uuid.uuid5(uuid.NAMESPACE_DNS, f"guriq.content.{prereq_key}")
            session.add(SkillPrerequisite(
                skill_identity_id=skill_id,
                prerequisite_identity_id=prereq_id,
            ))

    session.commit()
    return skill_id


def _create_exercise(session: Session, canonical_key: str, skill_id: UUID, difficulty: str,
                     lesson_ref: bool = False) -> tuple[UUID, UUID]:
    """Create an exercise identity, version, publication, and skill link."""
    from app.modules.content.models import ExercisePublication

    exercise_id = uuid.uuid5(uuid.NAMESPACE_DNS, f"guriq.content.{canonical_key}")

    # Create identity
    identity = ExerciseIdentity(
        id=exercise_id,
        canonical_key=canonical_key,
        slug=canonical_key.split(":")[-1],
        exercise_type="exact_short_answer",
    )
    session.add(identity)
    session.flush()

    # Create version
    version_id = uuid.uuid5(uuid.NAMESPACE_DNS, f"guriq.content.{canonical_key}:v1")
    version = ExerciseVersion(
        id=version_id,
        exercise_identity_id=exercise_id,
        version_number=1,
        canonical_hash="exhash",
        content_json={"prompt": "Test prompt", "type": "exact_short_answer"},
        solution_data={"correct_answer": {"value": "test"}},
        skill_version_refs=[],
        lesson_version_ref=uuid.uuid4() if lesson_ref else None,
        dependency_hashes={},
        difficulty=difficulty,
        difficulty_explicitly_set=True,
        difficulty_set_at=datetime.utcnow(),
    )
    session.add(version)

    # Create publication
    pub = ExercisePublication(
        id=uuid.uuid4(),
        exercise_identity_id=exercise_id,
        exercise_version_id=version_id,
        status="ACTIVE",
    )
    session.add(pub)

    # Create skill link
    session.add(ExerciseSkill(
        exercise_identity_id=exercise_id,
        skill_identity_id=skill_id,
    ))

    session.commit()
    return exercise_id, version_id


def _create_evidence(session: Session, user: User, exercise_identity_id: UUID, exercise_version_id: UUID, matched: bool):
    """Create evidence for a user's exercise submission."""
    evidence = Evidence(
        id=uuid.uuid4(),
        user_id=user.id,
        exercise_identity_id=exercise_identity_id,
        exercise_version_id=exercise_version_id,
        submission_data={"answer": "test"},
        evaluation_result={"matched": matched},
    )
    session.add(evidence)
    session.commit()


# ---------------------------------------------------------------------------
# Proficiency helpers
# ---------------------------------------------------------------------------

class TestProficiencyHelpers:
    def test_compute_proficiency_below_threshold(self):
        """Fewer than 3 attempts -> None."""
        assert _compute_proficiency(2, 2) is None
        assert _compute_proficiency(0, 0) is None
        assert _compute_proficiency(1, 0) is None

    def test_compute_proficiency_at_threshold(self):
        """Exactly 3 attempts -> computed value."""
        result = _compute_proficiency(3, 2)
        assert result is not None
        assert result == 2 / 3

    def test_compute_proficiency_perfect(self):
        """Perfect score."""
        result = _compute_proficiency(10, 10)
        assert result == 1.0

    def test_compute_proficiency_zero(self):
        """Zero correct."""
        result = _compute_proficiency(5, 0)
        assert result == 0.0

    def test_difficulty_fallback_beginner(self):
        """Beginner fallback order."""
        assert _difficulty_fallback_order("beginner") == ["beginner", "intermediate", "advanced"]

    def test_difficulty_fallback_intermediate(self):
        """Intermediate fallback order."""
        assert _difficulty_fallback_order("intermediate") == ["intermediate", "beginner", "advanced"]

    def test_difficulty_fallback_advanced(self):
        """Advanced fallback order."""
        assert _difficulty_fallback_order("advanced") == ["advanced", "intermediate", "beginner"]


# ---------------------------------------------------------------------------
# Cycle detection
# ---------------------------------------------------------------------------

class TestCycleDetection:
    def test_no_cycle_single_node(self):
        """Single node with no prerequisites has no cycle."""
        assert _has_cycle({uuid.uuid4()}, {}) is False

    def test_no_cycle_linear(self):
        """Linear chain A->B->C has no cycle."""
        a, b, c = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        prereq_map = {a: {b}, b: {c}}
        assert _has_cycle({a, b, c}, prereq_map) is False

    def test_cycle_two_nodes(self):
        """A->B and B->A is a cycle."""
        a, b = uuid.uuid4(), uuid.uuid4()
        prereq_map = {a: {b}, b: {a}}
        assert _has_cycle({a, b}, prereq_map) is True

    def test_cycle_three_nodes(self):
        """A->B->C->A is a cycle."""
        a, b, c = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        prereq_map = {a: {b}, b: {c}, c: {a}}
        assert _has_cycle({a, b, c}, prereq_map) is True

    def test_cycle_with_external_node(self):
        """External node not in set should not cause false positive."""
        a, b, c = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        prereq_map = {a: {b}, b: {c}, c: {a}}
        # Only check a and b
        assert _has_cycle({a, b}, prereq_map) is False


# ---------------------------------------------------------------------------
# Evidence-backed skills
# ---------------------------------------------------------------------------

class TestEvidenceBackedSkills:
    def test_no_evidence(self, db_session: Session, system_user: User):
        """No evidence -> empty dict."""
        result = _get_evidence_backed_skills(db_session, system_user.id)
        assert result == {}

    def test_evidence_with_match(self, db_session: Session, system_user: User):
        """Evidence with matched=true should be counted."""
        skill_id = _create_skill(db_session, "skill:test1")
        exercise_id, version_id = _create_exercise(db_session, "exercise:test1", skill_id, "beginner")
        _create_evidence(db_session, system_user, exercise_id, version_id, matched=True)

        result = _get_evidence_backed_skills(db_session, system_user.id)
        assert skill_id in result
        assert result[skill_id][0] == 1  # attempt_count

    def test_evidence_without_match(self, db_session: Session, system_user: User):
        """Evidence with matched=false should NOT be counted."""
        skill_id = _create_skill(db_session, "skill:test2")
        exercise_id, version_id = _create_exercise(db_session, "exercise:test2", skill_id, "beginner")
        _create_evidence(db_session, system_user, exercise_id, version_id, matched=False)

        result = _get_evidence_backed_skills(db_session, system_user.id)
        assert skill_id not in result  # not evidence-backed

    def test_mixed_evidence(self, db_session: Session, system_user: User):
        """Mixed evidence -> only matches counted."""
        skill_id = _create_skill(db_session, "skill:test3")
        exercise_id, version_id = _create_exercise(db_session, "exercise:test3", skill_id, "beginner")
        _create_evidence(db_session, system_user, exercise_id, version_id, matched=True)
        _create_evidence(db_session, system_user, exercise_id, version_id, matched=False)
        _create_evidence(db_session, system_user, exercise_id, version_id, matched=True)

        result = _get_evidence_backed_skills(db_session, system_user.id)
        assert skill_id in result
        assert result[skill_id][0] == 3  # attempt_count
        assert result[skill_id][1] == 2  # correct_count

    def test_cross_user_isolation(self, db_session: Session, system_user: User):
        """Evidence from another user should not count."""
        from app.modules.users.models import User
        from app.core.security import get_password_hash

        other_user = User(
            email="other@test.com",
            password_hash=get_password_hash("other"),
        )
        db_session.add(other_user)
        db_session.commit()
        db_session.refresh(other_user)

        skill_id = _create_skill(db_session, "skill:test4")
        exercise_id, version_id = _create_exercise(db_session, "exercise:test4", skill_id, "beginner")
        _create_evidence(db_session, other_user, exercise_id, version_id, matched=True)

        result = _get_evidence_backed_skills(db_session, system_user.id)
        assert result == {}


# ---------------------------------------------------------------------------
# Prerequisite-eligible skills
# ---------------------------------------------------------------------------

class TestPrerequisiteEligibleSkills:
    def test_root_skill_eligible(self, db_session: Session, system_user: User):
        """Root skill with no prerequisites is eligible."""
        skill_id = _create_skill(db_session, "skill:root1")

        evidence_backed = {}
        result = _get_prerequisite_eligible_skills(db_session, system_user.id, evidence_backed)

        assert len(result) == 1
        assert result[0][0] == skill_id

    def test_prerequisite_not_satisfied(self, db_session: Session, system_user: User):
        """Skill with unsatisfied prerequisite is NOT eligible; prerequisite (root) IS eligible."""
        prereq_id = _create_skill(db_session, "skill:prereq1")
        skill_id = _create_skill(db_session, "skill:child1", prerequisites=["skill:prereq1"])

        evidence_backed = {}
        result = _get_prerequisite_eligible_skills(db_session, system_user.id, evidence_backed)

        # Prerequisite is a root skill -> eligible. Child requires prereq -> NOT eligible.
        assert len(result) == 1
        assert result[0][0] == prereq_id

    def test_all_prerequisites_satisfied(self, db_session: Session, system_user: User):
        """Skill with all prerequisites satisfied is eligible; prerequisite (root) also eligible."""
        prereq_id = _create_skill(db_session, "skill:prereq2")
        skill_id = _create_skill(db_session, "skill:child2", prerequisites=["skill:prereq2"])

        # Create evidence-backed skill
        exercise_id, version_id = _create_exercise(db_session, "exercise:prereq2", prereq_id, "beginner")
        _create_evidence(db_session, system_user, exercise_id, version_id, matched=True)

        evidence_backed = _get_evidence_backed_skills(db_session, system_user.id)
        result = _get_prerequisite_eligible_skills(db_session, system_user.id, evidence_backed)

        # Both prerequisite (root) and child (now satisfied) are eligible
        assert len(result) == 2
        skill_ids = {r[0] for r in result}
        assert prereq_id in skill_ids
        assert skill_id in skill_ids

    def test_multiple_prerequisites_all_required(self, db_session: Session, system_user: User):
        """Multiple prerequisites: all must be satisfied."""
        prereq1_id = _create_skill(db_session, "skill:prereq_a")
        prereq2_id = _create_skill(db_session, "skill:prereq_b")
        skill_id = _create_skill(db_session, "skill:child_ab", prerequisites=["skill:prereq_a", "skill:prereq_b"])

        # Only satisfy one prerequisite
        exercise_id1, version_id1 = _create_exercise(db_session, "exercise:prereq_a", prereq1_id, "beginner")
        _create_evidence(db_session, system_user, exercise_id1, version_id1, matched=True)

        evidence_backed = _get_evidence_backed_skills(db_session, system_user.id)
        result = _get_prerequisite_eligible_skills(db_session, system_user.id, evidence_backed)

        # Both prerequisites (roots) are eligible; child needs BOTH -> not eligible
        assert len(result) == 2
        skill_ids = {r[0] for r in result}
        assert prereq1_id in skill_ids
        assert prereq2_id in skill_ids
        assert skill_id not in skill_ids

    def test_cycle_detected(self, db_session: Session, system_user: User):
        """Cycle in prerequisites should return empty."""
        a_id = _create_skill(db_session, "skill:a")
        b_id = _create_skill(db_session, "skill:b")

        # Create cycle: a needs b, b needs a
        from app.modules.content.models import SkillPrerequisite
        db_session.add(SkillPrerequisite(skill_identity_id=a_id, prerequisite_identity_id=b_id))
        db_session.add(SkillPrerequisite(skill_identity_id=b_id, prerequisite_identity_id=a_id))
        db_session.commit()

        evidence_backed = {}
        result = _get_prerequisite_eligible_skills(db_session, system_user.id, evidence_backed)

        assert result == []

    def test_unpublished_skill_excluded(self, db_session: Session, system_user: User):
        """Unpublished skill should not be returned."""
        skill_id = _create_skill(db_session, "skill:unpub1")

        # Retire the publication
        from app.modules.content.models import SkillPublication
        pub = db_session.query(SkillPublication).filter(
            SkillPublication.skill_identity_id == skill_id
        ).first()
        pub.status = "RETIRED"
        db_session.commit()

        evidence_backed = {}
        result = _get_prerequisite_eligible_skills(db_session, system_user.id, evidence_backed)

        assert len(result) == 0


# ---------------------------------------------------------------------------
# Target skill selection
# ---------------------------------------------------------------------------

class TestTargetSkillSelection:
    def test_no_skills(self, db_session: Session, system_user: User):
        """No skills -> no target."""
        result = select_target_skill(system_user, db_session)
        assert result.is_no_target
        assert result.reason is not None

    def test_root_skill_unknown_proficiency(self, db_session: Session, system_user: User):
        """Root skill with no evidence -> selected (unknown proficiency)."""
        skill_id = _create_skill(db_session, "skill:unknown1")

        result = select_target_skill(system_user, db_session)

        assert not result.is_no_target
        assert result.skill_identity_id == skill_id

    def test_known_proficiency_selected(self, db_session: Session, system_user: User):
        """Skill with known proficiency < 0.75 -> selected."""
        skill_id = _create_skill(db_session, "skill:known1")

        # Create 4 attempts, 2 correct -> proficiency = 0.5
        exercise_id, version_id = _create_exercise(db_session, "exercise:known1", skill_id, "beginner")
        for _ in range(4):
            _create_evidence(db_session, system_user, exercise_id, version_id, matched=True)
        for _ in range(4):
            _create_evidence(db_session, system_user, exercise_id, version_id, matched=False)

        result = select_target_skill(system_user, db_session)

        assert not result.is_no_target
        assert result.skill_identity_id == skill_id

    def test_mastered_skill_skipped(self, db_session: Session, system_user: User):
        """Skill with proficiency >= 0.75 -> skipped."""
        skill_id = _create_skill(db_session, "skill:master1")

        # Create 10 attempts, 9 correct -> proficiency = 0.9
        exercise_id, version_id = _create_exercise(db_session, "exercise:master1", skill_id, "beginner")
        for _ in range(9):
            _create_evidence(db_session, system_user, exercise_id, version_id, matched=True)
        for _ in range(1):
            _create_evidence(db_session, system_user, exercise_id, version_id, matched=False)

        result = select_target_skill(system_user, db_session)

        assert result.is_no_target

    def test_unknown_preferred_over_known(self, db_session: Session, system_user: User):
        """Unknown proficiency preferred over known proficiency."""
        skill1_id = _create_skill(db_session, "skill:unknown_pref")
        skill2_id = _create_skill(db_session, "skill:known_pref")

        # Create evidence for skill2 (known)
        exercise_id2, version_id2 = _create_exercise(db_session, "exercise:known_pref", skill2_id, "beginner")
        for _ in range(3):
            _create_evidence(db_session, system_user, exercise_id2, version_id2, matched=True)

        result = select_target_skill(system_user, db_session)

        # Should prefer unknown (skill1)
        assert result.skill_identity_id == skill1_id

    def test_lowest_proficiency_selected(self, db_session: Session, system_user: User):
        """Lowest proficiency selected among known skills."""
        skill1_id = _create_skill(db_session, "skill:low1")
        skill2_id = _create_skill(db_session, "skill:low2")

        # skill1: 2/4 = 0.5
        exercise_id1, version_id1 = _create_exercise(db_session, "exercise:low1", skill1_id, "beginner")
        for _ in range(2):
            _create_evidence(db_session, system_user, exercise_id1, version_id1, matched=True)
        for _ in range(2):
            _create_evidence(db_session, system_user, exercise_id1, version_id1, matched=False)

        # skill2: 3/4 = 0.75
        exercise_id2, version_id2 = _create_exercise(db_session, "exercise:low2", skill2_id, "beginner")
        for _ in range(3):
            _create_evidence(db_session, system_user, exercise_id2, version_id2, matched=True)
        for _ in range(1):
            _create_evidence(db_session, system_user, exercise_id2, version_id2, matched=False)

        result = select_target_skill(system_user, db_session)

        # skill1 has lower proficiency (0.5 < 0.75)
        assert result.skill_identity_id == skill1_id


# ---------------------------------------------------------------------------
# Exercise selection
# ---------------------------------------------------------------------------

class TestExerciseSelection:
    def test_no_exercises(self, db_session: Session, system_user: User):
        """No exercises for skill -> no exercise."""
        skill_id = _create_skill(db_session, "skill:noex1")

        result = select_exercise(system_user, skill_id, db_session)

        assert result.is_no_exercise

    def test_single_exercise_selected(self, db_session: Session, system_user: User):
        """Single exercise -> selected."""
        skill_id = _create_skill(db_session, "skill:singleex1")
        exercise_id, version_id = _create_exercise(db_session, "exercise:singleex1", skill_id, "beginner")

        result = select_exercise(system_user, skill_id, db_session)

        assert not result.is_no_exercise
        assert result.exercise_version_id == version_id
        assert result.difficulty == "beginner"

    def test_difficulty_fallback(self, db_session: Session, system_user: User):
        """Fallback to next difficulty when primary not available."""
        skill_id = _create_skill(db_session, "skill:fallback1")

        # Create intermediate exercise (no beginner)
        exercise_id, version_id = _create_exercise(db_session, "exercise:fallback_int", skill_id, "intermediate")

        result = select_exercise(system_user, skill_id, db_session, target_difficulty="beginner")

        assert not result.is_no_exercise
        assert result.difficulty == "intermediate"

    def test_completed_exercise_prefers_alternative(self, db_session: Session, system_user: User):
        """Completed exercise should be deprioritized when alternatives exist."""
        skill_id = _create_skill(db_session, "skill:comp_pref1")

        # Create two exercises
        exercise_id1, version_id1 = _create_exercise(db_session, "exercise:comp1", skill_id, "beginner")
        exercise_id2, version_id2 = _create_exercise(db_session, "exercise:comp2", skill_id, "beginner")

        # Mark first as completed
        _create_evidence(db_session, system_user, exercise_id1, version_id1, matched=True)

        result = select_exercise(system_user, skill_id, db_session)

        # Should prefer uncompleted (version_id2)
        assert result.exercise_version_id == version_id2

    def test_only_completed_available(self, db_session: Session, system_user: User):
        """When only completed exercise exists, it should still be selected."""
        skill_id = _create_skill(db_session, "skill:only_comp1")

        exercise_id, version_id = _create_exercise(db_session, "exercise:only_comp1", skill_id, "beginner")
        _create_evidence(db_session, system_user, exercise_id, version_id, matched=True)

        result = select_exercise(system_user, skill_id, db_session)

        assert not result.is_no_exercise
        assert result.exercise_version_id == version_id

    def test_legacy_version_excluded(self, db_session: Session, system_user: User):
        """Legacy version (difficulty_explicitly_set=false) should be excluded."""
        from app.modules.content.models import ExercisePublication

        skill_id = _create_skill(db_session, "skill:legacy1")
        exercise_id = uuid.uuid5(uuid.NAMESPACE_DNS, "guriq.content.exercise:legacy1")

        # Create legacy version
        legacy_version = ExerciseVersion(
            id=uuid.uuid4(),
            exercise_identity_id=exercise_id,
            version_number=1,
            canonical_hash="legacy",
            content_json={"prompt": "old", "type": "exact_short_answer"},
            solution_data={"correct_answer": {"value": "x"}},
            skill_version_refs=[],
            lesson_version_ref=None,
            dependency_hashes={},
            difficulty="beginner",
            difficulty_explicitly_set=False,  # legacy
            difficulty_set_at=None,
        )
        db_session.add(legacy_version)

        # Create publication
        pub = ExercisePublication(
            id=uuid.uuid4(),
            exercise_identity_id=exercise_id,
            exercise_version_id=legacy_version.id,
            status="ACTIVE",
        )
        db_session.add(pub)

        # Create skill link
        db_session.add(ExerciseSkill(
            exercise_identity_id=exercise_id,
            skill_identity_id=skill_id,
        ))
        db_session.commit()

        result = select_exercise(system_user, skill_id, db_session)

        # Legacy version should be excluded
        assert result.is_no_exercise


# ---------------------------------------------------------------------------
# Full selection (select_next)
# ---------------------------------------------------------------------------

class TestFullSelection:
    def test_complete_flow(self, db_session: Session, system_user: User, seeded_db: Dict[str, any]):
        """Complete selection flow with seeded data."""
        result = select_next(system_user, db_session)

        # Should have a target skill
        assert not result.target_skill.is_no_target
        assert result.target_skill.skill_identity_id is not None

        # Should have an exercise (or at least attempt)
        assert result.exercise is not None

    def test_no_target_no_exercise(self, db_session: Session, system_user: User):
        """No skills at all -> no target, no exercise."""
        result = select_next(system_user, db_session)

        assert result.target_skill.is_no_target
        assert result.exercise.is_no_exercise


# ---------------------------------------------------------------------------
# SQLite JSON boolean compatibility
# ---------------------------------------------------------------------------

class TestSQLiteJSONCompatibility:
    def test_matched_expression_true(self, db_session: Session):
        """_evidence_matched_expr should work on SQLite."""
        from sqlalchemy import and_

        # Insert test data
        db_session.execute(text(
            "INSERT INTO evidence (id, user_id, exercise_identity_id, exercise_version_id, "
            "submission_data, evaluation_result, created_at) "
            "VALUES (:id, :uid, :eid, :vid, :sd, :er, :ts)"
        ), {
            "id": str(uuid.uuid4()),
            "uid": 1,
            "eid": str(uuid.uuid4()),
            "vid": str(uuid.uuid4()),
            "sd": "{}",
            "er": '{"matched": true}',
            "ts": "2026-01-01T00:00:00",
        })

        expr = _evidence_matched_expr()
        result = db_session.execute(
            select(Evidence).where(expr == True)
        ).first()

        assert result is not None

    def test_matched_expression_false(self, db_session: Session):
        """_evidence_matched_expr should filter out false values."""
        db_session.execute(text(
            "INSERT INTO evidence (id, user_id, exercise_identity_id, exercise_version_id, "
            "submission_data, evaluation_result, created_at) "
            "VALUES (:id, :uid, :eid, :vid, :sd, :er, :ts)"
        ), {
            "id": str(uuid.uuid4()),
            "uid": 1,
            "eid": str(uuid.uuid4()),
            "vid": str(uuid.uuid4()),
            "sd": "{}",
            "er": '{"matched": false}',
            "ts": "2026-01-01T00:00:00",
        })

        expr = _evidence_matched_expr()
        result = db_session.execute(
            select(Evidence).where(expr == True)
        ).first()

        # Should not match false
        assert result is None
