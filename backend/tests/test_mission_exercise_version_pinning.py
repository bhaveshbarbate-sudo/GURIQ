"""
Test Mission → ExerciseVersion pinning behavior.

Verifies:
1. Mission references specific ExerciseVersion (v1) at creation time
2. Publishing v2 later does NOT change existing mission's reference
3. Deleting v1 sets mission.exercise_version_id to NULL (SET NULL behavior)
4. Mission remains valid after v1 deletion
"""

import pytest
import uuid
from datetime import date
from sqlalchemy.orm import Session

from app.modules.content.models import (
    ExerciseIdentity,
    ExerciseVersion,
    ExercisePublication,
)
from app.modules.content.persistence import (
    create_exercise_version,
    publish_exercise_version,
    get_published_exercise,
)
from app.modules.content.schemas import ExerciseContent
from app.modules.missions.models import Mission
from app.modules.missions.persistence import create_missions_for_user
from app.modules.missions.schemas import Mission as MissionSchema
from app.modules.users.models import User
from app.core.security import get_password_hash


@pytest.fixture
def test_user(db_session: Session) -> User:
    """Create a test user with unique email."""
    import uuid
    unique_email = f"test_{uuid.uuid4().hex[:8]}@mission-pinning.test"
    user = User(
        email=unique_email,
        password_hash=get_password_hash("TestPass123!"),
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def create_test_exercise_content(prompt: str = "What is 2+2?") -> ExerciseContent:
    """Create test exercise content."""
    return ExerciseContent(
        prompt=prompt,
        type="exact_short_answer",
        correct_answer={"value": "4"},
        normalization="trim_case_unicode",
        skills=[],
        lesson=None,
        difficulty="beginner",
    )


def test_exercise_version_pinning_same_identity(db_session: Session, test_user: User):
    """
    Test that multiple versions of the SAME exercise identity work correctly.

    This mirrors the existing test in test_persistence.py:
    1. Create exercise version 1
    2. Publish version 1
    3. Modify the SAME content object (correct_answer, NOT prompt - prompt determines identity)
    4. Create exercise version 2
    5. Publish version 2
    6. Verify published version is now v2
    """
    # Step 1: Create exercise version 1
    exercise_content = create_test_exercise_content("What is 2+2?")
    version_v1 = create_exercise_version(test_user, exercise_content)
    publish_exercise_version(test_user, version_v1.exercise_identity_id, version_v1.id)

    # Verify v1 is published
    published = get_published_exercise(version_v1.exercise_identity_id)
    assert published.id == version_v1.id
    print(f"✓ v1 published: {version_v1.id}")

    # Step 2: Modify SAME content object (change correct_answer, NOT prompt - prompt determines identity)
    exercise_content.correct_answer = {"value": "5"}  # Changed answer, same prompt = same identity
    version_v2 = create_exercise_version(test_user, exercise_content)
    publish_exercise_version(test_user, version_v2.exercise_identity_id, version_v2.id)

    # Verify v2 is now published
    published = get_published_exercise(version_v2.exercise_identity_id, session=db_session)
    assert published.id == version_v2.id
    print(f"✓ v2 published: {version_v2.id}")

    # Verify both versions have same identity
    assert version_v1.exercise_identity_id == version_v2.exercise_identity_id
    assert version_v1.version_number == 1
    assert version_v2.version_number == 2
    print(f"✓ Both versions share identity: {version_v1.exercise_identity_id}")


def test_mission_pins_exercise_version_at_creation(db_session: Session, test_user: User):
    """
    Test that a Mission pins to a specific ExerciseVersion at creation time.

    Steps:
    1. Create exercise version 1
    2. Create mission referencing exercise version 1
    3. Create exercise version 2 (same identity, different content)
    4. Publish exercise version 2
    5. Verify mission still references exercise version 1
    """
    # Step 1: Create exercise version 1
    exercise_content = create_test_exercise_content("What is 2+2?")
    version_v1 = create_exercise_version(test_user, exercise_content)
    publish_exercise_version(test_user, version_v1.exercise_identity_id, version_v1.id)

    # Step 2: Create mission with exercise_version_id manually set to v1
    # (The service layer doesn't auto-set this yet, but the model supports it)
    mission_schema = MissionSchema(
        milestone_index=1,
        mission_type="learn",
        difficulty="beginner",
        title="Learn Addition v1",
        description="Learn how to add 2+2 using version 1 of the exercise.",
        rationale="This mission uses exercise version 1.",
    )

    missions = create_missions_for_user(
        user=test_user,
        missions=[mission_schema],
        mission_date=date.today(),
    )
    mission = missions[0]

    # Manually set exercise_version_id to v1 (simulating future service layer behavior)
    mission.exercise_version_id = version_v1.id
    db_session.add(mission)
    db_session.commit()
    db_session.refresh(mission)

    # Verify mission has exercise_version_id set to v1
    assert mission.exercise_version_id == version_v1.id
    print(f"✓ Mission created with exercise_version_id: {mission.exercise_version_id}")

    # Step 3: Create exercise version 2 (same identity, different content)
    exercise_content.correct_answer = {"value": "5"}  # Changed answer, same prompt = same identity
    version_v2 = create_exercise_version(test_user, exercise_content)
    publish_exercise_version(test_user, version_v2.exercise_identity_id, version_v2.id)

    # Verify v2 is now the published version
    published = get_published_exercise(version_v2.exercise_identity_id, session=db_session)
    assert published.id == version_v2.id
    print(f"✓ Published exercise is now version 2: {published.id}")

    # Step 4: Refresh mission and verify it still references v1
    db_session.refresh(mission)
    assert mission.exercise_version_id == version_v1.id
    assert mission.exercise_version_id != version_v2.id
    print(f"✓ Mission still references version 1: {mission.exercise_version_id}")


def test_deleted_exercise_version_sets_mission_fk_null(db_session: Session, test_user: User):
    """
    Test that deleting an ExerciseVersion sets mission.exercise_version_id to NULL.

    Steps:
    1. Create exercise version 1
    2. Create mission referencing exercise version 1
    3. Delete exercise version 1 (and its publication)
    4. Verify mission.exercise_version_id becomes NULL
    5. Verify mission remains valid (can be loaded, has all other fields)
    """
    from sqlalchemy import text

    # Step 1: Create exercise version 1
    exercise_content = create_test_exercise_content("What is 5+5?")
    version_v1 = create_exercise_version(test_user, exercise_content)
    publish_exercise_version(test_user, version_v1.exercise_identity_id, version_v1.id)

    # Step 2: Create mission referencing exercise version 1
    mission_schema = MissionSchema(
        milestone_index=1,
        mission_type="learn",
        difficulty="beginner",
        title="Learn Addition v1",
        description="Learn how to add 5+5 using version 1 of the exercise.",
        rationale="This mission uses exercise version 1.",
    )

    missions = create_missions_for_user(
        user=test_user,
        missions=[mission_schema],
        mission_date=date.today(),
    )
    mission = missions[0]

    # Manually set exercise_version_id to v1
    mission.exercise_version_id = version_v1.id
    db_session.add(mission)
    db_session.commit()
    db_session.refresh(mission)

    mission_id = mission.id
    print(f"✓ Mission {mission_id} created with exercise_version_id: {mission.exercise_version_id}")

    # Step 3: Delete exercise version 1
    # Need to delete publication first (FK constraint)
    db_session.query(ExercisePublication).filter(
        ExercisePublication.exercise_version_id == version_v1.id
    ).delete(synchronize_session=False)
    db_session.commit()

    # Now delete the exercise version
    db_session.delete(version_v1)
    db_session.commit()
    print(f"✓ Deleted exercise version 1")

    # Step 4: Refresh mission and verify exercise_version_id is NULL
    db_session.refresh(mission)
    print(f"Mission.exercise_version_id after v1 delete: {mission.exercise_version_id}")

    # The Mission model has ondelete="SET NULL" on the FK
    # After v1 is deleted, the FK should become NULL
    assert mission.exercise_version_id is None, (
        f"Expected exercise_version_id to be NULL after v1 deletion, "
        f"but got {mission.exercise_version_id}. "
        f"The Mission model defines ondelete='SET NULL' on the exercise_version_id FK."
    )
    print(f"✓ Mission.exercise_version_id is now NULL (SET NULL behavior)")

    # Step 5: Verify mission remains valid
    db_session.refresh(mission)
    assert mission.id == mission_id
    assert mission.user_id == test_user.id
    assert mission.mission_type == "learn"
    assert mission.difficulty == "beginner"
    assert mission.title == "Learn Addition v1"
    assert mission.description == "Learn how to add 5+5 using version 1 of the exercise."
    assert mission.rationale == "This mission uses exercise version 1."
    assert mission.is_completed is False
    assert mission.milestone_index == 1
    print(f"✓ Mission remains valid with all other fields intact")


def test_non_exercise_mission_has_null_exercise_version(db_session: Session, test_user: User):
    """
    Test that non-exercise missions (reflect, progress_update) have NULL exercise_version_id.
    """
    # Create a reflect mission (non-exercise type)
    mission_schema = MissionSchema(
        milestone_index=1,
        mission_type="reflect",
        difficulty="beginner",
        title="Reflect on Progress",
        description="Take time to reflect on your learning progress.",
        rationale="Reflection mission does not reference an exercise.",
    )

    missions = create_missions_for_user(
        user=test_user,
        missions=[mission_schema],
        mission_date=date.today(),
    )
    mission = missions[0]

    # Verify exercise_version_id is NULL for non-exercise missions
    assert mission.exercise_version_id is None
    assert mission.mission_type == "reflect"
    print(f"✓ Non-exercise mission has NULL exercise_version_id")


if __name__ == "__main__":
    # Allow running directly with pytest
    pytest.main([__file__, "-v"])