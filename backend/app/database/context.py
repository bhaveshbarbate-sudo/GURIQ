"""
Database Context Utilities
--------------------------
Provides utilities for setting database session context for Row Level Security (RLS).

This module handles setting PostgreSQL session variables that RLS policies can use
to determine the current user for row-level access control.

Important: Uses SET (session-scoped) for context that persists across transactions
within the same session. The context is explicitly cleared when the session is
closed (in get_db()'s finally block and get_user_scoped_session() context manager)
to prevent connection pooling leaks. Context does NOT automatically clear on
transaction commit/rollback.
"""

from sqlalchemy.orm import Session
from sqlalchemy import text, inspect
from typing import Optional


def _is_postgresql(session: Session) -> bool:
    """Check if the session is connected to a PostgreSQL database."""
    try:
        dialect = inspect(session.bind).dialect
        return dialect.name == 'postgresql'
    except Exception:
        return False


def set_user_context(session: Session, user_id: Optional[int] = None) -> None:
    """
    Set the PostgreSQL session variable for RLS user identification.

    Uses SET (session-scoped) instead of SET LOCAL to persist across transactions
    within the same session. The context is cleared when the session is closed
    in get_db()'s finally block and get_user_scoped_session() context manager,
    preventing connection pooling leaks.

    Args:
        session: SQLAlchemy session to modify
        user_id: The authenticated user's ID, or None to clear context (fail-closed)
    """
    # Only execute PostgreSQL-specific RLS context setting
    if not _is_postgresql(session):
        # SQLite and other dialects don't support SET
        # RLS is not used on these databases, so we skip silently
        return

    if user_id is not None:
        # Set the user ID as a session-level variable (persists across transactions)
        session.execute(text("SET app.current_user_id = :user_id"),
                       {"user_id": user_id})
    else:
        # Clear any existing user context - fail-closed approach
        # Setting to empty string will cause casting to integer to fail in policies
        session.execute(text("SET app.current_user_id = ''"))


def get_user_context(session: Session) -> Optional[int]:
    """
    Get the current user ID from the PostgreSQL session context.

    Returns the user ID as an integer if set, or None if not set or invalid.
    This is primarily useful for debugging or service-layer checks.

    Args:
        session: SQLAlchemy session to query

    Returns:
        The current user ID as int, or None if not set/invalid
    """
    # Only works on PostgreSQL
    if not _is_postgresql(session):
        return None

    try:
        result = session.execute(text("SELECT NULLIF(current_setting('app.current_user_id'), '')::int"))
        row = result.fetchone()
        if row and row[0] is not None:
            return int(row[0])
    except Exception:
        # Any error (invalid cast, missing setting, etc.) means no valid user context
        pass
    return None