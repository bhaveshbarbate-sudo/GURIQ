#!/usr/bin/env python
"""
Seed deterministic test data for visual regression testing.
Creates a test user with missions, roadmap, progress, achievements,
weekly reviews, and Nova conversations matching reference images.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, date, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

# Import all models to ensure they're registered
from app.models.user_progress import UserProgress, UserAchievement, WeeklyReview
from app.modules.users.models import User
from app.modules.auth.models import VerificationToken, PasswordResetToken, RefreshToken
from app.modules.roadmap.models import Roadmap, RoadmapPhase
from app.modules.missions.models import Mission, MissionAttempt, Reflection
from app.modules.ai.models import Conversation, Message as AIMessage
from app.modules.content.models import (
    SkillIdentity, SkillVersion, SkillPublication, SkillPrerequisite,
    LessonIdentity, LessonVersion, LessonPublication, LessonSkill, LessonConcept,
    ExerciseIdentity, ExerciseVersion, ExercisePublication, ExerciseSkill, Concept
)

# Password hashing
from app.core.security import hash_password, verify_password

# Test user data
TEST_EMAIL = "visual-test@guriq.app"
TEST_PASSWORD = "VisualTest123!"
TEST_NAME = "Alex Chen"

def canonical_hash(content: dict, dependencies: dict = None) -> str:
    """Deterministic SHA256 over canonical JSON."""
    payload = {"content": content, "dependencies": dependencies or {}}
    encoded = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def seed_visual_test_data():
    engine = create_engine("postgresql://postgres:testpass123@localhost:5434/guriq_rls_test")

    with Session(engine) as session:
        # Create test user
        print("Creating test user...")
        user = User(
            email=TEST_EMAIL,
            password_hash=hash_password(TEST_PASSWORD),
            is_verified=True
        )
        session.add(user)
        try:
            session.commit()
            print(f"Created user: {user.id}")
        except IntegrityError:
            session.rollback()
            user = session.query(User).filter(User.email == TEST_EMAIL).first()
            if user:
                print(f"User already exists: {user.id}")
            else:
                raise

        # Create profile
        print("Creating profile...")
        from app.modules.users.models import Profile
        profile = session.query(Profile).filter(Profile.user_id == user.id).first()
        if not profile:
            profile = Profile(
                user_id=user.id,
                name=TEST_NAME,
                age=28,
                skills="TypeScript, React, Node.js, Python",
                interests="AI, Machine Learning, Full-stack development",
                future_goal="Become an AI Engineer at a top tech company"
            )
            session.add(profile)
            session.commit()
            print("Created profile")
        else:
            print("Profile already exists")

        # Create roadmap
        print("Creating roadmap...")
        phases_data = [
            {"order": 1, "title": "ML Foundations & Python Mastery", "description": "Master Python for ML, understand core ML concepts, and build your first models with scikit-learn."},
            {"order": 2, "title": "Deep Learning with PyTorch", "description": "Learn neural networks, CNNs, RNNs, and transformers. Build and train models on real datasets."},
            {"order": 3, "title": "MLOps & Production Deployment", "description": "Deploy models with Docker, FastAPI, and Kubernetes. Implement monitoring, CI/CD, and model versioning."}
        ]
        roadmap = session.query(Roadmap).filter(Roadmap.user_id == user.id, Roadmap.is_active == True).first()
        if not roadmap:
            roadmap = Roadmap(
                user_id=user.id,
                goal="Become an AI Engineer",
                duration_days=90,
                summary="A focused 90-day path from full-stack developer to AI Engineer, covering ML fundamentals, model deployment, and production systems.",
                phases_data=phases_data,
                is_active=True,
                version_number=1,
                source="ai"
            )
            session.add(roadmap)
            session.commit()
            print(f"Created roadmap: {roadmap.id}")
        else:
            print("Roadmap already exists")
            # Update phases_data to match reference
            roadmap.phases_data = phases_data
            session.commit()

        # Create roadmap phases
        print("Creating roadmap phases...")
        for i, phase_data in enumerate(phases_data):
            phase = session.query(RoadmapPhase).filter(
                RoadmapPhase.roadmap_id == roadmap.id,
                RoadmapPhase.order == i + 1
            ).first()
            if not phase:
                phase = RoadmapPhase(
                    roadmap_id=roadmap.id,
                    title=phase_data["title"],
                    description=phase_data["description"],
                    order=i + 1
                )
                session.add(phase)
            else:
                # Update to match reference
                phase.title = phase_data["title"]
                phase.description = phase_data["description"]
        session.commit()
        print("Created/updated roadmap phases")

        # Create missions for today
        print("Creating missions...")
        today = date.today()
        missions_data = [
            {
                "mission_date": today,
                "mission_type": "learning",
                "difficulty": "Medium",
                "title": "Build a REST API with Node.js",
                "description": "Create a complete REST API with Express.js including authentication, validation, and error handling. Focus on clean architecture and proper separation of concerns.",
                "rationale": "APIs are the backbone of modern applications. This will strengthen your backend skills for the AI Engineer path.",
                "is_completed": False
            },
            {
                "mission_date": today,
                "mission_type": "practice",
                "difficulty": "Easy",
                "title": "Review TypeScript Generics",
                "description": "Complete the TypeScript generics exercises. Focus on constraint syntax, conditional types, and mapped types.",
                "rationale": "Strong TypeScript skills are essential for building maintainable AI applications.",
                "is_completed": True
            },
            {
                "mission_date": today,
                "mission_type": "project",
                "difficulty": "Hard",
                "title": "Deploy ML Model to Production",
                "description": "Take a trained model and deploy it using Docker and FastAPI. Set up monitoring, logging, and health checks.",
                "rationale": "Production ML engineering requires deployment skills. This bridges the gap between model training and real-world impact.",
                "is_completed": False
            }
        ]

        for mdata in missions_data:
            mission = session.query(Mission).filter(
                Mission.user_id == user.id,
                Mission.mission_date == mdata["mission_date"],
                Mission.title == mdata["title"]
            ).first()
            if not mission:
                mission = Mission(
                    user_id=user.id,
                    roadmap_id=roadmap.id,
                    mission_date=mdata["mission_date"],
                    mission_type=mdata["mission_type"],
                    difficulty=mdata["difficulty"],
                    title=mdata["title"],
                    description=mdata["description"],
                    rationale=mdata["rationale"],
                    is_completed=mdata["is_completed"]
                )
                session.add(mission)
        session.commit()
        print("Created missions")

        # Create user progress
        print("Creating user progress...")
        progress = session.query(UserProgress).filter(UserProgress.user_id == user.id).first()
        if not progress:
            progress = UserProgress(
                user_id=user.id,
                growth_score=68,
                xp=1250,
                level=3,
                current_streak=5,
                longest_streak=12
            )
            session.add(progress)
            session.commit()
            print("Created user progress")
        else:
            print("User progress already exists")

        # Create achievements
        print("Creating achievements...")
        achievements = session.query(UserAchievement).filter(UserAchievement.user_id == user.id).first()
        if not achievements:
            achievements = UserAchievement(
                user_id=user.id,
                unlocked={
                    "first_mission": "2024-01-15T10:30:00Z",
                    "week_streak": "2024-01-22T14:15:00Z",
                    "first_reflection": "2024-01-16T09:00:00Z",
                    "level_3_reached": "2024-02-01T16:45:00Z"
                }
            )
            session.add(achievements)
            session.commit()
            print("Created achievements")
        else:
            print("Achievements already exist")

        # Create weekly reviews
        print("Creating weekly reviews...")
        reviews_data = [
            {
                "user_id": user.id,
                "week_start_date": date(2024, 2, 5),
                "completed_count": 3,
                "attempt_count": 4,
                "mean_reflection_score": 85,
                "mean_attempt_score": 78,
                "xp_gained": 280,
                "streak_current": 5,
                "streak_longest": 12,
                "top_mission_type": "learning"
            },
            {
                "user_id": user.id,
                "week_start_date": date(2024, 1, 29),
                "completed_count": 4,
                "attempt_count": 5,
                "mean_reflection_score": 82,
                "mean_attempt_score": 75,
                "xp_gained": 320,
                "streak_current": 4,
                "streak_longest": 12,
                "top_mission_type": "practice"
            },
            {
                "user_id": user.id,
                "week_start_date": date(2024, 1, 22),
                "completed_count": 2,
                "attempt_count": 3,
                "mean_reflection_score": 78,
                "mean_attempt_score": 72,
                "xp_gained": 180,
                "streak_current": 3,
                "streak_longest": 12,
                "top_mission_type": "learning"
            }
        ]

        for rdata in reviews_data:
            review = session.query(WeeklyReview).filter(
                WeeklyReview.user_id == rdata["user_id"],
                WeeklyReview.week_start_date == rdata["week_start_date"]
            ).first()
            if not review:
                review = WeeklyReview(**rdata)
                session.add(review)
        session.commit()
        print("Created weekly reviews")

        # Create Nova conversations
        print("Creating Nova conversations...")
        conv_data = [
            {
                "user_id": user.id,
                "title": "Planning my AI Engineer roadmap",
                "messages": [
                    {"role": "user", "content": "I want to transition from full-stack development to AI Engineering. Can you help me create a 90-day roadmap?"},
                    {"role": "assistant", "content": "Absolutely! I'll help you build a focused 90-day roadmap. Based on your full-stack background, we'll focus on three phases: ML Foundations (30 days), Deep Learning with PyTorch (35 days), and MLOps/Production Deployment (25 days). Let me break this down..."},
                    {"role": "user", "content": "That sounds great. What should I focus on in the first week?"},
                    {"role": "assistant", "content": "Week 1: Python for ML mastery. Focus on NumPy, Pandas, Matplotlib/Seaborn, and scikit-learn basics. Complete the 'Python for Data Science' exercises on your platform. Set up your environment with Jupyter and virtual environments."}
                ]
            },
            {
                "user_id": user.id,
                "title": "Understanding transformer architecture",
                "messages": [
                    {"role": "user", "content": "Can you explain the transformer architecture in simple terms?"},
                    {"role": "assistant", "content": "The transformer is a neural network architecture that uses self-attention mechanisms instead of recurrence. It processes all tokens in parallel, making it much faster to train than RNNs. Key components: multi-head attention, positional encoding, feed-forward networks, and layer normalization."}
                ]
            },
            {
                "user_id": user.id,
                "title": "Career transition advice",
                "messages": [
                    {"role": "user", "content": "What skills should I prioritize for an AI Engineering role?"},
                    {"role": "assistant", "content": "Prioritize: 1) Python mastery (NumPy, PyTorch), 2) ML fundamentals (supervised/unsupervised learning), 3) Deep learning (CNNs, RNNs, Transformers), 4) MLOps (Docker, Kubernetes, CI/CD), 5) System design for ML systems. Your full-stack background gives you an edge in MLOps and system design."}
                ]
            }
        ]

        for cdata in conv_data:
            conv = session.query(Conversation).filter(
                Conversation.user_id == cdata["user_id"],
                Conversation.title == cdata["title"]
            ).first()
            if not conv:
                conv = Conversation(
                    user_id=cdata["user_id"],
                    title=cdata["title"]
                )
                session.add(conv)
                session.flush()  # Get the ID

                for msg in cdata["messages"]:
                    ai_msg = AIMessage(
                        conversation_id=conv.id,
                        role=msg["role"],
                        content=msg["content"]
                    )
                    session.add(ai_msg)
            else:
                print(f"Conversation '{cdata['title']}' already exists")
        session.commit()
        print("Created Nova conversations")

        print("\n[SUCCESS] Visual test data seeded successfully!")
        print(f"Test user: {TEST_EMAIL} / {TEST_PASSWORD}")

if __name__ == "__main__":
    seed_visual_test_data()