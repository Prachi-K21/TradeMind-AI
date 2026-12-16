"""Thread-safe in-memory sliding-window rate limiter for Gemini chat protection.

Designed strictly for single-process local deployments using Python stdlib only
(no Redis or external infrastructure required). State is process-local and resets
when the FastAPI server restarts.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
from threading import Lock
import time
from typing import Callable, Deque, Dict


@dataclass(frozen=True)
class RateLimitDecision:
    """Outcome of a single atomic rate-limit check."""

    allowed: bool
    limit: int
    window_seconds: int
    remaining: int
    retry_after_seconds: int


class AssistantRateLimitError(RuntimeError):
    """Raised when a client IP exceeds the configured chat rate limit."""

    def __init__(
        self,
        *,
        retry_after_seconds: int,
        limit: int,
        window_seconds: int,
    ) -> None:
        self.retry_after_seconds = max(1, int(retry_after_seconds))
        self.limit = int(limit)
        self.window_seconds = int(window_seconds)
        unit = "second" if self.retry_after_seconds == 1 else "seconds"
        super().__init__(
            f"You're sending messages too quickly. Please wait {self.retry_after_seconds} {unit} before trying again."
        )


class SlidingWindowRateLimiter:
    """Exact per-client-IP sliding-window rate limiter with injectable clock."""

    def __init__(self, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._lock = Lock()
        self._buckets: Dict[str, Deque[float]] = {}

    def reset(self) -> None:
        """Clear all recorded request timestamps (primarily for isolated tests)."""
        with self._lock:
            self._buckets.clear()

    def check_and_consume(
        self,
        client_key: str,
        *,
        max_requests: int,
        window_seconds: int,
    ) -> RateLimitDecision:
        """Atomically evict expired entries and consume one slot if within limit."""
        limit = max(1, int(max_requests))
        window = max(1, int(window_seconds))
        key = (client_key or "unknown").strip() or "unknown"

        with self._lock:
            now = float(self._clock())
            cutoff = now - window
            bucket = self._buckets.get(key)
            if bucket is not None:
                while bucket and bucket[0] <= cutoff:
                    bucket.popleft()
                if not bucket:
                    del self._buckets[key]
                    bucket = None

            if bucket is not None and len(bucket) >= limit:
                oldest = bucket[0]
                wait_seconds = max(1, int(math.ceil((oldest + window) - now)))
                return RateLimitDecision(
                    allowed=False,
                    limit=limit,
                    window_seconds=window,
                    remaining=0,
                    retry_after_seconds=wait_seconds,
                )

            if bucket is None:
                bucket = deque()
                self._buckets[key] = bucket
            bucket.append(now)

            return RateLimitDecision(
                allowed=True,
                limit=limit,
                window_seconds=window,
                remaining=max(0, limit - len(bucket)),
                retry_after_seconds=0,
            )
