"""Battle session: database record lifecycle, real-time move cache and operation logging."""
import time

FLUSH_INTERVAL = 5


class MoveCache:
    """Buffers moves and flushes them to storage every `flush_interval` moves."""

    def __init__(self, flush_interval=FLUSH_INTERVAL, flush_callback=None):
        self.flush_interval = flush_interval
        self.pending_move_count = 0
        self.last_flush_time = None
        self._flush_callback = flush_callback

    def record_move(self):
        self.pending_move_count += 1
        if self.pending_move_count >= self.flush_interval:
            self.flush()

    def flush(self):
        if self._flush_callback is not None:
            self._flush_callback()
        self.pending_move_count = 0
        self.last_flush_time = time.time()


class BattleSession:
    """Coordinates the battle record in the database for one game."""

    def __init__(self, game_type, player1, player2, db_manager):
        self.game_type = game_type
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.game_id = None
        self.start_time = None
        self.moves = []
        self.cache = MoveCache(FLUSH_INTERVAL, self._persist_progress)

    @property
    def is_started(self):
        return self.game_id is not None

    def start(self):
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            self.game_type, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.log_operation("start", f"{self.player1.name} vs {self.player2.name}")
        return self.game_id

    def restore(self, game_id, start_time, moves):
        self.game_id = game_id
        self.start_time = start_time
        self.moves = list(moves)

    def add_move(self, token):
        self.moves.append(token)
        self.cache.record_move()

    def undo_last_move(self):
        if not self.moves:
            return None
        token = self.moves.pop()
        self.cache.flush()
        return token

    def log_operation(self, operation_type, detail=""):
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, operation_type, detail)

    def flush(self):
        if self.game_id is not None:
            self.cache.flush()

    def _persist_progress(self):
        if self.game_id is None:
            return
        self.db.update_game_progress(self.game_id, len(self.moves), " ".join(self.moves))

    def finish(self, winner_id):
        if self.game_id is None:
            return
        end_time = int(time.time())
        self.db.finish_game(self.game_id, winner_id, end_time,
                            len(self.moves), " ".join(self.moves))
        self.cache.last_flush_time = time.time()
        self.cache.pending_move_count = 0
