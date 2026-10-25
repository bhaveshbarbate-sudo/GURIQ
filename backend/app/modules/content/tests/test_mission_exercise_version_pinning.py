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
from app.modules.missions.persistence import create_missions_for_user
from app.modules.missions.models import Mission
from app.modules.missions.schemas import Mission as MissionSchema
from app.modules.users.models import User
from app.core.security import get_password_hash

@pytest.fixture
def test_user(db_session: Session) -> User:
    """Create a test user with unique email."""
    unique_email = f"test_{uuid.uuid4().hex[:8]}@mission-pinning.test"
    user = User(
        email=unique_email,
        password_hash=get_password_hash("testpass"),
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
