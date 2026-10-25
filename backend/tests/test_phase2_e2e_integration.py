#!/usr/bin/env python3
"""
End-to-End Phase 2 Integration Test

Verifies the complete Phase 2 flow:
1. Published ExerciseVersion exists
2. Create content-aware Mission -> stores exact exercise_version_id
3. Submit correct answer -> Evidence row created
4. +15 XP for that exercise_version
5. Submit same exercise again correctly -> second Evidence row, XP does NOT increase
6. Submit different exercise correctly -> another +15 XP
7. GET /progress reflects expected derived XP
8. Nova UserContext contains the practiced skill
9. Repeated calls are deterministic

Also verifies:
- Failed submission produces no content XP
- Existing mission/reflection XP remains intact
"""

import sys
from pathlib import Path

# Ensure backend is on path BEFORE any app imports
backend_path = str(Path(__file__).parent.parent)
if backend_path not in sys.path:
    sys.path.insert(0, backend_path)

import pytest
import uuid
from datetime import date, datetime
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app
from app.modules.users.models import User, Profile
from app.modules.auth.service import create_user, create_access_token_for_user
from app.modules.content.models import (
    ExerciseIdentity,
    ExerciseVersion,
    ExercisePublication,
    SkillIdentity,
    SkillVersion,
    SkillPublication,
    Evidence,
)
from app.modules.content.schemas import ExerciseContent, SkillContent
from app.modules.content.persistence import (
    create_exercise_version,
    publish_exercise_version,
    create_skill_version,
    publish_skill_version,
)
from app.modules.missions.models import Mission, MissionAttempt
from app.modules.missions.integration import (
    generate_and_persist_missions_for_user,
    complete_mission_for_user,
)
from app.modules.missions.schemas import Mission as MissionSchema
from app.modules.roadmap.models import Roadmap
from app.modules.roadmap.persistence import create_new_roadmap_version
from app.modules.roadmap.schemas import Roadmap as RoadmapSchema
from app.models.user_progress import UserProgress
from app.services.growth import recalc_xp_for_user, update_growth_score_for_user
from app.modules.ai.context import load_user_context
from backend.tests.conftest import TestingSessionLocal as SessionLocal
from app.core.security import create_access_token
from app.core.dependencies import get_db


# Setup test client with authentication
def get_test_client_and_user():
    """Create a test user and return authenticated TestClient."""
    # Create user
    user = create_user("test@example.com", "password123", "Test User")
    user_id = user.id

    # Create access token
    access_token, _ = create_access_token_for_user(user)

    # Create test client with auth header
    client = TestClient(app)
    client.headers.update({"Authorization": f"Bearer {access_token}"})

    return client, user_id, access_token


def create_test_skill(session: Session, user: User, title: str = "Test Skill") -> SkillIdentity:
    """Create a published skill for testing."""
    skill_content = SkillContent(
        title=title,
        description="A test skill",
        prerequisites=[],
        concepts=[],
    )
    skill_version = create_skill_version(user, skill_content)
    # Eagerly access the identity before session might close
    identity_id = skill_version.skill_identity_id
    publish_skill_version(user, identity_id, skill_version.id)
    # Return the identity by querying it directly
    identity = session.query(SkillIdentity).filter(SkillIdentity.id == identity_id).first()
    return identity


def create_test_exercise(
    session: Session,
    user: User,
    skill_identity: SkillIdentity,
    prompt: str = "What is 2 + 2?",
    correct_answer: str = "4",
    exercise_type: str = "exact_short_answer",
    difficulty: str = "beginner"
) -> ExerciseVersion:
    """Create and publish a test exercise."""
    exercise_content = ExerciseContent(
        prompt=prompt,
        type=exercise_type,
        correct_answer={"value": correct_answer},
        normalization="trim_case_unicode",
        skills=[skill_identity.canonical_key],
        lesson=None,
        difficulty=difficulty,
    )
    exercise_version = create_exercise_version(user, exercise_content)
    # Ensure solution_data is set (required by ExerciseVersion model)
    if exercise_version.solution_data is None:
        exercise_version.solution_data = {
            "correct_answer": exercise_content.correct_answer,
            "normalization": exercise_content.normalization,
            "mode": exercise_content.mode,
            "keywords": exercise_content.keywords,
        }
        session.add(exercise_version)
        session.commit()
        session.refresh(exercise_version)
    publish_exercise_version(user, exercise_version.exercise_identity_id, exercise_version.id)
    return exercise_version


class TestPhase2E2EIntegration:
    """End-to-end Phase 2 flow verification."""

    def setup_method(self):
        """Setup for each test method."""
        # Use the patched TestingSessionLocal from conftest for proper isolation
        self.session = SessionLocal()

        # Create user in this session
        user = create_user("test@example.com", "password123", "Test User")
        self.user_id = user.id
        self.session.commit()

        # Load the user object
        self.user = self.session.query(User).filter(User.id == self.user_id).first()
        assert self.user is not None

        # Ensure profile has a future_goal for mission generation
        profile = self.session.query(Profile).filter(Profile.user_id == self.user_id).first()
        if profile:
            profile.future_goal = "Learn Python programming"
            self.session.commit()
        else:
            profile = Profile(user_id=self.user_id, future_goal="Learn Python programming")
            self.session.add(profile)
            self.session.commit()

        # Create access token
        import app.core.security as sec_mod
        sec_mod.refresh_settings()
        access_token, _ = create_access_token_for_user(self.user)

        # Create test client with auth header using the same session
        import app.core.security as sec_mod
        sec_mod.refresh_settings()  # ensure test SECRET_KEY is active
        from app.core.dependencies import get_db, _get_session
        from app.core import dependencies as deps

        def override_get_db():
            try:
                yield self.session
            finally:
                pass
        def override_get_session():
            # _get_session is called directly (not via DI), so return session directly
            return self.session

        from app.main import app
        app.dependency_overrides[get_db] = override_get_db
        deps._get_session = override_get_session
        # CRITICAL: load_user_context imports get_db at module load time, so we must patch it there too
        import app.core.dependencies as core_deps
        core_deps.get_db = override_get_db

        from fastapi.testclient import TestClient
        self.client = TestClient(app)
        self.client.headers.update({"Authorization": f"Bearer {access_token}"})

    def teardown_method(self):
        """Cleanup after each test method."""
        from app.main import app
        from app.core.dependencies import get_db
        app.dependency_overrides.clear()
        # Clear the database for next test
        from backend.tests.conftest import _truncate_all_tables
        _truncate_all_tables(self.session)
        self.session.close()

    def test_full_phase2_flow(self):
        """Test the complete Phase 2 content -> mission -> evidence -> progress flow."""

        # ============================================================
        # STEP 1: Create published ExerciseVersion
        # ============================================================
        print("\n=== STEP 1: Create published ExerciseVersion ===")

        # Create skill
        skill = create_test_skill(self.session, self.user, "Python Basics")
        print(f"[OK] Created skill: {skill.canonical_key}")

        # Create first exercise (exact_short_answer)
        ex1_version = create_test_exercise(
            self.session, self.user, skill,
            prompt="What is 2 + 2?",
            correct_answer="4",
            exercise_type="exact_short_answer",
            difficulty="beginner"
        )
        print(f"[OK] Created exercise 1: {ex1_version.id} (v{ex1_version.version_number})")
        print(f"  Identity: {ex1_version.exercise_identity_id}")
        print(f"  Type: {ex1_version.content_json.get('type')}")

        # Create second exercise (different content)
        ex2_version = create_test_exercise(
            self.session, self.user, skill,
            prompt="What is the capital of France?",
            correct_answer="Paris",
            exercise_type="exact_short_answer",
            difficulty="beginner"
        )
        print(f"[OK] Created exercise 2: {ex2_version.id} (v{ex2_version.version_number})")

        # Verify both exercises are published and accessible via API
        print(f"  Checking exercise 1: identity={ex1_version.exercise_identity_id}, version={ex1_version.id}")
        print(f"  Exercise identity ID type: {type(ex1_version.exercise_identity_id)}")

        # Check what the API endpoint would do
        from app.modules.content.persistence import get_published_exercise
        pub = get_published_exercise(ex1_version.exercise_identity_id)
        print(f"  Published exercise from persistence: {pub}")
        if pub:
            print(f"  Pub version id: {pub.id}, expected: {ex1_version.id}")

        # Check the actual API path
        url = f"/api/v1/content/exercises/{ex1_version.exercise_identity_id}"
        print(f"  Calling URL: {url}")

        # First test without auth to see if it's an auth issue
        # The client has auth header already
        print(f"  Client headers: {dict(self.client.headers)}")
        response = self.client.get(url)
        print(f"  Response status: {response.status_code}")
        if response.status_code != 200:
            print(f"  Response: {response.status_code} - {response.text}")
            # Check if it's a routing issue
            print(f"  Client base_url: {self.client.base_url}")
            # Check if we can hit a health endpoint
            health_response = self.client.get("/api/v1/content/health")
            print(f"  Health endpoint: {health_response.status_code} - {health_response.text}")
        assert response.status_code == 200, f"Exercise 1 not found: {response.text}"
        ex1_data = response.json()
        assert ex1_data["id"] == str(ex1_version.id)
        print(f"[OK] Exercise 1 accessible via API")

        print(f"  Checking exercise 2: identity={ex2_version.exercise_identity_id}, version={ex2_version.id}")
        response = self.client.get(f"/api/v1/content/exercises/{ex2_version.exercise_identity_id}")
        if response.status_code != 200:
            print(f"  Response: {response.status_code} - {response.text}")
        assert response.status_code == 200, f"Exercise 2 not found: {response.text}"
        ex2_data = response.json()
        assert ex2_data["id"] == str(ex2_version.id)
        print(f"[OK] Exercise 2 accessible via API")

        # ============================================================
        # STEP 2: Create content-aware Mission with exercise_version_id
        # ============================================================
        print("\n=== STEP 2: Create content-aware Mission ===")

        # First, create a roadmap for the user
        roadmap_schema = RoadmapSchema(
            goal="Learn Python programming",
            duration_days=30,
            summary="Master Python basics",
            phases=[
                {"order": 1, "title": "Variables and Types", "description": "Learn variables"},
                {"order": 2, "title": "Control Flow", "description": "Learn if/else"},
            ]
        )
        roadmap = create_new_roadmap_version(
    user=self.user,
    roadmap_or_result=roadmap_schema,
    source="initial",
    modification_request=None,
    change_explanation=None,
)
        print(f"[OK] Created roadmap: {roadmap.id}")

        # Generate missions - we need to manually create one with exercise_version_id
        # The AI generation should ideally pick up published exercises, but for testing
        # we'll directly create a mission with the exercise_version_id

        from app.modules.missions.persistence import create_missions_for_user
        from app.modules.missions.schemas import Mission as MissionSchema

        mission_schema = MissionSchema(
            milestone_index=1,
            mission_type="practice",
            difficulty="beginner",
            title="Practice: What is 2 + 2?",
            description="Submit the correct answer for the addition exercise",
            rationale="Advances milestone 1: Variables and Types",
        )

        # Create mission with exercise_version_id
        missions = create_missions_for_user(
            user=self.user,
            missions=[mission_schema],
            roadmap_id=roadmap.id,
            mission_date=date.today(),
        )
        mission = missions[0]

        # Now manually set the exercise_version_id on the mission
        # (In production, the AI would generate this)
        mission.exercise_version_id = ex1_version.id
        self.session.add(mission)
        self.session.commit()
        self.session.refresh(mission)

        print(f"✓ Created mission: {mission.id}")
        print(f"  exercise_version_id: {mission.exercise_version_id}")
        print(f"  mission_type: {mission.mission_type}")

        # Verify mission stores exact exercise_version_id
        assert mission.exercise_version_id == ex1_version.id
        print(f"✓ Mission stores exact exercise_version_id")

        # ============================================================
        # STEP 3: Complete the mission (creates MissionAttempt)
        # ============================================================
        print("\n=== STEP 3: Complete the mission ===")

        attempt = complete_mission_for_user(self.user, mission.id)
        print(f"✓ Mission completed, attempt: {attempt.id}")
        assert attempt.status == "completed"

        # Verify mission is marked completed
        self.session.refresh(mission)
        assert mission.is_completed == True
        print(f"✓ Mission marked as completed")

        # ============================================================
        # STEP 4: Submit CORRECT answer -> Evidence row created
        # ============================================================
        print("\n=== STEP 4: Submit correct answer -> Evidence row created ===")

        # Submit exercise via API
        submit_payload = {
            "exercise_identity_id": str(ex1_version.exercise_identity_id),
            "exercise_version_id": str(ex1_version.id),
            "answer": {"value": "4"}
        }

        response = self.client.post(
            f"/api/v1/content/exercises/{ex1_version.exercise_identity_id}/submit",
            json=submit_payload
        )
        # DEBUG: Check security settings at submit time
        import app.core.security as sec_mod
        sec_mod.refresh_settings()
        secret = sec_mod._get_secret_key()
        auth_header = self.client.headers.get('authorization', '')
        token = auth_header.replace('Bearer ', '')
        from jose import jwt
        try:
            payload = jwt.decode(token, secret, algorithms=['HS256'])
            print(f"\nDEBUG: Token decoded successfully: {payload}")
        except Exception as e:
            print(f"\nDEBUG: Token decode failed: {e}")
        print(f"DEBUG: Secret key: {secret[:20]}...")
        print(f"DEBUG: Response status: {response.status_code}, body: {response.text}")
        assert response.status_code == 200, f"Submit failed: {response.text}"
        submit_result = response.json()

        print(f"✓ Submit response: correct={submit_result['correct']}, score={submit_result['score']}")
        print(f"  Evidence ID: {submit_result['evidence_id']}")

        assert submit_result["correct"] == True
        assert submit_result["score"] == 1.0
        assert "evidence_id" in submit_result

        # Verify Evidence row created in database
        evidence_row = self.session.query(Evidence).filter(
            Evidence.id == uuid.UUID(submit_result["evidence_id"])
        ).first()
        assert evidence_row is not None
        print(f"✓ Evidence row created in DB")
        print(f"  user_id: {evidence_row.user_id}")
        print(f"  exercise_identity_id: {evidence_row.exercise_identity_id}")
        print(f"  exercise_version_id: {evidence_row.exercise_version_id}")
        print(f"  evaluation_result: {evidence_row.evaluation_result}")

        # Verify evidence links to exact version
        assert evidence_row.exercise_version_id == ex1_version.id
        assert evidence_row.exercise_identity_id == ex1_version.exercise_identity_id
        assert evidence_row.evaluation_result.get("matched") == True
        print(f"✓ Evidence references exact exercise_version_id")

        # ============================================================
        # STEP 5: +15 XP for that exercise_version
        # ============================================================
        print("\n=== STEP 5: +15 XP for exercise_version ===")

        # Recalc XP
        mission_xp, reflection_xp, evidence_xp = recalc_xp_for_user(self.session, self.user)
        total_xp = mission_xp + reflection_xp + evidence_xp

        print(f"✓ XP breakdown: mission={mission_xp}, reflection={reflection_xp}, evidence={evidence_xp}")
        print(f"  Total XP: {total_xp}")

        # Evidence XP should be 15 (1 distinct correct exercise_version * 15)
        assert evidence_xp == 15, f"Expected evidence_xp=15, got {evidence_xp}"
        # Mission XP should be 10 (1 completed mission * 10)
        assert mission_xp == 10, f"Expected mission_xp=10, got {mission_xp}"
        assert total_xp == 25, f"Expected total_xp=25, got {total_xp}"
        print(f"✓ XP correctly calculated: 15 for evidence + 10 for mission = 25 total")

        # ============================================================
        # STEP 6: Submit same exercise again correctly -> second Evidence row, NO XP increase
        # ============================================================
        print("\n=== STEP 6: Submit same exercise again -> no XP increase ===")

        # Submit again with correct answer
        response = self.client.post(
            f"/api/v1/content/exercises/{ex1_version.exercise_identity_id}/submit",
            json=submit_payload
        )
        assert response.status_code == 200
        submit_result2 = response.json()

        print(f"✓ Second submit: correct={submit_result2['correct']}, evidence_id={submit_result2['evidence_id']}")

        # Verify second Evidence row created
        evidence2 = self.session.query(Evidence).filter(
            Evidence.id == uuid.UUID(submit_result2["evidence_id"])
        ).first()
        assert evidence2 is not None
        assert evidence2.id != evidence_row.id
        print(f"✓ Second Evidence row created (distinct ID)")

        # Recalc XP - should NOT increase (distinct exercise_version_id count is still 1)
        mission_xp2, reflection_xp2, evidence_xp2 = recalc_xp_for_user(self.session, self.user)
        total_xp2 = mission_xp2 + reflection_xp2 + evidence_xp2

        print(f"✓ XP after second submit: mission={mission_xp2}, reflection={reflection_xp2}, evidence={evidence_xp2}")
        print(f"  Total XP: {total_xp2}")

        # Evidence XP should STILL be 15 (DISTINCT exercise_version_id count)
        assert evidence_xp2 == 15, f"Expected evidence_xp=15 (no increase), got {evidence_xp2}"
        assert total_xp2 == 25, f"Expected total_xp=25 (no increase), got {total_xp2}"
        print(f"✓ XP correctly DID NOT increase on duplicate correct submission")

        # ============================================================
        # STEP 7: Submit DIFFERENT exercise correctly -> another +15 XP
        # ============================================================
        print("\n=== STEP 7: Submit different exercise -> +15 XP ===")

        # Submit second exercise
        submit_payload2 = {
            "exercise_identity_id": str(ex2_version.exercise_identity_id),
            "exercise_version_id": str(ex2_version.id),
            "answer": {"value": "Paris"}
        }

        response = self.client.post(
            f"/api/v1/content/exercises/{ex2_version.exercise_identity_id}/submit",
            json=submit_payload2
        )
        assert response.status_code == 200
        submit_result3 = response.json()

        print(f"✓ Third submit (ex2): correct={submit_result3['correct']}, evidence_id={submit_result3['evidence_id']}")

        # Recalc XP - should increase by 15 for new distinct exercise_version
        mission_xp3, reflection_xp3, evidence_xp3 = recalc_xp_for_user(self.session, self.user)
        total_xp3 = mission_xp3 + reflection_xp3 + evidence_xp3

        print(f"✓ XP after third submit: mission={mission_xp3}, reflection={reflection_xp3}, evidence={evidence_xp3}")
        print(f"  Total XP: {total_xp3}")

        # Evidence XP should now be 30 (2 distinct correct exercise_version_ids * 15)
        assert evidence_xp3 == 30, f"Expected evidence_xp=30, got {evidence_xp3}"
        assert total_xp3 == 40, f"Expected total_xp=40, got {total_xp3}"
        print(f"✓ XP correctly increased by 15 for new distinct exercise")

        # ============================================================
        # STEP 8: GET /progress reflects expected derived XP
        # ============================================================
        print("\n=== STEP 8: GET /progress reflects derived XP ===")

        response = self.client.get("/api/v1/progress/")
        assert response.status_code == 200
        progress = response.json()

        print(f"✓ Progress endpoint response:")
        print(f"  growth_score: {progress['growth_score']}")
        print(f"  xp: {progress['xp']}")
        print(f"  level: {progress['level']}")
        print(f"  current_streak: {progress['current_streak']}")
        print(f"  longest_streak: {progress['longest_streak']}")

        # XP should match what we calculated
        assert progress["xp"] == total_xp3 == 40
        print(f"✓ GET /progress returns correct XP: {progress['xp']}")

        # ============================================================
        # STEP 9: Nova UserContext contains practiced skill
        # ============================================================
        print("\n=== STEP 9: Nova UserContext contains practiced skill ===")

        context = load_user_context(self.user)
        print(f"✓ UserContext loaded:")
        print(f"  user_id: {context.user_id}")
        print(f"  name: {context.name}")
        print(f"  growth_score: {context.growth_score}")
        print(f"  level: {context.level}")
        print(f"  skills_practiced: {context.skills_practiced}")


        # Verify skills_practiced contains our skill
        assert context.skills_practiced is not None
        assert len(context.skills_practiced) >= 1, f"Expected skills_practiced to have at least 1 skill, got {context.skills_practiced}"

        practiced_skill = None
        for skill_entry in context.skills_practiced:
            if skill_entry["canonical_key"] == skill.canonical_key:
                practiced_skill = skill_entry
                break

        assert practiced_skill is not None, f"Skill {skill.canonical_key} not found in skills_practiced"
        print(f"✓ Nova UserContext contains practiced skill:")
        print(f"  canonical_key: {practiced_skill['canonical_key']}")
        print(f"  title: {practiced_skill['title']}")
        print(f"  attempt_count: {practiced_skill['attempt_count']}")
        print(f"  latest_correct: {practiced_skill['latest_correct']}")

        # Verify attempt_count is 2 (two correct submissions for ex1 + one for ex2, but only 1 skill)
        assert practiced_skill["attempt_count"] >= 2
        print(f"✓ Attempt count correctly aggregated")

        # ============================================================
        # STEP 10: Repeated calls are deterministic
        # ============================================================
        print("\n=== STEP 10: Repeated calls are deterministic ===")

        # Call progress endpoint multiple times
        for i in range(3):
            response = self.client.get("/api/v1/progress/")
            assert response.status_code == 200
            p = response.json()
            assert p["xp"] == 40
            assert p["growth_score"] == progress["growth_score"]
            assert p["level"] == progress["level"]
            print(f"  Call {i+1}: xp={p['xp']}, growth={p['growth_score']}, level={p['level']}")

        print(f"✓ Repeated calls return identical results")

        # Call load_user_context multiple times
        for i in range(3):
            ctx = load_user_context(self.user)
            assert ctx.growth_score == context.growth_score
            assert ctx.level == context.level
            assert len(ctx.skills_practiced) == len(context.skills_practiced)
            print(f"  Context call {i+1}: growth={ctx.growth_score}, skills={len(ctx.skills_practiced)}")

        print(f"✓ Repeated context loads are deterministic")

        # ============================================================
        # VERIFICATION: Failed submission produces no content XP
        # ============================================================
        print("\n=== VERIFICATION: Failed submission -> no content XP ===")

        # Submit wrong answer
        wrong_payload = {
            "exercise_identity_id": str(ex1_version.exercise_identity_id),
            "exercise_version_id": str(ex1_version.id),
            "answer": {"value": "5"}  # Wrong answer
        }

        response = self.client.post(
            f"/api/v1/content/exercises/{ex1_version.exercise_identity_id}/submit",
            json=wrong_payload
        )
        assert response.status_code == 200
        wrong_result = response.json()

        print(f"✓ Wrong answer submit: correct={wrong_result['correct']}, score={wrong_result['score']}")
        assert wrong_result["correct"] == False
        assert wrong_result["score"] == 0.0

        # Recalc XP - should NOT change
        mission_xp4, reflection_xp4, evidence_xp4 = recalc_xp_for_user(self.session, self.user)
        total_xp4 = mission_xp4 + reflection_xp4 + evidence_xp4

        print(f"✓ XP after wrong submit: mission={mission_xp4}, evidence={evidence_xp4}, total={total_xp4}")

        # Evidence XP should remain 30 (only counts correct distinct exercise_versions)
        assert evidence_xp4 == 30
        assert total_xp4 == 40
        print(f"✓ Failed submission correctly produces NO content XP")

        # ============================================================
        # VERIFICATION: Existing mission/reflection XP remains intact
        # ============================================================
        print("\n=== VERIFICATION: Mission/reflection XP intact ===")

        # Mission XP should still be 10
        assert mission_xp4 == 10
        print(f"✓ Mission XP ({mission_xp4}) remains intact")

        # Add a reflection to test reflection XP
        from app.modules.missions.integration import create_reflection_for_user
        from app.modules.missions.schemas import Reflection as ReflectionSchema

        reflection = create_reflection_for_user(
            self.user,
            mission.id,
            ReflectionSchema(content="This exercise helped me understand basic addition.")
        )
        print(f"✓ Created reflection: {reflection.id}")

        # Recalc XP
        mission_xp5, reflection_xp5, evidence_xp5 = recalc_xp_for_user(self.session, self.user)
        total_xp5 = mission_xp5 + reflection_xp5 + evidence_xp5

        print(f"✓ XP after reflection: mission={mission_xp5}, reflection={reflection_xp5}, evidence={evidence_xp5}")
        print(f"  Total XP: {total_xp5}")

        # Reflection XP should be +5
        assert reflection_xp5 == 5
        # Mission XP should still be 10
        assert mission_xp5 == 10
        # Evidence XP should still be 30
        assert evidence_xp5 == 30
        # Total should be 45
        assert total_xp5 == 45
        print(f"✓ All XP components correctly additive: 10 + 5 + 30 = 45")

        # Verify progress endpoint reflects this
        response = self.client.get("/api/v1/progress/")
        assert response.status_code == 200
        progress2 = response.json()
        assert progress2["xp"] == 45
        print(f"✓ GET /progress reflects updated XP: {progress2['xp']}")

        print("\n" + "="*60)
        print("🎉 ALL PHASE 2 INTEGRATION TESTS PASSED!")
        print("="*60)


if __name__ == "__main__":
    # Run with pytest or directly
    test = TestPhase2E2EIntegration()
    test.setup_method()
    try:
        test.test_full_phase2_flow()
    finally:
        test.teardown_method()