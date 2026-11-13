"""
Security Utilities
------------------
Provides:
- Password hashing and verification (Passlib + bcrypt).
- JWT access token creation and decoding (python-jose).

Security guarantees:
- Plaintext passwords are NEVER stored, logged, or returned.
- Only bcrypt password hashes are returned by hashing functions.
- SECRET_KEY is never exposed in return values or logs.
- Tokens are never logged.
"""

from passlib.context import CryptContext
from jose import JWTError, jwt
from datetime import datetime, timedelta, timezone
from typing import Optional
import os
import logging
import hashlib
import secrets

from app.config import Settings

# Module-level settings instance - will be refreshed by tests if needed
_settings_instance: Settings | None = None

def get_settings() -> Settings:
    """Get the settings instance, creating it if needed."""
    global _settings_instance
    if _settings_instance is None:
        _settings_instance = Settings()
    return _settings_instance

def refresh_settings() -> None:
    """Force recreation of settings instance (for testing with monkeypatch)."""
    global _settings_instance
    _settings_instance = Settings()

# Module-level logger — used only for non-sensitive operational events.
# Never log plaintext passwords, password hashes, tokens, or secrets.
logger = logging.getLogger(__name__)

# Bcrypt password hashing context.
# - schemes=["bcrypt"]: only bcrypt is allowed.
# - deprecated="auto": old hashes are marked deprecated automatically.
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# JWT configuration (single source of truth).
ALGORITHM = "HS256"
# Access token expiration: use the configured value from Settings so that
# ACCESS_TOKEN_EXPIRE_MINUTES env var is respected (fixes config drift).
# Default of 30 minutes matches the previous hardcoded value.
ACCESS_TOKEN_EXPIRE_MINUTES = get_settings().ACCESS_TOKEN_EXPIRE_MINUTES

# Refresh token configuration
REFRESH_TOKEN_BYTES = 32  # 256 bits of entropy


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_secret_key() -> str:
    """
    Resolve the configured JWT signing secret.

    Returns:
        The configured SECRET_KEY from settings or environment.

    Raises:
        RuntimeError: If no SECRET_KEY is configured. We refuse to sign
        or verify tokens with a placeholder secret in production-like
        contexts. Callers should ensure SECRET_KEY is set in the
        environment before invoking JWT functions.
    """
    secret = get_settings().SECRET_KEY or os.getenv("SECRET_KEY")
    if not secret:
        raise RuntimeError(
            "SECRET_KEY is not configured. Set the SECRET_KEY environment "
            "variable before issuing or verifying JWTs."
        )
    return secret


# ---------------------------------------------------------------------------
# Password hashing & verification
# ---------------------------------------------------------------------------

def hash_password(password: str) -> str:
    """
    Hash a plaintext password using bcrypt.

    Args:
        password: The plaintext password supplied by the caller.

    Returns:
        A bcrypt password hash (string). The plaintext password is
        never returned, stored, or logged.
    """
    if not isinstance(password, str) or password == "":
        raise ValueError("Password must be a non-empty string.")
    return pwd_context.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """
    Verify a plaintext password against a stored bcrypt hash.

    Args:
        plain_password: The plaintext password to verify.
        password_hash: The previously stored bcrypt hash.

    Returns:
        True if the password matches the hash, False otherwise.
        Never logs or returns the plaintext password.
    """
    if not isinstance(plain_password, str) or not isinstance(password_hash, str):
        return False
    if plain_password == "" or password_hash == "":
        return False
    try:
        return pwd_context.verify(plain_password, password_hash)
    except Exception:
        # Any verification failure (malformed hash, backend error, etc.)
        # is treated as a non-match. Do not leak details via logs.
        return False


# Backward-compatible alias for existing call sites.
get_password_hash = hash_password


# ---------------------------------------------------------------------------
# JWT access token utilities
# ---------------------------------------------------------------------------

def create_access_token(subject: str) -> str:
    """
    Create a signed JWT access token for the given subject.

    The subject represents the authenticated user's identifier (e.g. user ID).
    The token includes:
      - sub: the subject (user identifier)
      - exp: expiration timestamp (now + ACCESS_TOKEN_EXPIRE_MINUTES)
      - iat: issued-at timestamp

    Args:
        subject: The authenticated user's identifier (string).

    Returns:
        A signed JWT string.

    Raises:
        ValueError: If subject is not a non-empty string.
        RuntimeError: If SECRET_KEY is not configured.
    """
    if not isinstance(subject, str) or subject == "":
        raise ValueError("Subject must be a non-empty string.")

    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

    payload = {
        "sub": subject,
        "iat": now,
        "exp": expire,
    }

    secret_key = _get_secret_key()
    # python-jose signs with the configured algorithm.
    encoded_jwt = jwt.encode(payload, secret_key, algorithm=ALGORITHM)
    return encoded_jwt


def decode_access_token(token: str) -> Optional[str]:
    """
    Decode and validate a JWT access token.

    Verifies:
      - The configured signing algorithm (ALGORITHM).
      - The configured secret key (SECRET_KEY).
      - The token signature.
      - The token expiration.

    Args:
        token: The encoded JWT string.

    Returns:
        The subject (`sub` claim) if the token is valid, otherwise None.
        Returns None for invalid, expired, malformed, or missing-subject
        tokens. Never logs the token or secret.
    """
    if not isinstance(token, str) or token == "":
        return None

    try:
        secret_key = _get_secret_key()
    except RuntimeError:
        # If the secret is not configured, we cannot safely verify tokens.
        return None

    try:
        payload = jwt.decode(token, secret_key, algorithms=[ALGORITHM])
    except JWTError:
        # Covers ExpiredSignatureError, JWTClaimsError, JWTError, etc.
        return None
    except Exception:
        # Defensive: any unexpected backend error is treated as invalid.
        return None

    if not isinstance(payload, dict):
        return None

    subject = payload.get("sub")
    if not isinstance(subject, str) or subject == "":
        return None

    return subject


# ---------------------------------------------------------------------------
# Legacy JWT helpers (preserved for backward compatibility)
# ---------------------------------------------------------------------------
# These accept a dict payload and return the full payload dict. They are
# retained so existing call sites continue to work. New code should use
# create_access_token / decode_access_token above.

def _create_access_token_legacy(
    data: dict, expires_delta: Optional[timedelta] = None
) -> str:
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    # Fail closed: do NOT silently sign with a placeholder secret.
    # _get_secret_key raises RuntimeError if SECRET_KEY is not configured.
    secret_key = _get_secret_key()
    encoded_jwt = jwt.encode(to_encode, secret_key, algorithm=ALGORITHM)
    return encoded_jwt


def _decode_access_token_legacy(token: str) -> Optional[dict]:
    try:
        # Fail closed: do NOT decode with a placeholder secret.
        secret_key = _get_secret_key()
        payload = jwt.decode(token, secret_key, algorithms=[ALGORITHM])
        return payload
    except (RuntimeError, JWTError):
        return None


# ---------------------------------------------------------------------------
# Refresh token utilities
# ---------------------------------------------------------------------------
# Refresh tokens are cryptographically random opaque strings. Only a hash
# (SHA-256) is stored server-side. Never log raw refresh tokens.

def generate_refresh_token() -> str:
    """
    Generate a cryptographically secure random refresh token.

    Uses secrets.token_urlsafe(32) which produces 256 bits of entropy
    from the OS CSPRNG. The raw token is returned only once — the
    caller must store only the hash server-side.

    Returns:
        A URL-safe random string (43-44 characters of base64-encoded entropy).
    """
    return secrets.token_urlsafe(REFRESH_TOKEN_BYTES)


def hash_refresh_token(token: str) -> str:
    """
    Hash a refresh token using SHA-256 for secure storage.

    Only the hash is persisted to the database; the raw token is
    never stored or logged. SHA-256 is sufficient because refresh
    tokens already have 256 bits of entropy.

    Args:
        token: The raw refresh token string.

    Returns:
        The SHA-256 hex digest of the token.
    """
    if not isinstance(token, str) or token == "":
        raise ValueError("Token must be a non-empty string.")
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Verification token utilities (email verification, 60s expiry)
# ---------------------------------------------------------------------------

def generate_verification_token() -> str:
    """
    Generate a cryptographically secure random verification token.

    Uses secrets.token_urlsafe(32) which produces 256 bits of entropy
    from the OS CSPRNG. The raw token is returned only once — the
    caller must store only the hash server-side.

    Returns:
        A URL-safe random string (43-44 characters of base64-encoded entropy).
    """
    return secrets.token_urlsafe(REFRESH_TOKEN_BYTES)


def hash_verification_token(token: str) -> str:
    """
    Hash a verification token using SHA-256 for secure storage.

    Only the hash is persisted to the database; the raw token is
    never stored or logged.

    Args:
        token: The raw verification token string.

    Returns:
        The SHA-256 hex digest of the token.
    """
    if not isinstance(token, str) or token == "":
        raise ValueError("Token must be a non-empty string.")
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Password reset token utilities (single-use, 60s expiry)
# ---------------------------------------------------------------------------

def generate_password_reset_token() -> str:
    """
    Generate a cryptographically secure random password reset token.

    Uses secrets.token_urlsafe(32) which produces 256 bits of entropy
    from the OS CSPRNG. The raw token is returned only once — the
    caller must store only the hash server-side.

    Returns:
        A URL-safe random string (43-44 characters of base64-encoded entropy).
    """
    return secrets.token_urlsafe(REFRESH_TOKEN_BYTES)


def hash_password_reset_token(token: str) -> str:
    """
    Hash a password reset token using SHA-256 for secure storage.

    Only the hash is persisted to the database; the raw token is
    never stored or logged.

    Args:
        token: The raw password reset token string.

    Returns:
        The SHA-256 hex digest of the token.
    """
    if not isinstance(token, str) or token == "":
        raise ValueError("Token must be a non-empty string.")
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def verify_password_reset_token(token: str, token_hash: str) -> bool:
    """
    Verify a password reset token against its stored hash.

    Args:
        token: The raw password reset token string.
        token_hash: The previously stored SHA-256 hash.

    Returns:
        True if the token matches the hash, False otherwise.
    """
    if not isinstance(token, str) or not isinstance(token_hash, str):
        return False
    if token == "" or token_hash == "":
        return False
    try:
        computed_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        # Use constant-time comparison
        import hmac
        return hmac.compare_digest(computed_hash, token_hash)
    except Exception:
        return False


def revoke_password_reset_token(token_hash: str) -> bool:
    """
    Mark a password reset token as revoked (deleted from database).

    Args:
        token_hash: The SHA-256 hash of the token to revoke.

    Returns:
        True if the token was found and revoked, False otherwise.
    """
    # This function is a placeholder for the service layer to call.
    # The actual revocation happens in the service layer via database operations.
    # This function exists for API compatibility.
    return True
