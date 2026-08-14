"""Debug script for Phase 2.9c validation issue."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import json
from app.modules.evaluations.schemas import AttemptQualityOutput

# Test the mock provider's output
data = {
    "score": 75,
    "evidence_strength": "moderate",
    "feedback": "The attempt shows reasonable progress.",
    "strengths": ["Clear focus", "Good effort"],
    "concerns": ["Could be more thorough"],
}

try:
    out = AttemptQualityOutput.model_validate(data)
    print("SUCCESS:", out)
except Exception as e:
    print("ERROR:", type(e).__name__, str(e))

# Now test the full flow with the mock provider
print("\n--- Testing mock provider ---")
from app.modules.ai import providers as ai_providers
from app.modules.ai.providers import ProviderResult

original_complete = ai_providers.complete

def _fake_complete(messages):
    sys_content = ""
    for m in messages:
        if m.get("role") == "system":
            sys_content = str(m.get("content", ""))
            break
    print("System prompt contains 'attempt':", "attempt" in sys_content.lower())
    print("System prompt (first 200 chars):", sys_content[:200])
    if "attempt" in sys_content.lower() or "ATTEMPT" in sys_content:
        content = json.dumps(data)
    else:
        content = json.dumps({
            "score": 80,
            "specificity": 75,
            "depth": 70,
            "actionable_insight": 85,
            "feedback": "The reflection is thoughtful and specific.",
            "strengths": ["Honest self-assessment"],
            "suggestions": ["Consider next steps"],
        })
    return ProviderResult(content=content, provider="mock", model="mock-1")

ai_providers.complete = _fake_complete

# Now test the service
from app.modules.evaluations.service import evaluate_attempt_quality
from app.modules.evaluations.persistence import create_pending_evaluation
from app.modules.evaluations.models import EVAL_TYPE_ATTEMPT_QUALITY, STATUS_COMPLETED, STATUS_FAILED
from app.modules.users.models import User
from app.database.base import Base
from app.database.session import SessionLocal
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Create in-memory SQLite
from sqlalchemy.dialects import sqlite
from sqlalchemy.types import JSON

# Patch JSONB for SQLite
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.dialects.postgresql import JSONB

@compiles(JSONB, "sqlite")
def compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"

engine = create_engine("sqlite:///:memory:")
Base.metadata.create_all(engine)
TestSession = sessionmaker(bind=engine)

# Create user
s = TestSession()
user = User(email="test@example.com", hashed_password="x", is_active=True)
s.add(user)
s.commit()
user_id = int(user.id)
s.close()

# Create a mission attempt
from app.modules.missions.models import Mission, MissionAttempt
from app.modules.missions.persistence import create_missions_for_user, complete_mission_for_user
from app.modules.roadmap.persistence import save_roadmap_for_user

s = TestSession()
user = s.get(User, user_id)
roadmap = save_roadmap_for_user(user, {
    "goal": "Learn Python",
    "duration_weeks": 4,
    "weekly_time_minutes": 120,
    "skill_level": "beginner",
})
missions = create_missions_for_user(
    user=user,
    missions=[{
        "title": "Test Mission",
        "description": "Test description",
        "mission_type": "learning",
        "difficulty": "easy",
        "rationale": "Test rationale",
    }],
    roadmap_id=None,
    mission_date=None,
)
mission = missions[0]
attempt = complete_mission_for_user(user, int(mission.id))
s.close()

# Now evaluate
s = TestSession()
user = s.get(User, user_id)
mission = s.get(Mission, int(mission.id))
attempt = s.get(MissionAttempt, int(attempt.id))

result = evaluate_attempt_quality(user=user, mission=mission, attempt=attempt)
print(f"\nResult status: {result.status}")
print(f"Result score: {result.score}")
print(f"Result error_message: {result.error_message}")
print(f"Result validated_output: {result.validated_output}")
print(f"Result raw_ai_output: {result.raw_ai_output}")

ai_providers.complete = original_complete
