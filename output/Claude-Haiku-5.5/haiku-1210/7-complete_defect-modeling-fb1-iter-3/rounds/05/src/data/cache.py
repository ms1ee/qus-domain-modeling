"""Move-log cache that buffers battle progress and flushes it every few moves."""

import time


class BattleLogCache:
    """Counts buffered moves and tells the caller when a flush to storage is due."""

    def __init__(self, flush_interval=5):
        if flush_interval < 1:
            raise ValueError("flush_interval must be at least 1")
        self.flush_interval = flush_interval
        self.buffered_move_count = 0
        self.last_flush_time = None

    def register_move(self):
        """Record that one more move has been buffered."""
        self.buffered_move_count += 1

    def should_flush(self):
        """Return True when enough moves are buffered to write them out."""
        return self.buffered_move_count >= self.flush_interval

    def mark_flushed(self):
        """Reset the buffer after the moves have been written to storage."""
        self.buffered_move_count = 0
        self.last_flush_time = time.time()
