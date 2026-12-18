"""Common battle state handling shared by all board games.

Covers move bookkeeping, the 5-move operation cache, persistence hooks, forfeit and finishing.
"""
import time

CACHE_INTERVAL = 5


class BaseGame:
    GAME_TYPE = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.moves = []
        self.current_side = 1
        self.winner_side = None
        self.finished = False
        self.operation_log = []
        self._pending_logs = []
        self._pending_move_count = 0

    # ----- helpers -----
    def get_player(self, side):
        return self.player1 if side == 1 else self.player2

    def current_player(self):
        return self.get_player(self.current_side)

    def display_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.display_style

    def _switch_side(self):
        self.current_side = 3 - self.current_side

    def _log(self, operation, content):
        entry = (time.time(), operation, content)
        self.operation_log.append(entry)
        self._pending_logs.append(entry)

    # ----- lifecycle -----
    def start(self):
        """Create the database record and begin the battle."""
        if self.game_id is not None:
            raise RuntimeError("game has already been started")
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self._log("start", f"{self.player1.name} vs {self.player2.name}")
        self.flush()

    def resume(self, game_id, start_time, move_tokens):
        """Restore an unfinished game by replaying its stored moves."""
        if self.game_id is not None:
            raise RuntimeError("game has already been started")
        self.game_id = game_id
        self.start_time = start_time
        for token in move_tokens:
            if not self.replay_token(token):
                raise ValueError(f"无法回放着法：{token}")
        self._log("resume", f"从第 {len(self.moves)} 手继续对局")
        self.flush()

    def _record_move(self, token):
        self.moves.append(token)
        self._log("move", f"{len(self.moves)}:{token}")
        self._pending_move_count += 1
        if self._pending_move_count >= CACHE_INTERVAL:
            self.flush()

    def flush(self):
        """Write cached moves, logs and a snapshot to the database."""
        if self.game_id is None or self.finished:
            return
        sequence = " ".join(self.moves)
        logs = list(self._pending_logs)
        self.db_manager.save_progress(self.game_id, len(self.moves), sequence, logs, time.time())
        self._pending_logs = []
        self._pending_move_count = 0

    def _finish(self, winner_side, reason):
        self.end_time = time.time()
        self.winner_side = winner_side
        self.finished = True
        self._log("finish", reason)
        winner_id = self.get_player(winner_side).player_id if winner_side else None
        self.db_manager.finish_game(
            self.game_id, winner_id, self.end_time, len(self.moves), " ".join(self.moves)
        )
        self.db_manager.append_logs(self.game_id, self._pending_logs)
        self._pending_logs = []
        self._pending_move_count = 0

    def forfeit(self, side=None):
        """The given side (default: side to move) resigns."""
        if self.finished:
            return False, "对局已结束。"
        side = self.current_side if side is None else side
        winner = 3 - side
        loser_name = self.get_player(side).name
        self._finish(winner, f"{loser_name} 认输")
        return True, f"{loser_name} 认输，{self.get_player(winner).name} 获胜。"

    # ----- to be implemented by subclasses -----
    def play(self, text):
        raise NotImplementedError

    def replay_token(self, token):
        raise NotImplementedError

    def render(self):
        raise NotImplementedError

    def side_description(self, side):
        raise NotImplementedError
