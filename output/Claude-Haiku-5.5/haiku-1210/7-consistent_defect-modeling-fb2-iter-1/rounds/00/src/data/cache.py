"""In-memory cache that batches move records before writing them to the database."""


class BattleLogCache:
    """Buffers move records and flushes them every ``batch_size`` moves."""

    def __init__(self, db_manager, game_id, batch_size=5):
        self.db_manager = db_manager
        self.game_id = game_id
        self.batch_size = max(1, int(batch_size))
        self.pending = []  # list of (seq, move_text, timestamp)
        self.last_flushed_move_number = 0

    def add(self, seq, move_text, timestamp):
        self.pending.append((seq, move_text, timestamp))
        if len(self.pending) >= self.batch_size:
            self.flush()

    def discard(self, seq):
        """Drop the newest pending entry if it has not been flushed yet."""
        if self.pending and self.pending[-1][0] == seq:
            self.pending.pop()
            return True
        return False

    def flush(self):
        if not self.pending:
            return 0
        count = len(self.pending)
        self.db_manager.append_moves(self.game_id, self.pending)
        self.last_flushed_move_number = self.pending[-1][0]
        self.pending = []
        return count
