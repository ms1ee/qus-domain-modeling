"""Shared persistence, recovery and logging logic for board games."""
import time


def read_line(prompt):
    """Read a line from the console; returns None on end of input."""
    try:
        return input(prompt)
    except EOFError:
        return None


class BaseBoardGame:
    game_type = ""
    SAVE_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager=None):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.start_time = None
        self.moves = []
        self.finished = False
        self.winner = None
        self.operation_log = []
        self._unsaved_moves = 0

    def _board_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def _log(self, message):
        self.operation_log.append(f"[{time.strftime('%H:%M:%S')}] {message}")
        if self.game_id is not None and self.db_manager is not None:
            self.db_manager.add_operation_log(self.game_id, message)

    def _ensure_record(self):
        if self.game_id is not None or self.db_manager is None:
            return
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            self.game_type, self.player1.player_id, self.player2.player_id,
            int(self.start_time))
        self._log(f"新对局开始：{self.player1.name} vs {self.player2.name}")

    def _record_move(self, move_text):
        self.moves.append(move_text)
        self._unsaved_moves += 1
        if self._unsaved_moves >= self.SAVE_INTERVAL:
            self.flush(force=True)

    def _remove_last_move(self):
        if self.moves:
            self.moves.pop()
        self.flush(force=True)

    def flush(self, force=False):
        """Persist cached moves to the database (called every few moves and on exit)."""
        if self.finished or self.game_id is None or self.db_manager is None:
            return
        if not force and self._unsaved_moves == 0:
            return
        self.db_manager.save_progress(self.game_id, self.moves, len(self.moves))
        self._unsaved_moves = 0

    def _finish(self, winner):
        if self.finished:
            return
        self.finished = True
        self.winner = winner
        if self.game_id is not None and self.db_manager is not None:
            winner_id = winner.player_id if winner is not None else None
            self.db_manager.finish_game(self.game_id, winner_id, int(time.time()),
                                        len(self.moves), self.moves)
        self._log(f"对局结束，胜者：{winner.name if winner is not None else '和棋'}")

    def _execute_move(self, move_text):
        raise NotImplementedError

    def restore(self, game_id, move_texts):
        """Resume an unfinished game by replaying its stored moves."""
        self.game_id = game_id
        self.moves = []
        for text in move_texts:
            if not self._execute_move(text):
                raise ValueError(f"对局记录异常，无法恢复走法：{text}")
            self.moves.append(text)
        self._unsaved_moves = 0
