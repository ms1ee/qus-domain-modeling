"""Buffers battle moves and flushes them to the database every few moves."""
import datetime
import time


class MoveCache:
    DEFAULT_FLUSH_INTERVAL = 5

    def __init__(self, db_manager, game_id, flush_interval=DEFAULT_FLUSH_INTERVAL):
        self.db_manager = db_manager
        self.game_id = game_id
        self.flush_interval = flush_interval
        self._buffer = []
        self.last_flush_time = None

    @property
    def buffered_move_count(self):
        return len(self._buffer)

    def add_move(self, move_no, coordinate, color):
        self._buffer.append((move_no, coordinate, color, int(time.time())))
        if len(self._buffer) >= self.flush_interval:
            return self.flush()
        return 0

    def flush(self):
        if not self._buffer:
            return 0
        count = len(self._buffer)
        self.db_manager.add_moves(self.game_id, self._buffer)
        self._buffer = []
        self.last_flush_time = datetime.datetime.now()
        return count

    def undo_last(self):
        """Removes the most recent move, from the buffer or from the database."""
        if self._buffer:
            self._buffer.pop()
            return True
        return self.db_manager.delete_last_move(self.game_id)
