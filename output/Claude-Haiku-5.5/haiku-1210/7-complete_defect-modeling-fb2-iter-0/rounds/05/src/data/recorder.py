"""Battle move recorder with a 5-move write cache and undo support."""
import time


class BattleRecorder:
    """Buffers moves in memory and flushes them to the database every FLUSH_INTERVAL moves."""

    FLUSH_INTERVAL = 5

    def __init__(self, db_manager, game_id, initial_moves=0):
        self.db = db_manager
        self.game_id = game_id
        self.total_moves = initial_moves
        self.pending = []

    @property
    def flushed_moves(self):
        return self.total_moves - len(self.pending)

    def record_move(self, move_number, player_id, coordinate):
        self.pending.append((move_number, player_id, coordinate))
        self.total_moves = move_number
        if len(self.pending) >= self.FLUSH_INTERVAL:
            self.flush()

    def undo_last(self):
        """Removes the most recent move from the cache or from the database."""
        if self.total_moves <= 0:
            return False
        if self.pending:
            self.pending.pop()
        elif not self.db.delete_move(self.game_id, self.total_moves):
            return False
        self.total_moves -= 1
        return True

    def flush(self):
        if not self.pending:
            return
        self.db.save_moves(self.game_id, self.pending)
        self.pending = []
        self.db.update_battle_cache(self.game_id, 0, time.time())

    def finish(self):
        self.flush()
