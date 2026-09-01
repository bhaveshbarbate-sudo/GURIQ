#!/usr/bin/env python3
"""
Test Task 9 Progress API endpoints using TestClient
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'backend'))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.main import app
from backend.app.database.base import Base
from backend.app.database.session import SessionLocal
from backend.app.modules.users.models import User, Profile
from backend.app.modules.user_progress import UserProgress, UserAchievement, WeeklyReview
from backend.app.core.security import create_access_token
from backend.app.core.dependencies import get_db

def override_get_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

app.dependency_overrides[get_db] = override_get_db

def test_progress_endpoints():
    """Test the progress API endpoints."""
    client = TestClient(app)

    # Create a test user and profile directly in the DB
    from backend.app.database.base import Base
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()

    try:
        # Create user
        user = User(email="test@example.com", password_hash="hashed")
        db.add(user)
        db.flush()

        profile = Profile(
            user_id=user.id,
            name="Test User",
            skills="Python",
            interests="Learning",
            future_goal="Become better"
        )
        db.add(profile)
        db.flush()

        # Create some progress data
        progress = UserProgress(
            user_id=user.id,
            growth_score=75,
            xp=150,
            level=3,
            current_streak=4,
            longest_streak=6
        )
        db.add(progress)

        achievement = UserAchievement(
            user_id=user.id,
            unlocked={"first_mission": "2026-08-25T10:00:00Z"}
        )
        db.add(achievement)

        from datetime import date, datetime
        week_start = date.today()
        review = WeeklyReview(
            user_id=user.id,
            week_start_date=datetime.combine(week_start, datetime.min.time()),
            completed_count=5,
            attempt_count=7,
            mean_reflection_score=85,
            mean_attempt_score=78,
            xp_gained=50,
            streak_current=3,
            streak_longest=5,
            top_mission_type="practice",
            generated_at=datetime.utcnow()
        )
        db.add(review)

        db.commit()
        db.refresh(user)
        print(f"✓ Created test user: {user.id}")

        # Create access token
        access_token = create_access_token(data={"sub": str(user.id)})
        headers = {"Authorization": f"Bearer {access_token}"}

        # Test GET /progress
        response = client.get("/api/v1/progress/", headers=headers)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data["growth_score"] == 75
        assert data["xp"] == 150
        assert data["level"] == 3
        assert data["current_streak"] == 4
        assert data["longest_streak"] == 6
        print("✓ GET /progress/ works")

        # Test GET /progress/achievements
        response = client.get("/api/v1/progress/achievements", headers=headers)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "first_mission" in data["unlocked"]
        assert data["unlocked"]["first_mission"] == "2026-08-25T10:00:00Z"
        print("✓ GET /progress/achievements works")

        # Test GET /progress/weekly_reviews
        response = client.get("/api/v1/progress/weekly_reviews", headers=headers)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list)
        assert len(data) == 1
        review_data = data[0]
        assert review_data["completed_count"] == 5
        assert review_data["xp_gained"] == 50
        print("✓ GET /progress/weekly_reviews works")

        # Test GET /progress/weekly_reviews/{year}_{week}
        today = date.today()
        # Calculate ISO week
        import datetime
        year, week_num, _ = today.isocalendar()
        response = client.get(f"/api/v1/progress/weekly_reviews/{year}_{week_num}", headers=headers)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data["completed_count"] == 5
        print("✓ GET /progress/weekly_reviews/{year}_{week} works")

        print("🎉 ALL API TESTS PASSED")
        return True

    except Exception as e:
        print(f"❌ Error during testing: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        db.close()

if __name__ == "__main__":
    success = test_progress_endpoints()
    sys.exit(0 if success else 1)