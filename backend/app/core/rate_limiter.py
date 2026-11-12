-- Rate Limiter Implementation
"""
Rate limiter with sliding window algorithm for authentication endpoints.

Features:
- Separate per-minute and per-hour windows
- Automatic cleanup of stale identities (1-hour max age)
- Bounded memory (max 10,000 identities)
- Async-safe with per-identity locks
- Configurable via environment variables
- Process-local only (no Redis/shared storage)
"""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from app.config import Settings

# Module-level settings instance - will be refreshed by tests if needed
_settings_instance: Settings | None = None

def get_settings() -> Settings:
    """Get the settings instance, creating it if needed."""
    global _settings_instance
    if _settings_instance is None:
        _settings_instance = Settings()
    return _settings_instance

@dataclass
class RateLimitWindow:
    """
A sliding time window tracking request timestamps.
"""
    timestamps: List[float] = field(default_factory=list)

    def add(self, now: float) -> None:
        """Add a new request timestamp."""
        self.timestamps.append(now)

    def prune(self, now: float, window_seconds: int) -> None:
        """Remove timestamps older than the window."""
        cutoff = now - window_seconds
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
    """
    minute_window: RateLimitWindow = field(default_factory=RateLimitWindow)
    hour_window: RateLimitWindow = field(default_factory=RateLimitWindow)
    last_seen: float = field(default_factory=time.time)

    def update_last_seen(self) -> None:
        self.last_seen = time.time()

class RateLimiter:
    """
    In-memory rate limiter with sliding window algorithm.

    Memory bounds:
    - Maximum tracked identities: 10,000 (configurable)
    - Maximum age of inactive identity: 1 hour (configurable)
    - Cleanup runs every 60 seconds
    """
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

    def _reset_identity(self, key: str) -> None:
        """Remove an identity from the limiter (used for testing)."""
        self._identities.pop(key, None)
        self._locks.pop(key, None)