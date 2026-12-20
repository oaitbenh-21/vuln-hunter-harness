"""Thread-safe rate, concurrency and request-budget governance."""

from __future__ import annotations

import threading
import time
from collections import deque
from contextlib import contextmanager
from typing import Callable, Iterator


class BudgetExceeded(RuntimeError):
    """Raised when a request budget, rate or concurrency limit refuses a request."""

    def __init__(self, reason_code: str, message: str) -> None:
        super().__init__(message)
        self.reason_code = reason_code


class RequestCancelled(RuntimeError):
    """Raised when the operator or task cancellation event is set."""


class RateLimiter:
    """Enforce a minimum interval between requests to the same host.

    ``rps`` is requests per second. A value <= 0 disables limiting.
    """

    def __init__(self, rps: float = 5.0) -> None:
        self.rps = float(rps) if rps else 0.0
        self._next: dict[str, float] = {}
        self._lock = threading.Lock()

    def wait(self, key: str, *, cancel_event: threading.Event | None = None) -> float:
        if self.rps <= 0:
            return 0.0
        if cancel_event is not None and cancel_event.is_set():
            raise RequestCancelled("request was cancelled before rate-limit wait")
        interval = 1.0 / self.rps
        with self._lock:
            now = time.monotonic()
            ready = self._next.get(key, 0.0)
            if now < ready:
                delay = ready - now
                self._next[key] = ready + interval
            else:
                delay = 0.0
                self._next[key] = now + interval
        if delay > 0:
            if cancel_event is not None:
                if cancel_event.wait(delay):
                    raise RequestCancelled("request was cancelled during rate-limit wait")
            else:
                time.sleep(delay)
        return delay


class RequestGovernor:
    """Shared request budget, global RPM window and concurrency gate.

    Limits are explicit: ``None`` means unlimited for that dimension; a value of
    zero therefore denies every request rather than silently disabling safety.
    """

    def __init__(
        self,
        *,
        max_requests: int | None = None,
        max_requests_per_minute: int | None = 120,
        max_concurrency: int | None = 3,
        window_seconds: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_requests = None if max_requests is None else int(max_requests)
        self.max_requests_per_minute = (
            None if max_requests_per_minute is None else int(max_requests_per_minute)
        )
        self.max_concurrency = None if max_concurrency is None else int(max_concurrency)
        self.window_seconds = float(window_seconds)
        self._clock = clock
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._timestamps: deque[float] = deque()
        self._total = 0
        self._active = 0
        self._cancelled = 0

    def _prune(self, now: float) -> None:
        cutoff = now - self.window_seconds
        while self._timestamps and self._timestamps[0] <= cutoff:
            self._timestamps.popleft()

    @contextmanager
    def slot(
        self,
        *,
        cancel_event: threading.Event | None = None,
        deadline_monotonic: float | None = None,
        wait_timeout: float = 30.0,
    ) -> Iterator[None]:
        start = self._clock()
        hard_deadline = start + max(0.0, float(wait_timeout))
        if deadline_monotonic is not None:
            hard_deadline = min(hard_deadline, deadline_monotonic)
        with self._cond:
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    self._cancelled += 1
                    self._cond.notify_all()
                    raise RequestCancelled("request was cancelled")
                now = self._clock()
                if deadline_monotonic is not None and now >= deadline_monotonic:
                    raise BudgetExceeded("deadline_exceeded", "task deadline exceeded")
                if self.max_requests is not None and self._total >= self.max_requests:
                    raise BudgetExceeded(
                        "request_budget_exhausted",
                        f"request budget exhausted ({self._total}/{self.max_requests})",
                    )
                self._prune(now)
                if (
                    self.max_requests_per_minute is not None
                    and len(self._timestamps) >= self.max_requests_per_minute
                ):
                    wait_for = 0.0
                    if self._timestamps:
                        wait_for = max(0.0, self._timestamps[0] + self.window_seconds - now)
                    remaining = max(0.0, hard_deadline - now)
                    if remaining <= 0:
                        raise BudgetExceeded("rate_limit_timeout", "requests-per-minute limit reached")
                    self._cond.wait(timeout=max(0.005, min(remaining, wait_for or 0.05, 0.25)))
                    continue
                if self.max_concurrency is not None and self._active >= self.max_concurrency:
                    remaining = max(0.0, hard_deadline - now)
                    if remaining <= 0:
                        raise BudgetExceeded("concurrency_limit", "concurrency limit reached")
                    self._cond.wait(timeout=max(0.005, min(remaining, 0.25)))
                    continue
                if now >= hard_deadline:
                    raise BudgetExceeded("deadline_exceeded", "request timed out waiting for an execution slot")
                self._total += 1
                self._timestamps.append(now)
                self._active += 1
                break
        try:
            yield
        finally:
            with self._cond:
                self._active -= 1
                self._cond.notify_all()

    def snapshot(self) -> dict[str, int | None]:
        with self._lock:
            now = self._clock()
            self._prune(now)
            return {
                "used": self._total,
                "max_requests": self.max_requests,
                "active": self._active,
                "max_concurrency": self.max_concurrency,
                "recent_window": len(self._timestamps),
                "max_requests_per_minute": self.max_requests_per_minute,
                "cancelled": self._cancelled,
            }
