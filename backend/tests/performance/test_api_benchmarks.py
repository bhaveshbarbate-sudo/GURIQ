#!/usr/bin/env python3
"""
Performance Benchmark Tests for GURIQ
======================================

Benchmarks key API endpoints to establish baseline performance metrics.
These tests use pytest-benchmark and are separated from the normal fast
test suite using the `performance` marker.

Run separately: pytest backend/tests/performance/ -v --tb=short -m performance
"""

import os
import sys
from datetime import date
from pathlib import Path

# Set test environment BEFORE any app imports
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

from app.core.security import create_access_token, hash_password
from app.database.base import Base
from app.database.session import SessionLocal
from app.main import app
from app.models.user_progress import UserProgress
from app.modules.missions.models import Mission
from app.modules.roadmap.models import Roadmap, RoadmapPhase
from app.modules.roadmap.persistence import _phases_to_jsonb
from app.modules.users.models import User, Profile


@pytest.fixture(scope="session", autouse=True)
def _ensure_schema():
    """Make sure all ORM tables exist in the (in-memory) test engine.

    The conftest already creates them at module import, but we re-assert
    here to keep this file runnable in isolation if needed.
    """
    engine = SessionLocal().get_bind()
    Base.metadata.create_all(engine)


@pytest.fixture(autouse=True)
def _disable_rate_limiter():
    """Force the rate limiter off for every perf test.

    Other test modules (notably tests/test_rate_limiting.py) leave
    RATE_LIMIT_ENABLED=true and accumulate per-identity counters in
    the global RateLimiter. We don't want that state to leak into the
    perf benchmarks.
    """
    import app.core.rate_limiter as rl
    rl._rate_limiter = None
    rl.refresh_settings()
    rl.get_settings().__class__.RATE_LIMIT_ENABLED = False
    yield
    # Restore so we don't break subsequent test files that rely on
    # RATE_LIMIT_ENABLED=true (test_rate_limiting).
    rl.get_settings().__class__.RATE_LIMIT_ENABLED = True


@pytest.fixture
def perf_user():
    """Create a single perf test user with full profile + roadmap + mission + progress.

    Returns the user_id. Uses the conftest's in-memory TestingSessionLocal.
    """
    session = SessionLocal()
    try:
        # Clean up any prior test data so this fixture is fully self-contained.
        from app.modules.ai.models import Conversation
        session.query(UserProgress).delete()
        session.query(Mission).delete()
        session.query(RoadmapPhase).delete()
        session.query(Roadmap).delete()
        session.query(Profile).delete()
        session.query(Conversation).delete()
        session.query(User).delete()
        session.commit()

        user = User(email="perf@test.com", password_hash=hash_password("Password123!"))
        session.add(user)
        session.commit()
        session.refresh(user)

        profile = Profile(
            user_id=user.id,
            name="Perf User",
            age=25,
            skills="Python",
            interests="AI",
            future_goal="Benchmark GURIQ",
        )
        session.add(profile)
        session.commit()

        roadmap = Roadmap(
            user_id=user.id,
            goal="Benchmark GURIQ",
            duration_days=30,
            summary="Perf test roadmap",
            phases_data=[],
        )
        session.add(roadmap)
        session.commit()
        session.refresh(roadmap)

        phases = [
            RoadmapPhase(roadmap_id=roadmap.id, order=1, title="Phase 1",
                          description="Initial setup and exploration phase"),
            RoadmapPhase(roadmap_id=roadmap.id, order=2, title="Phase 2",
                          description="Build and iterate on solutions"),
            RoadmapPhase(roadmap_id=roadmap.id, order=3, title="Phase 3",
                          description="Verify, ship, and reflect on outcomes"),
        ]
        session.add_all(phases)
        session.commit()

        roadmap.phases_data = _phases_to_jsonb(phases)
        session.commit()

        mission = Mission(
            user_id=user.id,
            mission_date=date.today(),
            mission_type="knowledge",
            difficulty="beginner",
            title="Test Mission",
            description="Test mission description",
            rationale="Test rationale",
            is_completed=False,
        )
        session.add(mission)
        session.commit()

        progress = UserProgress(
            user_id=user.id,
            growth_score=0,
            xp=0,
            level=1,
            current_streak=0,
            longest_streak=0,
        )
        session.add(progress)
        session.commit()

        return user.id
    finally:
        session.close()


@pytest.fixture
def perf_client(perf_user):
    """TestClient with auth overridden to the perf user (rate limits disabled)."""
    from app.core.dependencies import get_current_user

    def override_current_user():
        # Re-fetch the user from the in-memory DB to ensure freshness.
        session = SessionLocal()
        try:
            return session.query(User).filter_by(id=perf_user).first()
        finally:
            session.close()

    app.dependency_overrides[get_current_user] = override_current_user
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def _auth_header(user_id: int) -> dict:
    return {"Authorization": f"Bearer {create_access_token(str(user_id))}"}


# ──────────────────────────────────────────────
# Benchmark: GET /api/v1/progress/
# ──────────────────────────────────────────────

@pytest.mark.performance
class TestProgressPerformance:
    def test_progress_retrieval_benchmark(self, benchmark, perf_client, perf_user):
        """Benchmark progress retrieval endpoint."""
        headers = _auth_header(perf_user)

        def _call():
            return perf_client.get("/api/v1/progress/", headers=headers)

        # Warm-up
        _call()
        result = benchmark(_call)
        assert result.status_code == 200


# ──────────────────────────────────────────────
# Benchmark: POST /api/v1/missions
# ──────────────────────────────────────────────

@pytest.mark.performance
class TestMissionGenerationPerformance:
    def test_mission_generation_benchmark(self, benchmark, perf_client, perf_user):
        """Benchmark mission generation endpoint (mock provider)."""
        headers = _auth_header(perf_user)

        def _call():
            return perf_client.post("/api/v1/missions", headers=headers)

        # Warm-up
        _call()
        result = benchmark(_call)
        # Mock provider may return 201 (success) or 404 (no roadmap config).
        assert result.status_code in (200, 201, 404)


# ──────────────────────────────────────────────
# Benchmark: GET /api/v1/roadmap
# ──────────────────────────────────────────────

@pytest.mark.performance
class TestRoadmapPerformance:
    def test_roadmap_retrieval_benchmark(self, benchmark, perf_client, perf_user):
        """Benchmark roadmap retrieval endpoint."""
        headers = _auth_header(perf_user)

        def _call():
            return perf_client.get("/api/v1/roadmap", headers=headers)

        _call()
        result = benchmark(_call)
        assert result.status_code == 200


# ──────────────────────────────────────────────
# Benchmark: GET /api/v1/memory/search
# ──────────────────────────────────────────────

@pytest.mark.performance
class TestMemorySearchPerformance:
    def test_memory_search_benchmark(self, benchmark, perf_client, perf_user):
        """Benchmark memory search endpoint."""
        from app.modules.ai.embedding import _mock_embedding
        from app.modules.memory.models import MemoryNode

        session = SessionLocal()
        try:
            node1 = MemoryNode(
                user_id=perf_user,
                node_type="insight",
                content="Test insight 1",
                embedding=_mock_embedding("Test insight 1", 1536),
            )
            node2 = MemoryNode(
                user_id=perf_user,
                node_type="insight",
                content="Test insight 2",
                embedding=_mock_embedding("Test insight 2", 1536),
            )
            session.add_all([node1, node2])
            session.commit()
        finally:
            session.close()

        headers = _auth_header(perf_user)

        def _call():
            return perf_client.get(
                "/api/v1/memory/search", headers=headers, params={"q": "test"}
            )

        _call()
        result = benchmark(_call)
        assert result.status_code == 200


# ──────────────────────────────────────────────
# Benchmark: POST /api/v1/ai/chat
# ──────────────────────────────────────────────

@pytest.mark.performance
class TestAIAChatPerformance:
    def test_ai_chat_benchmark(self, benchmark, perf_client, perf_user):
        """Benchmark AI chat endpoint with mock provider."""
        headers = _auth_header(perf_user)

        def _call():
            return perf_client.post(
                "/api/v1/ai/chat", headers=headers, json={"message": "Hello"}
            )

        _call()
        result = benchmark(_call)
        assert result.status_code in (200, 503)
