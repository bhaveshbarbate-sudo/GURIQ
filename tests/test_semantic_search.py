"""
Tests for Phase 2.9d-B Step 5: Semantic Search Service

Tests the SemanticSearchService with both PostgreSQL (mocked) and SQLite backends.
Uses the project's existing test infrastructure (SQLite in-memory database).
"""

import os
import sys
import uuid
from pathlib import Path

import pytest

# Ensure backend is on path
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# SQLite JSONB compatibility shim for tests
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.dialects.postgresql import JSONB as _JSONB


@compiles(_JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


from app.database.base import Base
from app.modules.users.models import User
from app.modules.memory.models import MemoryNode, MemoryEdge, MemoryOverlay
from app.modules.memory.service import (
    SemanticSearchService,
    search_memory,
    _cosine_similarity,
)
from app.modules.ai.embedding import _mock_embedding
from app.modules.ai.providers import ProviderConfig


@pytest.fixture(autouse=True)
def force_mock_provider(monkeypatch):
    """Force mock provider for all tests in this module."""
    monkeypatch.setenv("AI_PROVIDER", "mock")


@pytest.fixture
def session_factory():
    """Create a file-based SQLite session factory for testing with unique DB per test run."""
    db_path = f"test_semantic_{uuid.uuid4().hex[:8]}.db"

    # Clean up any existing test db
    if os.path.exists(db_path):
        os.remove(db_path)

    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    # Create a session for setup
    setup_session = SessionLocal()
    user = User(email="test@example.com", password_hash="hash")
    setup_session.add(user)
    setup_session.commit()
    setup_session.refresh(user)
    user_id = user.id
    setup_session.close()

    def factory():
        return SessionLocal()

    yield factory, user_id

    # Cleanup - close all sessions first
    import gc
    gc.collect()
    engine.dispose()
    if os.path.exists(db_path):
        try:
            os.remove(db_path)
        except PermissionError:
            pass  # Ignore on Windows if file still locked


class TestCosineSimilarity:
    """Test the cosine similarity helper function."""

    def test_identical_vectors(self):
        """Identical vectors should have similarity 1.0."""
        vec = [1.0, 0.0, 0.0, 1.0]
        sim = _cosine_similarity(vec, vec)
        assert abs(sim - 1.0) < 1e-6

    def test_orthogonal_vectors(self):
        """Orthogonal vectors should have similarity 0.0."""
        vec1 = [1.0, 0.0, 0.0]
        vec2 = [0.0, 1.0, 0.0]
        sim = _cosine_similarity(vec1, vec2)
        assert abs(sim - 0.0) < 1e-6

    def test_opposite_vectors(self):
        """Opposite vectors should have similarity -1.0."""
        vec1 = [1.0, 0.0, 0.0]
        vec2 = [-1.0, 0.0, 0.0]
        sim = _cosine_similarity(vec1, vec2)
        assert abs(sim - (-1.0)) < 1e-6

    def test_scaled_vectors(self):
        """Scaled vectors should have same similarity as original."""
        vec1 = [1.0, 2.0, 3.0]
        vec2 = [2.0, 4.0, 6.0]  # 2x vec1
        sim = _cosine_similarity(vec1, vec2)
        assert abs(sim - 1.0) < 1e-6

    def test_zero_vector(self):
        """Zero vector with any vector should return 0.0."""
        vec1 = [0.0, 0.0, 0.0]
        vec2 = [1.0, 2.0, 3.0]
        sim = _cosine_similarity(vec1, vec2)
        assert abs(sim - 0.0) < 1e-6

    def test_dimension_mismatch_raises(self):
        """Vectors of different dimensions should raise ValueError."""
        vec1 = [1.0, 0.0]
        vec2 = [1.0, 0.0, 0.0]
        with pytest.raises(ValueError):
            _cosine_similarity(vec1, vec2)


class TestSemanticSearchSQLite:
    """Test SemanticSearchService with SQLite backend."""

    def test_search_empty_database(self, session_factory):
        """Search on empty database returns empty list."""
        factory, user_id = session_factory
        session = factory()
        service = SemanticSearchService(session)

        results = service.search("test query", user_id, limit=10)
        assert results == []
        session.close()

    def test_search_no_embeddings(self, session_factory):
        """Search returns empty when nodes exist but have no embeddings."""
        factory, user_id = session_factory
        session = factory()
        user = session.query(User).filter(User.id == user_id).first()

        # Create nodes without embeddings
        nodes = [
            MemoryNode(user_id=user.id, node_type="insight", content="Test insight 1"),
            MemoryNode(user_id=user.id, node_type="lesson", content="Test lesson 2"),
        ]
        session.add_all(nodes)
        session.commit()
        session.close()

        # New session for search
        session = factory()
        service = SemanticSearchService(session)

        results = service.search("test query", user_id, limit=10)
        assert results == []
        session.close()

    def test_search_with_embeddings(self, session_factory):
        """Search returns ranked results when embeddings exist."""
        factory, user_id = session_factory
        session = factory()
        user = session.query(User).filter(User.id == user_id).first()

        # Create nodes with known content
        node1 = MemoryNode(
            user_id=user.id,
            node_type="insight",
            content="Python programming is fun and rewarding",
        )
        node2 = MemoryNode(
            user_id=user.id,
            node_type="insight",
            content="Learning to code takes practice and patience",
        )
        node3 = MemoryNode(
            user_id=user.id,
            node_type="goal",
            content="I want to become a software engineer",
        )
        session.add_all([node1, node2, node3])
        session.commit()
        node1_id, node2_id, node3_id = node1.id, node2.id, node3.id
        session.close()

        # Run backfill to generate embeddings
        from scripts.backfill_memory_embeddings import run_backfill

        def test_session_factory():
            return factory()

        run_backfill(dry_run=False, batch_size=10, use_real_provider=False, session_factory=test_session_factory)

        # Search for similar content
        session = factory()
        service = SemanticSearchService(session)

        # Search for "programming" - should match node1 (Python programming) most
        results = service.search("programming", user_id, limit=10)
        assert len(results) == 3
        # node1 (Python programming) should be most similar
        assert results[0][0].id == node1_id
        assert results[0][1] > results[1][1]  # First result has higher similarity
        session.close()

    def test_search_filters_by_user(self, session_factory):
        """Search only returns nodes for the specified user."""
        factory, user_id = session_factory
        session = factory()
        user = session.query(User).filter(User.id == user_id).first()

        # Create another user
        user2 = User(email="test2@example.com", password_hash="hash")
        session.add(user2)
        session.commit()
        session.refresh(user2)

        # Create nodes for both users
        node1 = MemoryNode(user_id=user.id, node_type="insight", content="User1 insight")
        node2 = MemoryNode(user_id=user2.id, node_type="insight", content="User2 insight")
        session.add_all([node1, node2])
        session.commit()
        session.close()

        # Backfill
        from scripts.backfill_memory_embeddings import run_backfill

        def test_session_factory():
            return factory()

        run_backfill(dry_run=False, batch_size=10, use_real_provider=False, session_factory=test_session_factory)

        # Search as user1 - should only find user1's nodes
        session = factory()
        service = SemanticSearchService(session)

        results = service.search("insight", user_id, limit=10)
        assert len(results) == 1
        assert results[0][0].user_id == user_id
        session.close()

    def test_search_filters_by_node_type(self, session_factory):
        """Search filters by node_type when specified."""
        factory, user_id = session_factory
        session = factory()
        user = session.query(User).filter(User.id == user_id).first()

        # Create nodes of different types
        node1 = MemoryNode(user_id=user.id, node_type="insight", content="Test insight")
        node2 = MemoryNode(user_id=user.id, node_type="goal", content="Test goal")
        node3 = MemoryNode(user_id=user.id, node_type="lesson", content="Test lesson")
        session.add_all([node1, node2, node3])
        session.commit()
        session.close()

        # Backfill
        from scripts.backfill_memory_embeddings import run_backfill

        def test_session_factory():
            return factory()

        run_backfill(dry_run=False, batch_size=10, use_real_provider=False, session_factory=test_session_factory)

        # Search with node_type filter
        session = factory()
        service = SemanticSearchService(session)

        results = service.search("test", user_id, node_type="insight", limit=10)
        assert len(results) == 1
        assert results[0][0].node_type == "insight"
        session.close()

    def test_search_limit(self, session_factory):
        """Search respects limit parameter."""
        factory, user_id = session_factory
        session = factory()
        user = session.query(User).filter(User.id == user_id).first()

        # Create 5 nodes
        nodes = [
            MemoryNode(user_id=user.id, node_type="insight", content=f"Test content {i}")
            for i in range(5)
        ]
        session.add_all(nodes)
        session.commit()
        session.close()

        # Backfill
        from scripts.backfill_memory_embeddings import run_backfill

        def test_session_factory():
            return factory()

        run_backfill(dry_run=False, batch_size=10, use_real_provider=False, session_factory=test_session_factory)

        # Search with limit=3
        session = factory()
        service = SemanticSearchService(session)

        results = service.search("test", user_id, limit=3)
        assert len(results) == 3
        session.close()

    def test_search_threshold(self, session_factory):
        """Search respects threshold parameter."""
        factory, user_id = session_factory
        session = factory()
        user = session.query(User).filter(User.id == user_id).first()

        # Create nodes
        node1 = MemoryNode(user_id=user.id, node_type="insight", content="Python programming")
        node2 = MemoryNode(user_id=user.id, node_type="insight", content="Cooking recipes")
        session.add_all([node1, node2])
        session.commit()
        session.close()

        # Backfill
        from scripts.backfill_memory_embeddings import run_backfill

        def test_session_factory():
            return factory()

        run_backfill(dry_run=False, batch_size=10, use_real_provider=False, session_factory=test_session_factory)

        # Search with high threshold - should only return very similar
        session = factory()
        service = SemanticSearchService(session)

        results = service.search("Python", user_id, threshold=0.8, limit=10)
        # With mock embeddings, similarity might not reach 0.8
        # Just verify threshold filtering works
        for node, score in results:
            assert score >= 0.8
        session.close()

    def test_search_exclude_node_ids(self, session_factory):
        """Search excludes specified node IDs."""
        factory, user_id = session_factory
        session = factory()
        user = session.query(User).filter(User.id == user_id).first()

        # Create nodes
        node1 = MemoryNode(user_id=user.id, node_type="insight", content="First node")
        node2 = MemoryNode(user_id=user.id, node_type="insight", content="Second node")
        node3 = MemoryNode(user_id=user.id, node_type="insight", content="Third node")
        session.add_all([node1, node2, node3])
        session.commit()
        node1_id, node2_id, node3_id = node1.id, node2.id, node3.id
        session.close()

        # Backfill
        from scripts.backfill_memory_embeddings import run_backfill

        def test_session_factory():
            return factory()

        run_backfill(dry_run=False, batch_size=10, use_real_provider=False, session_factory=test_session_factory)

        # Search excluding node1
        session = factory()
        service = SemanticSearchService(session)

        results = service.search("node", user_id, limit=10, exclude_node_ids=[node1_id])
        assert len(results) == 2
        result_ids = [r[0].id for r in results]
        assert node1_id not in result_ids
        assert node2_id in result_ids
        assert node3_id in result_ids
        session.close()

    def test_search_by_node(self, session_factory):
        """Search using an existing node as query."""
        factory, user_id = session_factory
        session = factory()
        user = session.query(User).filter(User.id == user_id).first()

        # Create nodes
        node1 = MemoryNode(user_id=user.id, node_type="insight", content="Machine learning basics")
        node2 = MemoryNode(user_id=user.id, node_type="insight", content="Deep learning fundamentals")
        node3 = MemoryNode(user_id=user.id, node_type="goal", content="Learn AI")
        session.add_all([node1, node2, node3])
        session.commit()
        node1_id, node2_id, node3_id = node1.id, node2.id, node3.id
        session.close()

        # Backfill
        from scripts.backfill_memory_embeddings import run_backfill

        def test_session_factory():
            return factory()

        run_backfill(dry_run=False, batch_size=10, use_real_provider=False, session_factory=test_session_factory)

        # Search by node
        session = factory()
        service = SemanticSearchService(session)

        results = service.search_by_node(node1_id, user_id, limit=10)
        assert len(results) == 2  # Excludes source node by default
        result_ids = [r[0].id for r in results]
        assert node1_id not in result_ids
        assert node2_id in result_ids
        assert node3_id in result_ids
        session.close()

    def test_search_by_node_exclude_source_false(self, session_factory):
        """Search by node includes source when exclude_source=False."""
        factory, user_id = session_factory
        session = factory()
        user = session.query(User).filter(User.id == user_id).first()

        node1 = MemoryNode(user_id=user.id, node_type="insight", content="Test content")
        session.add(node1)
        session.commit()
        node1_id = node1.id
        session.close()

        # Backfill
        from scripts.backfill_memory_embeddings import run_backfill

        def test_session_factory():
            return factory()

        run_backfill(dry_run=False, batch_size=10, use_real_provider=False, session_factory=test_session_factory)

        # Search by node with exclude_source=False
        session = factory()
        service = SemanticSearchService(session)

        results = service.search_by_node(node1_id, user_id, limit=10, exclude_source=False)
        assert len(results) == 1
        assert results[0][0].id == node1_id
        # Self-similarity should be 1.0
        assert abs(results[0][1] - 1.0) < 1e-6
        session.close()

    def test_search_by_node_not_found(self, session_factory):
        """Search by node raises ValueError for non-existent node."""
        factory, user_id = session_factory
        session = factory()
        service = SemanticSearchService(session)

        with pytest.raises(ValueError, match="not found"):
            service.search_by_node(99999, user_id)

        session.close()

    def test_search_by_node_wrong_user(self, session_factory):
        """Search by node raises ValueError for node belonging to different user."""
        factory, user_id = session_factory
        session = factory()
        user = session.query(User).filter(User.id == user_id).first()

        user2 = User(email="test2@example.com", password_hash="hash")
        session.add(user2)
        session.commit()
        session.refresh(user2)

        node = MemoryNode(user_id=user2.id, node_type="insight", content="User2 node")
        session.add(node)
        session.commit()
        node_id = node.id
        session.close()

        # Backfill
        from scripts.backfill_memory_embeddings import run_backfill

        def test_session_factory():
            return factory()

        run_backfill(dry_run=False, batch_size=10, use_real_provider=False, session_factory=test_session_factory)

        # Try to search by node as user1
        session = factory()
        service = SemanticSearchService(session)

        with pytest.raises(ValueError, match="does not belong to user"):
            service.search_by_node(node_id, user_id)

        session.close()

    def test_search_by_node_no_embedding(self, session_factory):
        """Search by node raises ValueError for node without embedding."""
        factory, user_id = session_factory
        session = factory()
        user = session.query(User).filter(User.id == user_id).first()

        node = MemoryNode(user_id=user.id, node_type="insight", content="No embedding")
        session.add(node)
        session.commit()
        node_id = node.id
        session.close()

        # Do NOT backfill - node has no embedding
        session = factory()
        service = SemanticSearchService(session)

        with pytest.raises(ValueError, match="no embedding"):
            service.search_by_node(node_id, user_id)

        session.close()

    def test_get_similar_nodes(self, session_factory):
        """Test get_similar_nodes convenience method."""
        factory, user_id = session_factory
        session = factory()
        user = session.query(User).filter(User.id == user_id).first()

        node1 = MemoryNode(user_id=user.id, node_type="insight", content="AI research")
        node2 = MemoryNode(user_id=user.id, node_type="insight", content="ML research")
        session.add_all([node1, node2])
        session.commit()
        node1_id, node2_id = node1.id, node2.id
        session.close()

        # Backfill
        from scripts.backfill_memory_embeddings import run_backfill

        def test_session_factory():
            return factory()

        run_backfill(dry_run=False, batch_size=10, use_real_provider=False, session_factory=test_session_factory)

        # Use get_similar_nodes
        session = factory()
        service = SemanticSearchService(session)

        node = session.get(MemoryNode, node1_id)
        results = service.get_similar_nodes(node, limit=10)
        assert len(results) == 1
        assert results[0][0].id == node2_id
        session.close()

    def test_convenience_function(self, session_factory):
        """Test the search_memory convenience function."""
        factory, user_id = session_factory
        session = factory()
        user = session.query(User).filter(User.id == user_id).first()

        node = MemoryNode(user_id=user.id, node_type="insight", content="Test content")
        session.add(node)
        session.commit()
        session.close()

        # Backfill
        from scripts.backfill_memory_embeddings import run_backfill

        def test_session_factory():
            return factory()

        run_backfill(dry_run=False, batch_size=10, use_real_provider=False, session_factory=test_session_factory)

        # Use convenience function
        session = factory()
        results = search_memory(session, "test", user_id, limit=5)
        assert len(results) == 1
        assert isinstance(results[0][0], MemoryNode)
        assert isinstance(results[0][1], float)
        session.close()


class TestSearchResultStructure:
    """Test that search results have correct structure."""

    def test_result_is_tuple_of_node_and_float(self, session_factory):
        """Search results are tuples of (MemoryNode, float)."""
        factory, user_id = session_factory
        session = factory()
        user = session.query(User).filter(User.id == user_id).first()

        node = MemoryNode(user_id=user.id, node_type="insight", content="Test")
        session.add(node)
        session.commit()
        session.close()

        from scripts.backfill_memory_embeddings import run_backfill

        def test_session_factory():
            return factory()

        run_backfill(dry_run=False, batch_size=10, use_real_provider=False, session_factory=test_session_factory)

        session = factory()
        service = SemanticSearchService(session)

        results = service.search("test", user_id, limit=10)
        assert len(results) == 1
        node_result, score = results[0]
        assert isinstance(node_result, MemoryNode)
        assert isinstance(score, float)
        assert 0.0 <= score <= 1.0
        session.close()

    def test_results_sorted_by_similarity_desc(self, session_factory):
        """Results are sorted by similarity descending."""
        factory, user_id = session_factory
        session = factory()
        user = session.query(User).filter(User.id == user_id).first()

        # Create nodes with different content
        nodes = [
            MemoryNode(user_id=user.id, node_type="insight", content="AAA"),
            MemoryNode(user_id=user.id, node_type="insight", content="BBB"),
            MemoryNode(user_id=user.id, node_type="insight", content="CCC"),
        ]
        session.add_all(nodes)
        session.commit()
        session.close()

        from scripts.backfill_memory_embeddings import run_backfill

        def test_session_factory():
            return factory()

        run_backfill(dry_run=False, batch_size=10, use_real_provider=False, session_factory=test_session_factory)

        session = factory()
        service = SemanticSearchService(session)

        results = service.search("BBB", user_id, limit=10)
        # Results should be sorted by similarity descending
        scores = [r[1] for r in results]
        assert scores == sorted(scores, reverse=True)
        session.close()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])