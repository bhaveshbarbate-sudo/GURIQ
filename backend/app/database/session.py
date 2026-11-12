from sqlalchemy.orm import Session, sessionmaker
from contextlib import contextmanager
from typing import Optional
from .connection import engine

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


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