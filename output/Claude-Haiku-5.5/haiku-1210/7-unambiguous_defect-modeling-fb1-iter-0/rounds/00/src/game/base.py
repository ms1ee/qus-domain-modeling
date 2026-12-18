"""Shared battle flow for board games: moves, undo, forfeit, persistence and the console loop."""
import time

CMD_UNDO = ("undo", "悔棋")
CMD_FORFEIT = ("forfeit", "认输")
CMD_SAVE = ("save", "保存退出")
CMD_HELP = ("help", "帮助")


class BattleGame:
    """Base class. Subclasses implement board-specific hooks.

    Subclass hooks:
      _create_board() -> board
      _try_move(text) -> (ok, message, outcome)   outcome: None to continue, or winning Player
      _revert_last()  -> restores board/state for the last move (notations handled here)
      _render_board() -> str
      current_player() -> Player
    """

    GAME_TYPE = ""
    GAME_NAME = ""
    MOVE_HINT = ""
    FLUSH_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config_manager = config_manager
        self.board = self._create_board()
        self.notations = []
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.undo_available = False
        self.last_flushed_count = 0
        self.operation_logs = []

    # ----- hooks -----
    def _create_board(self):
        raise NotImplementedError

    def _try_move(self, text):
        raise NotImplementedError

    def _revert_last(self):
        raise NotImplementedError

    def _render_board(self):
        raise NotImplementedError

    def current_player(self):
        raise NotImplementedError

    def _extra_command(self, command):
        return None

    def _turn_text(self):
        return f"当前轮到：{self.current_player().name}"

    def _help_text(self):
        return (f"可用命令：悔棋/undo（仅可撤销上一步）、认输/forfeit、"
                f"保存退出/save、帮助/help。走法格式：{self.MOVE_HINT}")

    def _result_text(self):
        if self.winner is not None:
            return f"对局结束，胜者：{self.winner.name}"
        return "对局结束。"

    def _display_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    # ----- lifecycle -----
    def start_new(self):
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time)
        self._log("start", f"{self.GAME_NAME}对局开始：{self.player1.name} vs {self.player2.name}")
        return self.game_id

    def resume(self, game_id, notations, start_time=None):
        """Restore an unfinished battle by replaying its recorded moves (no duplicate records)."""
        self.game_id = game_id
        self.start_time = start_time if start_time is not None else time.time()
        for text in notations:
            if self.finished:
                break
            ok, message, outcome = self._try_move(text)
            if not ok:
                raise ValueError(f"非法走法 {text}: {message}")
            self.notations.append(text) if False else None
            if outcome is not None:
                self._finish(outcome)
        self.undo_available = False
        self.last_flushed_count = len(self.notations)
        self._log("resume", "恢复未完成对局")
        return self.game_id

    def make_move(self, text):
        if self.finished:
            return False, "对局已结束。"
        if self.game_id is None:
            self.start_new()
        ok, message, outcome = self._try_move(text)
        if not ok:
            return False, message
        self.undo_available = True
        self._log("move", message)
        if outcome is not None:
            self._finish(outcome)
        else:
            self._flush()
        return True, message

    def undo(self):
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self.undo_available or not self.notations:
            return False, "只能撤销上一步棋。"
        self._revert_last()
        self.notations.pop()
        self.undo_available = False
        self._log("undo", "撤销上一步")
        self._flush(force=True)
        return True, "已撤销上一步。"

    def forfeit(self, player):
        if self.finished:
            return False, "对局已结束。"
        if player.player_id == self.player1.player_id:
            winner = self.player2
        else:
            winner = self.player1
        self._log("forfeit", f"{player.name} 认输")
        self._finish(winner)
        return True, f"{player.name} 认输，{winner.name} 获胜。"

    def _finish(self, winner):
        self.finished = True
        self.winner = winner
        if self.game_id is not None:
            self.db.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                time.time(),
                len(self.notations),
                ",".join(self.notations),
            )
        self.last_flushed_count = len(self.notations)
        self._log("finish", self._result_text())

    def _flush(self, force=False):
        """Cache-style persistence: write to the database every FLUSH_INTERVAL moves."""
        if self.game_id is None or self.finished:
            return
        pending = len(self.notations) - self.last_flushed_count
        if force or pending >= self.FLUSH_INTERVAL or pending < 0:
            self.db.update_battle_progress(self.game_id, len(self.notations), ",".join(self.notations))
            self.last_flushed_count = len(self.notations)

    def _log(self, operation_type, detail):
        timestamp = time.time()
        self.operation_logs.append((operation_type, timestamp, detail))
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, operation_type, detail, timestamp)

    # ----- console loop -----
    def run(self, input_func=input, output_func=print):
        """Run the interactive loop. Returns "finished" or "suspended"."""
        if self.game_id is None:
            self.start_new()
        output_func(f"=== {self.GAME_NAME} | {self.player1.name} vs {self.player2.name} ===")
        while True:
            output_func(self._render_board())
            if self.finished:
                output_func(self._result_text())
                return "finished"
            player = self.current_player()
            output_func(self._turn_text())
            try:
                raw = input_func(f"{player.name} 请输入走法（{self.MOVE_HINT}）或命令: ")
            except (EOFError, KeyboardInterrupt):
                self._flush(force=True)
                output_func("对局已自动保存，可稍后通过【继续对局】恢复。")
                return "suspended"
            command = raw.strip()
            lowered = command.lower()
            if not command:
                output_func("输入不能为空，请重新输入。")
                continue
            if lowered in CMD_UNDO:
                _, message = self.undo()
            elif lowered in CMD_FORFEIT:
                _, message = self.forfeit(player)
            elif lowered in CMD_SAVE:
                self._flush(force=True)
                output_func("对局已保存，返回主菜单。")
                return "suspended"
            elif lowered in CMD_HELP:
                message = self._help_text()
            else:
                extra = self._extra_command(lowered)
                if extra is not None:
                    message = extra
                else:
                    _, message = self.make_move(command)
            output_func(message)
