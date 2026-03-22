"""Token bucket rate limiter for venue API calls."""

from __future__ import annotations

import asyncio
import time


class TokenBucketRateLimiter:
    """
    Token bucket rate limiter.

    Allows bursts up to `capacity` and refills at `rate_per_second`.
    Use 80% of the venue's actual limit for safety margin.

    Example:
        Polymarket free tier: ~100 req/min = 1.67/sec
        Use: TokenBucketRateLimiter(rate_per_second=1.3, capacity=10)
    """

    def __init__(self, rate_per_second: float, capacity: int) -> None:
        self._rate = rate_per_second
        self._capacity = capacity
        self._tokens = float(capacity)
        self._last_refill = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        """Wait until a token is available, then consume it."""
        async with self._lock:
            while True:
                self._refill()
                if self._tokens >= 1.0:
                    self._tokens -= 1.0
                    return
                # Calculate wait time for next token
                wait_time = (1.0 - self._tokens) / self._rate
                await asyncio.sleep(wait_time)

    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_refill
        self._tokens = min(
            float(self._capacity),
            self._tokens + elapsed * self._rate,
        )
        self._last_refill = now

    @property
    def available_tokens(self) -> float:
        self._refill()
        return self._tokens
