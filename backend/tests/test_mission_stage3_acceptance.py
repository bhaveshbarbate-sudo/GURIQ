"""
Phase 4B Stage 3 Acceptance Tests

Focused API-level tests that verify:
A. API serialization: persisted exercise_version_id is returned as the same UUID
B. Forged LLM identifier: LLM-supplied exercise_version_id is ignored, canonical difficulty wins
C. Non-exercise missions: reflect/progress_update retain exercise_version_id=NULL

Uses existing test fixtures (db_session, client) and conventions.
"""

import pytest
import uuid
from datetime import date
from sqlalchemy.orm import Session
from fastapi.testclient import TestClient

from app.main import app
from app.modules.auth.service import create_user, create_access_token_for_user
from app.modules.roadmap.schemas import Roadmap as RoadmapSchema, RoadmapPhase
from app.modules.roadmap.persistence import create_new_roadmap_version
from app.modules.content.schemas import ExerciseContent, SkillContent
from app.modules.content.persistence import (
    create_exercise_version, publish_exercise_version,
    create_skill_version, publish_skill_version,
)
from app.modules.content.models import SkillIdentity, ExerciseVersion, ExercisePublication, ExerciseSkill
from app.modules.missions.models import Mission
from app.modules.missions.schemas import Mission as MissionSchema
from app.modules.missions.persistence import create_missions_for_user
from app.core.security import create_access_token


# Helper: create authenticated client
def _create_auth_client(session: Session, email: str = "test@acceptance.test"):
    user = create_user(email, "TestPass123!", "Acceptance Test User")
    session.add(user)
    session.commit()
    session.refresh(user)

    # Ensure profile has goal for mission generation
    from app.modules.users.models import Profile
    profile = session.query(Profile).filter(Profile.user_id == user.id).first()
    if profile:
        profile.future_goal = "Learn Python programming"
    else:
        session.add(Profile(user_id=user.id, future_goal="Learn Python programming"))
    session.commit()

    # Create access token and client
    from app.core.security import refresh_settings
    refresh_settings()
    access_token, _ = create_access_token_for_user(user)

    from app.core.dependencies import get_db
    from app.core import dependencies as deps

    def override_get_db():
        try:
            yield session
        finally:
            pass

    def override_get_session():
        return session

    deps._get_session = override_get_session
    app.dependency_overrides[get_db] = override_get_db
    deps.get_db = override_get_db

    from fastapi.testclient import TestClient
    client = TestClient(app)
    client.headers.update({"Authorization": f"Bearer {access_token}"})

    return client, user, session


# Helper: create published skill + exercise with explicit provenance
def _seed_skill_and_exercise(session: Session, user, skill_title: str = "Acceptance Skill", ex_prompt: str = "What is 2+2?", difficulty: str = "beginner"):
    skill_content = SkillContent(title=skill_title, description="A test skill", prerequisites=[], concepts=[])
    skill_version = create_skill_version(user, skill_content)
    publish_skill_version(user, skill_version.skill_identity_id, skill_version.id)
    skill = session.query(SkillIdentity).filter(SkillIdentity.id == skill_version.skill_identity_id).first()

    exercise_content = ExerciseContent(
        prompt=ex_prompt,
        type="exact_short_answer",
        correct_answer={"value": "4"},
        normalization="trim_case_unicode",
        skills=[skill.canonical_key],
        lesson=None,
        difficulty=difficulty,
    )
    ex_version = create_exercise_version(user, exercise_content)
    # Note: create_exercise_version internally creates ExerciseSkill mapping from skills=[skill.canonical_key]
    publish_exercise_version(user, ex_version.exercise_identity_id, ex_version.id)
    session.commit()

    return skill, ex_version


# ============================================================================
# GAP A: API Serialization
# ============================================================================

def test_api_serialization_returns_persisted_exercise_version_id(db_session: Session):
    """
    API-level test: mission generated through real route returns the
    persisted exercise_version_id as the exact same UUID.

    Steps:
    1. Create user with active roadmap and published exercise
    2. Call POST /missions (real endpoint, real auth)
    3. Verify response contains exercise_version_id matching the selector's choice
    4. Verify DB persisted the same UUID
    """
    client, user, session = _create_auth_client(db_session, "serial@acceptance.test")

    # Seed skill + exercise with UNIQUE prompt to avoid canonical key collision
    skill, ex_version = _seed_skill_and_exercise(session, user, skill_title="Serial Skill A", ex_prompt="What is 2+2 serial?", difficulty="beginner")

    # Create active roadmap (required for mission generation)
    roadmap_schema = RoadmapSchema(
        goal="Learn Python programming",
        duration_days=30,
        summary="Master Python basics now",
        phases=[
            RoadmapPhase(order=1, title="Variables and Types", description="Learn about variables and types"),
            RoadmapPhase(order=2, title="Control Flow", description="Learn about if/else control flow"),
        ],
    )
    create_new_roadmap_version(user, roadmap_schema, source="initial")
    session.commit()

    # Call real mission generation endpoint
    response = client.post("/api/v1/missions/")
    assert response.status_code == 201, f"Mission generation failed: {response.text}"
    data = response.json()

    assert "missions" in data and len(data["missions"]) > 0
    mission = data["missions"][0]

    # API should return exercise_version_id (not null for exercise missions)
    assert "exercise_version_id" in mission, "exercise_version_id missing from response"
    assert mission["exercise_version_id"] is not None, "exercise_version_id should not be null for exercise missions"

    # The UUID in the response must match what was persisted
    persisted_uuid = mission["exercise_version_id"]
    assert isinstance(persisted_uuid, str) and len(persisted_uuid) == 36

    # Verify in database
    db_mission = session.query(Mission).filter(Mission.id == mission["id"]).first()
    assert db_mission is not None
    assert db_mission.exercise_version_id is not None
    assert str(db_mission.exercise_version_id) == persisted_uuid

    # Also verify GET /missions/today returns the same
    response_today = client.get("/api/v1/missions/today")
    assert response_today.status_code == 200
    today_data = response_today.json()
    today_mission = today_data["missions"][0]
    assert today_mission["exercise_version_id"] == persisted_uuid

    # Cleanup
    app.dependency_overrides.clear()


def test_api_serialization_legacy_mission_serializes_null(db_session: Session):
    """
    Legacy missions (created without exercise_version_id) should serialize
    with exercise_version_id=null, not crash or omit the field.
    """
    client, user, session = _create_auth_client(db_session, "legacy@acceptance.test")

    # Create roadmap for user
    roadmap_schema = RoadmapSchema(
        goal="Learn Python",
        duration_days=30,
        summary="Summary of learning plan",
        phases=[
            RoadmapPhase(order=1, title="Phase 1", description="Description of phase one"),
            RoadmapPhase(order=2, title="Phase 2", description="Description of phase two"),
        ],
    )
    create_new_roadmap_version(user, roadmap_schema, source="initial")
    session.commit()

    # Create a reflect mission (non-exercise type) directly in DB
    mission_schema = MissionSchema(
        milestone_index=1,
        mission_type="reflect",
        difficulty="beginner",
        title="Reflect on Learning",
        description="Reflect on your learning progress today.",
        rationale="Non-exercise mission with no exercise reference.",
    )
    missions = create_missions_for_user(user=user, missions=[mission_schema], mission_date=None)
    mission = missions[0]
    # Ensure it has NULL exercise_version_id
    assert mission.exercise_version_id is None
    session.commit()

    # Now call GET /missions/today - should return the mission with exercise_version_id=null
    response = client.get("/api/v1/missions/today")
    assert response.status_code == 200
    data = response.json()
    assert len(data["missions"]) >= 1

    # Find our reflect mission
    reflect_mission = next((m for m in data["missions"] if m["mission_type"] == "reflect"), None)
    assert reflect_mission is not None, "Reflect mission not found in response"

    # exercise_version_id should be present and null
    assert "exercise_version_id" in reflect_mission, "Field missing from response"
    assert reflect_mission["exercise_version_id"] is None, f"Expected null, got {reflect_mission['exercise_version_id']}"

    # Cleanup
    app.dependency_overrides.clear()


# ============================================================================
# GAP B: Forged LLM Identifier + Canonical Difficulty
# ============================================================================

def test_forged_llm_exercise_version_id_is_ignored(db_session: Session, monkeypatch):
    """
    Integration test: LLM output containing a forged exercise_version_id
    and a conflicting difficulty must be rejected.

    The integration layer must:
    1. Ignore any exercise_version_id in LLM output
    2. Use selector's exercise_version_id
    3. Override LLM difficulty with canonical difficulty from ExerciseVersion
    """
    client, user, session = _create_auth_client(db_session, "forged@acceptance.test")

    # Seed TWO exercises with DIFFERENT difficulties
    skill, ex_version_beginner = _seed_skill_and_exercise(session, user, skill_title="Forged Skill 1", ex_prompt="What is 2+2 forged?", difficulty="beginner")
    _, ex_version_advanced = _seed_skill_and_exercise(session, user, skill_title="Forged Skill 2", ex_prompt="Solve x^2+1=0 forged?", difficulty="advanced")

    # Create active roadmap (required for mission generation)
    roadmap_schema = RoadmapSchema(
        goal="Learn Python programming",
        duration_days=30,
        summary="Master Python basics now",
        phases=[
            RoadmapPhase(order=1, title="Variables and Types", description="Learn about variables and types"),
            RoadmapPhase(order=2, title="Control Flow", description="Learn about if/else control flow"),
        ],
    )
    create_new_roadmap_version(user, roadmap_schema, source="initial")
    session.commit()

    # The selector will pick ONE based on proficiency (beginner since no evidence yet)
    # We'll intercept the LLM call to inject a forged exercise_version_id + conflicting difficulty

    from app.modules.ai.providers import ProviderResult, complete
    from app.modules.missions.service import generate_missions

    # Capture what the LLM was asked to produce
    original_complete = complete

    def mock_complete(messages, **kwargs):
        # Return a fenced JSON with a FORGED exercise_version_id and WRONG difficulty
        # The advanced exercise's ID is used but with beginner difficulty (conflict)
        forged_payload = {
            "missions": [
                {
                    "milestone_index": 1,
                    "mission_type": "learn",
                    "difficulty": "advanced",  # CONFLICTS with canonical beginner
                    "title": "Forged Mission",
                    "description": "This has a forged exercise_version_id",
                    "rationale": "Testing forged input rejection",
                    "exercise_version_id": str(ex_version_advanced.id),  # FORGED - not what selector picked
                }
            ]
        }
        import json
        reply = (
            "Nova is ready. "
            f"(mock provider, model=mock) "
            f"```json\n{json.dumps(forged_payload, indent=2)}\n```"
        )
        return ProviderResult(content=reply, provider="mock", model="mock")

    # Patch the provider in the missions service module
    import app.modules.missions.service as missions_service
    monkeypatch.setattr(missions_service, "provider_complete", mock_complete)

    # Now call the real generation endpoint
    response = client.post("/api/v1/missions/")
    assert response.status_code == 201, f"Mission generation failed: {response.text}"
    data = response.json()
    mission = data["missions"][0]

    # Verify the FORGED exercise_version_id was IGNORED
    # The selector picks the beginner exercise (no evidence), not advanced
    persisted_uuid = mission["exercise_version_id"]
    assert persisted_uuid is not None
    # It should be the beginner exercise's version, NOT the advanced one we forged
    assert persisted_uuid != str(ex_version_advanced.id), "Forged advanced exercise_version_id was incorrectly used!"

    # Verify canonical difficulty OVERRIDES the LLM's 'advanced' difficulty
    # The canonical exercise is beginner, so difficulty must be 'beginner'
    assert mission["difficulty"] == "beginner", f"Canonical difficulty not enforced: got {mission['difficulty']}"

    # Verify in database
    db_mission = session.query(Mission).filter(Mission.id == mission["id"]).first()
    assert db_mission is not None
    assert str(db_mission.exercise_version_id) == persisted_uuid
    assert db_mission.difficulty == "beginner"

    # Cleanup
    app.dependency_overrides.clear()


# ============================================================================
# GAP C: Non-Exercise Missions
# ============================================================================

@pytest.mark.parametrize("mission_type", ["reflect", "progress_update"])
def test_non_exercise_missions_retain_null_exercise_version_id(db_session: Session, mission_type: str):
    """
    Non-exercise mission types (reflect, progress_update) generated through
    the integration path must have exercise_version_id=NULL and serialize as null.

    Note: The current mock provider only generates 'learn' and 'practice' missions.
    This test directly creates missions via the integration layer to verify
    the behavior is preserved for all non-exercise types.
    """
    client, user, session = _create_auth_client(db_session, f"nonex_{mission_type}@acceptance.test")

    # Create roadmap
    roadmap_schema = RoadmapSchema(
        goal="Learn Python",
        duration_days=30,
        summary="Summary of learning plan",
        phases=[
            RoadmapPhase(order=1, title="Phase 1", description="Description of phase one"),
            RoadmapPhase(order=2, title="Phase 2", description="Description of phase two"),
        ],
    )
    create_new_roadmap_version(user, roadmap_schema, source="initial")
    session.commit()

    # Create non-exercise mission directly via persistence (bypassing LLM)
    mission_schema = MissionSchema(
        milestone_index=1,
        mission_type=mission_type,
        difficulty="beginner",
        title=f"{mission_type.capitalize()} Mission",
        description=f"Test {mission_type} mission type.",
        rationale=f"Non-exercise mission of type {mission_type}.",
    )
    missions = create_missions_for_user(user=user, missions=[mission_schema], mission_date=None)
    mission = missions[0]
    assert mission.exercise_version_id is None
    session.commit()

    # Call GET /missions/today to verify API serialization
    response = client.get("/api/v1/missions/today")
    assert response.status_code == 200
    data = response.json()

    target_mission = next((m for m in data["missions"] if m["mission_type"] == mission_type), None)
    assert target_mission is not None, f"{mission_type} mission not found in response"

    # exercise_version_id must be present and null
    assert "exercise_version_id" in target_mission, "Field missing"
    assert target_mission["exercise_version_id"] is None, f"Expected null for {mission_type}, got {target_mission['exercise_version_id']}"

    # Cleanup
    app.dependency_overrides.clear()


# ============================================================================
# Run existing tests to ensure no regression
# ============================================================================

def test_existing_pin_tests_still_pass(db_session: Session):
    """
    Smoke test: ensure the existing pinning tests' core assertions
    still hold by running their logic in this session.
    """
    # This mirrors the existing test: exercise_version pinning at creation
    from app.modules.content.persistence import get_published_exercise

    user = create_user("pin_smoke@acceptance.test", "TestPass123!", "Pin Smoke")
    db_session.add(user); db_session.commit(); db_session.refresh(user)

    skill_content = SkillContent(title="Pin Skill", description="Desc", prerequisites=[], concepts=[])
    skill_version = create_skill_version(user, skill_content)
    publish_skill_version(user, skill_version.skill_identity_id, skill_version.id)
    skill = db_session.query(SkillIdentity).filter(SkillIdentity.id == skill_version.skill_identity_id).first()

    exercise_content = ExerciseContent(
        prompt="Smoke test prompt",
        type="exact_short_answer",
        correct_answer={"value": "1"},
        normalization="trim_case_unicode",
        skills=[skill.canonical_key],
        lesson=None,
        difficulty="beginner",
    )
    v1 = create_exercise_version(user, exercise_content)
    publish_exercise_version(user, v1.exercise_identity_id, v1.id)

    # Create mission with v1 pinned
    mission_schema = MissionSchema(
        milestone_index=1, mission_type="learn", difficulty="beginner",
        title="Pin Test", description="Test description for pin test.", rationale="Test rationale for pin test.",
    )
    missions = create_missions_for_user(user=user, missions=[mission_schema], mission_date=None)
    mission = missions[0]
    mission.exercise_version_id = v1.id
    db_session.add(mission); db_session.commit(); db_session.refresh(mission)

    # Create v2 (same identity)
    exercise_content.correct_answer = {"value": "2"}
    v2 = create_exercise_version(user, exercise_content)
    publish_exercise_version(user, v2.exercise_identity_id, v2.id)
    db_session.commit()

    # v2 is now published, but mission should still reference v1
    published = get_published_exercise(v2.exercise_identity_id, session=db_session)
    assert published.id == v2.id
    db_session.refresh(mission)
    assert mission.exercise_version_id == v1.id
    assert mission.exercise_version_id != v2.id

    # Cleanup
    app.dependency_overrides.clear()


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--no-cov"])