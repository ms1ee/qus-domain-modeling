"""Battle move cache: buffers moves and flushes them to the database every N moves."""
import time


class BattleCache:
    def __init__(self, db_manager, game_id, flush_interval=5, next_move_number=1):
        self.db = db_manager
        self.game_id = game_id
        self.flush_interval = max(1, int(flush_interval))
        self.next_move_number = next_move_number
        self._buffer = []
        self.last_flush_time = time.time()

    @property
    def buffered_move_count(self):
        return len(self._buffer)

    def add_move(self, move_number, coordinate, timestamp=None):
        self._buffer.append((move_number, coordinate, timestamp or time.time()))
        self.next_move_number = move_number + 1
        if len(self._buffer) >= self.flush_interval:
            self.flush()

    def flush(self):
        if not self._buffer:
            return 0
        count = len(self._buffer)
        self.db.append_moves(self.game_id, self._buffer)
        self._buffer = []
        self.last_flush_time = time.time()
        return count

    def remove_last(self, move_number):
        """Remove the most recent move from the buffer, or from the database if already flushed."""
        if self._buffer and self._buffer[-1][0] == move_number:
            self._buffer.pop()
            self.next_move_number = move_number
            return True
        self.next_move_number = move_number
        return self.db.delete_move(self.game_id, move_number)
