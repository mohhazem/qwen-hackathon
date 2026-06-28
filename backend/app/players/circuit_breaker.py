"""A per-key (per-model) circuit breaker. Closed -> Open after `threshold` consecutive
failures; a terminal failure latches Open immediately (a dead quota must not be probed).
After `cooldown` the breaker allows exactly one half-open probe per window."""
import time
from collections.abc import Callable


class _State:
    __slots__ = ("failures", "opened_at", "latched")

    def __init__(self) -> None:
        self.failures = 0
        self.opened_at: float | None = None
        self.latched = False


class CircuitBreaker:
    def __init__(self, *, threshold: int = 5, cooldown: float = 45.0,
                 now: Callable[[], float] = time.monotonic) -> None:
        self._threshold = threshold
        self._cooldown = cooldown
        self._now = now
        self._state: dict[str, _State] = {}

    def allow(self, key: str) -> bool:
        e = self._state.get(key)
        if e is None:
            return True
        if e.latched:
            return False
        if e.opened_at is None:
            return True
        if self._now() - e.opened_at >= self._cooldown:
            e.opened_at = self._now()  # start a fresh probe window
            return True
        return False

    def record_success(self, key: str) -> None:
        e = self._state.get(key)
        if e is not None:
            e.failures = 0
            e.opened_at = None

    def record_failure(self, key: str, *, terminal: bool = False) -> None:
        e = self._state.setdefault(key, _State())
        if terminal:
            e.latched = True
            e.opened_at = self._now()
            return
        e.failures += 1
        if e.failures >= self._threshold:
            e.opened_at = self._now()
