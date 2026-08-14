"""
Roadmap Persistence Service
---------------------------
Service-layer logic for persisting a validated Phase 2.4.1 Roadmap
to the database.

Responsibilities:
- Persist an already-validated `Roadmap` (or `RoadmapGenerationResult`)
  for the authenticated User.
- Enforce server-owned ownership (the `user_id` is ALWAYS derived
  from the authenticated User; the client can NEVER supply it).
- Keep `phases_data` (JSONB) and `RoadmapPhase` rows synchronized.
- Provide atomic, transactional persistence (no partial writes).
- Translate raw SQLAlchemy errors into safe domain errors.

This module does NOT:
- Call the AI provider. Phase 2.4.1 (`service.generate_roadmap`) is
  responsible for AI output validation. This module only persists
  already-validated data.
- Accept a user_id from the client. Ownership is ALWAYS derived
  from the authenticated User passed in by the caller.
- Trust any identifier supplied inside the Roadmap payload.
- Implement API endpoints, background jobs, onboarding triggers,
  or frontend integration.
- Modify the working Phase 2.4.1 generation implementation.

Phase representation:
- `phases_data` (JSONB on the `Roadmap` row) is the source of truth
  for the full ordered phase list. It matches the Phase 2.4.1
  Pydantic schema exactly.
- `RoadmapPhase` rows mirror the JSONB list for relational query
  convenience. They are kept synchronized inside the same
  transaction (delete-all + insert-all). They are NOT an
  independent source of truth.

Failure handling:
- All SQLAlchemy errors are translated to `RoadmapPersistenceError`
  with a safe, client-facing message. The original exception is
  chained (for logs) but never leaked in the message.
- The transaction is rolled back on any failure, so partial roadmap
  data is never left behind.

Phase 2.8 — Versioning:
- A user may have multiple Roadmap rows (one per version). Exactly
  one row per user is marked `is_active=True` at any time.
- `create_new_roadmap_version` is the canonical write path. It
  deactivates the user's current active version (if any) and
  inserts a new active version with the next `version_number`.
  The old version is preserved (is_active=False) for history.
- `get_roadmap_for_user` returns the user's active version (or
  None if the user has no roadmap yet).
- `get_roadmap_by_id_for_user` returns a specific roadmap row
  ONLY if it belongs to the authenticated user. This is the
  ownership check used by PATCH /roadmaps/{id}.
- `get_roadmap_history_for_user` returns all versions for the
  user, newest first. It is for audit/admin use and is NOT
  exposed by the public API in this phase.
"""

from __future__ import annotations

import logging
from typing import List, Optional, Union

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.modules.roadmap.models import Roadmap, RoadmapPhase
from app.modules.roadmap.schemas import (
    Roadmap as RoadmapSchema,
    RoadmapGenerationResult,
    RoadmapPhase as RoadmapPhaseSchema,
)
from app.modules.users.models import User


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Source constants (Phase 2.8)
# ---------------------------------------------------------------------------

SOURCE_INITIAL = "initial"
SOURCE_MODIFICATION = "modification"
SOURCE_REBUILD = "rebuild"

_VALID_SOURCES = frozenset({SOURCE_INITIAL, SOURCE_MODIFICATION, SOURCE_REBUILD})


# ---------------------------------------------------------------------------
# Domain errors
# ---------------------------------------------------------------------------

class RoadmapPersistenceError(Exception):
    """
    Raised when a roadmap cannot be persisted.

    Safe to expose to clients. The original SQLAlchemy error is
    chained (for logs) but never leaked in the message.
    """


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_session() -> Session:
    """Return a new database session from the existing SessionLocal factory."""
    return SessionLocal()


def _extract_roadmap(
    roadmap_or_result: Union[RoadmapSchema, RoadmapGenerationResult],
) -> RoadmapSchema:
    """
    Normalize the input to a `RoadmapSchema`.

    Accepts either a `Roadmap` directly or a `RoadmapGenerationResult`
    (in which case the embedded `.roadmap` is used). The provider
    metadata on `RoadmapGenerationResult` is intentionally NOT
    persisted — it is audit/log data, not roadmap data.
    """
    if isinstance(roadmap_or_result, RoadmapGenerationResult):
        return roadmap_or_result.roadmap
    if isinstance(roadmap_or_result, RoadmapSchema):
        return roadmap_or_result
    raise TypeError(
        "roadmap_or_result must be a Roadmap or RoadmapGenerationResult."
    )


def _phases_to_jsonb(phases: List[RoadmapPhaseSchema]) -> List[dict]:
    """
    Serialize the validated phase list to a JSONB-compatible list of
    plain dicts.

    The output preserves the exact ordering of the input list. Only
    the allowlisted fields (order, title, description) are included.
    """
    return [
        {
            "order": int(p.order),
            "title": str(p.title),
            "description": str(p.description),
        }
        for p in phases
    ]


def _next_version_number(session: Session, user_id: int) -> int:
    """
    Return the next version_number for the given user.

    Computed as (max existing version_number for user) + 1, or 1 if
    the user has no existing versions. This is monotonic per user
    and never reuses a number.
    """
    max_v = (
        session.query(Roadmap)
        .filter(Roadmap.user_id == user_id)
        .order_by(Roadmap.version_number.desc())
        .first()
    )
    if max_v is None:
        return 1
    return int(max_v.version_number) + 1


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def create_new_roadmap_version(
    user: User,
    roadmap_or_result: Union[RoadmapSchema, RoadmapGenerationResult],
    *,
    source: str = SOURCE_INITIAL,
    modification_request: Optional[str] = None,
    change_explanation: Optional[str] = None,
) -> Roadmap:
    """
    Create a new roadmap version for the authenticated user.

    This is the canonical write path for Phase 2.8. It is used by:
      - POST /roadmap (initial generation) -> source='initial'
      - PATCH /roadmaps/{id} (modification) -> source='modification'
      - POST /roadmaps/rebuild (rebuild)     -> source='rebuild'

    Behavior:
    - If the user has no roadmap yet, a new active version is
      created with version_number=1, is_active=True, and the
      provided source.
    - If the user already has an active roadmap, the existing
      active row is deactivated (is_active=False) and a new
      active row is inserted with version_number = previous + 1.
      The old row is preserved for history (is_active=False).
    - The `RoadmapPhase` rows are kept synchronized with
      `phases_data` inside the same transaction (delete-all +
      insert-all on the new row only).
    - The entire operation is atomic. If any step fails, the
      transaction is rolled back and no partial roadmap data is
      left behind.

    The caller MUST pass the authenticated User. Ownership is
    derived from the User object — never from any client-supplied
    identifier. The client cannot supply a user_id and there is no
    path through this function that touches another user's roadmap.

    Args:
        user: The authenticated User.
        roadmap_or_result: Either a validated `Roadmap` or a
            `RoadmapGenerationResult` (the embedded roadmap is used).
        source: One of 'initial', 'modification', 'rebuild'.
        modification_request: The user's natural-language
            modification request (PATCH only). Stored for audit.
            Must be None for 'initial' and 'rebuild'.
        change_explanation: Short, server-generated explanation
            of what changed in this version. Exposed to clients.

    Returns:
        The newly created (active) Roadmap ORM object (refreshed).

    Raises:
        ValueError: If user is None, the input is the wrong type,
            or source is invalid.
        RoadmapPersistenceError: If the database operation fails.
    """
    if user is None:
        raise ValueError("User must not be None.")

    if source not in _VALID_SOURCES:
        raise ValueError(
            f"source must be one of {sorted(_VALID_SOURCES)}, got {source!r}."
        )

    if source == SOURCE_MODIFICATION:
        if modification_request is None or not str(modification_request).strip():
            raise ValueError(
                "modification_request is required when source='modification'."
            )
    else:
        # For 'initial' and 'rebuild', modification_request must be None.
        if modification_request is not None:
            raise ValueError(
                "modification_request must be None when source is "
                f"{source!r}."
            )

    roadmap_schema = _extract_roadmap(roadmap_or_result)

    # Build the JSONB payload from the validated phase list. We use
    # the Pydantic-validated phases (not anything from the raw
    # payload) so the JSONB column is guaranteed to match the
    # validated Roadmap exactly.
    phases_jsonb = _phases_to_jsonb(roadmap_schema.phases)

    # Normalize optional text fields.
    mod_req_clean: Optional[str] = None
    if modification_request is not None:
        mod_req_clean = str(modification_request).strip() or None

    change_exp_clean: Optional[str] = None
    if change_explanation is not None:
        change_exp_clean = str(change_explanation).strip() or None

    session: Session = _get_session()
    try:
        # Look up the user's current active roadmap (if any).
        current_active = (
            session.query(Roadmap)
            .filter(Roadmap.user_id == user.id, Roadmap.is_active == True)  # noqa: E712
            .first()
        )

        # Compute the next version number.
        next_version = _next_version_number(session, user.id)

        # Deactivate the current active version (if any). This is
        # the non-destructive versioning step: the old row is
        # preserved with is_active=False.
        parent_id: Optional[int] = None
        if current_active is not None:
            current_active.is_active = False
            parent_id = int(current_active.id)

        # Insert the new active version.
        new_roadmap = Roadmap(
            user_id=user.id,
            goal=roadmap_schema.goal,
            duration_days=roadmap_schema.duration_days,
            summary=roadmap_schema.summary,
            phases_data=phases_jsonb,
            version_number=next_version,
            is_active=True,
            source=source,
            parent_version_id=parent_id,
            modification_request=mod_req_clean,
            change_explanation=change_exp_clean,
        )
        session.add(new_roadmap)
        # Flush so the new roadmap gets an id and the phase rows
        # can reference it.
        session.flush()

        # Insert the new phase rows in order. We do NOT touch the
        # old roadmap's phase rows — they remain attached to the
        # old (now inactive) roadmap for history.
        for p in roadmap_schema.phases:
            session.add(
                RoadmapPhase(
                    roadmap_id=new_roadmap.id,
                    order=int(p.order),
                    title=str(p.title),
                    description=str(p.description),
                )
            )

        # Commit the whole transaction atomically.
        try:
            session.commit()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning("Failed to persist roadmap version.")
            raise RoadmapPersistenceError(
                "Failed to persist roadmap."
            ) from exc

        session.refresh(new_roadmap)
        return new_roadmap
    except RoadmapPersistenceError:
        raise
    except SQLAlchemyError as exc:
        # Defensive: any unexpected SQLAlchemy error is wrapped and
        # the transaction is rolled back.
        try:
            session.rollback()
        except Exception:
            pass
        logger.warning("Unexpected database error while persisting roadmap.")
        raise RoadmapPersistenceError(
            "Failed to persist roadmap."
        ) from exc
    finally:
        session.close()


def save_roadmap_for_user(
    user: User,
    roadmap_or_result: Union[RoadmapSchema, RoadmapGenerationResult],
) -> Roadmap:
    """
    Backward-compatible wrapper for `create_new_roadmap_version`.

    Preserves the Phase 2.4.2 Part 2 contract: creates the initial
    roadmap for a user with no roadmap, or updates the existing
    roadmap in place. In Phase 2.8, "update in place" is implemented
    as "create a new version and deactivate the old one" — the
    public API contract (one active roadmap per user) is preserved.

    This wrapper exists so existing callers (Phase 2.4.2 Part 3
    integration, Phase 2.5 router, Phase 2.6 onboarding integration,
    Phase 2.7 verification) continue to work without modification.

    Args:
        user: The authenticated User.
        roadmap_or_result: Either a validated `Roadmap` or a
            `RoadmapGenerationResult`.

    Returns:
        The persisted Roadmap ORM object (the new active version).

    Raises:
        ValueError: If user is None or the input is the wrong type.
        RoadmapPersistenceError: If the database operation fails.
    """
    return create_new_roadmap_version(
        user=user,
        roadmap_or_result=roadmap_or_result,
        source=SOURCE_INITIAL,
        modification_request=None,
        change_explanation=None,
    )


def get_roadmap_for_user(user: User) -> Optional[Roadmap]:
    """
    Return the active persisted Roadmap for the authenticated user.

    Returns None if the user has no active roadmap yet. This is a
    read-only helper used by the API endpoints. It does NOT create
    a roadmap.

    The caller MUST pass the authenticated User. Ownership is derived
    from the User object — never from any client-supplied identifier.

    Args:
        user: The authenticated User.

    Returns:
        The active Roadmap ORM object, or None if no active roadmap
        exists.

    Raises:
        ValueError: If user is None.
        RoadmapPersistenceError: If the database read fails.
    """
    if user is None:
        raise ValueError("User must not be None.")

    session: Session = _get_session()
    try:
        return (
            session.query(Roadmap)
            .filter(Roadmap.user_id == user.id, Roadmap.is_active == True)  # noqa: E712
            .first()
        )
    except SQLAlchemyError as exc:
        logger.warning("Failed to load roadmap.")
        raise RoadmapPersistenceError(
            "Failed to load roadmap."
        ) from exc
    finally:
        session.close()


def get_roadmap_by_id_for_user(user: User, roadmap_id: int) -> Optional[Roadmap]:
    """
    Return a specific Roadmap row ONLY if it belongs to the user.

    This is the ownership check used by PATCH /roadmaps/{id}. It
    enforces that the client can NEVER access or modify another
    user's roadmap, even if they guess or supply a roadmap id.

    The caller MUST pass the authenticated User. Ownership is derived
    from the User object — never from any client-supplied identifier.
    The roadmap_id is treated as an opaque identifier; it is only
    used to look up the row, and the row is only returned if its
    `user_id` matches the authenticated user's id.

    Args:
        user: The authenticated User.
        roadmap_id: The internal DB id of the roadmap row.

    Returns:
        The Roadmap ORM object if it belongs to the user, else None.

    Raises:
        ValueError: If user is None or roadmap_id is not an int.
        RoadmapPersistenceError: If the database read fails.
    """
    if user is None:
        raise ValueError("User must not be None.")
    if not isinstance(roadmap_id, int) or isinstance(roadmap_id, bool):
        raise ValueError("roadmap_id must be an int.")

    session: Session = _get_session()
    try:
        return (
            session.query(Roadmap)
            .filter(Roadmap.id == roadmap_id, Roadmap.user_id == user.id)
            .first()
        )
    except SQLAlchemyError as exc:
        logger.warning("Failed to load roadmap by id.")
        raise RoadmapPersistenceError(
            "Failed to load roadmap."
        ) from exc
    finally:
        session.close()


def get_roadmap_history_for_user(user: User) -> List[Roadmap]:
    """
    Return all roadmap versions for the authenticated user, newest first.

    This is for audit/admin use and is NOT exposed by the public
    API in this phase. It is provided so future phases (e.g., a
    history endpoint) can reuse the persistence boundary.

    The caller MUST pass the authenticated User. Ownership is derived
    from the User object — never from any client-supplied identifier.

    Args:
        user: The authenticated User.

    Returns:
        A list of Roadmap ORM objects, ordered by version_number
        descending. Empty list if the user has no roadmaps.

    Raises:
        ValueError: If user is None.
        RoadmapPersistenceError: If the database read fails.
    """
    if user is None:
        raise ValueError("User must not be None.")

    session: Session = _get_session()
    try:
        return (
            session.query(Roadmap)
            .filter(Roadmap.user_id == user.id)
            .order_by(Roadmap.version_number.desc())
            .all()
        )
    except SQLAlchemyError as exc:
        logger.warning("Failed to load roadmap history.")
        raise RoadmapPersistenceError(
            "Failed to load roadmap."
        ) from exc
    finally:
        session.close()


__all__ = [
    "RoadmapPersistenceError",
    # Source constants
    "SOURCE_INITIAL",
    "SOURCE_MODIFICATION",
    "SOURCE_REBUILD",
    # Write path
    "create_new_roadmap_version",
    "save_roadmap_for_user",  # backward-compatible wrapper
    # Read paths
    "get_roadmap_for_user",
    "get_roadmap_by_id_for_user",
    "get_roadmap_history_for_user",
]
