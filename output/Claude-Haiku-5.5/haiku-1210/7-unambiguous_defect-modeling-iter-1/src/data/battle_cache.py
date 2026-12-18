"""Buffered write-back cache that flushes battle progress every few moves."""
import time


class BattleCache:
    """Buffers move progress and flushes it to the database every N moves.

    A forced flush is used on undo, pause, and game end so no state is lost.
    """

    FLUSH_INTERVAL = 5

    def __init__(self, db_manager, game_id, flush_interval=FLUSH_INTERVAL):
        self.db_manager = db_manager
        self.game_id = game_id
        self.cache_id = f"cache-{game_id}"
        self.flush_interval = flush_interval
        self.buffered_move_count = 0
        self.last_flush_time = None
        self._flushed_count = 0
        self._flushed_sequence = ""
        self._pending_count = 0
        self._pending_sequence = ""

    def mark_flushed(self, move_count, move_sequence):
        """Record that the database already holds the given state."""
        self._flushed_count = move_count
        self._flushed_sequence = move_sequence
        self._pending_count = move_count
        self._pending_sequence = move_sequence
        self.buffered_move_count = 0
        self.last_flush_time = time.time()

    def update(self, total_moves, move_sequence, force=False):
        """Register the latest state. Returns True if a flush happened."""
        self._pending_count = total_moves
        self._pending_sequence = move_sequence
        self.buffered_move_count = abs(total_moves - self._flushed_count)
        if force or self.buffered_move_count >= self.flush_interval:
            return self.flush()
        return False

    def flush(self):
        if (
            self.last_flush_time is not None
            and self._pending_count == self._flushed_count
            and self._pending_sequence == self._flushed_sequence
        ):
            return False
        self.db_manager.update_game_progress(
            self.game_id, self._pending_count, self._pending_sequence
        )
        self._flushed_count = self._pending_count
        self._flushed_sequence = self._pending_sequence
        self.buffered_move_count = 0
        self.last_flush_time = time.time()
        return True

    def has_unflushed(self):
        return self.buffered_move_count > 0
