"""Battle write-buffer used to cache progress every N moves."""


class BattleCache:
    """Counts moves since the last flush and signals when a flush is due."""

    def __init__(self, buffer_size=5):
        try:
            size = int(buffer_size)
        except (TypeError, ValueError):
            size = 5
        self.buffer_size = max(1, size)
        self._pending = 0

    @property
    def pending_moves(self):
        return self._pending

    def add_move(self):
        """Register one move. Returns True when the buffer is full and must be flushed."""
        self._pending += 1
        return self._pending >= self.buffer_size

    def flush(self):
        self._pending = 0
