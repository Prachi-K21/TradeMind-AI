"""Thread-safe per-key single-flight cache using Python standard library primitives.

Guarantees:
- Multiple simultaneous cold-cache callers for the same ``(key, signature)`` execute
  ``compute()`` exactly once; all waiting callers receive the same completed result.
- Independent cache keys never block each other while computing (lock is only held
  for O(1) dictionary coordination, never during expensive computation).
- Failed computations never poison the cache and never leave waiters deadlocked;
  subsequent requests retry cleanly.
- Cache invalidation via changed ``signature`` or ``clear()`` prevents stale in-flight
  computations from writing outdated results back into the cache.
"""

from __future__ import annotations

from dataclasses import dataclass
from threading import Condition, Event
from typing import Callable, Dict, Generic, Hashable, Optional, Tuple, TypeVar

K = TypeVar("K", bound=Hashable)
S = TypeVar("S", bound=Hashable)
V = TypeVar("V")


@dataclass(frozen=True)
class _CacheEntry(Generic[S, V]):
    signature: S
    value: V


class _InFlightCall(Generic[V]):
    """Synchronization handle shared by concurrent callers for one (key, signature)."""

    def __init__(self) -> None:
        self.event = Event()
        self.value: Optional[V] = None
        self.error: Optional[BaseException] = None
        self.waiters: int = 0


class SingleFlightCache(Generic[K, S, V]):
    """Signature-validated cache with per-key single-flight deduplication."""

    def __init__(self) -> None:
        self._cond = Condition()
        self._generation: int = 0
        self._entries: Dict[K, _CacheEntry[S, V]] = {}
        self._inflight: Dict[Tuple[K, S], _InFlightCall[V]] = {}

    def clear(self) -> None:
        """Invalidate all cached entries and prevent stale in-flight write-backs."""
        with self._cond:
            self._generation += 1
            self._entries.clear()
            self._inflight.clear()
            self._cond.notify_all()

    def wait_for_waiters(self, key: K, expected: int, timeout: float = 5.0) -> bool:
        """Deterministically wait until at least ``expected`` followers are queued on ``key``."""
        with self._cond:
            def _enough_waiters() -> bool:
                return any(
                    k == key and call.waiters >= expected
                    for (k, _), call in self._inflight.items()
                )

            return self._cond.wait_for(_enough_waiters, timeout=timeout)

    def get_or_compute(
        self,
        key: K,
        signature: S,
        compute: Callable[[], V],
    ) -> V:
        """Return a cached value matching ``signature`` or run ``compute`` once per flight."""
        flight_key = (key, signature)

        with self._cond:
            entry = self._entries.get(key)
            if entry is not None and entry.signature == signature:
                return entry.value

            inflight = self._inflight.get(flight_key)
            if inflight is None:
                inflight = _InFlightCall[V]()
                self._inflight[flight_key] = inflight
                generation = self._generation
                is_leader = True
            else:
                inflight.waiters += 1
                self._cond.notify_all()
                is_leader = False

        if not is_leader:
            inflight.event.wait()
            if inflight.error is not None:
                raise inflight.error
            return inflight.value  # type: ignore[return-value]

        try:
            result = compute()
        except BaseException as exc:
            with self._cond:
                inflight.error = exc
                if self._inflight.get(flight_key) is inflight:
                    del self._inflight[flight_key]
                inflight.event.set()
                self._cond.notify_all()
            raise

        with self._cond:
            if self._generation == generation:
                self._entries[key] = _CacheEntry(signature=signature, value=result)
            inflight.value = result
            if self._inflight.get(flight_key) is inflight:
                del self._inflight[flight_key]
            inflight.event.set()
            self._cond.notify_all()

        return result
