"""
Memory Models
=============

SQLAlchemy ORM models for the structured knowledge graph memory layer.

Phase 2.9d-A scope:

- Structured Knowledge Graph Foundation
  - memory_nodes: represents entities in the user's growth knowledge graph
  - memory_edges: represents relationships between nodes
- Learning Overlay Foundation (Graphify-inspired)
  - memory_overlay: allows Nova to attach learning-state interpretations to nodes

Design principles:

1. All memory objects are owned by a single user (user_id).
2. No PostgreSQL-polymorphic foreign keys — node_id is optional and
   interpreted contextually by application logic.
3. Node/edge types are validated via String-backed enums consistent with
   the existing project convention (see onboarding_states.status).
4. JSONB is used for flexible metadata that may gain embeddings in Phase 2.9d-B.
5. Foreign keys use ON DELETE CASCADE for cleanup.
6. Unique constraints are carefully designed to work with SQLite's limited
   constraint syntax (no partial unique indexes).
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    TypeDecorator,
)
from sqlalchemy.dialects.postgresql import JSONB as _JSONB
from sqlalchemy.ext.compiler import compiles as _compiles
from sqlalchemy.orm import relationship

# ---------------------------------------------------------------------------
# SQLite JSONB compilation shim
# Maps PostgreSQL JSONB to SQLite JSON for DDL compilation.
# This is needed because models use JSONB from sqlalchemy.dialects.postgresql.
# The shim is registered conditionally based on the detected database dialect
# at engine creation time, so production (PostgreSQL) uses native JSONB
# while test environments (SQLite) get the compatibility mapping.
# ---------------------------------------------------------------------------


def _register_sqlite_jsonb_shim() -> None:
    """Register the JSONB -> JSON DDL shim for SQLite only.

    This is safe to call unconditionally: the decorator registrations
    are inert when the target dialect is not SQLite.  We guard on the
    dialect name so that production PostgreSQL engines never pick up
    the shim.
    """

    @_compiles(_JSONB, "sqlite")
    def _compile_jsonb_sqlite(type_, compiler, **kw):
        return "JSON"

    @_compiles(_JSONB, "pysqlite")
    def _compile_jsonb_pysqlite(type_, compiler, **kw):
        return "JSON"


# Register the shim only when the *current* engine dialect is SQLite.
# In production this is PostgreSQL and the shim is skipped entirely.
try:
    from .database.connection import engine as _engine
    if _engine.dialect.name in ("sqlite", "pysqlite"):
        _register_sqlite_jsonb_shim()
except Exception:
    # If the engine cannot be created (e.g. missing DATABASE_URL in
    # some import contexts), fall back to registering the shim so that
    # tests that inject their own SQLite engine still work.
    _register_sqlite_jsonb_shim()

from app.config import Settings
from app.database.base import Base
from app.modules.users.models import User
from app.core.security import get_settings


# ---------------------------------------------------------------------------
# Cross-database Vector type abstraction
# ---------------------------------------------------------------------------

# Try to import pgvector's VECTOR type
# pgvector >= 0.3.0 provides VECTOR from pgvector.sqlalchemy
# Older SQLAlchemy versions had VECTOR in sqlalchemy.dialects.postgresql
try:
    from pgvector.sqlalchemy import Vector as VECTOR  # type: ignore
    _HAS_PGVECTOR = True
except ImportError:
    try:
        from sqlalchemy.dialects.postgresql import VECTOR  # type: ignore
        _HAS_PGVECTOR = True
    except ImportError:
        _HAS_PGVECTOR = False
        VECTOR = None  # type: ignore


class VectorType(TypeDecorator):
    """Cross-database vector type.

    PostgreSQL with pgvector: uses VECTOR type
    PostgreSQL without pgvector / SQLite: stores as JSON TEXT
    """

    impl = Text
    cache_ok = True

    def __init__(self, dimension: int):
        super().__init__()
        self.dimension = dimension

    def load_dialect_impl(self, dialect):
        if dialect.name == 'postgresql' and _HAS_PGVECTOR:
            return dialect.type_descriptor(VECTOR(self.dimension))
        else:
            # SQLite and other dialects (or PostgreSQL without pgvector): store as JSON TEXT
            return dialect.type_descriptor(Text())

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if dialect.name == 'postgresql':
            # pgvector expects a list/array
            return value
        else:
            # SQLite: serialize to JSON
            import json
            return json.dumps(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if dialect.name == 'postgresql':
            return value
        else:
            # SQLite: deserialize from JSON
            import json
            return json.loads(value)


# Get embedding dimension from settings
EMBEDDING_DIMENSION = get_settings().EMBEDDING_DIMENSION

# ---------------------------------------------------------------------------
# Node type constants
# ---------------------------------------------------------------------------

NODE_TYPE_GOAL = "goal"
NODE_TYPE_SKILL = "skill"
NODE_TYPE_MISSION = "mission"
NODE_TYPE_ATTEMPT = "attempt"
NODE_TYPE_REFLECTION = "reflection"
NODE_TYPE_EVALUATION = "evaluation"
NODE_TYPE_INSIGHT = "insight"
NODE_TYPE_LESSON = "lesson"

# Frozen set used by the application layer for validation.
MEMORY_NODE_TYPES = frozenset({
    NODE_TYPE_GOAL,
    NODE_TYPE_SKILL,
    NODE_TYPE_MISSION,
    NODE_TYPE_ATTEMPT,
    NODE_TYPE_REFLECTION,
    NODE_TYPE_EVALUATION,
    NODE_TYPE_INSIGHT,
    NODE_TYPE_LESSON,
})


# ---------------------------------------------------------------------------
# Edge type constants
# ---------------------------------------------------------------------------

EDGE_TYPE_DERIVES_FROM = "derives_from"
EDGE_TYPE_SUPPORTS = "supports"
EDGE_TYPE_CONTRADICTS = "contradicts"
EDGE_TYPE_IMPROVES = "improves"
EDGE_TYPE_LEADS_TO = "leads_to"
EDGE_TYPE_EVALUATES = "evaluates"

# Frozen set used by the application layer for validation.
MEMORY_EDGE_TYPES = frozenset({
    EDGE_TYPE_DERIVES_FROM,
    EDGE_TYPE_SUPPORTS,
    EDGE_TYPE_CONTRADICTS,
    EDGE_TYPE_IMPROVES,
    EDGE_TYPE_LEADS_TO,
    EDGE_TYPE_EVALUATES,
})


# ---------------------------------------------------------------------------
# Confidence constants (Graphify-inspired)
# ---------------------------------------------------------------------------

CONFIDENCE_EXTRACTED = "extracted"
CONFIDENCE_INFERRED = "inferred"
CONFIDENCE_AMBIGUOUS = "ambiguous"

# Frozen set used by the application layer for validation.
MEMORY_EDGE_CONFIDENCES = frozenset({
    CONFIDENCE_EXTRACTED,
    CONFIDENCE_INFERRED,
    CONFIDENCE_AMBIGUOUS,
})


# ---------------------------------------------------------------------------
# Overlay tag constants (Graphify-inspired learning overlay)
# ---------------------------------------------------------------------------

TAG_PREFERRED = "preferred"
TAG_TENTATIVE = "tentative"
TAG_CONTESTED = "contested"

# Frozen set used by the application layer for validation.
MEMORY_OVERLAY_TAGS = frozenset({
    TAG_PREFERRED,
    TAG_TENTATIVE,
    TAG_CONTESTED,
})


# ---------------------------------------------------------------------------
# Helper strings for CHECK constraints
# ---------------------------------------------------------------------------

# Private copies for CHECK constraint generation
_MEMORY_NODE_TYPES = frozenset(MEMORY_NODE_TYPES)
_MEMORY_EDGE_TYPES = frozenset(MEMORY_EDGE_TYPES)
_MEMORY_EDGE_CONFIDENCES = frozenset(MEMORY_EDGE_CONFIDENCES)
_MEMORY_OVERLAY_TAGS = frozenset(MEMORY_OVERLAY_TAGS)

# Quoted versions for CHECK constraints (SQL requires quoted string literals)
_NODE_TYPE_VALUES_QUOTED = ",".join(f"'{v}'" for v in sorted(_MEMORY_NODE_TYPES))
_EDGE_TYPE_VALUES_QUOTED = ",".join(f"'{v}'" for v in sorted(_MEMORY_EDGE_TYPES))
_CONFIDENCE_VALUES_QUOTED = ",".join(f"'{v}'" for v in sorted(_MEMORY_EDGE_CONFIDENCES))
_TAG_VALUES_QUOTED = ",".join(f"'{v}'" for v in sorted(_MEMORY_OVERLAY_TAGS))


# ---------------------------------------------------------------------------
# Model: MemoryNode
# ---------------------------------------------------------------------------

class MemoryNode(Base):
    """
    A node in the user's structured knowledge graph.

    Nodes represent entities in the user's growth graph, either standalone
    (insights, lessons) or tied to an existing GURIQ domain object
    (missions, reflections, evaluations, etc.).

    Fields:
    - id              : Primary key.
    - user_id         : FK to users.id. Owns the node.
    - node_type       : Type of memory node (goal, skill, mission, attempt,
                        reflection, evaluation, insight, lesson).
    - node_id         : Optional FK to the source entity's primary key.
                        For example, a node with node_type='mission' and
                        node_id=<mission.pk> references the Mission row.
                        NULL for standalone insight/lesson nodes.
    - content         : Text content of the node (description, summary, etc.).
    - metadata_json   : JSONB for flexible per-node metadata (future embeddings,
                        scores, tags). Kept empty in Phase 2.9d-A.
    - created_at      : When the node was created (UTC).
    - updated_at      : When the node was last updated (UTC).
    """

    __tablename__ = "memory_nodes"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    node_type = Column(
        String(32),
        nullable=False,
    )
    node_id = Column(Integer, nullable=True)
    content = Column(Text, nullable=True)
    metadata_json = Column(_JSONB, nullable=False, default=dict)
    embedding = Column(VectorType(EMBEDDING_DIMENSION), nullable=True)
    created_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    # Relationships
    user = relationship("User")

    __table_args__ = (
        # Ensure node_type is a valid value
        CheckConstraint(
            f"node_type IN ({_NODE_TYPE_VALUES_QUOTED})",
            name="ck_memory_nodes_node_type_valid",
        ),
        # Unique constraint for nodes tied to a source entity (NULL allowed)
        # SQLite does not support partial unique indexes, so we handle this
        # at the application level: prevent duplicate non-NULL node_id per user+type
        # We add a regular unique constraint that allows multiple NULL node_ids
        UniqueConstraint(
            "user_id",
            "node_type",
            "node_id",
            name="uq_memory_nodes_owner_source",
        ),
        # Indexes for query efficiency
        Index("ix_memory_nodes_user_type", "user_id", "node_type"),
        Index("ix_memory_nodes_node_type", "node_type"),
    )

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<MemoryNode id={self.id} user_id={self.user_id} "
            f"type={self.node_type} node_id={self.node_id}>"
        )


# Comma-separated string for CHECK constraints
_NODE_TYPE_VALUES = ",".join(sorted(_MEMORY_NODE_TYPES))


# ---------------------------------------------------------------------------
# Model: MemoryEdge
# ---------------------------------------------------------------------------

class MemoryEdge(Base):
    """
    A directed edge between two memory nodes within the same user's graph.

    Edges represent relationships such as Goal → Skill, Mission → Attempt,
    or Reflection → Evaluation.  Both endpoints must belong to the same user
    as the edge.

    Fields:
    - id            : Primary key.
    - user_id       : FK to users.id. Must match source and target node owners.
    - source_node_id: FK to memory_nodes.id (edge origin).
    - target_node_id: FK to memory_nodes.id (edge destination).
    - edge_type     : Type of relationship (derives_from, supports, etc.).
    - confidence    : Graphify-inspired confidence: extracted | inferred | ambiguous.
    - metadata      : JSONB for flexible per-edge metadata.
    - created_at    : When the edge was created (UTC).
    """

    __tablename__ = "memory_edges"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_node_id = Column(
        Integer,
        ForeignKey("memory_nodes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    target_node_id = Column(
        Integer,
        ForeignKey("memory_nodes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    edge_type = Column(
        String(32),
        nullable=False,
    )
    confidence = Column(
        String(16),
        nullable=False,
        default=CONFIDENCE_INFERRED,
    )
    metadata_json = Column(_JSONB, nullable=False, default=dict)
    created_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )

    __table_args__ = (
        # Valid edge_type values
        CheckConstraint(
            f"edge_type IN ({_EDGE_TYPE_VALUES_QUOTED})",
            name="ck_memory_edges_edge_type_valid",
        ),
        # Valid confidence values
        CheckConstraint(
            f"confidence IN ({_CONFIDENCE_VALUES_QUOTED})",
            name="ck_memory_edges_confidence_valid",
        ),
        # Prevent self-edges (source == target)
        CheckConstraint(
            "source_node_id != target_node_id",
            name="ck_memory_edges_no_self_edge",
        ),
        # Prevent duplicate identical edges of the same type between the same nodes
        UniqueConstraint(
            "source_node_id",
            "target_node_id",
            "edge_type",
            name="uq_memory_edges_unique_relationship",
        ),
        # Composite index for efficient user-scoped edge traversal
        Index("ix_memory_edges_user_source", "user_id", "source_node_id"),
        Index("ix_memory_edges_user_target", "user_id", "target_node_id"),
    )

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<MemoryEdge id={self.id} user_id={self.user_id} "
            f"src={self.source_node_id} tgt={self.target_node_id} "
            f"type={self.edge_type}>"
        )


_EDGE_TYPE_VALUES = ",".join(sorted(_MEMORY_EDGE_TYPES))
_CONFIDENCE_VALUES = ",".join(sorted(_MEMORY_EDGE_CONFIDENCES))


# ---------------------------------------------------------------------------
# Model: MemoryOverlay
# ---------------------------------------------------------------------------

class MemoryOverlay(Base):
    """
    A learning-state interpretation attached to a memory node.

    Inspired by Graphify's learning overlay.  Allows Nova to record
    confidence-based judgments about a node:

    - preferred : the user consistently succeeds with this approach
    - tentative : Nova is uncertain but testing this hypothesis
    - contested : conflicting evidence or user disagreement

    Fields:
    - id              : Primary key.
    - user_id         : FK to users.id.
    - node_id         : FK to memory_nodes.id.
    - tag             : preferred | tentative | contested.
    - confidence      : Float in range [0, 1] (default 0.5).
    - provenance      : Short string describing the source of this judgment.
    - recency_weight  : Float in range [0, 1] for time-decayed significance.
    - created_at      : When the overlay was created (UTC).
    - updated_at      : When the overlay was last updated (UTC).
    """

    __tablename__ = "memory_overlays"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    node_id = Column(
        Integer,
        ForeignKey("memory_nodes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tag = Column(
        String(16),
        nullable=False,
    )
    confidence = Column(
        Float,
        nullable=False,
        default=0.5,
    )
    provenance = Column(
        String(255),
        nullable=True,
    )
    recency_weight = Column(
        Float,
        nullable=False,
        default=1.0,
    )
    created_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    __table_args__ = (
        # Valid tag values
        CheckConstraint(
            f"tag IN ({_TAG_VALUES_QUOTED})",
            name="ck_memory_overlays_tag_valid",
        ),
        # Confidence range [0, 1]
        CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="ck_memory_overlays_confidence_range",
        ),
        # Recency weight range [0, 1]
        CheckConstraint(
            "recency_weight >= 0 AND recency_weight <= 1",
            name="ck_memory_overlays_recency_weight_range",
        ),
        # One overlay tag per (user, node, tag) — prevents duplicate tags on
        # the same node for the same user, but allows updating confidence
        UniqueConstraint(
            "user_id",
            "node_id",
            "tag",
            name="uq_memory_overlays_user_node_tag",
        ),
        # Index for efficient user-scoped overlay queries
        Index("ix_memory_overlays_user_node", "user_id", "node_id"),
    )

    # Relationship
    node = relationship("MemoryNode", foreign_keys=[node_id])

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<MemoryOverlay id={self.id} user_id={self.user_id} "
            f"node_id={self.node_id} tag={self.tag}>"
        )


_TAG_VALUES = ",".join(sorted(_MEMORY_OVERLAY_TAGS))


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
    # Overlay tag constants
    "TAG_PREFERRED",
    "TAG_TENTATIVE",
    "TAG_CONTESTED",
    # Validation sets
    "MEMORY_NODE_TYPES",
    "MEMORY_EDGE_TYPES",
    "MEMORY_EDGE_CONFIDENCES",
    "MEMORY_OVERLAY_TAGS",
    # Helper strings for CHECK constraints
    "_NODE_TYPE_VALUES",
    "_EDGE_TYPE_VALUES",
    "_CONFIDENCE_VALUES",
    "_TAG_VALUES",
]