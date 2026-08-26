"""
GURIQ Memory Module
===================

Phase 2.9d-A: Native Nova Memory Foundation
Phase 2.9d-B: Embedding-based Semantic Memory

Provides a structured knowledge graph layer over existing GURIQ domain
entities, enabling semantic memory and learning overlay capabilities.
"""

from .models import (
    MemoryNode,
    MemoryEdge,
    MemoryOverlay,
    NODE_TYPE_GOAL,
    NODE_TYPE_SKILL,
    NODE_TYPE_MISSION,
    NODE_TYPE_ATTEMPT,
    NODE_TYPE_REFLECTION,
    NODE_TYPE_EVALUATION,
    NODE_TYPE_INSIGHT,
    NODE_TYPE_LESSON,
    EDGE_TYPE_DERIVES_FROM,
    EDGE_TYPE_SUPPORTS,
    EDGE_TYPE_CONTRADICTS,
    EDGE_TYPE_IMPROVES,
    EDGE_TYPE_LEADS_TO,
    EDGE_TYPE_EVALUATES,
    CONFIDENCE_EXTRACTED,
    CONFIDENCE_INFERRED,
    CONFIDENCE_AMBIGUOUS,
    TAG_PREFERRED,
    TAG_TENTATIVE,
    TAG_CONTESTED,
)
from .service import (
    SemanticSearchService,
    search_memory,
)
from .schemas import (
    MemoryNodeResponse,
    MemorySearchResponse,
    MemorySearchRequest,
)

__all__ = [
    "MemoryNode",
    "MemoryEdge",
    "MemoryOverlay",
    # Node type constants
    "NODE_TYPE_GOAL",
    "NODE_TYPE_SKILL",
    "NODE_TYPE_MISSION",
    "NODE_TYPE_ATTEMPT",
    "NODE_TYPE_REFLECTION",
    "NODE_TYPE_EVALUATION",
    "NODE_TYPE_INSIGHT",
    "NODE_TYPE_LESSON",
    # Edge type constants
    "EDGE_TYPE_DERIVES_FROM",
    "EDGE_TYPE_SUPPORTS",
    "EDGE_TYPE_CONTRADICTS",
    "EDGE_TYPE_IMPROVES",
    "EDGE_TYPE_LEADS_TO",
    "EDGE_TYPE_EVALUATES",
    # Confidence constants
    "CONFIDENCE_EXTRACTED",
    "CONFIDENCE_INFERRED",
    "CONFIDENCE_AMBIGUOUS",
    # Tag constants
    "TAG_PREFERRED",
    "TAG_TENTATIVE",
    "TAG_CONTESTED",
    # Semantic Search Service
    "SemanticSearchService",
    "search_memory",
    # API Schemas
    "MemoryNodeResponse",
    "MemorySearchResponse",
    "MemorySearchRequest",
]
