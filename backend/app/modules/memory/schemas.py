"""
Memory Module Schemas
---------------------
Pydantic models for memory semantic search request/response validation.
"""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ---------------------------------------------------------------------------
# Limits
# ---------------------------------------------------------------------------

MAX_QUERY_LENGTH = 4000
MIN_LIMIT = 1
MAX_LIMIT = 100
DEFAULT_LIMIT = 10
THRESHOLD_MIN = -1.0
THRESHOLD_MAX = 1.0
DEFAULT_THRESHOLD = 0.0


# ---------------------------------------------------------------------------
# Request Schema
# ---------------------------------------------------------------------------

class MemorySearchRequest(BaseModel):
    """Request parameters for semantic memory search."""

    query: str = Field(
        ...,
        description="The text to search for semantically similar memories.",
        max_length=MAX_QUERY_LENGTH,
    )
    node_type: Optional[str] = Field(
        default=None,
        description="Optional filter by memory node type.",
        max_length=32,
    )
    limit: int = Field(
        default=DEFAULT_LIMIT,
        ge=MIN_LIMIT,
        le=MAX_LIMIT,
        description="Maximum number of results to return.",
    )
    threshold: float = Field(
        default=THRESHOLD_MIN,
        ge=THRESHOLD_MIN,
        le=THRESHOLD_MAX,
        description="Minimum cosine similarity score (-1.0 to 1.0).",
    )

    @field_validator("query")
    @classmethod
    def _validate_query(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("query must be a string.")
        stripped = v.strip()
        if stripped == "":
            raise ValueError("query must not be empty or whitespace-only.")
        return stripped


# ---------------------------------------------------------------------------
# Response Schemas
# ---------------------------------------------------------------------------

class MemoryNodeResponse(BaseModel):
    """Safe public representation of a single memory node."""

    id: int = Field(
        ...,
        ge=1,
        description="Internal DB primary key.",
    )
    node_type: str = Field(
        ...,
        min_length=1,
        max_length=32,
        description="Type of memory node.",
    )
    node_id: Optional[int] = Field(
        default=None,
        description="Optional source entity primary key.",
    )
    content: Optional[str] = Field(
        default=None,
        description="Text content of the memory node.",
    )
    metadata_json: dict = Field(
        default_factory=dict,
        description="Flexible per-node metadata.",
    )
    created_at: str = Field(
        ...,
        description="When the node was created (UTC, ISO 8601).",
    )
    updated_at: str = Field(
        ...,
        description="When the node was last updated (UTC, ISO 8601).",
    )
    similarity_score: float = Field(
        ...,
        ge=-1.0,
        le=1.0,
        description="Cosine similarity score between query and node embedding.",
    )

    model_config = ConfigDict(from_attributes=True)


class MemorySearchResponse(BaseModel):
    """Response payload for semantic memory search."""

    items: List[MemoryNodeResponse] = Field(
        default_factory=list,
        description="List of matched memory nodes with similarity scores.",
    )
    count: int = Field(
        ...,
        ge=0,
        description="Total number of results returned.",
    )
    query: str = Field(
        ...,
        description="The original search query.",
    )
    node_type_filter: Optional[str] = Field(
        default=None,
        description="Node type filter applied (if any).",
    )
    limit: int = Field(
        ...,
        ge=1,
        description="Maximum number of results requested.",
    )
    threshold: float = Field(
        ...,
        ge=-1.0,
        le=1.0,
        description="Minimum similarity threshold applied.",
    )


__all__ = [
    "MemorySearchRequest",
    "MemoryNodeResponse",
    "MemorySearchResponse",
    # Limits
    "MAX_QUERY_LENGTH",
    "MIN_LIMIT",
    "MAX_LIMIT",
    "DEFAULT_LIMIT",
    "THRESHOLD_MIN",
    "THRESHOLD_MAX",
]