#!/usr/bin/env python3
"""
Test Task 9 Models - simplified version that works with current imports
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'backend'))

from backend.app.database.base import Base
from backend.app.models.user_progress import UserProgress, UserAchievement, WeeklyReview
from backend.app.modules.users.models import User, Profile, UserStats
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

def test_model_creation():
    """Test that models can be created and tables created."""
    print("Testing Task 9 model creation...")

    # Create in-memory SQLite database
    engine = create_engine('sqlite:///:memory:')
    Base.metadata.create_all(engine)

    Session = sessionmaker(bind=engine)
    session = Session()

    try:
        # Create test user
        user = User(
            email="test@example.com",
            password_hash="hashed_password"
        )
        session.add(user)
        session.flush()

        # Create profile
        profile = Profile(
            user_id=user.id,
            name="Test User",
            skills="Python, Testing",
            interests="Learning, Growth",
            future_goal="Become a better developer"
        )
        session.add(profile)
        session.flush()

        # Create user stats (existing)
        stats = UserStats(
            user_id=user.id,
            xp=100,
            level=2,
            streak=3
        )
        session.add(stats)
        session.flush()

        # Test UserProgress creation
        progress = UserProgress(
            user_id=user.id,
            growth_score=75,
            xp=150,
            level=3,
            current_streak=4,
            longest_streak=6
        )
        session.add(progress)
        session.flush()
        print("✓ Created UserProgress: score={}".format(progress.growth_score))

        # Test UserAchievement creation
        achievement = UserAchievement(
            user_id=user.id,
            unlocked={"first_mission": "2026-08-25T10:00:00Z"}
        )
        session.add(achievement)
        session.flush()
        print("✓ Created UserAchievement: keys={}".format(list(achievement.unlocked.keys())))

        # Test WeeklyReview creation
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
        session.add(review)
        session.flush()
        print("✓ Created WeeklyReview: completed={}".format(review.completed_count))

        session.commit()
        print("✓ All model objects created and committed successfully")

        # Verify relationships
        assert len(user.progress) == 1
        assert len(user.achievements) == 1
        assert len(user.weekly_reviews) == 1
        print("✓ Relationships work correctly")

        # Verify we can query them back
        saved_progress = session.query(UserProgress).filter(UserProgress.user_id == user.id).first()
        saved_achievement = session.query(UserAchievement).filter(UserAchievement.user_id == user.id).first()
        saved_review = session.query(WeeklyReview).filter(WeeklyReview.user_id == user.id).first()

        assert saved_progress is not None
        assert saved_achievement is not None
        assert saved_review is not None

        print("✓ Saved progress: score={}".format(saved_progress.growth_score))
        print("✓ Saved achievement keys: {}".format(list(saved_achievement.unlocked.keys())))
        print("✓ Saved review completed: {}".format(saved_review.completed_count))

        print("*** ALL TESTS PASSED ***")
        return True

    except Exception as e:
        print("❌ Error during testing: {}".format(e))
        import traceback
        traceback.print_exc()
        session.rollback()
        return False
    finally:
        session.close()

if __name__ == "__main__":
    success = test_model_creation()
    sys.exit(0 if success else 1)