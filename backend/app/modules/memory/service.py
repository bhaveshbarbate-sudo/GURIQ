"""
Memory Service - Semantic Search Layer
======================================

Provides semantic search capabilities over MemoryNode embeddings.
Supports both PostgreSQL (with pgvector/HNSW) and SQLite (in-memory).

Phase 2.9d-B Step 5: Semantic Search Service
"""

from __future__ import annotations

import math
from typing import List, Optional, Tuple

from sqlalchemy import select, text, func
from sqlalchemy.orm import Session

from app.modules.ai.embedding import embed, get_config
from app.modules.memory.models import MemoryNode
from app.modules.memory.schemas import THRESHOLD_MIN


def _cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
    """Calculate cosine similarity between two vectors."""
    if len(vec1) != len(vec2):
        raise ValueError("Vectors must have the same dimension")

    dot_product = sum(a * b for a, b in zip(vec1, vec2))
    norm1 = math.sqrt(sum(a * a for a in vec1))
    norm2 = math.sqrt(sum(b * b for b in vec2))

    if norm1 == 0 or norm2 == 0:
        return 0.0

    return dot_product / (norm1 * norm2)


class SemanticSearchService:
    """
    Service for semantic search over memory nodes using embeddings.

    Supports two backends:
    - PostgreSQL with pgvector: Uses HNSW index for efficient ANN search
    - SQLite: Falls back to in-memory cosine similarity computation
    """

    def __init__(self, session: Session):
        self.session = session

    def _is_postgresql(self) -> bool:
        """Check if the session is connected to PostgreSQL."""
        return self.session.bind.dialect.name == 'postgresql'

    def search(
        self,
        query_text: str,
        user_id: int,
        *,
        node_type: Optional[str] = None,
        limit: int = 10,
        threshold: float = THRESHOLD_MIN,
        exclude_node_ids: Optional[List[int]] = None,
    ) -> List[Tuple[MemoryNode, float]]:
        """
        Search for memory nodes semantically similar to query_text.

        Args:
            query_text: The text to search for
            user_id: User ID to scope the search (required for security)
            node_type: Optional filter by node type
            limit: Maximum number of results to return
            threshold: Minimum cosine similarity score (-1.0 to 1.0)
            exclude_node_ids: Optional list of node IDs to exclude from results

        Returns:
            List of (MemoryNode, similarity_score) tuples, sorted by score descending
        """
        # Generate query embedding
        query_embedding = embed(query_text)

        if self._is_postgresql():
            return self._search_postgresql(
                query_embedding, user_id, node_type, limit, threshold, exclude_node_ids
            )
        else:
            return self._search_sqlite(
                query_embedding, user_id, node_type, limit, threshold, exclude_node_ids
            )

    def _search_postgresql(
        self,
        query_embedding: List[float],
        user_id: int,
        node_type: Optional[str],
        limit: int,
        threshold: float,
        exclude_node_ids: Optional[List[int]],
    ) -> List[Tuple[MemoryNode, float]]:
        """
        PostgreSQL search using pgvector cosine distance.

        Uses the HNSW index (ix_memory_nodes_embedding_hnsw) for efficient
        approximate nearest neighbor search.

        The pgvector extension provides the <=> operator for cosine distance.
        When the HNSW index is built with vector_cosine_ops, the query planner
        can use it for efficient ANN search.
        """
        # Serialize the query embedding to pgvector array literal format
        vec_str = "[" + ",".join(str(x) for x in query_embedding) + "]"

        # Build the query using raw SQL for the vector operators.
        # We use a subquery to apply LIMIT first (via the HNSW index),
        # then filter by threshold and fetch full node objects.
        # This ensures the HNSW index is used for the initial ANN retrieval.
        vec_param = {"vec": vec_str}
        query_conditions: List[str] = ["user_id = :user_id", "embedding IS NOT NULL"]
        if node_type:
            query_conditions.append("node_type = :node_type")
            vec_param["node_type"] = node_type
        if exclude_node_ids:
            # Build placeholder list for exclude
            placeholders = ",".join(f":exclude_{i}" for i in range(len(exclude_node_ids)))
            query_conditions.append(f"id NOT IN ({placeholders})")
            for i, nid in enumerate(exclude_node_ids):
                vec_param[f"exclude_{i}"] = nid
        vec_param["user_id"] = user_id

        where_clause = " AND ".join(query_conditions)

        # Use raw SQL to leverage pgvector's <=> cosine distance operator
        sql = text(f"""
            SELECT id, 1 - (embedding <=> :vec) AS similarity
            FROM memory_nodes
            WHERE {where_clause}
            ORDER BY embedding <=> :vec
            LIMIT :limit * 2
        """)
        vec_param["limit"] = limit

        # Execute the query - the HNSW index supports this ORDER BY
        rows = self.session.execute(sql, vec_param).fetchall()

        # Fetch full MemoryNode objects and apply threshold filter
        node_ids = [row[0] for row in rows]
        nodes = self.session.execute(
            select(MemoryNode).where(MemoryNode.id.in_(node_ids))
        ).scalars().all()
        node_map = {n.id: n for n in nodes}

        results = []
        for row in rows:
            node_id, similarity = row[0], row[1]
            node = node_map.get(node_id)
            if node is not None and similarity >= threshold:
                results.append((node, similarity))

        # Sort by similarity descending (already sorted, but be explicit)
        results.sort(key=lambda x: x[1], reverse=True)
        return results[:limit]

    def _search_sqlite(
        self,
        query_embedding: List[float],
        user_id: int,
        node_type: Optional[str],
        limit: int,
        threshold: float,
        exclude_node_ids: Optional[List[int]],
    ) -> List[Tuple[MemoryNode, float]]:
        """
        SQLite search using in-memory cosine similarity.

        Since SQLite doesn't have pgvector, we fetch all candidate nodes
        and compute similarity in Python. This is acceptable for development
        and small datasets.
        """
        # Base query: select nodes with non-null embeddings for this user
        stmt = select(MemoryNode).where(
            MemoryNode.user_id == user_id,
            MemoryNode.embedding.is_not(None),
        )

        # Add node_type filter if provided
        if node_type:
            stmt = stmt.where(MemoryNode.node_type == node_type)

        # Exclude specific node IDs if provided
        if exclude_node_ids:
            stmt = stmt.where(MemoryNode.id.notin_(exclude_node_ids))

        # Fetch all candidates (no LIMIT here - we need all for ranking)
        nodes = self.session.execute(stmt).scalars().all()

        # Compute cosine similarity for each node
        results = []
        for node in nodes:
            if node.embedding is not None:
                similarity = _cosine_similarity(query_embedding, node.embedding)
                if similarity >= threshold:
                    results.append((node, similarity))

        # Sort by similarity descending and apply limit
        results.sort(key=lambda x: x[1], reverse=True)
        return results[:limit]

    def search_by_embedding(
        self,
        query_embedding: List[float],
        user_id: int,
        *,
        node_type: Optional[str] = None,
        limit: int = 10,
        threshold: float = THRESHOLD_MIN,
        exclude_node_ids: Optional[List[int]] = None,
    ) -> List[Tuple[MemoryNode, float]]:
        """
        Search for nodes similar to a given embedding vector.

        Args:
            query_embedding: Pre-computed embedding vector to search with
            user_id: User ID to scope the search (required for security)
            node_type: Optional filter by node type
            limit: Maximum number of results
            threshold: Minimum cosine similarity score
            exclude_node_ids: Optional list of node IDs to exclude from results

        Returns:
            List of (MemoryNode, similarity_score) tuples
        """
        if self._is_postgresql():
            return self._search_postgresql(
                query_embedding, user_id, node_type, limit, threshold, exclude_node_ids
            )
        else:
            return self._search_sqlite(
                query_embedding, user_id, node_type, limit, threshold, exclude_node_ids
            )

    def search_by_node(
        self,
        source_node_id: int,
        user_id: int,
        *,
        node_type: Optional[str] = None,
        limit: int = 10,
        threshold: float = THRESHOLD_MIN,
        exclude_source: bool = True,
    ) -> List[Tuple[MemoryNode, float]]:
        """
        Search for nodes similar to an existing memory node.

        Args:
            source_node_id: ID of the node to use as query
            user_id: User ID to scope the search (required for security)
            node_type: Optional filter by node type
            limit: Maximum number of results
            threshold: Minimum cosine similarity score
            exclude_source: Whether to exclude the source node from results

        Returns:
            List of (MemoryNode, similarity_score) tuples
        """
        # Fetch the source node
        source_node = self.session.get(MemoryNode, source_node_id)

        if source_node is None:
            raise ValueError(f"MemoryNode {source_node_id} not found")

        if source_node.user_id != user_id:
            raise ValueError("Source node does not belong to user")

        if source_node.embedding is None:
            raise ValueError("Source node has no embedding")

        exclude_ids = [source_node_id] if exclude_source else None

        # Use the source node's embedding directly
        return self.search_by_embedding(
            query_embedding=source_node.embedding,
            user_id=user_id,
            node_type=node_type,
            limit=limit,
            threshold=threshold,
            exclude_node_ids=exclude_ids,
        )

    def get_similar_nodes(
        self,
        node: MemoryNode,
        *,
        node_type: Optional[str] = None,
        limit: int = 10,
        threshold: float = THRESHOLD_MIN,
    ) -> List[Tuple[MemoryNode, float]]:
        """
        Convenience method to find nodes similar to a given MemoryNode object.

        Args:
            node: The MemoryNode to search from
            node_type: Optional filter by node type
            limit: Maximum number of results
            threshold: Minimum cosine similarity score

        Returns:
            List of (MemoryNode, similarity_score) tuples
        """
        if node.embedding is None:
            raise ValueError("Node has no embedding")

        return self.search_by_embedding(
            query_embedding=node.embedding,
            user_id=node.user_id,
            node_type=node_type,
            limit=limit,
            threshold=threshold,
            exclude_node_ids=[node.id],
        )


# Module-level convenience function for simple use cases
def search_memory(
    session: Session,
    query_text: str,
    user_id: int,
    *,
    node_type: Optional[str] = None,
    limit: int = 10,
    threshold: float = THRESHOLD_MIN,
) -> List[Tuple[MemoryNode, float]]:
    """
    Convenience function for one-off semantic searches.

    Args:
        session: Database session
        query_text: Text to search for
        user_id: User ID to scope search
        node_type: Optional node type filter
        limit: Max results
        threshold: Minimum similarity score

    Returns:
        List of (MemoryNode, similarity_score) tuples
    """
    service = SemanticSearchService(session)
    return service.search(
        query_text=query_text,
        user_id=user_id,
        node_type=node_type,
        limit=limit,
        threshold=threshold,
    )


__all__ = [
    "SemanticSearchService",
    "search_memory",
    "_cosine_similarity",
]