"""Buffers move records and flushes them to the database every few moves."""

DEFAULT_FLUSH_INTERVAL = 5


class MoveCache:
    def __init__(self, db_manager, game_id, flush_interval=DEFAULT_FLUSH_INTERVAL):
        self.db_manager = db_manager
        self.game_id = game_id
        self.flush_interval = flush_interval
        self._pending = []

    @property
    def pending_moves(self):
        return len(self._pending)

    def add(self, move_number, coordinate, timestamp):
        self._pending.append((move_number, coordinate, timestamp))
        if len(self._pending) >= self.flush_interval:
            self.flush()

    def flush(self):
        if not self._pending:
            return 0
        count = len(self._pending)
        self.db_manager.add_moves(self.game_id, self._pending)
        self._pending = []
        return count

    def remove_last(self, move_number):
        """Remove the most recent move (used by undo). Returns True if it was pending."""
        if self._pending and self._pending[-1][0] == move_number:
            self._pending.pop()
            return True
        self.db_manager.delete_move(self.game_id, move_number)
        return False
