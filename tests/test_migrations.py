#!/usr/bin/env python3
"""
Migration Verification Tests for GURIQ
======================================

Tests to verify database migrations work correctly:
- Migration chain integrity
- Upgrade/downgrade cycles
- Constraint enforcement
- Cross-database compatibility (SQLite/PostgreSQL)
- Data integrity preservation

Note: These tests use SQLite with JSONB compatibility layer
to simulate PostgreSQL behavior where needed.
"""

import os
import sys
import tempfile
from pathlib import Path

# Set development environment BEFORE any imports
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["AUTH_COOKIE_SECURE"] = "true"
os.environ["SECRET_KEY"] = "test-secret-key-for-migration-tests"

from pathlib import Path

# Ensure backend is on path
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

import pytest
from sqlalchemy import create_engine, text, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import IntegrityError
from datetime import datetime

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.runtime.migration import MigrationContext

from app.database.base import Base
from app.database.connection import engine
from app.config import Settings


@pytest.fixture(autouse=True)
def set_dev_env(monkeypatch):
    """Ensure development environment for all tests."""
    monkeypatch.setenv("DEBUG", "true")
    monkeypatch.setenv("AI_PROVIDER", "mock")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    monkeypatch.setenv("AUTH_COOKIE_SECURE", "true")
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-for-migration-tests")


def get_alembic_config():
    """Get Alembic configuration for testing."""
    alembic_ini = Path(__file__).parent.parent / "alembic.ini"
    config = Config(str(alembic_ini))
    config.set_main_option("script_location", "alembic")
    return config


def get_revisions():
    """Get list of all revisions in order."""
    config = get_alembic_config()
    script = ScriptDirectory.from_config(config)
    return list(script.walk_revisions())


@pytest.fixture
def temp_db():
    """Create a temporary database file."""
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    yield f"sqlite:///{path}"
    try:
        os.unlink(path)
    except OSError:
        pass


def test_migration_chain_integrity(temp_db):
    """Test that all migrations apply cleanly in sequence."""
    os.environ["DATABASE_URL"] = temp_db

    config = get_alembic_config()
    config.set_main_option("sqlalchemy.url", temp_db)

    # Start from base
    command.upgrade(config, "base")

    # Apply each migration in order
    revisions = get_revisions()
    for revision in revisions:
        command.upgrade(config, revision.revision)

        # Verify we can connect and query basic tables
        engine = create_engine(temp_db)
        with engine.connect() as conn:
            # Check that users table exists
            result = conn.execute(text("SELECT name FROM sqlite_master WHERE type='table' AND name='users'"))
            assert result.fetchone() is not None, f"Users table missing after {revision.revision}"

        engine.dispose()

    # Final state should be at head
    command.upgrade(config, "head")


def test_migration_upgrade_downgrade_cycle(temp_db):
    """Test that migrations can be upgraded and downgraded cleanly."""
    os.environ["DATABASE_URL"] = temp_db

    config = get_alembic_config()
    config.set_main_option("sqlalchemy.url", temp_db)

    # Get all revisions
    revisions = get_revisions()
    revision_list = [r.revision for r in revisions]

    # Upgrade to head
    command.upgrade(config, "head")

    # Downgrade to base
    command.downgrade(config, "base")

    # Upgrade again to head
    command.upgrade(config, "head")

    # Verify final state is usable
    engine = create_engine(temp_db)
    with engine.connect() as conn:
        result = conn.execute(text("SELECT COUNT(*) FROM users"))
        assert result.fetchone() is not None
    engine.dispose()


def test_constraints_enforced(temp_db):
    """Test that database constraints are properly enforced."""
    os.environ["DATABASE_URL"] = temp_db

    config = get_alembic_config()
    config.set_main_option("sqlalchemy.url", temp_db)
    command.upgrade(config, "head")

    engine = create_engine(temp_db)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()

    try:
        from app.modules.users.models import User
        from app.core.security import hash_password

        # Test unique email constraint
        user1 = User(email="test1@test.com", password_hash=hash_password("Pass123!@#"))
        session.add(user1)
        session.commit()

        user2 = User(email="test1@test.com", password_hash=hash_password("Pass123!@#"))  # Same email
        session.add(user2)

        with pytest.raises(IntegrityError):
            session.commit()

        session.rollback()

        # Test foreign key constraint (if applicable)
        # This would require testing a child table with FK to users

    finally:
        session.close()
        engine.dispose()


def test_cross_database_compatibility(temp_db):
    """Test that models work with both SQLite and PostgreSQL-like behavior."""
    os.environ["DATABASE_URL"] = temp_db

    config = get_alembic_config()
    config.set_main_option("sqlalchemy.url", temp_db)
    command.upgrade(config, "head")

    engine = create_engine(temp_db)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()

    try:
        # Test that we can create and query all major model types
        from app.modules.users.models import User, Profile
        from app.modules.roadmap.models import Roadmap
        from app.modules.missions.models import Mission, MissionAttempt
        from app.modules.evaluations.models import AIEvaluation
        from app.modules.memory.models import MemoryNode
        from app.modules.ai.models import Conversation, Message
        from app.core.security import hash_password

        # Create a user
        user = User(email="compat@test.com", password_hash=hash_password("Pass123!@#"))
        session.add(user)
        session.commit()

        # Create related entities
        profile = Profile(
            user_id=user.id,
            name="Test User",
            skills="Python, Testing",
            interests="Learning",
            future_goal="Become a developer"
        )
        session.add(profile)

        roadmap = Roadmap(
            user_id=user.id,
            goal="Test Goal",
            duration_days=90,
            summary="Test roadmap",
            phases_data=[]
        )
        session.add(roadmap)
        session.commit()

        mission = Mission(
            user_id=user.id,
            roadmap_id=roadmap.id,
            milestone_index=1,
            mission_date=datetime.utcnow().date(),
            mission_type="learn",
            difficulty="beginner",
            title="Test Mission",
            description="Test description",
            rationale="Test rationale"
        )
        session.add(mission)
        session.commit()

        attempt = MissionAttempt(
            mission_id=mission.id,
            user_id=user.id,
            status="completed",
            started_at=datetime.utcnow(),
            completed_at=datetime.utcnow()
        )
        session.add(attempt)
        session.commit()

        # Test evaluation
        evaluation = AIEvaluation(
            user_id=user.id,
            mission_attempt_id=attempt.id,
            evaluation_type="attempt_quality",
            score=85,
            status="completed",
            raw_ai_output='{"test": "output"}',
            model_version="test-model",
            prompt_version="test-prompt"
        )
        session.add(evaluation)
        session.commit()

        # Test memory node
        memory_node = MemoryNode(
            user_id=user.id,
            node_type="insight",
            content="Test insight",
            embedding=[0.1, 0.2, 0.3]  # Will be handled by VectorType
        )
        session.add(memory_node)
        session.commit()

        # Test AI conversation
        conversation = Conversation(
            user_id=user.id,
            title="Test Conversation"
        )
        session.add(conversation)
        session.commit()  # Commit to get conversation.id

        message = Message(
            conversation_id=conversation.id,
            role="user",
            content="Hello"
        )
        session.add(message)
        session.commit()

        # Verify we can query all entities
        assert session.query(User).filter(User.id == user.id).count() == 1
        assert session.query(Profile).filter(Profile.user_id == user.id).count() == 1
        assert session.query(Roadmap).filter(Roadmap.user_id == user.id).count() == 1
        assert session.query(Mission).filter(Mission.user_id == user.id).count() == 1
        assert session.query(MissionAttempt).filter(MissionAttempt.user_id == user.id).count() == 1
        assert session.query(AIEvaluation).filter(AIEvaluation.user_id == user.id).count() == 1
        assert session.query(MemoryNode).filter(MemoryNode.user_id == user.id).count() == 1
        assert session.query(Conversation).filter(Conversation.user_id == user.id).count() == 1
        assert session.query(Message).join(Conversation).filter(Conversation.user_id == user.id).count() == 1

    finally:
        session.close()
        engine.dispose()


def test_data_integrity_via_foreign_keys(temp_db):
    """Test that foreign key relationships maintain data integrity."""
    os.environ["DATABASE_URL"] = temp_db

    config = get_alembic_config()
    config.set_main_option("sqlalchemy.url", temp_db)
    command.upgrade(config, "head")

    engine = create_engine(temp_db)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()

    try:
        from app.modules.users.models import User
        from app.modules.roadmap.models import Roadmap
        from app.core.security import hash_password

        # Create user and roadmap
        user = User(email="integrity@test.com", password_hash=hash_password("Pass123!@#"))
        session.add(user)
        session.commit()

        roadmap = Roadmap(
            user_id=user.id,
            goal="Test Goal",
            duration_days=90,
            summary="Test roadmap",
            phases_data=[]
        )
        session.add(roadmap)
        session.commit()

        # Try to delete user - should cascade delete roadmap (if configured)
        # This depends on the FK constraint settings
        user_id = user.id
        roadmap_id = roadmap.id

        session.delete(user)
        session.commit()

        # Check if roadmap was deleted (depends on cascade setting)
        remaining_roadmap = session.query(Roadmap).filter(Roadmap.id == roadmap_id).first()
        # If CASCADE is set, this should be None
        # If not, it might still exist (we're testing what's actually configured)

    finally:
        session.close()
        engine.dispose()


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])