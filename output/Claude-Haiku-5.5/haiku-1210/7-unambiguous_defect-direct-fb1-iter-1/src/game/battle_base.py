"""Shared framework for battle modules: persistence, move caching, operation log and input loop."""

import time

QUIT_WORDS = {"quit", "q", "exit", "暂停", "退出"}
FORFEIT_WORDS = {"forfeit", "resign", "认输"}
UNDO_WORDS = {"undo", "悔棋", "撤销"}
HELP_WORDS = {"help", "帮助", "?"}
TIP_WORDS = {"tip", "提示"}
DEFAULT_CACHE_INTERVAL = 5
DEFAULT_SPACING = 2


class BattleBase:
    """Common state and behaviour for a two-player battle."""

    game_type = None
    GAME_NAME = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.finished = False
        self.winner = None
        self.result = None
        self.move_tokens = []
        self.operation_log = []

    # ------------------------------------------------------------------ #
    # Configuration helpers
    # ------------------------------------------------------------------ #
    def cache_interval(self):
        value = getattr(self.config_manager, "cache_interval", None)
        if isinstance(value, int) and not isinstance(value, bool) and value > 0:
            return value
        return DEFAULT_CACHE_INTERVAL

    def board_spacing(self):
        value = getattr(self.config_manager, "board_spacing", None)
        if isinstance(value, int) and value > 0:
            return value
        return DEFAULT_SPACING

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def start(self):
        """Create the game record in the database (only once)."""
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db_manager.create_game_record(
                self.game_type, self.player1.player_id, self.player2.player_id, self.start_time)
        return self.game_id

    def flush(self):
        """Cache the move sequence of the unfinished game to the database."""
        if self.game_id is None or self.finished:
            return
        self.db_manager.save_progress(self.game_id, " ".join(self.move_tokens), int(time.time()))

    def log_operation(self, action, detail=""):
        timestamp = int(time.time())
        self.operation_log.append((timestamp, action, detail))
        if self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, action, detail, timestamp)

    def _finish(self, winner, result):
        self.finished = True
        self.winner = winner
        self.result = result
        self.end_time = int(time.time())
        if self.game_id is not None:
            winner_id = winner.player_id if winner is not None else None
            self.db_manager.finish_game(self.game_id, winner_id, self.end_time,
                                        len(self.move_tokens), " ".join(self.move_tokens),
                                        result=result)

    # ------------------------------------------------------------------ #
    # Game flow
    # ------------------------------------------------------------------ #
    def current_player(self):
        raise NotImplementedError

    def _apply_token(self, token):
        """Apply a move token to the board. Returns 'invalid', 'continue', 'win' or 'draw'."""
        raise NotImplementedError

    def play_token(self, token):
        """Apply a move, record it, and handle caching and game end."""
        mover = self.current_player()
        status = self._apply_token(token)
        if status == "invalid":
            return status
        self.move_tokens.append(token)
        if status in ("win", "draw"):
            self._finish(mover if status == "win" else None, status)
            return status
        if len(self.move_tokens) % self.cache_interval() == 0:
            self.flush()
        return status

    def restore(self, record):
        """Rebuild an unfinished game from its database record by replaying moves."""
        self.game_id = record["game_id"]
        self.start_time = record["start_time"]
        raw = record["move_sequence"] or ""
        for token in raw.split():
            mover = self.current_player()
            status = self._apply_token(token)
            if status == "invalid":
                raise ValueError(f"第 {len(self.move_tokens) + 1} 步 '{token}' 无效")
            self.move_tokens.append(token)
            if status in ("win", "draw"):
                self._finish(mover if status == "win" else None, status)
                return

    def forfeit(self, player):
        if self.finished:
            return
        winner = self.player2 if player.player_id == self.player1.player_id else self.player1
        self.log_operation("forfeit", f"{player.name} 认输")
        self._finish(winner, "forfeit")

    def _result_text(self):
        if self.result == "draw":
            return "对局结束：和棋。"
        if self.winner is None:
            return "对局结束。"
        if self.result == "forfeit":
            return f"对局结束：{self.winner.name} 获胜（对方认输）。"
        return f"对局结束：恭喜 {self.winner.name} 获胜！"

    def render_board(self):
        raise NotImplementedError

    def prompt(self):
        raise NotImplementedError

    def handle_input(self, text):
        raise NotImplementedError

    def run(self):
        """Interactive loop. Returns True when the game has finished."""
        self.start()
        print(f"\n对局开始：{self.player1.name} vs {self.player2.name}（{self.GAME_NAME}）")
        try:
            while not self.finished:
                print(self.render_board())
                try:
                    text = input(self.prompt())
                except EOFError:
                    print()
                    break
                if self.handle_input(text.strip()) == "quit":
                    print("对局已暂停，进度已保存，可在主菜单中选择“继续对局”恢复。")
                    break
        except KeyboardInterrupt:
            print("\n检测到异常中断，已保存当前对局进度。")
        finally:
            if not self.finished:
                self.flush()
        if self.finished:
            print(self.render_board())
            print(self._result_text())
        return self.finished
