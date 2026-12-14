"""Thread-safe per-host rate limiting."""

from __future__ import annotations

import threading
import time
from collections import defaultdict


class RateLimiter:
    """Enforce a minimum interval between requests to the same host.

    ``rps`` is requests per second. A value <= 0 disables limiting.
    """

    def __init__(self, rps: float = 5.0) -> None:
        self.rps = float(rps) if rps else 0.0
        self._next: dict[str, float] = defaultdict(float)
        self._lock = threading.Lock()

    def wait(self, key: str) -> float:
        if self.rps <= 0:
            return 0.0
        interval = 1.0 / self.rps
        with self._lock:
            now = time.monotonic()
            ready = self._next[key]
            if now < ready:
                delay = ready - now
                self._next[key] = ready + interval
            else:
                delay = 0.0
                self._next[key] = now + interval
        if delay > 0:
            time.sleep(delay)
        return delay
