"""Battle move recorder with a write-through cache (flushes every few moves)."""

import time


class BattleRecorder:
    DEFAULT_CACHE_SIZE = 5

    def __init__(self, db_manager, game_id, moves=None, cache_size=DEFAULT_CACHE_SIZE):
        self.db = db_manager
        self.game_id = game_id
        self.moves = list(moves or [])
        self.cache_size = max(1, int(cache_size))
        self._flushed_count = len(self.moves)
        self.last_flush_time = None

    @property
    def pending_count(self):
        return len(self.moves) - self._flushed_count

    def record_move(self, notation):
        self.moves.append(notation)
        if self.pending_count >= self.cache_size:
            self.flush()

    def undo_last(self):
        if not self.moves:
            return None
        removed = self.moves.pop()
        self._flushed_count = min(self._flushed_count, len(self.moves))
        self.flush()
        return removed

    def flush(self):
        self.db.update_game_progress(self.game_id, len(self.moves), ";".join(self.moves))
        self._flushed_count = len(self.moves)
        self.last_flush_time = time.time()
