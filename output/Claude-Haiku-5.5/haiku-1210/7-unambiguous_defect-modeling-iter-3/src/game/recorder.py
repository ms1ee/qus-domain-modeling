import time


class MoveCache:
    """Batches move persistence: flush is requested every batch_size moves."""

    def __init__(self, batch_size=5):
        self.batch_size = max(1, int(batch_size))
        self.pending_move_count = 0
        self.last_flush_move_number = 0

    def add_move(self):
        self.pending_move_count += 1
        return self.pending_move_count >= self.batch_size

    def remove_move(self):
        if self.pending_move_count > 0:
            self.pending_move_count -= 1

    def mark_flushed(self, move_number):
        self.pending_move_count = 0
        self.last_flush_move_number = move_number


class BattleRecorder:
    """Writes battle progress, moves and operation logs through DatabaseManager."""

    MOVE_SEPARATOR = ";"

    def __init__(self, db_manager, game_type, player1_id, player2_id, config_manager,
                 game_id=None, moves=None):
        self.db = db_manager
        self.game_type = game_type
        self.player1_id = player1_id
        self.player2_id = player2_id
        self.game_id = game_id
        self.moves = list(moves) if moves else []
        batch = config_manager.get("cache_batch_size", 5) if config_manager else 5
        self.cache = MoveCache(batch)
        self.start_time = time.time()
        self.end_time = None

    @classmethod
    def parse_moves(cls, sequence):
        return [m for m in (sequence or "").split(cls.MOVE_SEPARATOR) if m]

    def start(self):
        if self.game_id is None:
            self.game_id = self.db.create_game_record(
                self.game_type, self.player1_id, self.player2_id, self.start_time
            )
            self.log("start", f"{self.game_type} {self.player1_id} vs {self.player2_id}")
        return self.game_id

    def record_move(self, move):
        self.moves.append(move)
        if self.cache.add_move():
            self.flush()

    def remove_last_move(self):
        if not self.moves:
            return None
        move = self.moves.pop()
        self.cache.remove_move()
        self.flush()
        return move

    def flush(self):
        if self.game_id is None:
            return
        self.db.update_game_progress(
            self.game_id, len(self.moves), self.MOVE_SEPARATOR.join(self.moves)
        )
        self.cache.mark_flushed(len(self.moves))

    def log(self, operation, detail=""):
        if self.game_id is None:
            return
        self.db.add_operation_log(self.game_id, operation, time.time(), detail)

    def finish(self, winner_id):
        self.end_time = time.time()
        self.db.finish_game(
            self.game_id,
            winner_id,
            self.end_time,
            len(self.moves),
            self.MOVE_SEPARATOR.join(self.moves),
        )
        self.cache.mark_flushed(len(self.moves))
