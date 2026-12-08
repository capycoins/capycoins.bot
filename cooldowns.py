import time


class UserCooldown:
    """Tiny per-user cooldown that works for both text and slash commands."""

    def __init__(self, seconds: float):
        self.seconds = seconds
        self._last: dict[int, float] = {}

    def hit(self, user_id: int) -> float:
        """Returns 0 and starts the cooldown, or the number of seconds still left."""
        now = time.monotonic()
        left = self._last.get(user_id, -1e9) + self.seconds - now
        if left > 0:
            return left
        self._last[user_id] = now
        return 0.0