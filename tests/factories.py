"""
Test factories for creating deterministic test data.
Provides factory functions for all major models in the GURIQ system.
"""

import uuid
from datetime import datetime
from typing import Optional, Any

from sqlalchemy.orm import Session

from app.modules.users.models import User, Profile
from app.modules.roadmap.models import Roadmap, RoadmapPhase
from app.modules.missions.models import Mission, MissionAttempt, Reflection
from app.core.security import hash_password


class UserFactory:
    """Factory for creating User instances with deterministic data."""

    @staticmethod
    def create(
        session: Session,
        email: Optional[str] = None,
        password: str = "Password123!",
    ) -> User:
        """Create a user with deterministic or overridden data.

        Note: the ``is_active`` / ``is_verified`` / ``full_name`` parameters
        were removed in Phase 0. They no longer exist on the ``User`` model
        (which carries only id, email, password_hash, created_at,
        updated_at), so passing them raised
        ``TypeError: 'is_active' is an invalid keyword argument for User``
        for every caller.
        """
        if email is None:
            email = f"user_{uuid.uuid4().hex[:8]}@test.com"

        user = User(
            email=email,
            password_hash=hash_password(password),
        )

        session.add(user)
        session.commit()
        session.refresh(user)
        return user

    @staticmethod
    def create_batch(
        session: Session,
        count: int,
        email_pattern: str = "user_{i}@test.com",
    ) -> list[User]:
        """Create multiple users at once."""
        users = []
        for i in range(count):
            email = email_pattern.format(i=i, uuid=uuid.uuid4().hex[:8])
            user = UserFactory.create(session, email=email)
            users.append(user)
        return users


class ProfileFactory:
    """Factory for creating Profile instances with deterministic data."""

    @staticmethod
    def create(
        session: Session,
        user_id: int,
        name: Optional[str] = None,
        age: Optional[int] = None,
        skills: Optional[str] = None,
        interests: Optional[str] = None,
        future_goal: Optional[str] = None,
        bio: Optional[str] = None,
    ) -> Profile:
        """Create a profile with deterministic or overridden data."""
        if name is None:
            name = f"User {uuid.uuid4().hex[:6]}"
        if future_goal is None:
            future_goal = "To become a successful software engineer"

        profile = Profile(
            user_id=user_id,
            name=name,
            age=age or 25,
            skills=skills or "Python, JavaScript, SQL",
            interests=interests or "Technology, Learning, Innovation",
            future_goal=future_goal,
            bio=bio or f"Test user profile created at {datetime.utcnow()}",
        )
        session.add(profile)
        session.commit()
        session.refresh(profile)
        return profile


class RoadmapFactory:
    """Factory for creating Roadmap instances with deterministic data."""

    @staticmethod
    def create(
        session: Session,
        user_id: int,
        goal: Optional[str] = None,
        duration_days: int = 90,
        summary: Optional[str] = None,
        is_active: bool = True,
        version_number: int = 1,
        source: str = "initial",
    ) -> Roadmap:
        """Create a roadmap with deterministic or overridden data."""
        if goal is None:
            goal = f"Test Goal {uuid.uuid4().hex[:6]}"
        if summary is None:
            summary = "A test roadmap for development purposes"

        roadmap = Roadmap(
            user_id=user_id,
            goal=goal,
            duration_days=duration_days,
            summary=summary,
            is_active=is_active,
            version_number=version_number,
            source=source,
        )
        session.add(roadmap)
        session.commit()
        session.refresh(roadmap)
        return roadmap

    @staticmethod
    def create_with_phases(
        session: Session,
        user_id: int,
        num_phases: int = 3,
        **kwargs
    ) -> Roadmap:
        """Create a roadmap with associated phases."""
        roadmap = RoadmapFactory.create(session, user_id=user_id, **kwargs)

        for i in range(num_phases):
            phase = RoadmapPhase(
                roadmap_id=roadmap.id,
                phase_number=i + 1,
                title=f"Phase {i + 1}",
                description=f"Description for phase {i + 1}",
                duration_days=kwargs.get("duration_days", 90) // num_phases,
            )
            session.add(phase)

        session.commit()
        return roadmap


class MissionFactory:
    """Factory for creating Mission instances with deterministic data."""

    MISSION_TYPES = ["learn", "practice", "build", "reflect", "progress_update"]
    DIFFICULTIES = ["beginner", "intermediate", "advanced"]

    @staticmethod
    def create(
        session: Session,
        user_id: int,
        roadmap_id: Optional[int] = None,
        milestone_index: int = 1,
        mission_type: str = "learn",
        difficulty: str = "beginner",
        title: Optional[str] = None,
        description: Optional[str] = None,
        rationale: Optional[str] = None,
        is_completed: bool = False,
    ) -> Mission:
        """Create a mission with deterministic or overridden data."""
        if title is None:
            title = f"Test Mission {uuid.uuid4().hex[:6]}"
        if description is None:
            description = "A test mission for development purposes"
        if rationale is None:
            rationale = "This mission helps you progress toward your goal"

        if mission_type not in MissionFactory.MISSION_TYPES:
            mission_type = "learn"
        if difficulty not in MissionFactory.DIFFICULTIES:
            difficulty = "beginner"

        mission = Mission(
            user_id=user_id,
            roadmap_id=roadmap_id,
            milestone_index=milestone_index,
            mission_type=mission_type,
            difficulty=difficulty,
            title=title,
            description=description,
            rationale=rationale,
            is_completed=is_completed,
        )
        session.add(mission)
        session.commit()
        session.refresh(mission)
        return mission

    @staticmethod
    def create_attempt(
        session: Session,
        mission_id: int,
        user_id: int,
        status: str = "started",
    ) -> MissionAttempt:
        """Create a mission attempt."""
        attempt = MissionAttempt(
            mission_id=mission_id,
            user_id=user_id,
            status=status,
            started_at=datetime.utcnow(),
        )
        session.add(attempt)
        session.commit()
        session.refresh(attempt)
        return attempt

    @staticmethod
    def create_reflection(
        session: Session,
        attempt_id: int,
        user_id: int,
        content: Optional[str] = None,
    ) -> Reflection:
        """Create a reflection on a mission attempt."""
        if content is None:
            content = f"Test reflection created at {datetime.utcnow()}"

        reflection = Reflection(
            attempt_id=attempt_id,
            user_id=user_id,
            content=content,
        )
        session.add(reflection)
        session.commit()
        session.refresh(reflection)
        return reflection


class ConversationFactory:
    """Factory for creating AI conversation instances."""

    @staticmethod
    def create(
        session: Session,
        user_id: int,
        title: Optional[str] = None,
    ):
        """Create an AI conversation."""
        from app.modules.ai.models import Conversation

        if title is None:
            title = f"Test Conversation {uuid.uuid4().hex[:6]}"

        conversation = Conversation(
            user_id=user_id,
            title=title,
        )
        session.add(conversation)
        session.commit()
        session.refresh(conversation)
        return conversation


class MemoryNodeFactory:
    """Factory for creating MemoryNode instances."""

    @staticmethod
    def create(
        session: Session,
        user_id: int,
        node_type: str = "insight",
        content: Optional[str] = None,
        embedding: Optional[list] = None,
    ):
        """Create a memory node."""
        from app.modules.memory.models import MemoryNode

        if content is None:
            content = f"Test memory content {uuid.uuid4().hex[:6]}"
        if embedding is None:
            from app.modules.ai.embedding import _mock_embedding
            embedding = _mock_embedding(content, 1536)

        node = MemoryNode(
            user_id=user_id,
            node_type=node_type,
            content=content,
            embedding=embedding,
        )
        session.add(node)
        session.commit()
        session.refresh(node)
        return node


__all__ = [
    "UserFactory",
    "ProfileFactory",
    "RoadmapFactory",
    "MissionFactory",
    "ConversationFactory",
    "MemoryNodeFactory",
]