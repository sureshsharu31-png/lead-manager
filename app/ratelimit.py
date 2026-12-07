
"""In-memory login rate limiter."""

import time

MAX_FAILURES = 5
WINDOW_SECONDS = 15 * 60
MAX_KEYS = 10_000


class LoginLimiter:

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._failures: dict[tuple, list[float]] = {}

    def _recent(self, key: tuple) -> list[float]:
        cutoff = self._clock() - WINDOW_SECONDS

        recent = [
            t for t in self._failures.get(key, [])
            if t > cutoff
        ]

        if recent:
            self._failures[key] = recent
        else:
            self._failures.pop(key, None)

        return recent

    def blocked(self, key: tuple) -> bool:
        return len(self._recent(key)) >= MAX_FAILURES

    def record_failure(self, key: tuple) -> None:
        if len(self._failures) >= MAX_KEYS:
            self._failures.pop(next(iter(self._failures)))

        self._failures[key] = (
            self._recent(key) + [self._clock()]
        )

    def reset(self, key: tuple) -> None:
        self._failures.pop(key, None)
