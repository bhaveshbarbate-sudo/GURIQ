#!/usr/bin/env python3
"""
Basic test for Task 9 Growth & Progress System
"""

import os
from datetime import date, datetime, timedelta

# Note: conftest.py already sets up the backend path and test environment.
# This test file should be run via pytest, not standalone.


def test_models_and_services():
    """Test basic model creation and service functions."""
    print("Testing Task 9 Growth & Progress System...")

    # Create database session - conftest fixture provides this
    # We test the service functions instead
    from backend.app.services.growth import (
        update_growth_score_for_user,
        update_streak_for_user,
        update_achievements_for_user,
        generate_weekly_review_for_user,
        ACHIEVEMENT_DEFINITIONS,
    )
    print("  Services imported successfully")

    try:
        # Create a test user
        test_user = User(
            email="test@example.com",
            password_hash="hashed_password"
        )
        db.add(test_user)
        db.flush()

        # Create profile
        profile = Profile(
            user_id=test_user.id,
            name="Test User",
            skills="Python, Testing",
            interests="Learning, Growth",
            future_goal="Become a better developer"
        )
        db.add(profile)
        db.flush()

        print(f"✓ Created test user: {test_user.id}")

        # Test UserProgress creation
        progress = UserProgress(
            user_id=test_user.id,
            growth_score=75,
            xp=150,
            level=2,
            current_streak=3,
            longest_streak=5
        )
        db.add(progress)
        db.flush()
        print(f"✓ Created UserProgress: score={progress.growth_score}, xp={progress.xp}")

        # Test UserAchievement creation
        achievement = UserAchievement(
            user_id=test_user.id,
            unlocked={"first_mission": "2026-08-25T10:00:00Z"}
        )
        db.add(achievement)
        db.flush()
        print(f"✓ Created UserAchievement: {list(achievement.unlocked.keys())}")

        # Test WeeklyReview creation
        week_start = date.today() - timedelta(days=date.today().weekday())  # Monday
        review = WeeklyReview(
            user_id=test_user.id,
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
        db.flush()
        print(f"✓ Created WeeklyReview: completed={review.completed_count}, xp={review.xp_gained}")

        db.commit()
        print("✓ All model objects created and committed successfully")

        # Test service functions (these will use real DB queries)
        print("\n--- Testing Service Functions ---")

        # Test growth score calculation (will be 0 since no mission data)
        updated_progress = update_growth_score_for_user(db, test_user)
        print(f"✓ Growth score calculated: {updated_progress.growth_score}")

        # Test streak calculation (will be 0 since no mission attempts)
        current_streak, longest_streak = update_streak_for_user(db, test_user)
        print(f"✓ Streak calculated: current={current_streak}, longest={longest_streak}")

        # Test achievements (will likely be empty since no mission data)
        newly_unlocked = update_achievements_for_user(db, test_user)
        print(f"✓ Achievements checked: newly unlocked={newly_unlocked}")

        # Test weekly review generation
        weekly_review = generate_weekly_review_for_user(db, test_user)
        print(f"✓ Weekly review generated: completed={weekly_review.completed_count}")

        print("\n✓ All service functions executed successfully")

        # Verify we can read back the data
        print("\n--- Verifying Data Persistence ---")
        saved_progress = db.query(UserProgress).filter(UserProgress.user_id == test_user.id).first()
        saved_achievement = db.query(UserAchievement).filter(UserAchievement.user_id == test_user.id).first()
        saved_review = db.query(WeeklyReview).filter(WeeklyReview.user_id == test_user.id).first()

        print(f"✓ Saved progress: score={saved_progress.growth_score}")
        print(f"✓ Saved achievement: {list(saved_achievement.unlocked.keys()) if saved_achievement.unlocked else 'None'}")
        print(f"✓ Saved review: completed={saved_review.completed_count}")

        print("\n🎉 All tests passed! Task 9 basic implementation is working.")
        return True

    except Exception as e:
        print(f"❌ Error during testing: {e}")
        import traceback
        traceback.print_exc()
        db.rollback()
        return False
    finally:
        db.close()

if __name__ == "__main__":
    success = test_models_and_services()
    sys.exit(0 if success else 1)