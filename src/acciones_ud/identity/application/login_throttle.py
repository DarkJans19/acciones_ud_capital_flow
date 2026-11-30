"""In-process bounded login attempt budget (AUD-06)."""

from collections import OrderedDict, deque
from threading import Lock
from time import monotonic


class LoginThrottle:
    """Count recent failures per key; successful login clears the key.

    This is process-local. For multiple workers, replace it with a shared
    store while preserving the same allow/record/reset contract.
    """

    def __init__(
        self,
        max_attempts: int = 10,
        window_seconds: int = 900,
        max_keys: int = 10000,
    ) -> None:
        self.max_attempts = max(1, max_attempts)
        self.window_seconds = max(1, window_seconds)
        self.max_keys = max(1, max_keys)
        self._attempts: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = Lock()

    def allow(self, key: str, now: float | None = None) -> bool:
        instant = monotonic() if now is None else now
        with self._lock:
            return len(self._recent(key, instant)) < self.max_attempts

    def record_failure(self, key: str, now: float | None = None) -> None:
        instant = monotonic() if now is None else now
        with self._lock:
            self._recent(key, instant).append(instant)

    def reset(self, key: str) -> None:
        with self._lock:
            self._attempts.pop(key, None)

    def _recent(self, key: str, now: float) -> deque[float]:
        attempts = self._attempts.get(key)
        if attempts is None:
            attempts = deque()
            self._attempts[key] = attempts
            if len(self._attempts) > self.max_keys:
                self._attempts.popitem(last=False)
        else:
            self._attempts.move_to_end(key)
        cutoff = now - self.window_seconds
        while attempts and attempts[0] <= cutoff:
            attempts.popleft()
        return attempts
