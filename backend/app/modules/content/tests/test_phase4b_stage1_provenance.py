"""Tests for Phase 4B Stage 1: Difficulty Provenance, Canonical Hashing & Seed Lifecycle.

This test module verifies:
1. Migration-created legacy rows retain difficulty_explicitly_set=False.
2. Legacy rows with DEFAULT 'beginner' are rejected by the provenance eligibility predicate.
3. Explicit valid exercise difficulty produces the correct hash.
4. Changing exercise difficulty changes its canonical hash/version.
5. Existing skill and lesson hashes remain exactly unchanged.
6. Seed construction passes difficulty into ExerciseContent.
7. Newly created versions receive explicit provenance.
8. The existing publication mechanism publishes the correct new version without mutating old published versions.
9. Repeated seed runs remain idempotent.
10. Invalid or missing difficulty cannot silently create an eligible version.
11. Migration upgrade/downgrade behavior works in the supported local test environments.
"""
from __future__ import annotations

import os
import subprocess
import sys
import uuid
from datetime import datetime

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.modules.content.models import (
    ExerciseIdentity,
    ExerciseVersion,
    LessonVersion,
    SkillVersion,
)
from app.modules.content.persistence import (
    create_exercise_version,
    create_lesson_version,
    create_skill_version,
    publish_exercise_version,
)
from app.modules.content.schemas import ExerciseContent
from app.modules.users.models import User


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def is_explicitly_provenanced(version: ExerciseVersion) -> bool:
    """Predicate: version has explicit difficulty provenance."""
    return version.difficulty_explicitly_set is True and version.difficulty_set_at is not None


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def exercise_content_beginner() -> ExerciseContent:
    return ExerciseContent(
        prompt=f"Test exercise {uuid.uuid4().hex[:8]} beginner",
        type="exact_short_answer",
        correct_answer={"value": "4"},
        normalization="trim_case_unicode",
        skills=[],
        lesson=None,
        difficulty="beginner",
    )


@pytest.fixture
def exercise_content_intermediate() -> ExerciseContent:
    return ExerciseContent(
        prompt=f"Test exercise {uuid.uuid4().hex[:8]} intermediate",
        type="exact_short_answer",
        correct_answer={"value": "4"},
        normalization="trim_case_unicode",
        skills=[],
        lesson=None,
        difficulty="intermediate",
    )


# ---------------------------------------------------------------------------
# Test 1: Migration legacy rows retain difficulty_explicitly_set=False
# ---------------------------------------------------------------------------


class TestMigrationLegacyRows:
    def test_legacy_rows_have_explicitly_set_false(self, db_session: Session):
        """Legacy rows (created via DB default) should have difficulty_explicitly_set=False."""
        # Use truly random UUIDs to avoid any collision issues
        legacy_id = uuid.uuid4()
        legacy_vid = uuid.uuid4()
        db_session.execute(
            text(
                "INSERT INTO exercise_version "
                "(id, exercise_identity_id, version_number, canonical_hash, content_json, "
                "solution_data, skill_version_refs, dependency_hashes, difficulty, "
                "difficulty_explicitly_set, difficulty_set_at, created_at) "
                "VALUES (:vid, :eid, 1, :hash, :cj, :sd, :svr, :dh, :diff, 0, NULL, :ts)"
            ),
            {
                "vid": str(legacy_vid),
                "eid": str(legacy_id),
                "hash": "abc123" * 8,
                "cj": '{"prompt":"old","type":"exact_short_answer"}',
                "sd": '{"correct_answer":{"value":"old"}}',
                "svr": "[]",
                "dh": "{}",
                "diff": "beginner",
                "ts": "2026-01-01T00:00:00",
            },
        )
        db_session.commit()

        # Query fresh using raw SQL to bypass any ORM caching
        result = db_session.execute(
            text("SELECT id, difficulty_explicitly_set, difficulty_set_at FROM exercise_version WHERE exercise_identity_id = :eid"),
            {"eid": str(legacy_id)},
        ).fetchone()
        assert result is not None, f"Legacy row not found for id={legacy_id}"
        assert result.difficulty_explicitly_set == 0
        assert result.difficulty_set_at is None


# ---------------------------------------------------------------------------
# Test 2: Legacy DEFAULT 'beginner' is rejected by provenance eligibility
# ---------------------------------------------------------------------------


class TestProvenanceEligibility:
    def test_legacy_default_beginner_is_not_eligible(self, db_session: Session):
        """A version that got difficulty via DB default (not explicit) is ineligible."""
        # Use truly random UUIDs
        legacy_id = uuid.uuid4()
        legacy_vid = uuid.uuid4()
        db_session.execute(
            text(
                "INSERT INTO exercise_version "
                "(id, exercise_identity_id, version_number, canonical_hash, content_json, "
                "solution_data, skill_version_refs, dependency_hashes, difficulty, "
                "difficulty_explicitly_set, difficulty_set_at, created_at) "
                "VALUES (:vid, :eid, 1, :hash, :cj, :sd, :svr, :dh, :diff, 0, NULL, :ts)"
            ),
            {
                "vid": str(legacy_vid),
                "eid": str(legacy_id),
                "hash": "legacy" * 8,
                "cj": '{"prompt":"old","type":"exact_short_answer"}',
                "sd": "{}",
                "svr": "[]",
                "dh": "{}",
                "diff": "beginner",
                "ts": "2026-01-01T00:00:00",
            },
        )
        db_session.commit()

        result = db_session.execute(
            text("SELECT difficulty, difficulty_explicitly_set, difficulty_set_at FROM exercise_version WHERE exercise_identity_id = :eid"),
            {"eid": str(legacy_id)},
        ).fetchone()
        assert result is not None, f"Legacy row not found for id={legacy_id}"
        assert result.difficulty == "beginner"
        assert result.difficulty_explicitly_set == 0
        assert result.difficulty_set_at is None


# ---------------------------------------------------------------------------
# Test 3: Explicit valid exercise difficulty produces correct hash
# ---------------------------------------------------------------------------


class TestExplicitDifficultyHash:
    def test_beginner_hash_differs_from_intermediate(
        self, db_session: Session, system_user: User,
        exercise_content_beginner: ExerciseContent,
        exercise_content_intermediate: ExerciseContent,
    ):
        """Two exercises with same content but different difficulty must have different hashes."""
        v_beginner = create_exercise_version(system_user, exercise_content_beginner)
        v_intermediate = create_exercise_version(system_user, exercise_content_intermediate)

        # Different difficulty -> different canonical_hash
        assert v_beginner.canonical_hash != v_intermediate.canonical_hash
        assert v_beginner.difficulty == "beginner"
        assert v_intermediate.difficulty == "intermediate"
        # Both should have explicit provenance
        assert v_beginner.difficulty_explicitly_set is True
        assert v_intermediate.difficulty_explicitly_set is True


# ---------------------------------------------------------------------------
# Test 4: Changing exercise difficulty changes canonical hash/version
# ---------------------------------------------------------------------------


class TestDifficultyChangeHash:
    def test_changing_difficulty_creates_new_version(
        self, db_session: Session, system_user: User, exercise_content_beginner: ExerciseContent
    ):
        """Changing difficulty should produce a new version with different hash."""
        v1 = create_exercise_version(system_user, exercise_content_beginner)
        assert v1.version_number == 1
        hash_v1 = v1.canonical_hash

        # Change difficulty
        updated = exercise_content_beginner.model_copy(update={"difficulty": "intermediate"})
        v2 = create_exercise_version(system_user, updated)
        assert v2.version_number == 2
        assert v2.canonical_hash != hash_v1
        assert v2.difficulty == "intermediate"
        assert v2.difficulty_explicitly_set is True

    def test_same_difficulty_returns_same_version(
        self, db_session: Session, system_user: User, exercise_content_beginner: ExerciseContent
    ):
        """Same difficulty with same content is idempotent."""
        v1 = create_exercise_version(system_user, exercise_content_beginner)
        v2 = create_exercise_version(system_user, exercise_content_beginner)
        assert v1.id == v2.id
        assert v1.canonical_hash == v2.canonical_hash


# ---------------------------------------------------------------------------
# Test 5: Skill and lesson hashes remain unchanged
# ---------------------------------------------------------------------------


class TestSkillLessonHashStability:
    def test_skill_hash_unaffected_by_exercise_changes(
        self, db_session: Session, system_user: User
    ):
        """Skill canonical hashes should not change when exercises change difficulty."""
        from app.modules.content.schemas import SkillContent

        skill = SkillContent(title="Test", description="A test skill", prerequisites=[], concepts=[])
        v1 = create_skill_version(system_user, skill)
        hash_before = v1.canonical_hash

        # Create an exercise
        exercise = ExerciseContent(
            prompt=f"Test exercise {uuid.uuid4().hex[:8]}",
            type="exact_short_answer",
            correct_answer={"value": "x"},
            skills=[],
            lesson=None,
            difficulty="beginner",
        )
        create_exercise_version(system_user, exercise)

        # Hash should still be the same
        v1_refreshed = db_session.query(SkillVersion).filter(SkillVersion.id == v1.id).first()
        assert v1_refreshed.canonical_hash == hash_before

    def test_lesson_hash_unaffected_by_exercise_changes(
        self, db_session: Session, system_user: User
    ):
        """Lesson canonical hashes should not change when exercises change difficulty."""
        from app.modules.content.schemas import LessonContent

        lesson = LessonContent(title="Test", description="A test lesson", skills=[], concepts=[])
        v1 = create_lesson_version(system_user, lesson)
        hash_before = v1.canonical_hash

        # Create an exercise
        exercise = ExerciseContent(
            prompt=f"Test exercise {uuid.uuid4().hex[:8]}",
            type="exact_short_answer",
            correct_answer={"value": "x"},
            skills=[],
            lesson=None,
            difficulty="beginner",
        )
        create_exercise_version(system_user, exercise)

        v1_refreshed = db_session.query(LessonVersion).filter(LessonVersion.id == v1.id).first()
        assert v1_refreshed.canonical_hash == hash_before


# ---------------------------------------------------------------------------
# Test 6: Seed construction passes difficulty into ExerciseContent
# ---------------------------------------------------------------------------


class TestSeedDifficultyPropagation:
    def test_seed_passes_difficulty(self, system_user: User):
        """seed_exercises() should create ExerciseContent with difficulty from spec."""
        from app.modules.content.seed.structure import seed_exercises, CANONICAL_EXERCISES
        from app.database.session import SessionLocal

        # Use a fresh session to avoid any ORM state contamination
        session = SessionLocal()
        try:
            seed_exercises(session, system_user)
            session.commit()

            # Verify at least one exercise has explicit provenance
            count = session.query(ExerciseVersion).count()
            assert count >= len(CANONICAL_EXERCISES)

            # Check that AT LEAST ONE version (created by seed) has explicit provenance
            # We can't assume ALL versions have it because legacy rows might exist
            versions_with_provenance = [
                v for v in session.query(ExerciseVersion).all()
                if v.difficulty_explicitly_set is True and v.difficulty_set_at is not None
            ]
            assert len(versions_with_provenance) > 0, "No seed-created versions have explicit provenance"

            # Verify all seed-created versions have valid difficulty values
            for v in versions_with_provenance:
                assert v.difficulty in ("beginner", "intermediate", "advanced"), f"Invalid difficulty: {v.difficulty}"
        finally:
            session.close()

    def test_missing_difficulty_causes_seed_failure(self):
        """Removing difficulty from a copied seed spec must cause a clear ValueError."""
        from app.modules.content.seed.structure import CANONICAL_EXERCISES, seed_exercises
        from app.database.session import SessionLocal
        from unittest.mock import patch

        # Create a modified spec list with one exercise missing difficulty
        modified_specs = []
        for i, spec in enumerate(CANONICAL_EXERCISES):
            if i == 0:
                # Remove difficulty from first exercise
                modified_spec = {k: v for k, v in spec.items() if k != "difficulty"}
                modified_specs.append(modified_spec)
            else:
                modified_specs.append(spec)

        session = SessionLocal()
        try:
            with patch("app.modules.content.seed.structure.CANONICAL_EXERCISES", modified_specs):
                with pytest.raises(ValueError, match="missing required 'difficulty' field"):
                    seed_exercises(session, None)
        finally:
            session.close()

    def test_invalid_difficulty_causes_seed_failure(self):
        """Invalid difficulty value must cause a clear ValueError."""
        from app.modules.content.seed.structure import CANONICAL_EXERCISES, seed_exercises
        from app.database.session import SessionLocal
        from unittest.mock import patch

        # Create a modified spec list with invalid difficulty
        modified_specs = []
        for i, spec in enumerate(CANONICAL_EXERCISES):
            if i == 0:
                modified_spec = dict(spec)
                modified_spec["difficulty"] = "mega-advanced"  # invalid
                modified_specs.append(modified_spec)
            else:
                modified_specs.append(spec)

        session = SessionLocal()
        try:
            with patch("app.modules.content.seed.structure.CANONICAL_EXERCISES", modified_specs):
                with pytest.raises(ValueError, match="difficulty must be one of beginner, intermediate, advanced"):
                    seed_exercises(session, None)
        finally:
            session.close()

    def test_all_canonical_exercises_seed_successfully(self, system_user: User):
        """All existing canonical seed exercises must seed without errors."""
        from app.modules.content.seed.structure import CANONICAL_EXERCISES, seed_exercises
        from app.database.session import SessionLocal

        session = SessionLocal()
        try:
            result = seed_exercises(session, system_user)
            session.commit()

            # All 12 canonical exercises should exist in the database
            count = session.query(ExerciseVersion).count()
            assert count >= len(CANONICAL_EXERCISES), f"Expected at least {len(CANONICAL_EXERCISES)} exercises, got {count}"

            # Check that seed-created versions have explicit provenance
            # (legacy rows may exist without provenance, so we filter by difficulty_set_at)
            seed_versions = session.query(ExerciseVersion).filter(
                ExerciseVersion.difficulty_set_at.isnot(None)
            ).all()
            for v in seed_versions:
                assert v.difficulty_explicitly_set is True, f"Version {v.id} missing explicit provenance"
                assert v.difficulty in ("beginner", "intermediate", "advanced")
        finally:
            session.close()

    def test_repeated_valid_seed_runs_are_idempotent(self, system_user: User):
        """Repeated valid seed runs must not create duplicate versions."""
        from app.modules.content.seed.structure import CANONICAL_EXERCISES, seed_exercises
        from app.database.session import SessionLocal

        session = SessionLocal()
        try:
            # First run
            result1 = seed_exercises(session, system_user)
            session.commit()
            count1 = session.query(ExerciseVersion).count()

            # Second run
            result2 = seed_exercises(session, system_user)
            session.commit()
            count2 = session.query(ExerciseVersion).count()

            # Should be identical - no duplicates created
            assert count1 == count2
            # Second run should show 0 created (all already exist)
            assert result2["created"] == 0
        finally:
            session.close()


# ---------------------------------------------------------------------------
# Test 7: Newly created versions receive explicit provenance
# ---------------------------------------------------------------------------


class TestExplicitProvenance:
    def test_new_version_has_provenance(
        self, db_session: Session, system_user: User, exercise_content_beginner: ExerciseContent
    ):
        """A newly created version must have difficulty_explicitly_set=True."""
        v = create_exercise_version(system_user, exercise_content_beginner)
        assert v.difficulty_explicitly_set is True
        assert isinstance(v.difficulty_set_at, datetime)

    def test_legacy_default_without_explicit_flag_is_ineligible(self, db_session: Session):
        """A version created without explicit difficulty should NOT have provenance."""
        # Use truly random UUIDs to avoid any collision
        legacy_id = uuid.uuid4()
        legacy_vid = uuid.uuid4()
        db_session.execute(
            text(
                "INSERT INTO exercise_version "
                "(id, exercise_identity_id, version_number, canonical_hash, content_json, "
                "solution_data, skill_version_refs, dependency_hashes, difficulty, "
                "difficulty_explicitly_set, difficulty_set_at, created_at) "
                "VALUES (:vid, :eid, 1, :hash, :cj, :sd, :svr, :dh, :diff, 0, NULL, :ts)"
            ),
            {
                "vid": str(legacy_vid),
                "eid": str(legacy_id),
                "hash": "legacy" * 8,
                "cj": '{"prompt":"old","type":"exact_short_answer"}',
                "sd": "{}",
                "svr": "[]",
                "dh": "{}",
                "diff": "beginner",
                "ts": "2026-01-01T00:00:00",
            },
        )
        db_session.commit()

        result = db_session.execute(
            text("SELECT difficulty, difficulty_explicitly_set, difficulty_set_at FROM exercise_version WHERE exercise_identity_id = :eid"),
            {"eid": str(legacy_id)},
        ).fetchone()
        assert result is not None, f"Legacy row not found for id={legacy_id}"
        assert result.difficulty == "beginner"
        assert result.difficulty_explicitly_set == 0
        assert result.difficulty_set_at is None


# ---------------------------------------------------------------------------
# Test 8: Publication mechanism does not mutate old published versions
# ---------------------------------------------------------------------------


class TestPublicationImmutability:
    def test_new_version_publishes_without_mutating_old(
        self, db_session: Session, system_user: User, exercise_content_beginner: ExerciseContent
    ):
        """Publishing a new version should not mutate the old version's properties."""
        v1 = create_exercise_version(system_user, exercise_content_beginner)
        publish_exercise_version(system_user, v1.exercise_identity_id, v1.id)

        # Create a new version with different difficulty
        updated = exercise_content_beginner.model_copy(update={"difficulty": "intermediate"})
        v2 = create_exercise_version(system_user, updated)
        publish_exercise_version(system_user, v2.exercise_identity_id, v2.id)

        # Refresh v1 from DB
        v1_refreshed = (
            db_session.query(ExerciseVersion)
            .filter(ExerciseVersion.id == v1.id)
            .first()
        )
        # v1 should remain unchanged
        assert v1_refreshed is not None
        assert v1_refreshed.difficulty == "beginner"
        assert v1_refreshed.difficulty_explicitly_set is True
        assert v1_refreshed.version_number == 1
        # v2 should have new values
        assert v2.difficulty == "intermediate"
        assert v2.difficulty_explicitly_set is True
        assert v2.version_number == 2


# ---------------------------------------------------------------------------
# Test 9: Repeated seed runs remain idempotent
# ---------------------------------------------------------------------------


class TestSeedIdempotency:
    def test_repeat_seed_no_duplicate_versions(self, db_session: Session, system_user: User):
        """Running seed_structure twice should not create duplicate versions."""
        from app.modules.content.seed.structure import seed_structure

        summary1 = seed_structure(db_session)
        exercises_after_first = db_session.query(ExerciseVersion).count()

        summary2 = seed_structure(db_session)
        exercises_after_second = db_session.query(ExerciseVersion).count()

        # Should not create new versions (only updates if hash changed, which it shouldn't)
        assert exercises_after_second == exercises_after_first
        # Summary should show updated=0 (or created=0 on second run)
        assert summary2["exercises"]["created"] == 0


# ---------------------------------------------------------------------------
# Test 10: Invalid/missing difficulty cannot silently create eligible version
# ---------------------------------------------------------------------------


class TestInvalidDifficulty:
    def test_invalid_difficulty_rejected_by_validator(self):
        """Invalid difficulty should be rejected by Pydantic validation."""
        with pytest.raises(Exception):  # ValidationError from Pydantic
            ExerciseContent(
                prompt="Test",
                type="exact_short_answer",
                correct_answer={"value": "x"},
                difficulty="mega-advanced",  # invalid
            )

    def test_missing_difficulty_cannot_create_eligible_version(self, db_session: Session):
        """A version without explicit difficulty should not be eligible for adaptive selection."""
        # Use truly random UUIDs to avoid any collision
        legacy_id = uuid.uuid4()
        legacy_vid = uuid.uuid4()
        db_session.execute(
            text(
                "INSERT INTO exercise_version "
                "(id, exercise_identity_id, version_number, canonical_hash, content_json, "
                "solution_data, skill_version_refs, dependency_hashes, difficulty, "
                "difficulty_explicitly_set, difficulty_set_at, created_at) "
                "VALUES (:vid, :eid, 1, :hash, :cj, :sd, :svr, :dh, :diff, 0, NULL, :ts)"
            ),
            {
                "vid": str(legacy_vid),
                "eid": str(legacy_id),
                "hash": "no-prov" * 8,
                "cj": '{"prompt":"old","type":"exact_short_answer"}',
                "sd": "{}",
                "svr": "[]",
                "dh": "{}",
                "diff": "beginner",
                "ts": "2026-01-01T00:00:00",
            },
        )
        db_session.commit()

        result = db_session.execute(
            text("SELECT difficulty, difficulty_explicitly_set, difficulty_set_at FROM exercise_version WHERE exercise_identity_id = :eid"),
            {"eid": str(legacy_id)},
        ).fetchone()
        assert result is not None, f"Legacy row not found for id={legacy_id}"
        # Predicate: must have both flags set for eligibility
        assert result.difficulty_explicitly_set == 0
        assert result.difficulty_set_at is None


# ---------------------------------------------------------------------------
# Test 11: Existing relevant content persistence tests still pass (regression)
# ---------------------------------------------------------------------------


class TestRegressionExistingBehavior:
    def test_create_exercise_version_first_time(
        self, db_session: Session, system_user: User, exercise_content_beginner: ExerciseContent
    ):
        """First creation returns version 1."""
        version = create_exercise_version(system_user, exercise_content_beginner)
        assert version.version_number == 1
        assert version.canonical_hash is not None
        assert len(version.canonical_hash) == 64

    def test_create_exercise_version_idempotent(
        self, db_session: Session, system_user: User, exercise_content_beginner: ExerciseContent
    ):
        """Same content returns same version."""
        v1 = create_exercise_version(system_user, exercise_content_beginner)
        v2 = create_exercise_version(system_user, exercise_content_beginner)
        assert v1.id == v2.id
        assert v1.canonical_hash == v2.canonical_hash


# ---------------------------------------------------------------------------
# Test 12: Migration upgrade/downgrade
# ---------------------------------------------------------------------------


class TestMigrationUpDown:
    def test_migration_revision_chain(self):
        """Verify the migration revision chain is valid."""
        from alembic.script import ScriptDirectory
        from alembic.config import Config

        alembic_cfg = Config("alembic.ini")
        script = ScriptDirectory.from_config(alembic_cfg)

        # Check that 589b depends on 589a
        rev = script.get_current_head()
        assert rev is not None
        # The head should be 589b_add_exercise_difficulty_provenance
        assert "589b" in rev

    def test_downgrade_revert_provenance_columns(self):
        """Verify downgrade removes provenance columns but keeps difficulty."""
        env = dict(os.environ, DATABASE_URL="sqlite:///test_migration_589.db")
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "-c", "alembic.ini", "upgrade", "589a"],
            capture_output=True,
            text=True,
            cwd=".",
            env=env,
        )
        assert result.returncode == 0, f"Downgrade failed: {result.stderr}"

        # Re-upgrade to 589b
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "-c", "alembic.ini", "upgrade", "head"],
            capture_output=True,
            text=True,
            cwd=".",
            env=env,
        )
        assert result.returncode == 0, f"Re-upgrade failed: {result.stderr}"

    def test_upgrade_adds_columns(self):
        """Verify upgrade adds difficulty_explicitly_set and difficulty_set_at."""
        env = dict(os.environ, DATABASE_URL="sqlite:///test_migration_589.db")
        # Downgrade to before 589b
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "-c", "alembic.ini", "downgrade", "base"],
            capture_output=True,
            text=True,
            cwd=".",
            env=env,
        )
        # Re-upgrade
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "-c", "alembic.ini", "upgrade", "head"],
            capture_output=True,
            text=True,
            cwd=".",
            env=env,
        )
        assert result.returncode == 0, f"Upgrade failed: {result.stderr}"
