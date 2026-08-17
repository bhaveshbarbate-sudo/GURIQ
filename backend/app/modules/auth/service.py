"""
Authentication Service
----------------------
Service-layer logic for signup and login.

Responsibilities:
- User lookup by email.
- User creation for signup (with password hashing).
- Password authentication.
- Access-token creation using the existing security utility.

This module reuses:
- app.core.security.hash_password / verify_password / create_access_token
- app.database.session.SessionLocal
- app.modules.users.models.User

It does NOT:
- Create new database engines or sessions.
- Duplicate password hashing or JWT logic.
- Implement API endpoints or FastAPI dependencies.
"""

from typing import Optional, Tuple

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from app.database.session import SessionLocal
from app.modules.users.models import User, Profile


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_session() -> Session:
    """Return a new database session from the existing SessionLocal factory."""
    return SessionLocal()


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
