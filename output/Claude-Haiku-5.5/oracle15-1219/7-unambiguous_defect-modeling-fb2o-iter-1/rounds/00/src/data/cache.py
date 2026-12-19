"""Battle cache: buffers progress and flushes to the database every N moves."""

import time

DEFAULT_CACHE_INTERVAL = 5


class BattleCache:
    """Real-time battle logging cache.

    Moves are counted in memory; every `cache_interval` moves the current
    progress is written to the database so an abnormal exit can be recovered.
    """

    def __init__(self, db_manager, game_id, cache_interval=DEFAULT_CACHE_INTERVAL):
        if cache_interval < 1:
            raise ValueError("cache_interval must be at least 1")
        self.db_manager = db_manager
        self.game_id = game_id
        self.cache_interval = cache_interval
        self.pending_move_count = 0
        self.last_flush_time = None

    def record_move(self, total_moves, move_sequence):
        """Register one new move. Returns True if a flush happened."""
        self.pending_move_count += 1
        if self.pending_move_count >= self.cache_interval:
            self.flush(total_moves, move_sequence)
            return True
        return False

    def flush(self, total_moves, move_sequence):
        """Immediately write the cached progress to the database."""
        if self.game_id is None or self.db_manager is None:
            return
        self.db_manager.update_progress(self.game_id, total_moves, move_sequence)
        self.pending_move_count = 0
        self.last_flush_time = time.time()
