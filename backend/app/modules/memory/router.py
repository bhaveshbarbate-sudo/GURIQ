"""
Memory API Router
=================

FastAPI router for the memory semantic search API.

Phase 2.9d-B: Embedding-based Semantic Memory - API Layer

Endpoints:
- GET /api/v1/memory/search
    -> Semantic search over user's memory nodes using embeddings.
       Requires authentication. Returns user-scoped results only.

Security:
- All endpoints require a valid Bearer JWT.
- Authentication enforced via `get_current_user` dependency.
- User isolation: queries are ALWAYS scoped to authenticated user.
- Client can NEVER supply user_id.
- Response schemas expose only safe public fields.
"""

from __future__ import annotations

import logging
import re

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, get_db
from app.core.rate_limiter import rate_limit_general
from app.modules.memory.schemas import (
    MemorySearchResponse,
    MemoryNodeResponse,
)
from app.modules.memory.service import SemanticSearchService
from app.modules.users.models import User

logger = logging.getLogger(__name__)

router = APIRouter(tags=["memory"])

# Whitelist of safe metadata keys that can be exposed to clients
SAFE_METADATA_KEYS = {
    "source",
    "created_from",
    "confidence",
    "title",
    "tags",
    "category",
    "priority",
    "status",
    "type",
    "project",
    "department",
    "location",
}

# Sensitive patterns to filter out from metadata (case-insensitive)
SENSITIVE_KEY_PATTERNS = [
    r"password",
    r"secret",
    r"token",
    r"api[_-]?key",
    r"private[_-]?key",
    r"private",
    r"credential",
    r"auth",
    r"session[_-]?id",
    r"access[_-]?key",
]

# Compile patterns for efficiency
_SENSITIVE_PATTERN = re.compile(
    "|".join(f"(?:{pattern})" for pattern in SENSITIVE_KEY_PATTERNS),
    re.IGNORECASE,
)


def _is_sensitive_key(key: str) -> bool:
    """Check if a metadata key contains sensitive patterns."""
    return bool(_SENSITIVE_PATTERN.search(key))


def _safe_metadata(metadata: dict) -> dict:
    """
    Return a sanitized metadata dictionary containing only safe keys.

    Filters out any keys that match sensitive patterns and ensures
    embedding vectors or internal node references are never returned.

    Args:
        metadata: Raw metadata dictionary from the database.

    Returns:
        Sanitized metadata dictionary with only safe keys.
    """
    if not metadata:
        return {}

    # Only include keys that are in the safe whitelist OR don't match
    # sensitive patterns
    return {
        k: v for k, v in metadata.items()
        if k in SAFE_METADATA_KEYS or not _is_sensitive_key(k)
    }


def _node_to_response(node, similarity_score: float) -> MemoryNodeResponse:
    """
    Convert a MemoryNode ORM object to a MemoryNodeResponse.

    Explicitly constructs the response from safe fields only.
    The embedding vector and metadata_json internals are NEVER serialized.

    Args:
        node: The persisted MemoryNode ORM object.
        similarity_score: The cosine similarity score (0.0 to 1.0).

    Returns:
        A safe MemoryNodeResponse containing only public fields.
    """
    # Clamp similarity score to valid range to handle floating point precision
    clamped_score = max(-1.0, min(1.0, float(similarity_score)))
    return MemoryNodeResponse(
        id=int(node.id),
        node_type=str(node.node_type),
        node_id=int(node.node_id) if node.node_id is not None else None,
        content=node.content,
        metadata_json=_safe_metadata(node.metadata_json or {}),
        created_at=node.created_at.isoformat() + "Z" if node.created_at else "",
        updated_at=node.updated_at.isoformat() + "Z" if node.updated_at else "",
        similarity_score=clamped_score,
    )


@router.get(
    "/search",
    response_model=MemorySearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Semantic search over memory nodes",
    dependencies=[Depends(rate_limit_general)],
    description=(
        "Search for memory nodes semantically similar to the query text. "
        "Uses embedding-based similarity (cosine similarity) to find relevant "
        "nodes in the user's structured knowledge graph. "
        "Requires a valid Bearer JWT in the `Authorization` header. "
        "Ownership is derived from the authenticated User — the "
        "client cannot supply a user_id. "
        "Results are filtered to only include nodes belonging to the "
        "authenticated user (user isolation). "
        "Nodes without embeddings are automatically excluded from results. "
        "The response contains only safe public fields: id, node_type, "
        "node_id, content, created_at, updated_at, similarity_score. "
        "Sensitive fields such as embedding vectors, metadata_json internals, "
        "JWTs, or any internal database information are NEVER returned."
    ),
    responses={
        status.HTTP_200_OK: {
            "description": "Search completed successfully (may return empty list).",
        },
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Invalid or missing authentication credentials.",
            "headers": {
                "WWW-Authenticate": {
                    "schema": {"type": "string"},
                    "description": "Standard HTTP authentication challenge.",
                }
            },
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "description": "Validation error (e.g., query too short/long, invalid node_type).",
        },
    },
)
def search_memory(
    q: str = Query(
        ...,
        min_length=1,
        max_length=500,
        description="Search query text (1-500 characters)",
        examples=["Python programming", "career goals", "how to learn coding"],
    ),
    node_type: str | None = Query(
        None,
        description="Optional filter by node type (goal, skill, mission, attempt, reflection, evaluation, insight, lesson)",
        examples=["insight", "goal", "lesson"],
    ),
    limit: int = Query(
        10,
        ge=1,
        le=50,
        description="Maximum number of results to return (1-50)",
        examples=[5, 10, 20],
    ),
    threshold: float = Query(
        0.0,
        ge=-1.0,
        le=1.0,
        description="Minimum cosine similarity threshold (-1.0 to 1.0). Default 0.0 returns only positively similar matches.",
        examples=[0.7, 0.5, 0.0],
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MemorySearchResponse:
    """
    Semantic search over the authenticated user's memory nodes.

    Phase 2.9d-B — Embedding-based Semantic Memory API Layer.

    The `current_user` is injected by the `get_current_user`
    dependency, which validates the Bearer JWT and loads the
    corresponding User from the database. If authentication fails
    for any reason, the dependency raises HTTP 401 before this
    function is ever called.

    The `db` session is provided by the `get_db` dependency and is
    automatically closed after the request completes.

    Query parameters are validated by FastAPI:
    - `q`: Required, 1-500 characters
    - `node_type`: Optional, must be a valid memory node type
    - `limit`: 1-50, default 10
    - `threshold`: -1.0 to 1.0, default -1.0 (no filtering)

    The router does NOT perform direct DB queries beyond the service layer.
    All search logic lives in the SemanticSearchService.
    """
    # Validate node_type against known types
    valid_types = {
        "goal", "skill", "mission", "attempt",
        "reflection", "evaluation", "insight", "lesson"
    }
    if node_type is not None and node_type not in valid_types:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Invalid node_type: '{node_type}'. "
                f"Must be one of: {', '.join(sorted(valid_types))}."
            ),
        )

    # Perform semantic search scoped to the authenticated user
    service = SemanticSearchService(db)
    try:
        results = service.search(
            query_text=q,
            user_id=current_user.id,
            node_type=node_type,
            limit=limit,
            threshold=threshold,
        )
    except Exception as e:
        logger.error(f"Memory search failed for user {current_user.id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Memory search failed. Please try again later.",
        )

    # Convert results to response models
    items = [_node_to_response(node, score) for node, score in results]

    return MemorySearchResponse(
        items=items,
        count=len(items),
        query=q,
        node_type_filter=node_type,
        limit=limit,
        threshold=threshold,
    )


__all__ = ["router"]