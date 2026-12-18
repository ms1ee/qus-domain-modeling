"""Shared battle state handling for all board games: moves, undo, forfeit and persistence."""
import time

CACHE_FLUSH_INTERVAL = 5
DRAW = "draw"


class BaseBattle:
    """Common battle flow. Subclasses implement the board rules via hook methods.

    Hooks:
      normalize_move(text) -> canonical token or None
      _apply_token(token) -> (ok, message)      validates and applies a move to the board
      _revert_token(token)                       reverts the last applied move
      _check_outcome(token) -> None | winner index (0/1) | DRAW
      render() -> str
    """

    GAME_TYPE = None

    def __init__(self, player1, player2, db_manager, config_manager):
        if player1 is None or player2 is None:
            raise ValueError("两名玩家都必须指定")
        if player1.player_id == player2.player_id:
            raise ValueError("两名玩家必须不同")
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.move_tokens = []
        self.current_index = 0
        self.last_mover = None
        self.undo_available = False
        self.pending_moves = 0
        self.last_flush_time = None
        self.operation_log = []
        self.finished = False
        self.winner = None
        self.result = None

    @property
    def players(self):
        return (self.player1, self.player2)

    def current_player(self):
        return self.players[self.current_index]

    def board_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    # ----- lifecycle -----------------------------------------------------
    def start(self):
        """Create the battle record in the database and mark it as the unfinished battle."""
        if self.game_id is not None:
            raise RuntimeError("对局已经开始")
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        if self.config_manager is not None:
            self.config_manager.set_unfinished_game_id(self.game_id)
        self.log_operation("START", "对局开始")
        self._flush()

    def restore(self, game_id, move_tokens, start_time=None):
        """Rebuild an unfinished battle by replaying its stored moves."""
        if self.game_id is not None:
            raise RuntimeError("对局已经开始")
        self.game_id = game_id
        self.start_time = start_time if start_time is not None else time.time()
        self.move_tokens = []
        self.current_index = 0
        self.last_mover = None
        for token in move_tokens:
            ok, message = self._apply_token(token)
            if not ok:
                raise ValueError(f"无法恢复第 {len(self.move_tokens) + 1} 手: {message}")
            self.move_tokens.append(token)
            self.last_mover = self.current_index
            self.current_index = 1 - self.current_index
        self.undo_available = bool(self.move_tokens)
        self.pending_moves = 0
        if self.config_manager is not None:
            self.config_manager.set_unfinished_game_id(self.game_id)
        self.log_operation("RESTORE", f"从数据库恢复对局，共 {len(self.move_tokens)} 手")

    def save_progress(self):
        """Flush the cached moves to the database (used when leaving a battle)."""
        self._flush()
        return True

    # ----- player actions ------------------------------------------------
    def submit_move(self, text):
        """Try to play a move given as user text. Returns (ok, message)."""
        if self.finished:
            return False, "对局已经结束。"
        if self.game_id is None:
            return False, "对局尚未开始。"
        token = self.normalize_move(text)
        if token is None:
            return False, "输入格式错误，请重新输入走法。"
        ok, message = self._apply_token(token)
        if not ok:
            return False, message
        self._commit_move(token, self.current_index)
        outcome = self._check_outcome(token)
        if outcome == DRAW:
            self._finish(None)
        elif outcome is not None:
            self._finish(outcome)
        return True, message

    def undo_last_move(self):
        """Undo only the last move. Returns (ok, message)."""
        if self.finished:
            return False, "对局已经结束，无法撤销。"
        if not self.undo_available or not self.move_tokens:
            return False, "只能撤销上一步操作。"
        token = self.move_tokens.pop()
        self._revert_token(token)
        self.current_index = self.last_mover
        self.last_mover = (1 - self.current_index) if self.move_tokens else None
        self.undo_available = False
        self.pending_moves += 1
        self.log_operation("UNDO", f"撤销走法 {token}")
        self._flush()
        return True, f"已撤销上一步 {token}。"

    def forfeit(self, player_index):
        """The player at player_index resigns. Returns (ok, message)."""
        if self.finished:
            return False, "对局已经结束。"
        if player_index not in (0, 1):
            return False, "无效的玩家编号。"
        loser = self.players[player_index]
        winner_index = 1 - player_index
        self.log_operation("FORFEIT", f"{loser.name} 认输")
        self._finish(winner_index)
        return True, f"{loser.name} 认输，{self.players[winner_index].name} 获胜。"

    # ----- internals -----------------------------------------------------
    def sequence_text(self):
        return " ".join(self.move_tokens)

    def log_operation(self, operation_type, description):
        timestamp = time.time()
        if self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, operation_type, description, timestamp)
        self.operation_log.append((operation_type, description, timestamp))

    def _commit_move(self, token, mover_index):
        self.move_tokens.append(token)
        self.last_mover = mover_index
        self.current_index = 1 - mover_index
        self.undo_available = True
        self.pending_moves += 1
        if self.pending_moves >= CACHE_FLUSH_INTERVAL:
            self._flush()

    def _flush(self):
        if self.game_id is None:
            return
        self.db_manager.update_game_progress(self.game_id, len(self.move_tokens), self.sequence_text())
        self.pending_moves = 0
        self.last_flush_time = time.time()

    def _finish(self, winner_index):
        self.finished = True
        self.end_time = time.time()
        if winner_index is None:
            self.winner = None
            self.result = DRAW
        else:
            self.winner = self.players[winner_index]
            self.result = "win"
        winner_id = self.winner.player_id if self.winner else None
        self.db_manager.finish_game(
            self.game_id, winner_id, self.end_time, len(self.move_tokens), self.sequence_text()
        )
        self.pending_moves = 0
        self.log_operation("FINISH", "对局结束" if self.winner is None
                           else f"{self.winner.name} 获胜")
        if self.config_manager is not None and self.config_manager.get_unfinished_game_id() == self.game_id:
            self.config_manager.set_unfinished_game_id(None)

    # ----- hooks for subclasses ------------------------------------------
    def normalize_move(self, text):
        raise NotImplementedError

    def _apply_token(self, token):
        raise NotImplementedError

    def _revert_token(self, token):
        raise NotImplementedError

    def _check_outcome(self, token):
        raise NotImplementedError

    def render(self):
        raise NotImplementedError
