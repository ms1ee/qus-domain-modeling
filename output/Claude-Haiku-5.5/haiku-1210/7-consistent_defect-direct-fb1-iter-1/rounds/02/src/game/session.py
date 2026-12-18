"""Common battle-session logic shared by Gomoku and Chinese Chess."""

import time

FLUSH_INTERVAL = 5


class GameSession:
    """Base class: move logging, periodic caching (every 5 moves) and database synchronisation."""

    GAME_TYPE = None

    def __init__(self, player1, player2, db_manager, config_manager=None,
                 input_func=None, output_func=None):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self._input = input_func or input
        self._output = output_func or print
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.move_tokens = []
        self.operation_log = []
        self.finished = False
        self.winner = None

    # ----- helpers -----

    def _say(self, message=""):
        self._output(message)

    def _ask(self, prompt=""):
        return self._input(prompt)

    def _style(self):
        style = getattr(self.config, "board_style", None) if self.config is not None else None
        return style or "standard"

    def _log(self, text):
        self.operation_log.append(f"[{time.strftime('%H:%M:%S')}] {text}")

    def opponent_of(self, player):
        if player.player_id == self.player1.player_id:
            return self.player2
        return self.player1

    # ----- persistence -----

    def start_record(self):
        if self.game_id is not None:
            return
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self._log("对局开始")

    def restore_record(self, game_id, start_time, tokens):
        """Resume an unfinished battle from its cached move list."""
        self.game_id = game_id
        self.start_time = start_time
        self.load_moves(list(tokens))
        self._log(f"从存档恢复对局，已有 {len(self.move_tokens)} 步")

    def _record_move(self, token):
        if self.game_id is None:
            self.start_record()
        self.move_tokens.append(token)
        if len(self.move_tokens) % FLUSH_INTERVAL == 0:
            self.flush()

    def flush(self):
        if self.game_id is None or self.finished:
            return
        self.db.update_game_progress(self.game_id, len(self.move_tokens), " ".join(self.move_tokens))

    def suspend(self):
        """Save progress when leaving an unfinished battle."""
        if not self.finished:
            self.flush()
            self._log("对局暂存")

    def _finish(self, winner):
        if self.game_id is None:
            self.start_record()
        self.finished = True
        self.winner = winner
        self.end_time = int(time.time())
        winner_id = winner.player_id if winner is not None else None
        self.db.finish_game(
            self.game_id,
            winner_id,
            self.end_time,
            len(self.move_tokens),
            " ".join(self.move_tokens),
        )
        self._log("对局结束")

    def load_moves(self, tokens):
        raise NotImplementedError
