"""
Rate Limiter
------------
Lightweight, production-appropriate rate limiting for GURIQ Beta.

Design:
- In-memory sliding window rate limiter with configurable limits.
- Identity-based: user_id for authenticated endpoints, client IP for unauthenticated.
- Bounded memory: automatic cleanup of expired entries.
- Thread-safe: uses asyncio locks for concurrent access.
- Configurable: all limits controlled via environment variables (Settings).
- Replaceable: abstraction allows future Redis-backed implementation without
  changing business logic.

This is a Beta implementation for single-instance deployment. For multi-instance
production, the storage layer can be replaced with Redis while keeping the
same interface.

Security:
- NEVER accepts user_id from request body/query for rate-limit identity.
- Authenticated identity always derived from verified JWT (get_current_user).
- Unauthenticated identity derived from client IP via request.client.host
  (trusts the deployment proxy configuration).
- Rate-limit state does not expose internal counters, keys, or implementation
  details in responses.

Response behavior:
- HTTP 429 Too Many Requests with safe JSON body.
- Retry-After header set to seconds until the oldest request in the window expires.
"""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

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


@dataclass
class RateLimitWindow:
    """
    A sliding time window tracking request timestamps for a single identity.

    Uses a list of timestamps (Unix epoch seconds) to implement a precise
    sliding window. Entries older than the window are pruned on each check.
    """
    timestamps: List[float] = field(default_factory=list)

    def add(self, now: float) -> None:
        """Add a new request timestamp."""
        self.timestamps.append(now)

    def prune(self, now: float, window_seconds: int) -> None:
        """Remove timestamps older than the window."""
        cutoff = now - window_seconds
        # Keep only timestamps within the window
        self.timestamps = [ts for ts in self.timestamps if ts > cutoff]

    def count(self, now: float, window_seconds: int) -> int:
        """Return the count of requests within the window."""
        self.prune(now, window_seconds)
        return len(self.timestamps)

    def oldest_timestamp(self) -> Optional[float]:
        """Return the oldest timestamp in the window, or None if empty."""
        if not self.timestamps:
            return None
        return min(self.timestamps)

    def retry_after(self, now: float, window_seconds: int) -> int:
        """
        Return seconds until the oldest request expires from the window.

        Returns 0 if the window is empty.
        """
        oldest = self.oldest_timestamp()
        if oldest is None:
            return 0
        return max(0, int(oldest + window_seconds - now) + 1)


@dataclass
class RateLimitIdentity:
    """
    Rate limit state for a single identity (user or IP).

    Tracks multiple windows (e.g., per-minute and per-hour) independently.
    """
    minute_window: RateLimitWindow = field(default_factory=RateLimitWindow)
    hour_window: RateLimitWindow = field(default_factory=RateLimitWindow)
    last_seen: float = field(default_factory=time.time)

    def update_last_seen(self) -> None:
        self.last_seen = time.time()


class RateLimitExceeded(Exception):
    """
    Raised when a rate limit is exceeded.

    Contains information needed for the HTTP response without exposing
    internal implementation details.
    """
    def __init__(
        self,
        message: str,
        retry_after: int,
        limit: int,
        window_seconds: int,
    ):
        super().__init__(message)
        self.message = message
        self.retry_after = retry_after
        self.limit = limit
        self.window_seconds = window_seconds


class RateLimiter:
    """
    In-memory rate limiter with sliding window algorithm.

    Features:
    - Separate per-minute and per-hour windows
    - Automatic cleanup of stale identities
    - Bounded memory growth (max identities + max age)
    - Async-safe with per-identity locks
    - Configurable limits via Settings

    Memory bounds:
    - Maximum tracked identities: 10,000 (configurable)
    - Maximum age of inactive identity: 1 hour (configurable)
    - Cleanup runs every 60 seconds
    """

    # Memory bounds
    MAX_IDENTITIES = 10_000
    MAX_IDENTITY_AGE_SECONDS = 3600  # 1 hour
    CLEANUP_INTERVAL_SECONDS = 60

    def __init__(self):
        self._identities: Dict[str, RateLimitIdentity] = {}
        self._locks: Dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._cleanup_task: Optional[asyncio.Task] = None
        self._running = False

    async def start(self) -> None:
        """Start the background cleanup task."""
        # Check if rate limiting is enabled at runtime
        if not get_settings().RATE_LIMIT_ENABLED:
            return

        if self._running:
            return
        self._running = True
        self._cleanup_task = asyncio.create_task(self._cleanup_loop())

    async def stop(self) -> None:
        """Stop the background cleanup task."""
        self._running = False
        if self._cleanup_task:
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except (asyncio.CancelledError, RuntimeError):
                pass
        # Reset for potential re-use in tests
        self._identities.clear()
        self._locks.clear()

    async def _cleanup_loop(self) -> None:
        """Periodically remove stale identities to bound memory."""
        while self._running:
            try:
                await asyncio.sleep(self.CLEANUP_INTERVAL_SECONDS)
                await self._cleanup_stale()
            except asyncio.CancelledError:
                break
            except Exception:
                # Log but don't crash the cleanup loop
                pass

    async def _cleanup_stale(self) -> None:
        """Remove identities that haven't been seen recently or exceed max count."""
        now = time.time()

        # Remove stale identities
        stale_keys = [
            key for key, identity in self._identities.items()
            if now - identity.last_seen > self.MAX_IDENTITY_AGE_SECONDS
        ]
        for key in stale_keys:
            self._identities.pop(key, None)
            self._locks.pop(key, None)

        # If still over limit, remove oldest by last_seen
        if len(self._identities) > self.MAX_IDENTITIES:
            sorted_keys = sorted(
                self._identities.keys(),
                key=lambda k: self._identities[k].last_seen
            )
            to_remove = len(self._identities) - self.MAX_IDENTITIES
            for key in sorted_keys[:to_remove]:
                self._identities.pop(key, None)
                self._locks.pop(key, None)

    def _get_identity(self, key: str) -> RateLimitIdentity:
        """Get or create the rate limit state for an identity key."""
        if key not in self._identities:
            self._identities[key] = RateLimitIdentity()
        return self._identities[key]

    def _get_lock(self, key: str) -> asyncio.Lock:
        """Get the lock for an identity key."""
        return self._locks[key]

    async def check_limit(
        self,
        key: str,
        limit_per_minute: int,
        limit_per_hour: int,
    ) -> None:
        """
        Check if the identity has exceeded its rate limits.

        Args:
            key: The identity key (user_id:auth or ip:unauth)
            limit_per_minute: Maximum requests per minute
            limit_per_hour: Maximum requests per hour

        Raises:
            RateLimitExceeded: If either limit is exceeded
        """
        if not get_settings().RATE_LIMIT_ENABLED:
            return

        identity = self._get_identity(key)
        lock = self._get_lock(key)

        async with lock:
            now = time.time()
            identity.update_last_seen()

            # Check per-minute limit
            minute_count = identity.minute_window.count(now, 60)
            if minute_count >= limit_per_minute:
                retry_after = identity.minute_window.retry_after(now, 60)
                raise RateLimitExceeded(
                    message="Rate limit exceeded. Please try again later.",
                    retry_after=retry_after,
                    limit=limit_per_minute,
                    window_seconds=60,
                )

            # Check per-hour limit
            hour_count = identity.hour_window.count(now, 3600)
            if hour_count >= limit_per_hour:
                retry_after = identity.hour_window.retry_after(now, 3600)
                raise RateLimitExceeded(
                    message="Rate limit exceeded. Please try again later.",
                    retry_after=retry_after,
                    limit=limit_per_hour,
                    window_seconds=3600,
                )

            # Both checks passed - record the request
            identity.minute_window.add(now)
            identity.hour_window.add(now)


# Global rate limiter instance
_rate_limiter: Optional[RateLimiter] = None


def get_rate_limiter() -> RateLimiter:
    """Get or create the global rate limiter instance."""
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = RateLimiter()
    return _rate_limiter


async def init_rate_limiter() -> None:
    """Initialize the rate limiter (start cleanup task)."""
    limiter = get_rate_limiter()
    await limiter.start()


async def shutdown_rate_limiter() -> None:
    """Shutdown the rate limiter (stop cleanup task)."""
    global _rate_limiter
    if _rate_limiter:
        await _rate_limiter.stop()
        _rate_limiter = None


# ---------------------------------------------------------------------------
# FastAPI Dependencies
# ---------------------------------------------------------------------------

from fastapi import Request, HTTPException, status, Depends
from typing import Optional
from app.core.dependencies import get_current_user, _bearer_scheme
from app.modules.users.models import User
from fastapi.security import HTTPAuthorizationCredentials


async def get_client_ip(request: Request) -> str:
    """
    Extract client IP from request.

    Uses request.client.host which is set by the ASGI server.
    In production behind a trusted proxy (Vercel, nginx, ALB, etc.),
    the proxy should set X-Forwarded-For and the ASGI server should
    be configured to trust it (e.g., uvicorn --proxy-headers).

    This implementation uses the standard request.client.host which
    is correct for both direct connections and properly configured
    reverse proxies.
    """
    if request.client:
        return request.client.host
    return "unknown"


async def rate_limit_ai(request: Request, current_user: User = Depends(get_current_user)) -> None:
    """
    Rate limit dependency for AI endpoints.

    Uses user_id as identity. Applies both per-minute and per-hour limits.

    Endpoints: /ai/chat, /ai/verify, /roadmap (POST), /roadmaps/{id} (PATCH),
    /roadmaps/rebuild (POST), /missions (POST), /onboarding/complete (POST)
    """
    key = f"user:{current_user.id}:ai"
    limiter = get_rate_limiter()
    await limiter.check_limit(
        key=key,
        limit_per_minute=get_settings().RATE_LIMIT_AI_PER_MINUTE,
        limit_per_hour=get_settings().RATE_LIMIT_AI_PER_HOUR,
    )


async def rate_limit_auth(request: Request) -> None:
    """
    Rate limit dependency for authentication endpoints.

    Uses client IP as identity (unauthenticated). Applies per-minute limit.

    Endpoints: /auth/signup, /auth/login, /auth/refresh, /auth/logout
    """
    ip = await get_client_ip(request)
    key = f"ip:{ip}:auth"
    limiter = get_rate_limiter()
    await limiter.check_limit(
        key=key,
        limit_per_minute=get_settings().RATE_LIMIT_AUTH_PER_MINUTE,
        limit_per_hour=get_settings().RATE_LIMIT_AUTH_PER_MINUTE * 60,  # Hourly = minute * 60 as fallback
    )


async def _get_optional_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> Optional[User]:
    """
    Get current user if authenticated, otherwise return None.

    Unlike get_current_user, this does not raise on auth failure.
    """
    if credentials is None:
        return None
    if not credentials.scheme or credentials.scheme.lower() != "bearer":
        return None
    token = credentials.credentials
    if not token:
        return None
    from app.core.security import decode_access_token
    subject = decode_access_token(token)
    if subject is None:
        return None
    try:
        user_id = int(subject)
    except (TypeError, ValueError):
        return None
    from app.database.session import SessionLocal
    from app.modules.users.models import User
    session = SessionLocal()
    try:
        user = session.query(User).filter(User.id == user_id).first()
    except Exception:
        return None
    finally:
        session.close()
    if user is None:
        return None
    return user


async def rate_limit_general(request: Request, current_user: Optional[User] = Depends(_get_optional_current_user)) -> None:
    """
    Rate limit dependency for general API endpoints.

    Uses user_id for authenticated, IP for unauthenticated. Applies per-minute limit.

    Endpoints: /memory/search, /roadmap (GET), /roadmaps/{id} (GET),
    /missions/today, /evaluations/*, /ai/conversations*, /ai/health
    """
    if current_user:
        key = f"user:{current_user.id}:general"
    else:
        ip = await get_client_ip(request)
        key = f"ip:{ip}:general"

    limiter = get_rate_limiter()
    await limiter.check_limit(
        key=key,
        limit_per_minute=get_settings().RATE_LIMIT_GENERAL_PER_MINUTE,
        limit_per_hour=get_settings().RATE_LIMIT_GENERAL_PER_MINUTE * 60,  # Hourly = minute * 60 as fallback
    )


# ---------------------------------------------------------------------------
# Exception Handler Registration Helper
# ---------------------------------------------------------------------------

def register_rate_limit_exception_handler(app) -> None:
    """
    Register the RateLimitExceeded exception handler on the FastAPI app.

    Returns HTTP 429 with a safe JSON response and Retry-After header.
    """
    @app.exception_handler(RateLimitExceeded)
    async def rate_limit_exception_handler(request: Request, exc: RateLimitExceeded):
        headers = {}
        if exc.retry_after > 0:
            headers["Retry-After"] = str(exc.retry_after)

        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=exc.message,
            headers=headers,
        )