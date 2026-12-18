"""Shared battle lifecycle logic for board games."""
import time


class BaseGame:
    """Common state: players, move tokens, operation log, real-time cache and finishing."""

    GAME_TYPE = None
    AUTO_SAVE_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.status = "ready"
        self.move_tokens = []
        self.operation_log = []
        self.winner = None

    # ---------- state helpers ----------
    @property
    def finished(self):
        return self.status == "finished"

    def current_turn(self):
        """1 = player1 (first mover), 2 = player2."""
        return 1 if len(self.move_tokens) % 2 == 0 else 2

    def current_player(self):
        return self.player1 if self.current_turn() == 1 else self.player2

    def opponent_of(self, player):
        return self.player2 if player.player_id == self.player1.player_id else self.player1

    def side_label(self):
        return "先手" if self.current_turn() == 1 else "后手"

    def display_style(self):
        if self.config_manager is None:
            return "standard"
        return getattr(self.config_manager, "display_style", "standard")

    # ---------- lifecycle ----------
    def start(self, start_time=None):
        self.start_time = start_time if start_time is not None else time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.status = "ongoing"
        self.log_operation("start", f"对局开始: {self.player1.name} vs {self.player2.name}")

    def restore(self, game_id, start_time, tokens):
        """Rebuild an unfinished battle from its stored move sequence (data recovery)."""
        self.game_id = game_id
        self.start_time = start_time
        self.status = "ongoing"
        for index, token in enumerate(tokens, 1):
            if not self._apply_token(token):
                raise ValueError(f"第 {index} 步记录无效: {token}")
        self.log_operation("restore", f"从存档恢复对局，已走 {len(tokens)} 步")

    def record_move(self, token):
        self.move_tokens.append(token)
        if len(self.move_tokens) % self.AUTO_SAVE_INTERVAL == 0:
            self.flush()

    def flush(self):
        """Write the current move sequence to the database cache."""
        if self.game_id is None or self.status != "ongoing":
            return
        self.db.update_game_progress(self.game_id, len(self.move_tokens), " ".join(self.move_tokens))

    def log_operation(self, operation_type, content):
        timestamp = time.time()
        self.operation_log.append((operation_type, content, timestamp))
        if self.game_id is not None:
            self.db.log_operation(self.game_id, operation_type, content, timestamp)

    def finish(self, winner):
        self.winner = winner
        self.end_time = time.time()
        self.status = "finished"
        if self.game_id is not None:
            winner_id = winner.player_id if winner is not None else None
            self.db.finish_game(
                self.game_id, winner_id, self.end_time,
                len(self.move_tokens), " ".join(self.move_tokens),
            )
        result = winner.name if winner is not None else "和棋"
        self.log_operation("finish", f"对局结束: {result}")

    def forfeit(self, player):
        if self.status != "ongoing":
            return False, "对局未在进行中"
        winner = self.opponent_of(player)
        self.log_operation("forfeit", f"{player.name} 认输")
        self.finish(winner)
        return True, f"{player.name} 认输，{winner.name} 获胜"

    # ---------- hooks for subclasses ----------
    def _apply_token(self, token):
        raise NotImplementedError

    def undo(self):
        return False, "该游戏不支持悔棋"

    def get_hint(self):
        return None, "该游戏不支持提示"
