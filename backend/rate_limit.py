import time
from collections import defaultdict, deque


class RateLimiter:
    """Allow at most `limit` calls per key in any `window_seconds` period.

    State is kept in memory, which suits the single-process local app.
    """

    def __init__(self, limit: int, window_seconds: float):
        self.limit = limit
        self.window_seconds = window_seconds
        self._calls: defaultdict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> float:
        """Record a call and return 0, or return the seconds to wait when the
        key has used up its calls for the current window."""
        now = time.monotonic()
        calls = self._calls[key]
        while calls and calls[0] <= now - self.window_seconds:
            calls.popleft()
        if len(calls) >= self.limit:
            return calls[0] + self.window_seconds - now
        calls.append(now)
        return 0.0
