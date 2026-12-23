"""Deterministic clock abstraction for scheduling and lease expiry."""


class Clock:
    def __init__(self, start: float = 0.0) -> None:
        self._now = float(start)

    def now(self) -> float:
        return self._now

    def advance(self, seconds: float) -> float:
        if seconds < 0:
            raise ValueError("cannot move clock backwards")
        self._now += float(seconds)
        return self._now
