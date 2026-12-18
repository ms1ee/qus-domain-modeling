"""Shared battle lifecycle: record creation, 5-move log cache, recovery, finish."""
import time


class BaseGame:
    game_type = ""
    FLUSH_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.winner = None
        self.finished = False
        self.result_reason = ""
        self.operation_log = []
        self._pending = []

    # ----- hooks for subclasses -----------------------------------------
    def _current_player(self):
        raise NotImplementedError

    def move_tokens(self):
        raise NotImplementedError

    def replay(self, entries):
        raise NotImplementedError

    # ----- shared helpers -----------------------------------------------
    def read_input(self, prompt):
        try:
            return input(prompt)
        except EOFError:
            return "save"

    def _log_operation(self, text):
        self.operation_log.append("[%s] %s" % (time.strftime("%H:%M:%S"), text))

    def _record_action(self, action, payload=""):
        self._pending.append((action, payload))
        if len(self._pending) >= self.FLUSH_INTERVAL:
            self.flush()

    def start_record(self):
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            self.game_type, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.config.set_unfinished_game(self.game_id, self.game_type)

    def attach_existing(self, game_id):
        """Resume a stored battle by replaying its logged actions."""
        record = self.db.get_game(game_id)
        if record is None:
            raise ValueError("battle %s not found" % game_id)
        self.game_id = game_id
        self.start_time = record["start_time"]
        self.replay(self.db.get_game_logs(game_id))
        self._pending = []
        self._log_operation("恢复对局 %d" % game_id)

    def flush(self):
        if self.game_id is None:
            return
        if self._pending:
            self.db.append_game_logs(self.game_id, self._pending)
            self._pending = []
        tokens = self.move_tokens()
        self.db.save_progress(self.game_id, len(tokens), " ".join(tokens))

    def finish(self, winner, reason):
        if self.finished:
            return
        self.finished = True
        self.winner = winner
        self.end_time = int(time.time())
        self.result_reason = reason
        if winner is not None:
            self._log_operation("对局结束：%s，胜者 %s" % (reason, winner.name))
        else:
            self._log_operation("对局结束：%s" % reason)
        if self.game_id is not None:
            self.flush()
            tokens = self.move_tokens()
            self.db.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                self.end_time,
                len(tokens),
                " ".join(tokens),
            )
            self.config.clear_unfinished_game()
