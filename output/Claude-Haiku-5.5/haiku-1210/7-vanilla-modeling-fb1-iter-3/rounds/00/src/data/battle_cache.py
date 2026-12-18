"""Battle cache: buffers progress and flushes it to the database every 5 moves."""

import time

FLUSH_INTERVAL = 5


class BattleCache:
    """Accumulates moves and writes them to storage every ``flush_interval`` moves."""

    def __init__(self, db_manager, game_id, flush_interval=FLUSH_INTERVAL):
        self.db_manager = db_manager
        self.game_id = game_id
        self.flush_interval = flush_interval
        self.cached_move_count = 0
        self.last_flush_time = None

    def add_move(self, moves):
        """Register one new move; flush when the interval is reached."""
        self.cached_move_count += 1
        if self.cached_move_count >= self.flush_interval:
            return self.flush(moves)
        return False

    def flush(self, moves):
        """Write the full move list immediately (used on undo, suspend and finish)."""
        if self.db_manager is None or self.game_id is None:
            return False
        self.db_manager.save_progress(self.game_id, list(moves))
        self.cached_move_count = 0
        self.last_flush_time = time.time()
        return True
