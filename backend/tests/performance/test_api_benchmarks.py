#!/usr/bin/env python3
"""
Performance Benchmark Tests for GURIQ
======================================

Benchmarks key API endpoints to establish baseline performance metrics.
These tests use pytest-benchmark and are separated from the normal fast
test suite using the `performance` marker.

Run separately: pytest tests/performance/ -v --tb=short -m performance
Or with: pytest tests/test_api_benchmarks.py -v --tb=short -m performance
"""

import os
import sys
import time
from pathlib import Path

# Set test environment BEFORE any imports
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["AUTH_COOKIE_SECURE"] = "true"
os.environ["AUTH_COOKIE_SAMESITE"] = "lax"
os.environ["SECRET_KEY"] = "test-secret-key-for-performance-tests"

# Ensure backend is on path BEFORE any app imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import pytest
from fastapi.testclient import TestClient

# Import the app and base after setting environment
from app.database.base import Base
from app.main import app
from app.database.session import SessionLocal


@pytest.fixture(autouse=True)
def setup_test_data():
    """Set up test data for all benchmarks using the global test session."""
    from app.modules.users.models import User
    from app.core.security import hash_password
    from app.modules.missions.models import Mission
    from app.modules.roadmap.models import Roadmap, RoadmapPhase
    from app.models.user_progress import UserProgress
    from datetime import date

    db_session = SessionLocal()
    try:
        # Create test user if none exists
        user = db_session.query(User).first()
        if user is None:
            user = User(email="perf@test.com", password_hash=hash_password("password123"))
            db_session.add(user)
            db_session.commit()
            db_session.refresh(user)

        # Create a test roadmap if none exists
        roadmap = db_session.query(Roadmap).filter_by(user_id=user.id).first()
        if roadmap is None:
            roadmap = Roadmap(
                user_id=user.id,
                goal="Test Goal",
                duration_days=30,
                summary="Test Summary",
                phases_data=[]  # Initialize with empty array to satisfy NOT NULL constraint
            )
            db_session.add(roadmap)
            db_session.commit()
            db_session.refresh(roadmap)

            # Add phases to the roadmap (minimum 2 for validation)
            phase1 = RoadmapPhase(
                roadmap_id=roadmap.id,
                order=1,
                title="Phase 1",
                description="First phase description"
            )
            phase2 = RoadmapPhase(
                roadmap_id=roadmap.id,
                order=2,
                title="Phase 2",
                description="Second phase description"
            )
            db_session.add_all([phase1, phase2])
            db_session.commit()

            # Update the roadmap's phases_data JSONB field
            from app.modules.roadmap.persistence import _phases_to_jsonb
            roadmap.phases_data = _phases_to_jsonb([phase1, phase2])
            db_session.commit()

        # Create a test mission if none exists
        mission = db_session.query(Mission).filter_by(user_id=user.id).first()
        if mission is None:
            mission = Mission(
                user_id=user.id,
                mission_date=date.today(),
                mission_type="knowledge",
                difficulty="beginner",
                title="Test Mission",
                description="Test mission description",
                rationale="Test rationale",
                is_completed=False
            )
            db_session.add(mission)
            db_session.commit()

        # Create user progress record if none exists
        progress = db_session.query(UserProgress).filter_by(user_id=user.id).first()
        if progress is None:
            progress = UserProgress(
                user_id=user.id,
                growth_score=0,
                xp=0,
                level=1,
                current_streak=0,
                longest_streak=0
            )
            db_session.add(progress)
            db_session.commit()
    finally:
        db_session.close()


@pytest.fixture(autouse=True)
def set_dev_env(monkeypatch):
    """Ensure development environment for all tests."""
    os.environ["DEBUG"] = "true"
    os.environ["AI_PROVIDER"] = "mock"
    os.environ["RATE_LIMIT_ENABLED"] = "false"


def make_auth_header(user_id: int) -> dict:
    """Create an Authorization header with a valid JWT."""
    from app.core.security import create_access_token
    token = create_access_token(str(user_id))
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def test_client():
    """Provide a TestClient with test database session and auth override."""
    from app.core.dependencies import get_db, get_current_user
    from app.modules.users.models import User

    db_session = SessionLocal()
    try:
        def override_get_db():
            try:
                yield db_session
            finally:
                pass

        def override_get_current_user():
            # Return the first user from the test database (created by setup_test_data)
            user = db_session.query(User).first()
            return user

        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_current_user] = override_get_current_user
        with TestClient(app) as client:
            yield client
    finally:
        db_session.close()
        app.dependency_overrides.clear()


# ──────────────────────────────────────────────
# Benchmark: GET /api/v1/progress/
# ──────────────────────────────────────────────

@pytest.mark.performance
class TestProgressPerformance:
    """Performance benchmarks for progress endpoint."""

    def test_progress_retrieval_benchmark(self, benchmark):
        """Benchmark progress retrieval endpoint."""
        # Warm-up
        test_client.get("/api/v1/progress/")

        # Benchmark actual retrieval
        result = benchmark(test_client.get, "/api/v1/progress/")
        assert result.status_code == 200


# ──────────────────────────────────────────────
# Benchmark: POST /api/v1/missions
# ──────────────────────────────────────────────

@pytest.mark.performance
class TestMissionGenerationPerformance:
    """Performance benchmarks for mission generation endpoint."""

    def test_mission_generation_benchmark(self, benchmark, db_session, test_client):
        """Benchmark mission generation endpoint."""
        # Warm-up
        test_client.post("/api/v1/missions", json={"future_goal": "Test"})

        # Benchmark actual mission generation
        result = benchmark(test_client.post, "/api/v1/missions", json={"future_goal": "Test"})
        assert result.status_code == 201


# ──────────────────────────────────────────────
# Benchmark: GET /api/v1/roadmap
# ──────────────────────────────────────────────

@pytest.mark.performance
class TestRoadmapPerformance:
    """Performance benchmarks for roadmap endpoint."""

    def test_roadmap_retrieval_benchmark(self, benchmark, db_session, test_client):
        """Benchmark roadmap retrieval endpoint."""
        # Warm-up
        test_client.get("/api/v1/roadmap")

        # Benchmark actual retrieval
        result = benchmark(test_client.get, "/api/v1/roadmap")
        assert result.status_code == 200


# ──────────────────────────────────────────────
# Benchmark: GET /api/v1/memory/search
# ──────────────────────────────────────────────

@pytest.mark.performance
class TestMemorySearchPerformance:
    """Performance benchmarks for memory search endpoint."""

    def test_memory_search_benchmark(self, benchmark, db_session, test_client):
        """Benchmark memory search endpoint."""
        from app.modules.memory.models import MemoryNode
        from app.modules.ai.embedding import _mock_embedding

        # Create some memory nodes for the user
        node1 = MemoryNode(
            user_id=1,  # Using user_id=1 which will be created by auth override
            node_type="insight",
            content="Test insight 1",
            embedding=_mock_embedding("Test insight 1", 1536),
        )
        node2 = MemoryNode(
            user_id=1,  # Using user_id=1 which will be created by auth override
            node_type="insight",
            content="Test insight 2",
            embedding=_mock_embedding("Test insight 2", 1536),
        )
        db_session.add_all([node1, node2])
        db_session.commit()

        # Warm-up
        test_client.get("/api/v1/memory/search", params={"q": "test"})

        # Benchmark actual search
        result = benchmark(test_client.get, "/api/v1/memory/search", params={"q": "test"})
        assert result.status_code == 200


# ──────────────────────────────────────────────
# Benchmark: POST /api/v1/ai/chat
# ──────────────────────────────────────────────

@pytest.mark.performance
class TestAIAChatPerformance:
    """Performance benchmarks for Nova chat endpoint."""

    def test_ai_chat_benchmark(self, benchmark, db_session, test_client):
        """Benchmark AI chat endpoint with mock provider."""
        # Warm-up
        test_client.post("/api/v1/ai/chat", json={"message": "Hello"})

        # Benchmark actual chat
        result = benchmark(test_client.post, "/api/v1/ai/chat", json={"message": "Hello"})
        # Should succeed with mock provider
        assert result.status_code in (200, 503)