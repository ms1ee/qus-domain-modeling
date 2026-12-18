"""Batched move cache used for real-time battle logging and crash recovery."""

import time


class BattleCache:
    """Buffers moves and flushes them to the database every `batch_size` moves."""

    def __init__(self, db_manager, game_id, batch_size=5):
        self.db = db_manager
        self.game_id = game_id
        self.batch_size = batch_size
        self.pending = []
        self.last_flushed_move_index = 0
        self.flushed_at = None

    def add(self, move):
        self.pending.append(move)
        if len(self.pending) >= self.batch_size:
            self.flush()

    def discard_last(self, move_index):
        """Remove the newest move if it has not been flushed yet. Returns True on success."""
        if self.pending and self.pending[-1]["move_index"] == move_index:
            self.pending.pop()
            return True
        return False

    def flush(self):
        if not self.pending:
            return 0
        count = len(self.pending)
        self.db.save_moves(self.game_id, self.pending)
        self.last_flushed_move_index = self.pending[-1]["move_index"]
        self.flushed_at = time.time()
        self.pending = []
        return count
