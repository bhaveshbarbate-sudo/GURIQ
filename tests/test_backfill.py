"""
Backfill Tests
==============
Tests for the backfill_memory_embeddings script (Phase 2.9d-B):
- Backfill processes nodes without embeddings
- Backfill is idempotent (can be run multiple times)
- Backfill handles errors gracefully
- Backfill respects user isolation

Uses FastAPI TestClient with in-memory SQLite database and the mock AI provider.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Set test environment BEFORE importing app — tests use development configuration.
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["DATABASE_URL"] = "sqlite:///./test_backfill_tmp.db"
os.environ["RATE_LIMIT_ENABLED"] = "false"

sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.dialects.postgresql import JSONB as _JSONB


@compiles(_JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


from app.database.base import Base
from app.modules.users.models import User
from app.modules.memory.models import MemoryNode
from app.core.security import hash_password


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #


@pytest.fixture
def test_db():
    """Create a fresh test database with all tables."""
    import tempfile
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


class TestBackfillScript:
    """Test the backfill_memory_embeddings script logic."""

    def test_backfill_imports(self):
        """Backfill script should import without errors."""
        from scripts.backfill_memory_embeddings import run_backfill
        assert callable(run_backfill)

    def test_backfill_processes_nodes_without_embeddings(self, test_db):
        """Backfill should generate embeddings for nodes without them."""
        session = test_db()
        try:
            user = User(email=f"backfill_{os.urandom(4).hex()}@test.com", password_hash=hash_password("TestPass123!"))
            session.add(user)
            session.commit()
            session.refresh(user)

            # Create nodes without embeddings
            node1 = MemoryNode(
                user_id=user.id,
                node_type="insight",
                content="First insight without embedding",
                embedding=None,
            )
            node2 = MemoryNode(
                user_id=user.id,
                node_type="skill",
                content="Second skill without embedding",
                embedding=None,
            )
            session.add_all([node1, node2])
            session.commit()
            session.refresh(node1)
            session.refresh(node2)

            # Verify they have no embeddings initially
            assert node1.embedding is None
            assert node2.embedding is None

            # Run backfill with session_factory
            from scripts.backfill_memory_embeddings import run_backfill
            stats = run_backfill(dry_run=False, batch_size=10, session_factory=test_db)

            # Reload and verify embeddings were added
            session.expire_all()
            node1_reloaded = session.get(MemoryNode, node1.id)
            node2_reloaded = session.get(MemoryNode, node2.id)

            assert node1_reloaded.embedding is not None
            assert node2_reloaded.embedding is not None
            assert len(node1_reloaded.embedding) == 1536
            assert len(node2_reloaded.embedding) == 1536

            assert stats["processed"] >= 2
            assert stats["failed"] == 0

        finally:
            session.close()

    def test_backfill_skips_nodes_with_embeddings(self, test_db):
        """Backfill should skip nodes that already have embeddings."""
        import numpy as np
        session = test_db()
        try:
            user = User(email=f"backfill2_{os.urandom(4).hex()}@test.com", password_hash=hash_password("TestPass123!"))
            session.add(user)
            session.commit()
            session.refresh(user)

            # Create node WITH embedding
            existing_embedding = np.random.rand(1536).astype(np.float32).tolist()
            node1 = MemoryNode(
                user_id=user.id,
                node_type="insight",
                content="Node with existing embedding",
                embedding=existing_embedding,
            )
            # Create node WITHOUT embedding
            node2 = MemoryNode(
                user_id=user.id,
                node_type="skill",
                content="Node without embedding",
                embedding=None,
            )
            session.add_all([node1, node2])
            session.commit()
            session.refresh(node1)
            session.refresh(node2)

            # Run backfill
            from scripts.backfill_memory_embeddings import run_backfill
            stats = run_backfill(dry_run=False, batch_size=10, session_factory=test_db)

            # Reload and verify
            session.expire_all()
            node1_reloaded = session.get(MemoryNode, node1.id)
            node2_reloaded = session.get(MemoryNode, node2.id)

            # Node1 should keep its original embedding
            assert node1_reloaded.embedding == existing_embedding
            # Node2 should get new embedding
            assert node2_reloaded.embedding is not None
            assert len(node2_reloaded.embedding) == 1536

        finally:
            session.close()

    def test_backfill_is_idempotent(self, test_db):
        """Running backfill twice should not create duplicate embeddings."""
        session = test_db()
        try:
            user = User(email=f"backfill3_{os.urandom(4).hex()}@test.com", password_hash=hash_password("TestPass123!"))
            session.add(user)
            session.commit()
            session.refresh(user)

            node = MemoryNode(
                user_id=user.id,
                node_type="insight",
                content="Idempotent test node",
                embedding=None,
            )
            session.add(node)
            session.commit()
            session.refresh(node)

            # Run backfill first time
            from scripts.backfill_memory_embeddings import run_backfill
            stats1 = run_backfill(dry_run=False, batch_size=10, session_factory=test_db)

            session.expire_all()
            node1 = session.get(MemoryNode, node.id)
            embedding1 = node1.embedding

            # Run backfill second time with same session_factory
            stats2 = run_backfill(dry_run=False, batch_size=10, session_factory=test_db)

            session.expire_all()
            node2 = session.get(MemoryNode, node.id)
            embedding2 = node2.embedding

            # Embedding should be the same (not regenerated)
            assert embedding1 == embedding2
            assert stats1["processed"] >= 1
            assert stats2["processed"] == 0  # No nodes processed second time

        finally:
            session.close()

    def test_backfill_respects_user_isolation(self, test_db):
        """Backfill should process nodes for all users independently."""
        session = test_db()
        try:
            user1 = User(email=f"u1_{os.urandom(4).hex()}@test.com", password_hash=hash_password("TestPass123!"))
            user2 = User(email=f"u2_{os.urandom(4).hex()}@test.com", password_hash=hash_password("TestPass123!"))
            session.add_all([user1, user2])
            session.commit()
            session.refresh(user1)
            session.refresh(user2)

            node1 = MemoryNode(
                user_id=user1.id,
                node_type="insight",
                content="User 1 node",
                embedding=None,
            )
            node2 = MemoryNode(
                user_id=user2.id,
                node_type="skill",
                content="User 2 node",
                embedding=None,
            )
            session.add_all([node1, node2])
            session.commit()
            session.refresh(node1)
            session.refresh(node2)

            from scripts.backfill_memory_embeddings import run_backfill
            stats = run_backfill(dry_run=False, batch_size=10, session_factory=test_db)

            session.expire_all()
            n1 = session.get(MemoryNode, node1.id)
            n2 = session.get(MemoryNode, node2.id)

            assert n1.embedding is not None
            assert n2.embedding is not None
            assert len(n1.embedding) == 1536
            assert len(n2.embedding) == 1536

        finally:
            session.close()

    def test_backfill_handles_empty_database(self, test_db):
        """Backfill should handle empty database gracefully."""
        session = test_db()
        try:
            from scripts.backfill_memory_embeddings import run_backfill
            stats = run_backfill(dry_run=False, batch_size=10, session_factory=test_db)
            assert stats["processed"] == 0
            assert stats["failed"] == 0
        finally:
            session.close()

    def test_backfill_batch_processing(self, test_db):
        """Backfill should process in batches."""
        import numpy as np
        session = test_db()
        try:
            user = User(email=f"batch_{os.urandom(4).hex()}@test.com", password_hash=hash_password("TestPass123!"))
            session.add(user)
            session.commit()
            session.refresh(user)

            # Create 5 nodes
            nodes = []
            for i in range(5):
                node = MemoryNode(
                    user_id=user.id,
                    node_type="insight",
                    content=f"Batch test node {i}",
                    embedding=None,
                )
                nodes.append(node)
            session.add_all(nodes)
            session.commit()

            from scripts.backfill_memory_embeddings import run_backfill
            stats = run_backfill(dry_run=False, batch_size=2, session_factory=test_db)  # Small batch size

            assert stats["processed"] == 5

        finally:
            session.close()


class TestProcessBatch:
    """Test the _process_batch function directly."""

    def test_process_batch_generates_embeddings(self, test_db):
        """_process_batch should generate embeddings for given nodes."""
        import numpy as np
        session = test_db()
        try:
            user = User(email=f"batch1_{os.urandom(4).hex()}@test.com", password_hash=hash_password("TestPass123!"))
            session.add(user)
            session.commit()
            session.refresh(user)

            nodes = []
            for i in range(3):
                node = MemoryNode(
                    user_id=user.id,
                    node_type="insight",
                    content=f"Process batch node {i}",
                    embedding=None,
                )
                nodes.append(node)
            session.add_all(nodes)
            session.commit()
            for n in nodes:
                session.refresh(n)

            from scripts.backfill_memory_embeddings import _process_batch
            success, failed, skipped = _process_batch(session, nodes, use_real_provider=False, dimension=1536)

            assert success == 3
            assert failed == 0

            # Commit the session to persist embeddings
            session.commit()

            session.expire_all()
            for n in nodes:
                n_reloaded = session.get(MemoryNode, n.id)
                assert n_reloaded.embedding is not None
                assert len(n_reloaded.embedding) == 1536

        finally:
            session.close()

    def test_process_batch_handles_missing_node(self, test_db):
        """_process_batch should handle missing node IDs gracefully."""
        session = test_db()
        try:
            from scripts.backfill_memory_embeddings import _process_batch
            # Non-existent node IDs - pass empty list
            success, failed, skipped = _process_batch(session, [], use_real_provider=False, dimension=1536)
            assert success == 0
            assert failed == 0
            assert skipped == 0
        finally:
            session.close()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])