"""
Authentication Service
----------------------
Service-layer logic for signup, login, refresh, and logout.

Responsibilities:
- User lookup by email.
- User creation for signup (with password hashing).
- Password authentication.
- Access-token creation using the existing security utility.
- Refresh-token issuance, rotation, and revocation.
- Reuse detection via token families.

This module reuses:
- app.core.security.hash_password / verify_password / create_access_token
- app.core.security.generate_refresh_token / hash_refresh_token
- app.database.session.SessionLocal
- app.modules.users.models.User
- app.modules.auth.models.RefreshToken

It does NOT:
- Create new database engines or sessions.
- Duplicate password hashing or JWT logic.
- Implement API endpoints or FastAPI dependencies.
"""

from typing import Optional, Tuple
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
    generate_refresh_token,
    hash_refresh_token,
)
from app.config import Settings
from app.database.session import SessionLocal

# Module-level settings instance
settings = Settings()
from app.modules.users.models import User, Profile
from app.modules.auth.models import RefreshToken


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_session(user: Optional[User] = None) -> Session:
    """Return a new database session from the existing SessionLocal factory.

    If user is provided, sets RLS context for that user.
    """
    session = SessionLocal()
    if user is not None:
        from app.database.context import set_user_context
        set_user_context(session, user.id)
    return session


def _normalize_email(email: str) -> str:
    """
    Normalize an email address for consistent lookup and storage.

    - Ensures the value is a string.
    - Strips leading/trailing whitespace.
    - Converts to lowercase.

    Args:
        email: The raw email address.

    Returns:
        The normalized email address.

    Raises:
        ValueError: If the email is not a non-empty string.
    """
    if not isinstance(email, str):
        raise ValueError("Email must be a string.")
    normalized = email.strip().lower()
    if normalized == "":
        raise ValueError("Email must be a non-empty string.")
    return normalized


# ---------------------------------------------------------------------------
# User lookup
# ---------------------------------------------------------------------------

def get_user_by_email(email: str) -> Optional[User]:
    """
    Look up a user by email address.

    The email is normalized (stripped and lowercased) before lookup.

    Args:
        email: The email address to search for.

    Returns:
        The User object if found, otherwise None.
    """
    try:
        normalized_email = _normalize_email(email)
    except ValueError:
        return None

    session: Session = _get_session()
    try:
        return session.query(User).filter(User.email == normalized_email).first()
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Signup
# ---------------------------------------------------------------------------

class EmailAlreadyRegisteredError(Exception):
    """Raised when attempting to sign up with an email that already exists."""


def create_user(email: str, password: str, full_name: Optional[str] = None) -> User:
    """
    Create a new user for signup.

    - Normalizes the email (strip + lowercase).
    - Validates that the email is not already registered.
    - Hashes the plaintext password using the existing security utility.
    - Creates a User SQLAlchemy object and persists it.
    - Optionally creates a Profile for the user with the given full_name.
    - Does NOT store plaintext passwords.
    - Rolls back the transaction on commit failure.
    - Translates database-level unique-constraint violations into
      EmailAlreadyRegisteredError so callers never see DB internals.

    Args:
        email: The user's email address.
        password: The user's plaintext password.
        full_name: The user's full name (optional).

    Returns:
        The newly created User object (persisted in the database).

    Raises:
        ValueError: If email or password are invalid.
        EmailAlreadyRegisteredError: If the email is already in use.
    """
    normalized_email = _normalize_email(email)

    if not isinstance(password, str) or password == "":
        raise ValueError("Password must be a non-empty string.")

    session: Session = _get_session()
    try:
        existing = session.query(User).filter(User.email == normalized_email).first()
        if existing is not None:
            raise EmailAlreadyRegisteredError(
                f"A user with email '{normalized_email}' is already registered."
            )

        password_hash = hash_password(password)

        user = User(
            email=normalized_email,
            password_hash=password_hash,
        )
        session.add(user)
        session.flush()  # Get user ID

        # Create initial profile
        profile = Profile(
            user_id=user.id,
            name=full_name,
        )
        session.add(profile)

        try:
            session.commit()
        except IntegrityError:
            # Concurrent signup with the same email hit the unique constraint.
            # Roll back so the session is not left in a failed state, and
            # surface a domain-level error instead of DB internals.
            session.rollback()
            raise EmailAlreadyRegisteredError(
                f"A user with email '{normalized_email}' is already registered."
            )
        session.refresh(user)
        return user
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Login / password authentication
# ---------------------------------------------------------------------------

class AuthenticationError(Exception):
    """Raised when authentication fails (invalid credentials)."""


def authenticate_user(email: str, password: str) -> User:
    """
    Authenticate a user by email and password.

    - Normalizes the email (strip + lowercase).
    - Finds the user by email.
    - Verifies the supplied password against the stored password_hash.
    - Returns the authenticated User when credentials are valid.
    - Raises AuthenticationError when credentials are invalid.

    Args:
        email: The user's email address.
        password: The user's plaintext password.

    Returns:
        The authenticated User object.

    Raises:
        AuthenticationError: If the user does not exist or the password is invalid.
    """
    try:
        normalized_email = _normalize_email(email)
    except ValueError:
        raise AuthenticationError("Invalid credentials.")

    if not isinstance(password, str) or password == "":
        raise AuthenticationError("Invalid credentials.")

    user = get_user_by_email(normalized_email)
    if user is None:
        # Do not reveal whether the email exists.
        raise AuthenticationError("Invalid credentials.")

    if not verify_password(password, user.password_hash):
        raise AuthenticationError("Invalid credentials.")

    return user


# ---------------------------------------------------------------------------
# Access-token creation
# ---------------------------------------------------------------------------

def create_access_token_for_user(user: User) -> Tuple[str, str]:
    """
    Create a JWT access token for an authenticated user.

    Uses the existing create_access_token() utility and the user's
    database ID as the JWT subject.

    Args:
        user: The authenticated User object.

    Returns:
        A tuple of (access_token, token_type) where token_type is "bearer".
    """
    if user is None:
        raise ValueError("User must not be None.")

    subject = str(user.id)
    access_token = create_access_token(subject)
    token_type = "bearer"
    return access_token, token_type


# ---------------------------------------------------------------------------
# Exceptions for refresh token operations
# ---------------------------------------------------------------------------

class RefreshTokenError(Exception):
    """Raised when refresh token validation fails (reuse, expiry, revocation)."""


# ---------------------------------------------------------------------------
# Refresh token operations
# ---------------------------------------------------------------------------

def _create_refresh_token_for_user(
    session: Session,
    user_id: int,
    family_id: str,
    user_agent: Optional[str] = None,
    client_ip: Optional[str] = None,
) -> Tuple[str, str]:
    """
    Issue a new refresh token (opaque, random) for the given user.

    - Generates a cryptographically secure random token.
    - Computes its SHA-256 hash (only the hash is stored).
    - Persists a RefreshToken row with appropriate expiry.

    Args:
        session: The active db session.
        user_id: The user this token is bound to.
        family_id: Token family for reuse detection.
        user_agent: Optional user-agent string for auditing.
        client_ip: Optional client IP for auditing.

    Returns:
        A tuple of (raw_refresh_token, token_hash).
        The raw token must be sent to the client via cookie only.
    """
    raw_token = generate_refresh_token()
    token_hash = hash_refresh_token(raw_token)

    now = datetime.utcnow()
    expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    db_token = RefreshToken(
        user_id=user_id,
        token_hash=token_hash,
        family_id=family_id,
        created_at=now,
        expires_at=expires_at,
        user_agent=user_agent,
        created_ip=client_ip,
    )
    session.add(db_token)
    session.flush()

    return raw_token, token_hash


def _generate_family_id() -> str:
    """Generate a unique token-family identifier."""
    import secrets as _secrets
    return _secrets.token_urlsafe(32)


def issue_initial_refresh_token(
    session: Session,
    user: User,
    user_agent: Optional[str] = None,
    client_ip: Optional[str] = None,
) -> str:
    """
    Issue the initial refresh token for a user at login/signup.

    Args:
        session: The active db session.
        user: The authenticated User object.
        user_agent: Optional user-agent string for auditing.
        client_ip: Optional client IP for auditing.

    Returns:
        The raw refresh token string (must be sent via HttpOnly cookie only).
    """
    family_id = _generate_family_id()
    raw_token, _ = _create_refresh_token_for_user(
        session=session,
        user_id=user.id,
        family_id=family_id,
        user_agent=user_agent,
        client_ip=client_ip,
    )
    return raw_token


def create_access_token_for_user_with_refresh(
    user: User,
    user_agent: Optional[str] = None,
    client_ip: Optional[str] = None,
) -> Tuple[str, str, str]:
    """
    Create both a JWT access token and a raw refresh token for a user.

    This is the primary entry point for login/signup. It manages its
    own db session and issues a fresh refresh token in a new family.

    Args:
        user: The authenticated User object.
        user_agent: Optional user-agent for auditing.
        client_ip: Optional client IP for auditing.

    Returns:
        A tuple of (access_token, token_type, raw_refresh_token).
        The raw_refresh_token must only be set in an HttpOnly cookie.
    """
    access_token, token_type = create_access_token_for_user(user)

    session: Session = SessionLocal()
    try:
        raw_refresh_token = issue_initial_refresh_token(
            session=session,
            user=user,
            user_agent=user_agent,
            client_ip=client_ip,
        )
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    return access_token, token_type, raw_refresh_token


def rotate_refresh_token(
    raw_token: str,
    user_agent: Optional[str] = None,
    client_ip: Optional[str] = None,
) -> Tuple[str, str]:
    """
    Rotate (refresh) a refresh token.

    Lifecycle:
    1. Hash the incoming raw token and look it up in the database.
    2. If not found → raise RefreshTokenError (invalid token).
    3. If expired → revoke it and raise RefreshTokenError.
    4. If revoked and replaced_by_id is set → this is reuse; revoke
       the entire token family and raise RefreshTokenError.
    5. If revoked and NOT replaced → treat as reuse; revoke family
       and raise RefreshTokenError.
    6. If valid: revoke the current token, issue a new one in the
       same family, return the new raw token.

    Args:
        raw_token: The raw refresh token from the HttpOnly cookie.
        user_agent: Optional user-agent for the new token.
        client_ip: Optional client IP for the new token.

    Returns:
        A tuple of (new_access_token, new_raw_refresh_token).

    Raises:
        RefreshTokenError: If the token is invalid, expired, revoked,
            or a reuse is detected.
    """
    if not isinstance(raw_token, str) or raw_token == "":
        raise RefreshTokenError("Invalid refresh token.")

    token_hash = hash_refresh_token(raw_token)
    now = datetime.utcnow()

    session: Session = SessionLocal()
    try:
        stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        stored = session.execute(stmt).scalar_one_or_none()

        if stored is None:
            raise RefreshTokenError("Invalid refresh token.")

        # Check expiry
        if stored.expires_at < now:
            stored.revoked_at = now
            session.commit()
            raise RefreshTokenError("Refresh token has expired.")

        # Check if revoked
        if stored.revoked_at is not None:
            # If replaced_by_id is set, this was a normal rotation → reuse attempt
            # If replaced_by_id is null, manual revocation (logout)
            # Either way, treat as reuse → revoke the whole family
            _revoke_family(session, stored.family_id)
            session.commit()
            raise RefreshTokenError("Refresh token has been revoked.")

        # Validate the user still exists
        user = session.get(User, stored.user_id)
        if user is None:
            stored.revoked_at = now
            session.commit()
            raise RefreshTokenError("Invalid refresh token.")

        # Token is valid: revoke current, issue new one in same family
        new_access_token, token_type = create_access_token_for_user(user)
        new_raw_token, new_hash = _create_refresh_token_for_user(
            session=session,
            user_id=user.id,
            family_id=stored.family_id,
            user_agent=user_agent,
            client_ip=client_ip,
        )

        # Find the new token's ID to set replaced_by_id
        stmt_new = select(RefreshToken).where(RefreshToken.token_hash == new_hash)
        new_db_token = session.execute(stmt_new).scalar_one_or_none()

        # Mark the current token as replaced by the new one
        stored.revoked_at = now
        stored.replaced_by_id = new_db_token.id if new_db_token else None
        session.commit()

        return new_access_token, new_raw_token
    except RefreshTokenError:
        session.rollback()
        raise
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _revoke_family(session: Session, family_id: str) -> None:
    """
    Revoke all non-revoked tokens in a token family.

    Called when reuse is detected to invalidate the entire session.

    Args:
        session: The active db session.
        family_id: The token family identifier.
    """
    now = datetime.utcnow()
    stmt = (
        update(RefreshToken)
        .where(
            RefreshToken.family_id == family_id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    session.execute(stmt)


def revoke_refresh_token(raw_token: str) -> bool:
    """
    Revoke a refresh token by its raw value (for logout).

    Args:
        raw_token: The raw refresh token string from the cookie.

    Returns:
        True if the token was found and revoked, False if not found.
    """
    if not isinstance(raw_token, str) or raw_token == "":
        return False

    token_hash = hash_refresh_token(raw_token)
    session: Session = SessionLocal()
    try:
        stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        stored = session.execute(stmt).scalar_one_or_none()

        if stored is None:
            return False

        now = datetime.utcnow()
        stored.revoked_at = now
        session.commit()
        return True
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def revoke_user_refresh_tokens(user_id: int, family_id: Optional[str] = None) -> int:
    """
    Revoke all (or a specific family of) refresh tokens for a user.

    Used for admin operations or account-wide logout scenarios.

    Args:
        user_id: The user's ID.
        family_id: Optional family to restrict revocation to.

    Returns:
        The number of tokens revoked.
    """
    session: Session = SessionLocal()
    try:
        now = datetime.utcnow()
        stmt = (
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        if family_id:
            stmt = stmt.where(RefreshToken.family_id == family_id)
        result = session.execute(stmt)
        session.commit()
        return result.rowcount
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
