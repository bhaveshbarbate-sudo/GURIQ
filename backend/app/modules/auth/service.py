"""
Authentication Service
----------------------
Service-layer logic for signup, login, refresh, logout, email verification,
and password reset.

Responsibilities:
- User lookup by email.
- User creation for signup (with password hashing).
- Password authentication.
- Email verification (token generation, validation, expiration).
- Secure password reset (single-use tokens, 60s expiry, invalidation on reuse).
- Access-token creation using the existing security utility.
- Refresh-token issuance, rotation, and revocation.
- Reuse detection via token families.

This module reuses:
- app.core.security.hash_password / verify_password / create_access_token
- app.core.security.generate_refresh_token / hash_refresh_token
- app.core.security.generate_verification_token / hash_verification_token
- app.core.security.generate_password_reset_token / hash_password_reset_token
- app.database.session.SessionLocal
- app.modules.users.models.User / Profile
- app.modules.auth.models.RefreshToken / VerificationToken / PasswordResetToken

It does NOT:
- Create new database engines or sessions.
- Duplicate password hashing or JWT logic.
- Implement API endpoints or FastAPI dependencies.
"""

from typing import Optional, Tuple
from datetime import datetime, timedelta, timezone
import secrets
import hashlib
import os
import logging

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
    generate_refresh_token,
    hash_refresh_token,
    generate_verification_token,
    hash_verification_token,
    generate_password_reset_token,
    hash_password_reset_token,
    verify_password_reset_token,
    revoke_password_reset_token,
)
from app.config import Settings
from app.database.session import SessionLocal

# Module-level settings instance
settings = Settings()
from app.modules.users.models import User, Profile
from app.modules.auth.models import RefreshToken, VerificationToken, PasswordResetToken


# ---------------------------------------------------------------------------
# Password policy constants
# ---------------------------------------------------------------------------
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128
REQUIRE_UPPERCASE = True
REQUIRE_LOWERCASE = True
REQUIRE_DIGIT = True
REQUIRE_SPECIAL = True
SPECIAL_CHARS = set('!@#$%^&*()_+-=[]{}|;:,.<>?/')
HIBP_CHECK_ENABLED = True  # Can be disabled for testing
MATCH_COUNT_CACHE = {}  # Cache for HIBP k-anonymity results


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_session(user: Optional[User] = None) -> Session:
    \"\"\"Return a new database session from the existing SessionLocal factory.

    If user is provided, sets RLS context for that user.
    \"\"\"
    session = SessionLocal()
    if user is not None:
        from app.database.context import set_user_context
        set_user_context(session, user.id)
    return session


def _normalize_email(email: str) -> str:
    \"\"\"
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
    \"\"\"
    if not isinstance(email, str):
        raise ValueError('Email must be a string.')
    normalized = email.strip().lower()
    if normalized == '':
        raise ValueError('Email must be a non-empty string.')
    return normalized

# ---------------------------------------------------------------------------
# Password validation (HIBP + complexity)
# ---------------------------------------------------------------------------

def _check_haveibeenpwned(password: str) -> bool:
    \"\"\"
    Check if a password appears in known data breaches using Have I Been Pwned API.

    Uses k-anonymity (first 5 chars of SHA-1 hash) to avoid sending full hash.
    Caches results to avoid repeated API calls.

    Args:
        password: The plaintext password to check.

    Returns:
        True if the password was found in a breach, False otherwise.
    \"\"\"
    if not HIBP_CHECK_ENABLED:
        return False

    sha1_hash = hashlib.sha1(password.encode('utf-8')).hexdigest().upper()
    prefix = sha1_hash[:5]
    suffix = sha1_hash[5:]

    if prefix in MATCH_COUNT_CACHE:
        for h, count in MATCH_COUNT_CACHE[prefix]:
            if h == suffix:
                return count > 0
        return False

    try:
        import urllib.request
        url = f'https://api.pwnedpasswords.com/range/{prefix}'
        req = urllib.request.Request(url, headers={'User-Agent': 'GURIQ-Auth/1.0'})
        with urllib.request.urlopen(req, timeout=5) as response:
            data = response.read().decode('utf-8')

        matches = []
        for line in data.strip().split('\n'):
            if ':' in line:
                h, count = line.split(':')
                matches.append((h, int(count)))

        MATCH_COUNT_CACHE[prefix] = matches

        for h, count in matches:
            if h == suffix:
                return count > 0
        return False
    except Exception:
        # On any error (network, API changes, etc.), fail open - don't block user
        return False


def _validate_password_strength(password: str) -> None:
    \"\"\"
    Validate password meets minimum complexity requirements.

    Args:
        password: The plaintext password to validate.

    Raises:
        ValueError: If password doesn't meet requirements.
    \"\"\"
    if not isinstance(password, str):
        raise ValueError('Password must be a string.')

    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f'Password must be at least {MIN_PASSWORD_LENGTH} characters long.')

    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValueError(f'Password must not exceed {MAX_PASSWORD_LENGTH} characters.')

    if REQUIRE_UPPERCASE and not any(c.isupper() for c in password):
        raise ValueError('Password must contain at least one uppercase letter.')

    if REQUIRE_LOWERCASE and not any(c.islower() for c in password):
        raise ValueError('Password must contain at least one lowercase letter.')

    if REQUIRE_DIGIT and not any(c.isdigit() for c in password):
        raise ValueError('Password must contain at least one digit.')

    if REQUIRE_SPECIAL and not any(c in SPECIAL_CHARS for c in password):
        raise ValueError('Password must contain at least one special character.')

    if _check_haveibeenpwned(password):
        raise ValueError('This password has appeared in a data breach. Please choose a different password.')


# ---------------------------------------------------------------------------
# Token generation & hashing
# ---------------------------------------------------------------------------

def generate_verification_token() -> str:
    \"\"\"
    Generate a cryptographically secure random verification token.

    Uses secrets.token_urlsafe(32) which produces 256 bits of entropy
    from the OS CSPRNG. The raw token is returned only once - the
    caller must store only the hash server-side.

    Returns:
        A URL-safe random string (43-44 characters of base64-encoded entropy).
    \"\"\"
    return secrets.token_urlsafe(32)


def hash_verification_token(token: str) -> str:
    \"\"\"
    Hash a verification token using SHA-256 for secure storage.

    Only the hash is persisted to the database; the raw token is
    never stored or logged. SHA-256 is sufficient because verification
    tokens already have 256 bits of entropy.

    Args:
        token: The raw verification token string.

    Returns:
        The SHA-256 hex digest of the token.
    \"\"\"
    if not isinstance(token, str) or token == '':
        raise ValueError('Token must be a non-empty string.')
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def generate_password_reset_token() -> str:
    \"\"\"
    Generate a cryptographically secure random password reset token.

    Uses secrets.token_urlsafe(32) which produces 256 bits of entropy
    from the OS CSPRNG. The raw token is returned only once - the
    caller must store only the hash server-side.

    Returns:
        A URL-safe random string (43-44 characters of base64-encoded entropy).
    \"\"\"
    return secrets.token_urlsafe(32)


def hash_password_reset_token(token: str) -> str:
    \"\"\"
    Hash a password reset token using SHA-256 for secure storage.

    Only the hash is persisted to the database; the raw token is
    never stored or logged. SHA-256 is sufficient because reset
    tokens already have 256 bits of entropy.

    Args:
        token: The raw password reset token string.

    Returns:
        The SHA-256 hex digest of the token.
    \"\"\"
    if not isinstance(token, str) or token == '':
        raise ValueError('Token must be a non-empty string.')
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def verify_password_reset_token(raw_token: str, token_hash: str) -> bool:
    \"\"\"
    Verify a raw password reset token against its stored hash.

    Args:
        raw_token: The raw token provided by the user.
        token_hash: The stored hash from the database.

    Returns:
        True if the token matches the hash, False otherwise.
    \"\"\"
    if not isinstance(raw_token, str) or not isinstance(token_hash, str):
        return False
    if raw_token == '' or token_hash == '':
        return False
    computed_hash = hashlib.sha256(raw_token.encode('utf-8')).hexdigest()
    return secrets.compare_digest(computed_hash, token_hash)


def revoke_password_reset_token(token_hash: str) -> bool:
    \"\"\"
    Mark a password reset token as revoked in the database.

    Args:
        token_hash: The hash of the token to revoke.

    Returns:
        True if the token was found and revoked, False if not found.
    \"\"\"
    if not isinstance(token_hash, str) or token_hash == '':
        return False

    session: Session = SessionLocal()
    try:
        stmt = select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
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


# ---------------------------------------------------------------------------
# User lookup
# ---------------------------------------------------------------------------

def get_user_by_email(email: str) -> Optional[User]:
    \"\"\"
    Look up a user by email address.

    The email is normalized (stripped and lowercased) before lookup.

    Args:
        email: The email address to search for.

    Returns:
        The User object if found, otherwise None.
    \"\"\"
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
    \"\"\"Raised when attempting to sign up with an email that already exists.\"\"\"


def create_user(email: str, password: str, full_name: Optional[str] = None) -> User:
    """Create a new user account.

    Args:
        email: User's email address.
        password: Plaintext password (will be hashed).
        full_name: Optional full name for the profile.

    Returns:
        The newly created User object.

    Raises:
        EmailAlreadyRegisteredError: If email already exists.
        ValueError: If password is invalid (too short/long, missing complexity).
    """
    # Normalize email
    normalized_email = _normalize_email(email)

    # Password validation before any DB operations
    _validate_password_strength(password)

    session: Session = _get_session()
    try:
        # Check if email already exists
        existing = session.query(User).filter(User.email == normalized_email).first()
        if existing is not None:
            raise EmailAlreadyRegisteredError(
                f"A user with email '{normalized_email}' is already registered."
            )

        # Hash the password before storing
        password_hash = hash_password(password)

        user = User(
            email=normalized_email,
            password_hash=password_hash,
        )
        session.add(user)
        session.flush()  # Get user ID

        # Create profile
        profile = Profile(
            user_id=user.id,
            name=full_name,
        )
        session.add(profile)

        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            # Race condition on user creation - check again
            if session.query(User).filter(User.email == normalized_email).first():
                raise EmailAlreadyRegisteredError(
                    f"A user with email '{normalized_email}' is already registered."
                )
            # Re-insert if race condition
            user = User(
                email=normalized_email,
                password_hash=password_hash,
            )
            session.add(user)
            session.flush()
            profile = Profile(
                user_id=user.id,
                name=full_name,
            )
            session.add(profile)
            session.commit()
        session.refresh(user)
        return user
    finally:
        session.close()
    \"\"\"
    Create a new user for signup.

    - Normalizes the email (strip + lowercase).
    - Validates that the email is not already registered.
    - Validates password strength (complexity + HIBP check).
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
    \"\"\"
    normalized_email = _normalize_email(email)

    if not isinstance(password, str) or password == '':
        raise ValueError('Password must be a non-empty string.')

    _validate_password_strength(password)

    session: Session = _get_session()
    try:
        existing = session.query(User).filter(User.email == normalized_email).first()
        if existing is not None:
            raise EmailAlreadyRegisteredError(
                f'A user with email \'{normalized_email}\' is already registered.'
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
                f'A user with email \'{normalized_email}\' is already registered.'
            )
        session.refresh(user)
        return user
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Login / password authentication
# ---------------------------------------------------------------------------

class AuthenticationError(Exception):
    \"\"\"Raised when authentication fails (invalid credentials).\"\"\"


def authenticate_user(email: str, password: str) -> User:
    \"\"\"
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
    \"\"\"
    try:
        normalized_email = _normalize_email(email)
    except ValueError:
        raise AuthenticationError('Invalid credentials.')

    if not isinstance(password, str) or password == '':
        raise AuthenticationError('Invalid credentials.')

    user = get_user_by_email(normalized_email)
    if user is None:
        # Do not reveal whether the email exists.
        raise AuthenticationError('Invalid credentials.')

    if not verify_password(password, user.password_hash):
        raise AuthenticationError('Invalid credentials.')

    return user


# ---------------------------------------------------------------------------
# Email verification
# ---------------------------------------------------------------------------

class VerificationError(Exception):
    \"\"\"Raised when email verification fails.\"\"\"


def request_email_verification(email: str, user_agent: Optional[str] = None, client_ip: Optional[str] = None) -> str:
    \"\"\"
    Request email verification for a user.

    Generates a single-use verification token, stores its hash, and returns
    the raw token (to be sent via email). If a token already exists for this
    user, it is revoked and replaced.

    Args:
        email: The user's email address.
        user_agent: Optional user-agent string for auditing.
        client_ip: Optional client IP for auditing.

    Returns:
        The raw verification token string (must be sent via email only).

    Raises:
        VerificationError: If the user is not found.
    \"\"\"
    normalized_email = _normalize_email(email)
    user = get_user_by_email(normalized_email)
    if user is None:
        raise VerificationError('User not found.')

    # Revoke any existing verification tokens for this user
    session: Session = SessionLocal()
    try:
        now = datetime.utcnow()
        stmt = (
            update(VerificationToken)
            .where(
                VerificationToken.user_id == user.id,
                VerificationToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        session.execute(stmt)
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    # Generate new verification token
    raw_token = generate_verification_token()
    token_hash = hash_verification_token(raw_token)
    family_id = secrets.token_urlsafe(32)
    now = datetime.utcnow()
    expires_at = now + timedelta(seconds=60)  # 60 second expiry

    session = SessionLocal()
    try:
        db_token = VerificationToken(
            user_id=user.id,
            token_hash=token_hash,
            family_id=family_id,
            created_at=now,
            expires_at=expires_at,
            user_agent=user_agent,
            created_ip=client_ip,
        )
        session.add(db_token)
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    return raw_token


def verify_email_token(raw_token: str) -> bool:
    \"\"\"
    Verify an email verification token.

    Checks if the token exists, is not expired, and is not revoked.
    If valid, marks the token as revoked and returns True.

    Args:
        raw_token: The raw verification token from the email link.

    Returns:
        True if the token was valid and has been consumed, False otherwise.
    \"\"\"
    if not isinstance(raw_token, str) or raw_token == '':
        return False

    token_hash = hash_verification_token(raw_token)
    now = datetime.utcnow()

    session: Session = SessionLocal()
    try:
        stmt = select(VerificationToken).where(VerificationToken.token_hash == token_hash)
        stored = session.execute(stmt).scalar_one_or_none()

        if stored is None:
            return False

        # Check expiry
        if stored.expires_at < now:
            stored.revoked_at = now
            session.commit()
            return False

        # Check if already revoked
        if stored.revoked_at is not None:
            return False

        # Mark as revoked (consumed)
        stored.revoked_at = now
        session.commit()
        return True
    except Exception:
        session.rollback()
        return False
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Password reset
# ---------------------------------------------------------------------------

class PasswordResetError(Exception):
    \"\"\"Raised when password reset fails.\"\"\"


def request_password_reset(email: str, user_agent: Optional[str] = None, client_ip: Optional[str] = None) -> str:
    \"\"\"
    Request a password reset for a user.

    Generates a single-use reset token, stores its hash, and returns
    the raw token (to be sent via email). If a token already exists for this
    user, it is revoked and replaced (invalidate previous tokens).

    Args:
        email: The user's email address.
        user_agent: Optional user-agent string for auditing.
        client_ip: Optional client IP for auditing.

    Returns:
        The raw password reset token string (must be sent via email only).

    Raises:
        PasswordResetError: If the user is not found.
    \"\"\"
    normalized_email = _normalize_email(email)
    user = get_user_by_email(normalized_email)
    if user is None:
        # Don't reveal whether the email exists - always return success
        # But we need a token to send, so generate a dummy one that will fail verification
        # Actually, for security, we should NOT reveal if email exists. Return a fake token.
        # The verification will fail silently.
        dummy_token = generate_password_reset_token()
        return dummy_token

    # Revoke any existing password reset tokens for this user (invalidate previous)
    session: Session = SessionLocal()
    try:
        now = datetime.utcnow()
        stmt = (
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        session.execute(stmt)
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    # Generate new password reset token
    raw_token = generate_password_reset_token()
    token_hash = hash_password_reset_token(raw_token)
    family_id = secrets.token_urlsafe(32)
    now = datetime.utcnow()
    expires_at = now + timedelta(seconds=60)  # 60 second expiry as requested

    session = SessionLocal()
    try:
        db_token = PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            family_id=family_id,
            created_at=now,
            expires_at=expires_at,
            user_agent=user_agent,
            created_ip=client_ip,
        )
        session.add(db_token)
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    return raw_token


def verify_password_reset_token_service(raw_token: str) -> Optional[User]:
    \"\"\"
    Verify a password reset token and return the associated user if valid.

    Checks if the token exists, is not expired, and is not revoked.
    Does NOT consume the token - that happens on confirm.

    Args:
        raw_token: The raw password reset token from the email link.

    Returns:
        The User object if the token is valid, None otherwise.
    \"\"\"
    if not isinstance(raw_token, str) or raw_token == '':
        return None

    token_hash = hash_password_reset_token(raw_token)
    now = datetime.utcnow()

    session: Session = SessionLocal()
    try:
        stmt = select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
        stored = session.execute(stmt).scalar_one_or_none()

        if stored is None:
            return None

        # Check expiry
        if stored.expires_at < now:
            return None

        # Check if already revoked
        if stored.revoked_at is not None:
            return None

        # Get the user
        user = session.get(User, stored.user_id)
        return user
    finally:
        session.close()


def confirm_password_reset(raw_token: str, new_password: str) -> bool:
    \"\"\"
    Confirm a password reset by setting the new password.

    Validates the token, validates the new password strength,
    updates the user's password_hash, and revokes the token.

    Args:
        raw_token: The raw password reset token.
        new_password: The new plaintext password.

    Returns:
        True if the password was successfully reset, False otherwise.
    \"\"\"
    if not isinstance(raw_token, str) or raw_token == '':
        return False

    if not isinstance(new_password, str) or new_password == '':
        return False

    _validate_password_strength(new_password)

    token_hash = hash_password_reset_token(raw_token)
    now = datetime.utcnow()

    session: Session = SessionLocal()
    try:
        stmt = select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
        stored = session.execute(stmt).scalar_one_or_none()

        if stored is None:
            return False

        # Check expiry
        if stored.expires_at < now:
            return False

        # Check if already revoked
        if stored.revoked_at is not None:
            return False

        # Get the user
        user = session.get(User, stored.user_id)
        if user is None:
            return False

        # Update password
        user.password_hash = hash_password(new_password)

        # Revoke the token (mark as consumed)
        stored.revoked_at = now
        session.commit()
        return True
    except Exception:
        session.rollback()
        return False
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Access-token creation
# ---------------------------------------------------------------------------

def create_access_token_for_user(user: User) -> Tuple[str, str]:
    \"\"\"
    Create a JWT access token for an authenticated user.

    Uses the existing create_access_token() utility and the user's
    database ID as the JWT subject.

    Args:
        user: The authenticated User object.

    Returns:
        A tuple of (access_token, token_type) where token_type is 'bearer'.
    \"\"\"
    if user is None:
        raise ValueError('User must not be None.')

    subject = str(user.id)
    access_token = create_access_token(subject)
    token_type = 'bearer'
    return access_token, token_type


# ---------------------------------------------------------------------------
# Exceptions for refresh token operations
# ---------------------------------------------------------------------------

class RefreshTokenError(Exception):
    \"\"\"Raised when refresh token validation fails (reuse, expiry, revocation).\"\"\"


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
    \"\"\"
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
    \"\"\"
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
    \"\"\"Generate a unique token-family identifier.\"\"\"
    return secrets.token_urlsafe(32)


def issue_initial_refresh_token(
    session: Session,
    user: User,
    user_agent: Optional[str] = None,
    client_ip: Optional[str] = None,
) -> str:
    \"\"\"
    Issue the initial refresh token for a user at login/signup.

    Args:
        session: The active db session.
        user: The authenticated User object.
        user_agent: Optional user-agent string for auditing.
        client_ip: Optional client IP for auditing.

    Returns:
        The raw refresh token string (must be sent via HttpOnly cookie only).
    \"\"\"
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
    \"\"\"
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
    \"\"\"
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
    \"\"\"
    Rotate (refresh) a refresh token.

    Lifecycle:
    1. Hash the incoming raw token and look it up in the database.
    2. If not found -> raise RefreshTokenError (invalid token).
    3. If expired -> revoke it and raise RefreshTokenError.
    4. If revoked and replaced_by_id is set -> this is reuse; revoke
       the entire token family and raise RefreshTokenError.
    5. If revoked and NOT replaced -> treat as reuse; revoke family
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
    \"\"\"
    if not isinstance(raw_token, str) or raw_token == '':
        raise RefreshTokenError('Invalid refresh token.')

    token_hash = hash_refresh_token(raw_token)
    now = datetime.utcnow()

    session: Session = SessionLocal()
    try:
        stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        stored = session.execute(stmt).scalar_one_or_none()

        if stored is None:
            raise RefreshTokenError('Invalid refresh token.')

        # Check expiry
        if stored.expires_at < now:
            stored.revoked_at = now
            session.commit()
            raise RefreshTokenError('Refresh token has expired.')

        # Check if revoked
        if stored.revoked_at is not None:
            # If replaced_by_id is set, this was a normal rotation -> reuse attempt
            # If replaced_by_id is null, manual revocation (logout)
            # Either way, treat as reuse -> revoke the whole family
            _revoke_family(session, stored.family_id)
            session.commit()
            raise RefreshTokenError('Refresh token has been revoked.')

        # Validate the user still exists
        user = session.get(User, stored.user_id)
        if user is None:
            stored.revoked_at = now
            session.commit()
            raise RefreshTokenError('Invalid refresh token.')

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
    \"\"\"
    Revoke all non-revoked tokens in a token family.

    Called when reuse is detected to invalidate the entire session.

    Args:
        session: The active db session.
        family_id: The token family identifier.
    \"\"\"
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
    \"\"\"
    Revoke a refresh token by its raw value (for logout).

    Args:
        raw_token: The raw refresh token string from the cookie.

    Returns:
        True if the token was found and revoked, False if not found.
    \"\"\"
    if not isinstance(raw_token, str) or raw_token == '':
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
    \"\"\"
    Revoke all (or a specific family of) refresh tokens for a user.

    Used for admin operations or account-wide logout scenarios.

    Args:
        user_id: The user's ID.
        family_id: Optional family to restrict revocation to.

    Returns:
        The number of tokens revoked.
    \"\"\"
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
