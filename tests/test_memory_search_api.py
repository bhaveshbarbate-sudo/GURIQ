"""
Integration Tests for Memory Semantic Search API
================================================

Tests the GET /api/v1/memory/search endpoint with:
- Basic search functionality
- User isolation (users only see their own nodes)
- Empty results handling
- Validation errors (missing/empty query)
- Authentication requirements

Uses FastAPI TestClient with in-memory SQLite database.
"""

import os
import sys
import uuid
from pathlib import Path

# Set test environment BEFORE any app imports
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["AUTH_COOKIE_SECURE"] = "false"  # Must be false for TestClient (HTTP)
os.environ["AUTH_COOKIE_SAMESITE"] = "lax"
os.environ["SECRET_KEY"] = "test-secret-key-for-testing-purposes-only"

# Ensure backend is on path BEFORE any app imports
backend_path = str(Path(__file__).parent.parent / "backend")
if backend_path not in sys.path:
    sys.path.insert(0, backend_path)

import pytest
from fastapi.testclient import TestClient

from app.database.base import Base
from app.modules.users.models import User
from app.modules.memory.models import MemoryNode
from app.modules.ai.embedding import _mock_embedding
from app.core.security import create_access_token


@pytest.fixture
def two_users_with_nodes(db_session):
    """Create two users with memory nodes that have embeddings."""
    session = db_session

    # Create user 1
    user1 = User(email="user1@example.com", password_hash="hash")
    session.add(user1)
    session.commit()
    session.refresh(user1)
    user1_id = user1.id

    # Create user 2
    user2 = User(email="user2@example.com", password_hash="hash")
    session.add(user2)
    session.commit()
    session.refresh(user2)
    user2_id = user2.id

    # Create nodes for user 1 with embeddings
    dim = 1536
    node1_u1 = MemoryNode(
        user_id=user1_id,
        node_type="insight",
        content="Python programming is fun and rewarding",
        embedding=_mock_embedding("Python programming is fun and rewarding", dim),
    )
    node2_u1 = MemoryNode(
        user_id=user1_id,
        node_type="goal",
        content="I want to become a software engineer",
        embedding=_mock_embedding("I want to become a software engineer", dim),
    )
    node3_u1 = MemoryNode(
        user_id=user1_id,
        node_type="lesson",
        content="Learning to code takes practice and patience",
        embedding=_mock_embedding("Learning to code takes practice and patience", dim),
    )

    # Create nodes for user 2 with embeddings
    node1_u2 = MemoryNode(
        user_id=user2_id,
        node_type="insight",
        content="Cooking Italian food is my passion",
        embedding=_mock_embedding("Cooking Italian food is my passion", dim),
    )
    node2_u2 = MemoryNode(
        user_id=user2_id,
        node_type="goal",
        content="Open a restaurant someday",
        embedding=_mock_embedding("Open a restaurant someday", dim),
    )

    session.add_all([node1_u1, node2_u1, node3_u1, node1_u2, node2_u2])
    session.commit()

    node_ids = {
        "user1": [node1_u1.id, node2_u1.id, node3_u1.id],
        "user2": [node1_u2.id, node2_u2.id],
    }

    # Note: We do not close the session here because the db_session fixture will do it.
    return {
        "user1_id": user1_id,
        "user2_id": user2_id,
        "node_ids": node_ids,
    }


def make_auth_headers(user_id: int) -> dict:
    """Generate auth headers for a user."""
    token = create_access_token(str(user_id))
    return {"Authorization": f"Bearer {token}"}


class TestMemorySearchAPI:
    """Integration tests for GET /api/v1/memory/search"""

    def test_basic_search_returns_results(self, client, two_users_with_nodes):
        """Test basic semantic search returns matching nodes with scores."""
        user1_id = two_users_with_nodes["user1_id"]
        headers = make_auth_headers(user1_id)

        # Search for "programming" - should match user1's Python node
        response = client.get("/api/v1/memory/search", params={"q": "programming"}, headers=headers)

        assert response.status_code == 200
        data = response.json()

        assert "items" in data
        assert "count" in data
        assert "query" in data
        assert data["query"] == "programming"
        assert data["count"] >= 1

        # Check response structure
        for item in data["items"]:
            assert "id" in item
            assert "node_type" in item
            assert "similarity_score" in item
            assert isinstance(item["similarity_score"], float)
            assert 0.0 <= item["similarity_score"] <= 1.0
            assert "created_at" in item
            assert "updated_at" in item

    def test_search_user_isolation(self, client, two_users_with_nodes):
        """Test that users only see their own memory nodes."""
        user1_id = two_users_with_nodes["user1_id"]
        user2_id = two_users_with_nodes["user2_id"]
        headers1 = make_auth_headers(user1_id)
        headers2 = make_auth_headers(user2_id)

        # User 1 searches for "cooking" with high threshold - should find nothing (user2 has cooking content)
        response1 = client.get("/api/v1/memory/search", params={"q": "cooking", "threshold": 0.7}, headers=headers1)
        assert response1.status_code == 200
        data1 = response1.json()
        # User 1 has no cooking content, so should be empty
        assert data1["count"] == 0

        # User 2 searches for their cooking node using full content to ensure high similarity
        response2 = client.get("/api/v1/memory/search", params={"q": "Cooking Italian food is my passion", "threshold": 0.7}, headers=headers2)
        assert response2.status_code == 200
        data2 = response2.json()
        assert data2["count"] >= 1
        # Verify the result contains the cooking node
        assert any("cooking" in (item["content"] or "").lower() for item in data2["items"])

    def test_search_with_node_type_filter(self, client, two_users_with_nodes):
        """Test search with node_type filter."""
        user1_id = two_users_with_nodes["user1_id"]
        headers = make_auth_headers(user1_id)

        # Search with node_type=insight
        response = client.get(
            "/api/v1/memory/search",
            params={"q": "python", "node_type": "insight"},
            headers=headers
        )

        assert response.status_code == 200
        data = response.json()

        # Should only return insight nodes
        for item in data["items"]:
            assert item["node_type"] == "insight"
        assert data["node_type_filter"] == "insight"

    def test_search_with_limit(self, client, two_users_with_nodes):
        """Test search respects limit parameter."""
        user1_id = two_users_with_nodes["user1_id"]
        headers = make_auth_headers(user1_id)

        response = client.get(
            "/api/v1/memory/search",
            params={"q": "python", "limit": 2},
            headers=headers
        )

        assert response.status_code == 200
        data = response.json()
        assert data["count"] <= 2
        assert data["limit"] == 2

    def test_search_with_threshold(self, client, two_users_with_nodes):
        """Test search respects threshold parameter."""
        user1_id = two_users_with_nodes["user1_id"]
        headers = make_auth_headers(user1_id)

        # High threshold - use exact content match to get high similarity
        response = client.get(
            "/api/v1/memory/search",
            params={"q": "Python programming is fun and rewarding", "threshold": 0.9},
            headers=headers
        )

        assert response.status_code == 200
        data = response.json()

        # All returned results should meet threshold
        for item in data["items"]:
            assert item["similarity_score"] >= 0.9
        assert data["threshold"] == 0.9

    def test_empty_results_returns_empty_list(self, client, two_users_with_nodes):
        """Test search with no matches returns empty list (not error)."""
        user1_id = two_users_with_nodes["user1_id"]
        headers = make_auth_headers(user1_id)

        # Search for something that definitely won't match with high threshold
        response = client.get(
            "/api/v1/memory/search",
            params={"q": "xyzabc123nonexistentquery", "threshold": 0.9},
            headers=headers
        )

        assert response.status_code == 200
        data = response.json()
        assert data["items"] == []
        assert data["count"] == 0

    def test_missing_query_parameter_returns_422(self, client, two_users_with_nodes):
        """Test missing required 'q' parameter returns validation error."""
        user1_id = two_users_with_nodes["user1_id"]
        headers = make_auth_headers(user1_id)

        # No 'q' parameter
        response = client.get("/api/v1/memory/search", headers=headers)

        assert response.status_code == 422
        data = response.json()
        assert "detail" in data

    def test_empty_query_parameter_returns_422(self, client, two_users_with_nodes):
        """Test empty 'q' parameter returns validation error."""
        user1_id = two_users_with_nodes["user1_id"]
        headers = make_auth_headers(user1_id)

        # Empty 'q' parameter
        response = client.get("/api/v1/memory/search", params={"q": ""}, headers=headers)

        assert response.status_code == 422
        data = response.json()
        assert "detail" in data

    def test_query_too_long_returns_422(self, client, two_users_with_nodes):
        """Test query exceeding max length returns validation error."""
        user1_id = two_users_with_nodes["user1_id"]
        headers = make_auth_headers(user1_id)

        # Query > 500 chars
        long_query = "x" * 501
        response = client.get("/api/v1/memory/search", params={"q": long_query}, headers=headers)

        assert response.status_code == 422
        data = response.json()
        assert "detail" in data

    def test_invalid_node_type_returns_422(self, client, two_users_with_nodes):
        """Test invalid node_type returns validation error."""
        user1_id = two_users_with_nodes["user1_id"]
        headers = make_auth_headers(user1_id)

        response = client.get(
            "/api/v1/memory/search",
            params={"q": "test", "node_type": "invalid_type"},
            headers=headers
        )

        assert response.status_code == 422
        data = response.json()
        assert "detail" in data

    def test_invalid_limit_returns_422(self, client, two_users_with_nodes):
        """Test limit outside valid range returns validation error."""
        user1_id = two_users_with_nodes["user1_id"]
        headers = make_auth_headers(user1_id)

        # limit < 1
        response = client.get("/api/v1/memory/search", params={"q": "test", "limit": 0}, headers=headers)
        assert response.status_code == 422

        # limit > 50
        response = client.get("/api/v1/memory/search", params={"q": "test", "limit": 51}, headers=headers)
        assert response.status_code == 422

    def test_invalid_threshold_returns_422(self, client, two_users_with_nodes):
        """Test threshold outside valid range returns validation error."""
        user1_id = two_users_with_nodes["user1_id"]
        headers = make_auth_headers(user1_id)

        # threshold < -1.0
        response = client.get("/api/v1/memory/search", params={"q": "test", "threshold": -1.1}, headers=headers)
        assert response.status_code == 422

        # threshold > 1.0
        response = client.get("/api/v1/memory/search", params={"q": "test", "threshold": 1.1}, headers=headers)
        assert response.status_code == 422

    def test_unauthenticated_request_returns_401(self, client):
        """Test request without auth header returns 401."""
        response = client.get("/api/v1/memory/search", params={"q": "test"})

        assert response.status_code == 401
        data = response.json()
        assert "detail" in data
        assert "Invalid authentication credentials" in data["detail"]

    def test_invalid_token_returns_401(self, client):
        """Test request with invalid token returns 401."""
        headers = {"Authorization": "Bearer invalid.token.here"}
        response = client.get("/api/v1/memory/search", params={"q": "test"}, headers=headers)

        assert response.status_code == 401
        data = response.json()
        assert "detail" in data

    def test_results_sorted_by_similarity_desc(self, client, two_users_with_nodes):
        """Test results are sorted by similarity score descending."""
        user1_id = two_users_with_nodes["user1_id"]
        headers = make_auth_headers(user1_id)

        response = client.get("/api/v1/memory/search", params={"q": "python programming"}, headers=headers)

        assert response.status_code == 200
        data = response.json()

        if data["count"] > 1:
            scores = [item["similarity_score"] for item in data["items"]]
            assert scores == sorted(scores, reverse=True)

    def test_response_includes_all_metadata(self, client, two_users_with_nodes):
        """Test response includes all expected metadata fields."""
        user1_id = two_users_with_nodes["user1_id"]
        headers = make_auth_headers(user1_id)

        response = client.get(
            "/api/v1/memory/search",
            params={"q": "test", "node_type": "insight", "limit": 5, "threshold": 0.5},
            headers=headers
        )

        assert response.status_code == 200
        data = response.json()

        assert data["query"] == "test"
        assert data["node_type_filter"] == "insight"
        assert data["limit"] == 5
        assert data["threshold"] == 0.5
        assert "count" in data
        assert "items" in data