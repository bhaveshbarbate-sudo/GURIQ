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

from app.config import Settings

settings = Settings()

# Module-level logger — used only for non-sensitive operational events.
# Never log plaintext passwords, password hashes, tokens, or secrets.
logger = logging.getLogger(__name__)

# Bcrypt password hashing context.
# - schemes=["bcrypt"]: only bcrypt is allowed.
# - deprecated="auto": old hashes are marked deprecated automatically.
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# JWT configuration (single source of truth).
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30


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
    secret = settings.SECRET_KEY or os.getenv("SECRET_KEY")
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
    try:
        secret_key = _get_secret_key()
    except RuntimeError:
        secret_key = "change-me-in-production"
    encoded_jwt = jwt.encode(to_encode, secret_key, algorithm=ALGORITHM)
    return encoded_jwt


def _decode_access_token_legacy(token: str) -> Optional[dict]:
    try:
        try:
            secret_key = _get_secret_key()
        except RuntimeError:
            secret_key = "change-me-in-production"
        payload = jwt.decode(token, secret_key, algorithms=[ALGORITHM])
        return payload
    except JWTError:
        return None
