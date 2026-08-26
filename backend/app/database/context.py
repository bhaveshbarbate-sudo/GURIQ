"""
Database Context Utilities
--------------------------
Provides utilities for setting database session context for Row Level Security (RLS).

This module handles setting PostgreSQL session variables that RLS policies can use
to determine the current user for row-level access control.

Important: Uses SET LOCAL for transaction-scoped context to prevent connection
pooling leaks. The context is automatically cleared when the transaction ends.
"""

from sqlalchemy.orm import Session
from sqlalchemy import text
from typing import Optional


def set_user_context(session: Session, user_id: Optional[int] = None) -> None:
    """
    Set the PostgreSQL session variable for RLS user identification.

    Uses SET LOCAL to ensure the setting is transaction-scoped and automatically
    cleared when the transaction ends (COMMIT/ROLLBACK), preventing connection
    pooling leaks.

    Args:
        session: SQLAlchemy session to modify
        user_id: The authenticated user's ID, or None to clear context (fail-closed)
    """
    if user_id is not None:
        # Set the user ID as a transaction-local variable
        session.execute(text("SET LOCAL app.current_user_id = :user_id"),
                       {"user_id": user_id})
    else:
        # Clear any existing user context - fail-closed approach
        # Setting to empty string will cause casting to integer to fail in policies
        session.execute(text("SET LOCAL app.current_user_id = ''"))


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
    try:
        result = session.execute(text("SELECT NULLIF(current_setting('app.current_user_id'), '')::int"))
        row = result.fetchone()
        if row and row[0] is not None:
            return int(row[0])
    except Exception:
        # Any error (invalid cast, missing setting, etc.) means no valid user context
        pass
    return None