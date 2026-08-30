"""
Memory E2E Tests
================
Tests covering the memory semantic search API (Phase 2.9d-B):
- GET /api/v1/memory/search -> Semantic search over user's memory nodes

Uses FastAPI TestClient with in-memory SQLite database and the mock AI provider.
"""

from __future__ import annotations

import os
import sys
import tempfile
import uuid
from pathlib import Path

# Set test environment BEFORE importing app — tests use development configuration.
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["DATABASE_URL"] = "sqlite:///./test_memory_e2e_tmp.db"
os.environ["RATE_LIMIT_ENABLED"] = "false"

sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.dialects.postgresql import JSONB as _JSONB


@compiles(_JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


from app.database.base import Base
from app.main import app
from app.core.security import hash_password
from app.modules.users.models import User
from app.modules.memory.models import MemoryNode, MemoryEdge, MemoryOverlay
from app.core.dependencies import get_db


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #


@pytest.fixture(autouse=True)
def force_mock_provider(monkeypatch):
    """Force mock provider for all tests in this module."""
    monkeypatch.setenv("AI_PROVIDER", "mock")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./test_memory_e2e_tmp.db")


@pytest.fixture
def test_db():
    """Create a fresh test database with all tables."""
    db_fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(db_fd)

    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )

    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    yield TestingSessionLocal

    engine.dispose()
    try:
        os.unlink(db_path)
    except PermissionError:
        pass


@pytest.fixture
def client(test_db, monkeypatch):
    """Create a TestClient with the test database injected."""
    import app.modules.auth.service as auth_service
    import app.modules.missions.persistence as mission_persistence
    import app.modules.roadmap.persistence as roadmap_persistence
    import app.modules.users.service as user_service
    import app.modules.evaluations.persistence as eval_persistence
    import app.core.dependencies as core_dependencies

    monkeypatch.setattr(auth_service, "SessionLocal", test_db)
    monkeypatch.setattr(mission_persistence, "SessionLocal", test_db)
    monkeypatch.setattr(roadmap_persistence, "SessionLocal", test_db)
    monkeypatch.setattr(user_service, "SessionLocal", test_db)
    monkeypatch.setattr(eval_persistence, "SessionLocal", test_db)
    monkeypatch.setattr(core_dependencies, "SessionLocal", test_db)

    def override_get_db():
        session = test_db()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture
def test_user(test_db):
    """Create a test user and return it."""
    session = test_db()
    try:
        unique_email = f"memory_{uuid.uuid4().hex[:8]}@test.com"
        user = User(email=unique_email, password_hash=hash_password("TestPass123!"))
        session.add(user)
        session.commit()
        session.refresh(user)
        return user
    finally:
        session.close()


@pytest.fixture
def test_user_with_memory_nodes(test_db, test_user):
    """Create a test user with some memory nodes and embeddings."""
    import numpy as np
    session = test_db()
    try:
        # EMBEDDING_DIMENSION is 1536 in settings
        dim = 1536
        # Create a few memory nodes with embeddings
        node1 = MemoryNode(
            user_id=test_user.id,
            node_type="insight",
            content="Python list comprehensions are more readable than loops",
            embedding=np.random.rand(dim).astype(np.float32).tolist(),
        )
        node2 = MemoryNode(
            user_id=test_user.id,
            node_type="skill",
            content="Experience with FastAPI and Pydantic",
            embedding=np.random.rand(dim).astype(np.float32).tolist(),
        )
        node3 = MemoryNode(
            user_id=test_user.id,
            node_type="goal",
            content="Build a production-ready web application",
            embedding=np.random.rand(dim).astype(np.float32).tolist(),
        )
        session.add_all([node1, node2, node3])
        session.commit()
        session.refresh(node1)
        session.refresh(node2)
        session.refresh(node3)
        return [node1, node2, node3]
    finally:
        session.close()


def make_auth_header(user_id: int) -> dict:
    """Create an Authorization header with a valid JWT."""
    from app.core.security import _get_secret_key
    import jwt

    token = jwt.encode(
        {"sub": str(user_id), "iat": 1700000000, "exp": 9999999999},
        _get_secret_key(),
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


# --------------------------------------------------------------------------- #
# Test Cases
# --------------------------------------------------------------------------- #


class TestMemorySearchEndpoint:
    """Test memory search endpoint."""

    def test_search_requires_auth(self, client):
        """Memory search should require authentication."""
        r = client.get("/api/v1/memory/search?q=python")
        assert r.status_code == 401

    def test_search_requires_query(self, client, test_user):
        """Memory search should require query parameter."""
        auth = make_auth_header(test_user.id)
        r = client.get("/api/v1/memory/search", headers=auth)
        assert r.status_code == 422

    def test_search_returns_results(self, client, test_user, test_user_with_memory_nodes):
        """Search should return relevant results."""
        auth = make_auth_header(test_user.id)
        r = client.get(
            "/api/v1/memory/search?q=Python",
            headers=auth,
        )
        assert r.status_code == 200
        data = r.json()
        assert "items" in data
        assert "count" in data
        assert data["count"] >= 0
        assert data["query"] == "Python"
        assert isinstance(data["items"], list)

    def test_search_respects_limit(self, client, test_user, test_user_with_memory_nodes):
        """Search should respect limit parameter."""
        auth = make_auth_header(test_user.id)
        r = client.get(
            "/api/v1/memory/search?q=Python&limit=2",
            headers=auth,
        )
        assert r.status_code == 200
        data = r.json()
        assert len(data["items"]) <= 2

    def test_search_respects_threshold(self, client, test_user, test_user_with_memory_nodes):
        """Search should respect threshold parameter."""
        auth = make_auth_header(test_user.id)
        r = client.get(
            "/api/v1/memory/search?q=Python&threshold=0.5",
            headers=auth,
        )
        assert r.status_code == 200
        data = r.json()
        for item in data["items"]:
            assert item["similarity_score"] >= 0.5

    def test_search_respects_node_type_filter(self, client, test_user, test_user_with_memory_nodes):
        """Search should filter by node_type."""
        auth = make_auth_header(test_user.id)
        r = client.get(
            "/api/v1/memory/search?q=Python&node_type=skill",
            headers=auth,
        )
        assert r.status_code == 200
        data = r.json()
        for item in data["items"]:
            assert item["node_type"] == "skill"

    def test_search_invalid_node_type(self, client, test_user):
        """Search should reject invalid node_type."""
        auth = make_auth_header(test_user.id)
        r = client.get(
            "/api/v1/memory/search?q=Python&node_type=invalid_type",
            headers=auth,
        )
        assert r.status_code == 422
        assert "Invalid node_type" in r.json()["detail"]

    def test_search_query_length_validation(self, client, test_user):
        """Search should validate query length."""
        auth = make_auth_header(test_user.id)
        # Too short
        r = client.get("/api/v1/memory/search?q=", headers=auth)
        assert r.status_code == 422
        # Too long
        r = client.get(f"/api/v1/memory/search?q={'x' * 501}", headers=auth)
        assert r.status_code == 422

    def test_search_user_isolation(self, client, test_db):
        """Search results should be isolated by user."""
        # Create two users
        session = test_db()
        try:
            user1 = User(email=f"mem1_{uuid.uuid4().hex[:8]}@test.com", password_hash=hash_password("TestPass123!"))
            user2 = User(email=f"mem2_{uuid.uuid4().hex[:8]}@test.com", password_hash=hash_password("TestPass123!"))
            session.add_all([user1, user2])
            session.commit()
            session.refresh(user1)
            session.refresh(user2)
        finally:
            session.close()

        import numpy as np
        from app.modules.ai.embedding import _mock_embedding
        dim = 1536  # EMBEDDING_DIMENSION from settings
        # Add memory node for user1 with embedding matching mock embedding for "Secret"
        session = test_db()
        try:
            node = MemoryNode(
                user_id=user1.id,
                node_type="insight",
                content="Secret insight for user1",
                embedding=_mock_embedding("Secret", dim),
            )
            session.add(node)
            session.commit()
            session.refresh(node)
        finally:
            session.close()

        auth1 = make_auth_header(user1.id)
        auth2 = make_auth_header(user2.id)

        # User1 searches
        r1 = client.get("/api/v1/memory/search?q=Secret", headers=auth1)
        assert r1.status_code == 200
        assert r1.json()["count"] == 1

        # User2 searches same query - should get 0 results
        r2 = client.get("/api/v1/memory/search?q=Secret", headers=auth2)
        assert r2.status_code == 200
        assert r2.json()["count"] == 0


class TestMemoryNodeStructure:
    """Test memory node response structure."""

    def test_node_response_has_safe_fields(self, client, test_user, test_user_with_memory_nodes):
        """Memory node response should only have safe fields."""
        auth = make_auth_header(test_user.id)
        r = client.get("/api/v1/memory/search?q=Python", headers=auth)
        assert r.status_code == 200
        if r.json()["count"] > 0:
            item = r.json()["items"][0]
            safe_keys = {
                "id", "node_type", "node_id", "content",
                "metadata_json", "created_at", "updated_at", "similarity_score"
            }
            assert set(item.keys()) == safe_keys

    def test_node_response_no_embedding(self, client, test_user, test_user_with_memory_nodes):
        """Memory node response must never include embedding vector."""
        auth = make_auth_header(test_user.id)
        r = client.get("/api/v1/memory/search?q=Python", headers=auth)
        assert r.status_code == 200
        if r.json()["count"] > 0:
            for item in r.json()["items"]:
                assert "embedding" not in item


class TestMemoryEdge:
    """Test memory edge structure (no direct API, but validate model)."""

    def test_edge_model_constants(self):
        """Verify edge type constants."""
        from app.modules.memory.models import MEMORY_EDGE_TYPES
        assert "derives_from" in MEMORY_EDGE_TYPES
        assert "supports" in MEMORY_EDGE_TYPES
        assert "contradicts" in MEMORY_EDGE_TYPES
        assert "improves" in MEMORY_EDGE_TYPES
        assert "leads_to" in MEMORY_EDGE_TYPES
        assert "evaluates" in MEMORY_EDGE_TYPES

    def test_edge_confidence_constants(self):
        """Verify edge confidence constants."""
        from app.modules.memory.models import MEMORY_EDGE_CONFIDENCES
        assert "extracted" in MEMORY_EDGE_CONFIDENCES
        assert "inferred" in MEMORY_EDGE_CONFIDENCES
        assert "ambiguous" in MEMORY_EDGE_CONFIDENCES


class TestMemoryOverlay:
    """Test memory overlay structure (no direct API, but validate model)."""

    def test_overlay_tag_constants(self):
        """Verify overlay tag constants."""
        from app.modules.memory.models import MEMORY_OVERLAY_TAGS
        assert "preferred" in MEMORY_OVERLAY_TAGS
        assert "tentative" in MEMORY_OVERLAY_TAGS
        assert "contested" in MEMORY_OVERLAY_TAGS


if __name__ == "__main__":
    pytest.main([__file__, "-v"])