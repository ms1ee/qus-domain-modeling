"""Real-time move cache: flushes pending moves to the database every few moves."""
import time


class MoveCache:
    """Buffers move progress and writes it to the database every flush_interval moves."""

    DEFAULT_FLUSH_INTERVAL = 5

    def __init__(self, db_manager, game_id, flush_interval=DEFAULT_FLUSH_INTERVAL):
        self.db_manager = db_manager
        self.game_id = game_id
        self.flush_interval = flush_interval
        self.pending_move_count = 0
        self.last_flush_time = None

    def record_move(self, total_moves, move_sequence):
        """Register one new move; flushes automatically when the interval is reached."""
        self.pending_move_count += 1
        if self.pending_move_count >= self.flush_interval:
            self.flush(total_moves, move_sequence)
            return True
        return False

    def has_pending(self):
        return self.pending_move_count > 0

    def flush(self, total_moves, move_sequence):
        self.db_manager.save_progress(self.game_id, total_moves, move_sequence)
        self.pending_move_count = 0
        self.last_flush_time = time.time()
