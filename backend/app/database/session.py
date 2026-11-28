from sqlalchemy.orm import Session, sessionmaker
from contextlib import contextmanager
from typing import Optional
from .connection import engine, migration_engine

# guriq_app (NOBYPASSRLS) — used for user-scoped operations
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# guriq_migration (service-bypass enabled) — used for unauthenticated service operations
migration_SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=migration_engine)


@contextmanager
def get_user_scoped_session(user_id: Optional[int] = None):
    """Return a database session with optional RLS context for the given user.

    If user_id is provided, sets the RLS context for that user before yielding
    the session. This ensures proper row-level security enforcement even when
    the session is used outside of the FastAPI request/dependency lifecycle.

    The session is automatically closed and RLS context cleared when the
    context manager exits, even if an exception occurs.

    Args:
        user_id: Optional user ID to set as RLS context.

    Yields:
        A SQLAlchemy Session with RLS context configured if user_id provided.
    """
    session = SessionLocal()
    try:
        if user_id is not None:
            from app.database.context import set_user_context
            set_user_context(session, user_id)
        yield session
    finally:
        from app.database.context import set_user_context
        set_user_context(session, None)
        session.close()


@contextmanager
def get_service_session():
    """Return a database session using the migration engine (guriq_migration role).

    This session has service-bypass capability via can_service_bypass() = TRUE.
    Use for unauthenticated service operations that must bypass RLS:
    - user creation (signup)
    - user lookup by email (login, get_current_user)
    - token management (verification, password reset, refresh rotation)

    The session explicitly clears RLS context (app.current_user_id = '') to
    activate the service-bypass policy which requires empty user context.

    The session is automatically closed when the context manager exits.

    Yields:
        A SQLAlchemy Session bound to migration_engine (guriq_migration role).
    """
    session = migration_SessionLocal()
    try:
        # Explicitly clear RLS context to enable service-bypass policy
        # Service-bypass requires: app.current_user_id = '' AND can_service_bypass()
        from app.database.context import set_user_context
        set_user_context(session, None)
        yield session
    finally:
        session.close()