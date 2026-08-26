"""
Roadmap Models
--------------
SQLAlchemy ORM models for the roadmap module.

Currently exposes:
- Roadmap       ->  Persistent personalized roadmap for a single user.
                    Multiple versions per user (1:N with User) for
                    non-destructive versioning (Phase 2.8).
- RoadmapPhase  ->  A single ordered phase belonging to a Roadmap.
                    Many rows per Roadmap (1:N with Roadmap).

Design notes:
- The models are intentionally minimal. They persist ONLY the
  validated roadmap structure produced by Phase 2.4.1
  (`app.modules.roadmap.service.generate_roadmap`). They do NOT
  store provider metadata, raw AI responses, or any other
  untrusted data.
- `user_id` is the server-owned ownership field. The client can
  NEVER supply or modify it. It is always derived from the
  authenticated User.
- The structured roadmap data (goal, duration_days, summary,
  ordered phases) is stored as JSON on the Roadmap row. This
  matches the Phase 2.4.1 Pydantic schema exactly and keeps the
  persistence layer simple. The Pydantic schema remains the
  validation contract; the DB model is persistence only.
- `RoadmapPhase` is also modeled as a separate table for query
  convenience (e.g., "fetch phase N for user U") and to match the
  documented `roadmap_phases` table. The JSON column on `Roadmap`
  remains the source of truth for the full structure; the
  `RoadmapPhase` rows mirror it for relational access.
- No migrations are created in this phase. The repository does
  not yet have an established migration workflow that this phase
  requires.

Phase 2.8 — Versioning:
- A user may have multiple Roadmap rows (one per version). Exactly
  one row per user is marked `is_active=True` at any time. The
  active row is the one returned by GET /roadmap and is the one
  modified by PATCH /roadmaps/{id} and POST /roadmaps/rebuild.
- `version_number` is a 1-based, monotonically increasing integer
  scoped per user. It is assigned by the persistence layer at
  insert time and is never reused.
- `source` records how the version was created:
    * 'initial'      -> the first roadmap generated for the user
    * 'modification' -> created via PATCH /roadmaps/{id}
    * 'rebuild'      -> created via POST /roadmaps/rebuild
- `parent_version_id` is a self-referential FK to the previous
  active version (NULL for the initial version). It is for
  lineage/audit only and is NEVER exposed to clients.
- `modification_request` is the user's natural-language
  modification request (PATCH only). It is stored for audit and
  is NEVER exposed to clients.
- `change_explanation` is a short, server-generated explanation
  of what changed in this version. It is exposed to clients via
  the API response (Phase 2.8).
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB as _JSONB
from sqlalchemy.orm import relationship

from app.database.base import Base


# ---------------------------------------------------------------------------
# Model: Roadmap
# ---------------------------------------------------------------------------

class Roadmap(Base):
    """
    Persistent personalized roadmap for a single user.

    Multiple rows per user (one per version). Exactly one row per
    user is marked `is_active=True` at any time. The active row is
    the canonical roadmap for the user; older rows are preserved
    for history/audit and are NEVER returned by the public API.

    Fields:
    - id                  : Primary key.
    - user_id             : FK to users.id. NOT unique (1:N with
                            User for versioning). Server-owned.
    - goal                : The user's primary goal (echoed from
                            the validated Roadmap for query
                            convenience).
    - duration_days       : Total intended duration in days.
    - summary             : Short, motivating summary of the plan.
    - phases_data         : JSONB column holding the full ordered
                            list of phases (each with order, title,
                            description). This is the source of
                            truth for the structured roadmap data
                            and matches the Phase 2.4.1 Pydantic
                            schema.
    - version_number      : 1-based, monotonically increasing
                            version number scoped per user.
    - is_active           : True if this is the user's current
                            roadmap. Exactly one row per user has
                            is_active=True.
    - source              : How this version was created:
                            'initial' | 'modification' | 'rebuild'.
    - parent_version_id   : FK to roadmaps.id (self-referential).
                            The previous active version. NULL for
                            the initial version.
    - modification_request: The user's natural-language
                            modification request (PATCH only).
                            NULL for 'initial' and 'rebuild'.
    - change_explanation  : Short, server-generated explanation
                            of what changed in this version.
                            NULL for the initial version.
    - created_at          : When this version was created (UTC).
    - updated_at          : When this version was last updated (UTC).
    """

    __tablename__ = "roadmaps"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    goal = Column(String(200), nullable=False)
    duration_days = Column(Integer, nullable=False)
    summary = Column(Text, nullable=False)
    phases_data = Column(_JSONB, nullable=False)

    # Versioning columns (Phase 2.8)
    version_number = Column(Integer, nullable=False, default=1)
    is_active = Column(Boolean, nullable=False, default=True)
    source = Column(String(32), nullable=False, default="initial")
    parent_version_id = Column(
        Integer,
        ForeignKey("roadmaps.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    modification_request = Column(Text, nullable=True)
    change_explanation = Column(Text, nullable=True)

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

    user = relationship("User")
    phases = relationship(
        "RoadmapPhase",
        back_populates="roadmap",
        cascade="all, delete-orphan",
        order_by="RoadmapPhase.order",
    )
    parent_version = relationship(
        "Roadmap",
        remote_side="Roadmap.id",
        foreign_keys=[parent_version_id],
    )


# ---------------------------------------------------------------------------
# Model: RoadmapPhase
# ---------------------------------------------------------------------------

class RoadmapPhase(Base):
    """
    A single ordered phase belonging to a Roadmap.

    Many rows per Roadmap. The `order` field is 1-based and
    contiguous within a roadmap (matching the Phase 2.4.1
    Pydantic schema's phase-ordering invariant).

    Fields:
    - id          : Primary key.
    - roadmap_id  : FK to roadmaps.id. Indexed.
    - order       : 1-based ordinal position within the roadmap.
    - title       : Short, human-readable phase title.
    - description : Short paragraph describing the phase.
    - created_at  : When the phase was created (UTC).
    - updated_at  : When the phase was last updated (UTC).
    """

    __tablename__ = "roadmap_phases"

    id = Column(Integer, primary_key=True, index=True)
    roadmap_id = Column(
        Integer,
        ForeignKey("roadmaps.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    order = Column(Integer, nullable=False)
    title = Column(String(120), nullable=False)
    description = Column(Text, nullable=False)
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

    roadmap = relationship("Roadmap", back_populates="phases")


__all__ = [
    "Roadmap",
    "RoadmapPhase",
]
