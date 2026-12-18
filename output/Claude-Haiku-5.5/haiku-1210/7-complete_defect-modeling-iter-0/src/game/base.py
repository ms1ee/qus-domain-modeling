"""Shared battle flow used by all board games."""
import time

HELP_TEXT = (
    "命令说明:\n"
    "  走法输入: 直接输入坐标，例如五子棋 H8，象棋 b2e2\n"
    "  u  撤销上一步    t  提示(象棋)    f  认输\n"
    "  s  暂停并保存对局    h  显示帮助"
)


class BaseGame:
    """Common state machine: moves, undo, resign, caching and the interactive loop."""

    GAME_TYPE = ""
    GAME_NAME = ""
    SIDE_NAMES = ("先手", "后手")
    FLUSH_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.moves = []
        self.current_index = 0  # 0: player1 to move, 1: player2 to move
        self.finished = False
        self.winner = None
        self.can_undo = False

    # ----- helpers -----
    @property
    def current_player(self):
        return self.player1 if self.current_index == 0 else self.player2

    def _style(self):
        if self.config is None:
            return "standard"
        return self.config.get_display_style()

    def _log(self, operation, description):
        if self.game_id is not None and self.db is not None:
            self.db.add_operation_log(self.game_id, operation, description, time.time())

    # ----- hooks for subclasses -----
    def reset_board(self):
        raise NotImplementedError

    def validate_input(self, text):
        """Return (token, None) for a legal move or (None, error_message)."""
        raise NotImplementedError

    def apply_token(self, token, mover_index):
        raise NotImplementedError

    def render_board(self):
        raise NotImplementedError

    def is_win_after_move(self):
        """Called after the last move was applied and before turn switch."""
        return False

    def warnings_after_move(self):
        return []

    def get_tip(self):
        return "该游戏不提供提示功能。"

    # ----- lifecycle -----
    def start(self):
        if self.game_id is None and self.db is not None:
            self.start_time = time.time()
            self.game_id = self.db.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
            )
            self._log("start", f"开始对局 {self.player1.name} vs {self.player2.name}")
        return self.game_id

    def resume(self, record):
        """Rebuild the battle from a stored record (data recovery)."""
        self.game_id = record["game_id"]
        self.start_time = record["start_time"]
        self.moves = []
        self.current_index = 0
        self.finished = False
        self.winner = None
        self.reset_board()
        for raw in (record.get("move_sequence") or "").split():
            token, error = self.validate_input(raw)
            if token is None:
                raise ValueError(f"存档走法无效 {raw}: {error}")
            self.apply_token(token, self.current_index)
            self.moves.append(token)
            self.current_index ^= 1
        self.can_undo = False
        self._log("resume", f"恢复对局，已恢复 {len(self.moves)} 手")

    def make_move(self, text):
        """Try to play a move. Returns (ok, token_or_error)."""
        if self.finished:
            return False, "对局已结束"
        if self.game_id is None:
            self.start()
        token, error = self.validate_input(text)
        if token is None:
            return False, error
        mover = self.current_index
        self.apply_token(token, mover)
        self.moves.append(token)
        game_over = self.is_win_after_move()
        self.current_index ^= 1
        self.can_undo = True
        self._log("move", f"{self.SIDE_NAMES[mover]} 走子 {token}")
        if len(self.moves) % self.FLUSH_INTERVAL == 0:
            self.save_progress()
        if game_over:
            self._finish(mover)
        return True, token

    def undo(self):
        """Undo only the last move."""
        if self.finished:
            return False, "对局已结束，无法撤销"
        if not self.can_undo or not self.moves:
            return False, "只能撤销上一步走法"
        removed = self.moves.pop()
        self.current_index ^= 1
        self.reset_board()
        for index, token in enumerate(self.moves):
            self.apply_token(token, index % 2)
        self.can_undo = False
        self.save_progress()
        self._log("undo", f"撤销走法 {removed}")
        return True, f"已撤销走法 {removed}"

    def save_progress(self):
        if self.game_id is None or self.db is None:
            return
        self.db.save_cache(self.game_id, len(self.moves), " ".join(self.moves), time.time())

    def suspend(self):
        self.save_progress()
        self._log("suspend", f"暂停对局，已保存 {len(self.moves)} 手")

    def resign(self):
        if self.finished:
            return
        self._log("resign", f"{self.current_player.name} 认输")
        self._finish(self.current_index ^ 1)

    def _finish(self, winner_index):
        self.finished = True
        if winner_index is None:
            self.winner = None
        else:
            self.winner = self.player1 if winner_index == 0 else self.player2
        if self.game_id is not None and self.db is not None:
            self.db.finish_game(
                self.game_id,
                self.winner.player_id if self.winner else None,
                time.time(),
                len(self.moves),
                " ".join(self.moves),
            )
            self._log("finish", f"对局结束，胜者: {self.winner.name if self.winner else '无'}")

    def _result_text(self):
        if self.winner is not None:
            return f"对局结束！胜者: {self.winner.name}"
        return "对局结束（和棋或无胜者）"

    # ----- interactive loop -----
    def run(self, input_func=input, output_func=print):
        """Run the interactive battle. Returns 'finished' or 'suspended'."""
        self.start()
        output_func(f"=== {self.GAME_NAME} 对局: {self.player1.name}(先手) vs "
                    f"{self.player2.name}(后手) ===")
        while not self.finished:
            output_func(self.render_board())
            output_func(f"第 {len(self.moves) + 1} 手 | 轮到: {self.current_player.name} "
                        f"({self.SIDE_NAMES[self.current_index]})")
            try:
                raw = input_func("请输入走法或命令 (h帮助): ")
            except (EOFError, KeyboardInterrupt):
                raw = "s"
            cmd = (raw or "").strip()
            low = cmd.lower()
            if not low:
                continue
            if low == "h":
                output_func(HELP_TEXT)
                continue
            if low == "s":
                self.suspend()
                output_func("对局已暂停并保存，可通过“继续对局”恢复。")
                return "suspended"
            if low == "u":
                _, message = self.undo()
                output_func(message)
                continue
            if low == "t":
                output_func(self.get_tip())
                continue
            if low == "f":
                name = self.current_player.name
                self.resign()
                output_func(f"{name} 认输。")
                continue
            ok, info = self.make_move(cmd)
            if not ok:
                output_func(f"输入错误: {info}")
                continue
            output_func(f"已落子: {info}")
            for warning in self.warnings_after_move():
                output_func(warning)
        output_func(self.render_board())
        output_func(self._result_text())
        return "finished"
