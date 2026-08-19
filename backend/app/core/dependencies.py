"""
Reusable FastAPI Dependencies
-----------------------------
Provides shared, reusable FastAPI dependencies used across the API.

Currently exposes:
- get_current_user  ->  authenticates a request via a Bearer JWT and
                        returns the corresponding User from the database.
- get_db            ->  provides a database session for request scope.

Design notes:
- JWT cryptographic logic (signing, verification, decoding) lives in
  app.core.security. This module only orchestrates the auth flow.
- All authentication failures are translated into HTTP 401 Unauthorized
  with a generic message and the standard WWW-Authenticate: Bearer
  challenge header. No JWT internals, secret keys, database errors,
  user information, or token contents are ever leaked.
- The dependency uses the existing SessionLocal / database infrastructure.
  It does NOT create new engines, models, or migrations.
"""

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from typing import Generator

from app.core.security import decode_access_token
from app.database.session import SessionLocal
from app.modules.users.models import User


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_session() -> Session:
    """Return a new database session from the existing SessionLocal factory."""
    return SessionLocal()


def _unauthorized() -> HTTPException:
    """
    Build a generic HTTP 401 Unauthorized exception.

    All authentication failures (missing header, wrong scheme, missing
    token, malformed token, expired token, invalid signature, invalid
    subject, nonexistent user, etc.) are funneled through this helper
    so the response is identical and reveals nothing about the cause.

    Returns:
        An HTTPException with status 401, a generic detail message,
        and the standard WWW-Authenticate: Bearer challenge header.
    """
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid authentication credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )


# ---------------------------------------------------------------------------
# Bearer token extraction
# ---------------------------------------------------------------------------

# auto_error=False so we can produce our own generic 401 with the
# WWW-Authenticate header instead of FastAPI's default 403.
_bearer_scheme = HTTPBearer(auto_error=False)


# ---------------------------------------------------------------------------
# Public dependency: get_current_user
# ---------------------------------------------------------------------------

def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> User:
    """
    FastAPI dependency that authenticates the current request.

    Flow:
      1. Extract the Bearer token from the Authorization header.
      2. Validate the JWT using decode_access_token() (signature,
         expiration, and algorithm are all verified inside security.py).
      3. Extract the subject (user ID) from the JWT.
      4. Convert the subject to an integer.
      5. Load the corresponding User from the database.
      6. Return the authenticated User object.

    Any failure at any step is translated into HTTP 401 Unauthorized
    with a generic message and the WWW-Authenticate: Bearer header.
    No JWT internals, secret keys, database errors, user information,
    or token contents are ever leaked.

    Args:
        credentials: The HTTP Authorization credentials, injected by
            FastAPI's HTTPBearer security scheme. None when the header
            is missing or the scheme is not Bearer.

    Returns:
        The authenticated User object loaded from the database.

    Raises:
        HTTPException: 401 Unauthorized on any authentication failure.
    """
    # 1. Authorization header must be present and use the Bearer scheme.
    if credentials is None:
        raise _unauthorized()

    # HTTPBearer already enforces scheme == "Bearer" when auto_error=False
    # is used together with a valid header. We still defensively check.
    if not credentials.scheme or credentials.scheme.lower() != "bearer":
        raise _unauthorized()

    # 2. Token must be present.
    token = credentials.credentials
    if not token:
        raise _unauthorized()

    # 3. Validate the JWT (signature, expiration, algorithm).
    #    decode_access_token() returns the subject string on success,
    #    or None on any failure (malformed, expired, bad signature,
    #    missing subject, etc.). It never raises or leaks internals.
    subject = decode_access_token(token)
    if subject is None:
        raise _unauthorized()

    # 4. Convert the subject to an integer user ID.
    try:
        user_id = int(subject)
    except (TypeError, ValueError):
        raise _unauthorized()

    # 5. Load the User from the database.
    session: Session = _get_session()
    try:
        user = session.query(User).filter(User.id == user_id).first()
    except Exception:
        # Any database error is treated as an authentication failure.
        # Do not leak DB internals.
        raise _unauthorized()
    finally:
        session.close()

    # 6. The user must exist.
    if user is None:
        raise _unauthorized()

    return user


# ---------------------------------------------------------------------------
# Public dependency: get_db
# ---------------------------------------------------------------------------

def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency that provides a database session for the request scope.

    The session is automatically closed after the request completes.

    Yields:
        A SQLAlchemy Session object.
    """
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
