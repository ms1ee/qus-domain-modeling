"""Shared battle logic: persistence, caching, logging and replay."""
import time


class BaseGame:
    """Common behaviour of a two-player battle."""

    GAME_TYPE = None
    FLUSH_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.display_style = config_manager.get_display_style() if config_manager else "standard"
        self.moves = []
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.result = None
        self._flushed_count = 0
        self._pending_logs = []

    # ----- persistence -----
    def ensure_record(self):
        if self.game_id is None:
            self.start_time = time.time()
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id,
                self.start_time, display_style=self.display_style,
            )
            self.log("start", "%s vs %s" % (self.player1.name, self.player2.name))

    def log(self, operation_type, details):
        self._pending_logs.append((operation_type, time.time(), details))

    def flush(self):
        """Write cached moves, a recovery snapshot and buffered logs to the database."""
        if self.game_id is None:
            return
        if len(self.moves) != self._flushed_count:
            self.db_manager.cache_battle_progress(self.game_id, len(self.moves), " ".join(self.moves))
            self._flushed_count = len(self.moves)
        for operation_type, timestamp, details in self._pending_logs:
            self.db_manager.log_operation(self.game_id, operation_type, timestamp, details)
        self._pending_logs = []

    def record_move(self, token):
        self.moves.append(token)
        self.log("move", token)
        if len(self.moves) % self.FLUSH_INTERVAL == 0:
            self.flush()

    def finish(self, winner, result):
        self.log("finish", "%s: %s" % (result, winner.name if winner else "draw"))
        self.flush()
        self.finished = True
        self.winner = winner
        self.result = result
        self.db_manager.finish_game(
            self.game_id,
            winner.player_id if winner else None,
            time.time(),
            len(self.moves),
            " ".join(self.moves),
            result=result,
        )

    def suspend(self):
        self.log("suspend", "battle saved on exit")
        self.flush()

    def resume(self, game_id, start_time, tokens):
        """Restore an unfinished battle by replaying its stored moves."""
        self.game_id = game_id
        self.start_time = start_time
        for token in tokens:
            if not self.apply_move_token(token):
                break
            self.moves.append(token)
        self._flushed_count = len(self.moves)

    def _player_of(self, color):
        raise NotImplementedError

    def apply_move_token(self, token):
        raise NotImplementedError
