"""Phase 2.9d-B: Add embedding column to memory_nodes

Revision ID: 2fd7820bf0e3
Revises: f56a9d347469
Create Date: 2026-08-23 02:50:49.457718

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '2fd7820bf0e3'
down_revision: Union[str, Sequence[str], None] = 'f56a9d347469'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Embedding dimension from the model (EMBEDDING_DIMENSION = 1536)
EMBEDDING_DIMENSION = 1536


def _is_postgresql() -> bool:
    """Check if we're running against PostgreSQL."""
    from alembic import context
    return context.get_context().dialect.name == 'postgresql'


def _has_pgvector() -> bool:
    """Check if pgvector extension is available in the database."""
    try:
        from sqlalchemy.dialects.postgresql import VECTOR
        return True
    except ImportError:
        return False


def upgrade() -> None:
    """Upgrade schema - add embedding column to memory_nodes.

    Tries to use pgvector for native vector support.
    Falls back to TEXT storage if pgvector is unavailable.
    """
    if _is_postgresql():
        # Check if pgvector extension already exists
        conn = op.get_bind()
        result = conn.execute(sa.text(
            "SELECT 1 FROM pg_extension WHERE extname = 'vector'"
        )).fetchone()

        has_pgvector_ext = result is not None

        if has_pgvector_ext:
            # Use pgvector if available
            try:
                if _has_pgvector():
                    op.add_column(
                        'memory_nodes',
                        sa.Column(
                            'embedding',
                            postgresql.VECTOR(EMBEDDING_DIMENSION),
                            nullable=True,
                        )
                    )
                else:
                    op.execute(
                        f'ALTER TABLE memory_nodes '
                        f'ADD COLUMN embedding vector({EMBEDDING_DIMENSION})'
                    )

                # Create HNSW index
                op.execute(
                    f'CREATE INDEX ix_memory_nodes_embedding_hnsw '
                    f'ON memory_nodes USING hnsw (embedding vector_cosine_ops) '
                    f'WHERE embedding IS NOT NULL'
                )
            except Exception as e:
                print(f"Warning: Failed to create pgvector column: {e}")
                # Fallback to TEXT
                try:
                    conn.rollback()
                except Exception:
                    pass
                op.add_column(
                    'memory_nodes',
                    sa.Column(
                        'embedding',
                        sa.Text(),
                        nullable=True,
                    )
                )
        else:
            # pgvector not available - use TEXT storage
            print("Warning: pgvector extension not found, using TEXT for embeddings")
            op.add_column(
                'memory_nodes',
                sa.Column(
                    'embedding',
                    sa.Text(),
                    nullable=True,
                )
            )
    else:
        # SQLite (and other dialects): embedding column already handled
        # by the VectorType abstraction which stores as JSON TEXT
        op.add_column(
            'memory_nodes',
            sa.Column(
                'embedding',
                sa.Text(),
                nullable=True,
            )
        )


def downgrade() -> None:
    """Downgrade schema - remove embedding column from memory_nodes."""
    if _is_postgresql():
        # Drop HNSW index if it exists
        op.execute('DROP INDEX IF EXISTS ix_memory_nodes_embedding_hnsw')
        # Drop embedding column
        op.drop_column('memory_nodes', 'embedding')
    else:
        # SQLite: drop the TEXT column
        op.drop_column('memory_nodes', 'embedding')