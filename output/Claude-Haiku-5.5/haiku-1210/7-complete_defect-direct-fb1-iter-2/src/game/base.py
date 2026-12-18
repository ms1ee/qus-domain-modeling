"""Common battle lifecycle shared by every board game module."""
import time


class BaseGame:
    """Handles turns, move caching, persistence, undo, forfeit and the interactive loop.

    Subclasses implement: render, _apply_move_text, _restore_snapshot, _check_outcome,
    side_name, help_text and optionally _extra_command.
    """

    GAME_TYPE = None
    TITLE = ""
    FLUSH_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        if player1 is None or player2 is None:
            raise ValueError("两名玩家都必须指定")
        if player1.player_id == player2.player_id:
            raise ValueError("两名玩家不能相同")
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.current_player = player1
        self.move_history = []
        self.pending_moves = []
        self.operation_log = []
        self.finished = False
        self.winner = None
        self.result_reason = ""
        self.suspend_requested = False
        self._undo_snapshot = None

    # ------------------------------------------------------------------ utilities
    def other(self, player):
        if player.player_id == self.player1.player_id:
            return self.player2
        return self.player1

    def _style(self):
        return self.config.get_board_style() if self.config is not None else "standard"

    def _save_state(self):
        if self.config is None:
            return
        if self.finished:
            self.config.clear_unfinished_game()
        else:
            self.config.save_unfinished_game(self.to_state())

    def to_state(self):
        return {
            "game_type": self.GAME_TYPE,
            "game_id": self.game_id,
            "player1_id": self.player1.player_id,
            "player2_id": self.player2.player_id,
            "start_time": self.start_time,
            "moves": list(self.move_history),
        }

    # ------------------------------------------------------------------ lifecycle
    def start(self):
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
            )
        self._save_state()

    def restore(self, state):
        """Rebuild the board by replaying saved moves; raises ValueError if a move is invalid."""
        self.game_id = state.get("game_id")
        self.start_time = state.get("start_time")
        self.move_history = []
        self.pending_moves = []
        self.current_player = self.player1
        for text in state.get("moves", []):
            ok, _msg, canon = self._apply_move_text(text)
            if not ok:
                raise ValueError(f"暂存走法无效: {text}")
            self.move_history.append(canon)
            self.current_player = self.other(self.current_player)
        if self.game_id is not None:
            self.db.replace_move_logs(self.game_id, self.move_history)
        self._save_state()

    def flush(self):
        """Write cached moves to the database."""
        if self.game_id is None or not self.pending_moves:
            return
        start_no = len(self.move_history) - len(self.pending_moves)
        self.db.save_move_logs(self.game_id, start_no, self.pending_moves)
        self.pending_moves = []

    def suspend(self):
        self.flush()
        self._save_state()

    def log_operation(self, text):
        self.operation_log.append(text)
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, text, int(time.time()))

    def _record_move(self, text):
        self.move_history.append(text)
        self.pending_moves.append(text)
        if len(self.pending_moves) >= self.FLUSH_INTERVAL:
            self.flush()
        self._save_state()

    def finish(self, winner, reason):
        if self.finished:
            return
        self.flush()
        end_time = int(time.time())
        winner_id = winner.player_id if winner is not None else None
        if self.game_id is not None:
            self.db.finish_game(self.game_id, winner_id, end_time,
                                len(self.move_history), " ".join(self.move_history))
        self.finished = True
        self.winner = winner
        self.result_reason = reason
        if self.config is not None:
            self.config.clear_unfinished_game()
        self.log_operation(f"对局结束: {reason}")

    def forfeit(self, player):
        if self.finished:
            return
        self.log_operation(f"{player.name} 认输")
        self.finish(self.other(player), "认输")

    def undo(self):
        if not self.move_history:
            return "没有可悔的棋。"
        if self._undo_snapshot is None:
            return "只能悔最后一步。"
        self.move_history.pop()
        self._restore_snapshot()
        self._undo_snapshot = None
        self.current_player = self.other(self.current_player)
        self.pending_moves = []
        if self.game_id is not None:
            self.db.replace_move_logs(self.game_id, self.move_history)
        self.log_operation(f"{self.current_player.name} 悔棋")
        self._save_state()
        return "已悔棋。"

    def submit(self, text):
        """Validate and apply a move typed by the current player. Returns a message."""
        if self.finished:
            return "对局已结束。"
        mover = self.current_player
        ok, msg, canon = self._apply_move_text(text)
        if not ok:
            return msg
        self._record_move(canon)
        outcome = self._check_outcome(mover)
        if outcome is None:
            self.current_player = self.other(mover)
            self._save_state()
            return msg or "落子成功。"
        winner, reason = outcome
        self.finish(winner, reason)
        return f"对局结束：{reason}"

    def handle_input(self, line):
        """Process one line of user input. Returns a message string (possibly empty)."""
        cmd = line.strip().lower()
        if not cmd:
            return "输入不能为空，请重新输入。"
        if cmd in ("help", "h", "帮助"):
            return self.help_text()
        if cmd in ("quit", "exit", "menu", "返回", "退出"):
            self.suspend_requested = True
            return ""
        if cmd in ("undo", "悔棋"):
            return self.undo()
        if cmd in ("forfeit", "resign", "认输"):
            self.forfeit(self.current_player)
            return ""
        extra = self._extra_command(cmd)
        if extra is not None:
            return extra
        return self.submit(line.strip())

    def _result_text(self):
        if self.winner is None:
            return f"对局结束：平局（{self.result_reason}）"
        return f"对局结束：{self.winner.name} 获胜（{self.result_reason}）"

    def run(self, input_func=input, output_func=print):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start()
        else:
            self._save_state()
        notice = ""
        try:
            while not self.finished and not self.suspend_requested:
                self.render(output_func)
                if notice:
                    output_func(notice)
                    notice = ""
                output_func(f"轮到 {self.current_player.name}（{self.side_name(self.current_player)}）"
                            f"行动，输入 help 查看指令。")
                line = input_func("> ")
                notice = self.handle_input(line)
        except (KeyboardInterrupt, EOFError):
            output_func("\n对局被中断，已自动暂存，可通过“继续对局”恢复。")
            self.suspend()
            return "suspended"

        if self.finished:
            self.render(output_func)
            output_func(self._result_text())
            return "finished"
        self.suspend()
        return "suspended"

    # ------------------------------------------------------------------ hooks
    def render(self, output):
        raise NotImplementedError

    def side_name(self, player):
        raise NotImplementedError

    def help_text(self):
        raise NotImplementedError

    def _apply_move_text(self, text):
        """Return (ok, message, canonical_move_text). Must update the board on success."""
        raise NotImplementedError

    def _restore_snapshot(self):
        """Revert the board to the state before the last move using self._undo_snapshot."""
        raise NotImplementedError

    def _check_outcome(self, mover):
        """Return None to continue, or (winner_player_or_None, reason)."""
        raise NotImplementedError

    def _extra_command(self, cmd):
        return None
