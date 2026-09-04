from sqlalchemy.orm import Session, sessionmaker
from typing import Optional
from .connection import engine

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_user_scoped_session(user_id: Optional[int] = None) -> Session:
    """Return a new database session with optional RLS context for the given user.

    If user_id is provided, sets the RLS context for that user before returning
    the session. This ensures proper row-level security enforcement even when
    the session is used outside of the FastAPI request/dependency lifecycle.

    Args:
        user_id: Optional user ID to set as RLS context.

    Returns:
        A SQLAlchemy Session with RLS context configured if user_id provided.
    """
    session = SessionLocal()
    if user_id is not None:
        from app.database.context import set_user_context
        set_user_context(session, user_id)
    return session