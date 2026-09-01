"""
Memory Embedding Backfill Script
================================

Idempotent one-off script to populate missing MemoryNode embeddings.

USAGE
-----
    python scripts/backfill_memory_embeddings.py --dry-run   # Validate only
    python scripts/backfill_memory_embeddings.py --apply     # Execute backfill
    python scripts/backfill_memory_embeddings.py --apply --use-real-provider  # Use real embeddings
    python scripts/backfill_memory_embeddings.py --apply --batch-size 50

SAFETY GUARANTEES
-----------------
1. Default mode is DRY-RUN. Writes only occur with --apply.
2. Only processes rows WHERE embedding IS NULL (idempotent).
3. Default provider is deterministic mock (no network calls).
4. Real provider requires explicit --use-real-provider flag.
5. Processes in configurable batches with per-batch transactions.
6. Reports clear statistics: total, processed, success, failed, skipped, remaining.
7. On batch failure: rolls back that batch, reports error, continues with next batch.
8. Never overwrites existing embeddings.

ENVIRONMENT
-----------
- Uses the project's existing database configuration (DATABASE_URL).
- Requires backend on PYTHONPATH (handled automatically).
- If --use-real-provider is given, requires valid AI provider credentials
  (OPENAI_API_KEY, ANTHROPIC_API_KEY, etc.) per existing provider configuration.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

# Ensure backend is on sys.path
BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from dotenv import load_dotenv
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import Session

from app.config import Settings
from app.database.base import Base
from app.database.session import SessionLocal
from app.modules.ai.embedding import embed, get_config, DEFAULT_EMBEDDING_DIMENSION, _mock_embedding
from app.modules.memory.models import MemoryNode

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

DEFAULT_BATCH_SIZE = 100


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def _build_node_text(node: MemoryNode) -> str:
    """
    Build deterministic text representation for embedding.

    Priority:
    1. node.content if non-empty
    2. Deterministic construction from meaningful fields
    """
    if node.content and node.content.strip():
        return node.content.strip()

    # Construct from meaningful fields
    parts = [
        f"type:{node.node_type}",
    ]

    if node.node_id is not None:
        parts.append(f"source_id:{node.node_id}")

    # Include metadata if available
    if node.metadata_json:
        # Only include non-technical fields
        for key, value in node.metadata_json.items():
            if isinstance(value, (str, int, float, bool)):
                parts.append(f"{key}:{value}")

    return " | ".join(parts)


def _process_batch(
    session: Session,
    nodes: List[MemoryNode],
    use_real_provider: bool,
    dimension: int,
) -> tuple[int, int, int]:
    """
    Process a batch of nodes, generating embeddings.

    Returns:
        (success_count, failed_count, skipped_count)
    """
    success = 0
    failed = 0
    skipped = 0

    for node in nodes:
        try:
            text = _build_node_text(node)

            # Choose provider mode
            if use_real_provider:
                cfg = get_config()
                vec = embed(text, dimension=dimension)
            else:
                # Force mock mode - directly call mock to avoid real provider
                vec = _mock_embedding(text, dimension)

            # Validate dimension
            if len(vec) != dimension:
                raise ValueError(f"Embedding dimension mismatch: expected {dimension}, got {len(vec)}")

            # Assign to node (VectorType handles serialization for SQLite)
            node.embedding = vec
            success += 1

        except Exception as e:
            failed += 1
            print(f"  [ERROR] Failed node {node.id} ({node.node_type}): {e}", file=sys.stderr)

    return success, failed, skipped


def run_backfill(
    dry_run: bool = True,
    batch_size: int = DEFAULT_BATCH_SIZE,
    use_real_provider: bool = False,
    dimension: Optional[int] = None,
    session_factory: Optional[callable] = None,
) -> dict:
    """
    Execute the backfill process.

    Returns statistics dict.
    """
    # Use default dimension if not specified
    if dimension is None:
        dimension = DEFAULT_EMBEDDING_DIMENSION

    # Validate dimension
    if dimension <= 0 or dimension > 8192:
        raise ValueError(f"Invalid embedding dimension: {dimension}")

    # Use provided session factory or default to production
    if session_factory is None:
        session_factory = SessionLocal

    stats = {
        "total_candidates": 0,
        "processed": 0,
        "success": 0,
        "failed": 0,
        "skipped": 0,
        "remaining_null": 0,
    }

    # Count total candidates
    with session_factory() as session:
        total = session.scalar(
            select(func.count(MemoryNode.id)).where(MemoryNode.embedding.is_(None))
        )
        stats["total_candidates"] = total or 0

    if total == 0:
        print("No nodes need embedding backfill (all already have embeddings).")
        stats["remaining_null"] = 0
        return stats

    print(f"Found {total} nodes with NULL embeddings.")
    print(f"Provider mode: {'REAL' if use_real_provider else 'MOCK (default)'}")
    print(f"Embedding dimension: {dimension}")
    print(f"Batch size: {batch_size}")
    print(f"Dry run: {dry_run}")

    if dry_run:
        print("DRY RUN - no changes will be made.")
        # In dry-run, remaining_null equals total candidates
        stats["remaining_null"] = total
        return stats

    # Process in batches - fetch all candidate IDs upfront to avoid offset issues
    # as nodes get embeddings and stop being NULL
    with session_factory() as session:
        candidate_ids = list(session.scalars(
            select(MemoryNode.id)
            .where(MemoryNode.embedding.is_(None))
            .order_by(MemoryNode.id)
        ))

    if not candidate_ids:
        stats["remaining_null"] = 0
        return stats

    print(f"Found {len(candidate_ids)} nodes with NULL embeddings.")
    print(f"Provider mode: {'REAL' if use_real_provider else 'MOCK (default)'}")
    print(f"Embedding dimension: {dimension}")
    print(f"Batch size: {batch_size}")
    print(f"Dry run: {dry_run}")

    if dry_run:
        print("DRY RUN - no changes will be made.")
        stats["total_candidates"] = len(candidate_ids)
        stats["remaining_null"] = len(candidate_ids)
        return stats

    # Process candidate IDs in batches
    for i in range(0, len(candidate_ids), batch_size):
        batch_ids = candidate_ids[i:i + batch_size]
        print(f"\nProcessing batch {i//batch_size + 1}: {len(batch_ids)} nodes...")

        with session_factory() as session:
            # Fetch nodes by IDs
            stmt = select(MemoryNode).where(MemoryNode.id.in_(batch_ids))
            nodes = list(session.scalars(stmt))

            if not nodes:
                continue

            # Process batch
            success, failed, skipped = _process_batch(
                session, nodes, use_real_provider, dimension
            )

            if not dry_run:
                try:
                    session.commit()
                except Exception as e:
                    session.rollback()
                    print(f"  [ERROR] Batch commit failed: {e}", file=sys.stderr)
                    failed += success
                    success = 0

            stats["processed"] += len(nodes)
            stats["success"] += success
            stats["failed"] += failed
            stats["skipped"] += skipped

            if failed > 0:
                print(f"  Batch result: {success} success, {failed} failed")
            else:
                print(f"  Batch result: {success} success")

    # Final count of remaining NULL embeddings
    with session_factory() as session:
        remaining = session.scalar(
            select(func.count(MemoryNode.id)).where(MemoryNode.embedding.is_(None))
        )
        stats["remaining_null"] = remaining or 0

    return stats


def main() -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Idempotent MemoryNode embedding backfill",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    # Dry run (default) - show what would be processed
    python scripts/backfill_memory_embeddings.py --dry-run

    # Apply with mock provider (default, no network calls)
    python scripts/backfill_memory_embeddings.py --apply

    # Apply with real provider (requires valid API keys)
    python scripts/backfill_memory_embeddings.py --apply --use-real-provider

    # Custom batch size
    python scripts/backfill_memory_embeddings.py --apply --batch-size 50

    # Custom dimension (overrides configured EMBEDDING_DIMENSION)
    python scripts/backfill_memory_embeddings.py --apply --dimension 1536
""",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Show what would be processed without making changes (default)",
    )
    parser.add_argument(
        "--apply",
        action="store_false",
        dest="dry_run",
        help="Execute the backfill (writes to database)",
    )
    parser.add_argument(
        "--use-real-provider",
        action="store_true",
        default=False,
        help="Use real embedding provider instead of mock (requires valid API keys)",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=DEFAULT_BATCH_SIZE,
        help=f"Batch size for processing (default: {DEFAULT_BATCH_SIZE})",
    )
    parser.add_argument(
        "--dimension",
        type=int,
        default=None,
        help=f"Embedding dimension (default: {DEFAULT_EMBEDDING_DIMENSION} from config)",
    )

    args = parser.parse_args()

    # Load environment
    load_dotenv()

    # Print configuration
    settings = Settings()
    print(f"Database: {settings.DATABASE_URL}")
    print(f"AI Provider: {settings.AI_PROVIDER}")
    print(f"Embedding Dimension: {settings.EMBEDDING_DIMENSION}")

    try:
        stats = run_backfill(
            dry_run=args.dry_run,
            batch_size=args.batch_size,
            use_real_provider=args.use_real_provider,
            dimension=args.dimension,
        )

        # Print final statistics
        print("\n" + "=" * 50)
        print("BACKFILL SUMMARY")
        print("=" * 50)
        print(f"Total candidates (NULL embeddings): {stats['total_candidates']}")
        print(f"Processed: {stats['processed']}")
        print(f"  Success: {stats['success']}")
        print(f"  Failed:  {stats['failed']}")
        print(f"  Skipped: {stats['skipped']}")
        print(f"Remaining NULL embeddings: {stats['remaining_null']}")

        if stats['failed'] > 0:
            print("\n[WARN] Some nodes failed. Review errors above.")
            return 1
        elif stats['remaining_null'] > 0:
            print(f"\n[WARN] {stats['remaining_null']} nodes still have NULL embeddings.")
            return 1
        else:
            print("\n[OK] All embeddings backfilled successfully.")
            return 0

    except Exception as e:
        print(f"Fatal error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())