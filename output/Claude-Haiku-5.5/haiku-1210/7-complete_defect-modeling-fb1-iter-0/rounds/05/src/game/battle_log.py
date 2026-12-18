"""Battle logging with a move cache flushed every few moves."""
import time


class BattleLog:
    """Caches moves and flushes them to the database every `cache_interval` moves."""

    def __init__(self, db_manager, game_id, cache_interval=5):
        self.db_manager = db_manager
        self.game_id = game_id
        self.cache_interval = cache_interval
        self.pending = []  # list of (move_no, notation, timestamp)

    def record_move(self, move_no, notation):
        self.pending.append((move_no, notation, time.time()))
        if len(self.pending) >= self.cache_interval:
            self.flush()

    def flush(self):
        if self.pending:
            self.db_manager.save_moves(self.game_id, self.pending)
            self.pending = []

    def undo_last(self, move_no):
        """Removes the move `move_no` from the cache or from the database."""
        if self.pending and self.pending[-1][0] == move_no:
            self.pending.pop()
        else:
            self.db_manager.delete_moves_from(self.game_id, move_no)

    def log_operation(self, operation_type, details=""):
        self.db_manager.add_operation_log(self.game_id, operation_type, time.time(), details)
