"""Common battle-session logic shared by Gomoku and Xiangqi:
persistence, undo, forfeit, recovery and the interactive loop."""

import time


class BattleSession:
    """Base class for a two-player battle recorded in the database."""

    GAME_TYPE = None
    PROMPT = "请输入指令: "

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.start_time = None
        self.moves = []
        self.operation_log = []
        self.current_player = player1
        self.finished = False
        self.winner = None
        self.undo_available = False
        self.notice = ""

    # ----- persistence -----
    def _start_record(self):
        self.start_time = int(time.time())
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self._log(f"对局开始: {self.player1.name} vs {self.player2.name}")

    def _log(self, message):
        entry = f"[{time.strftime('%H:%M:%S')}] {message}"
        self.operation_log.append(entry)
        if self.game_id is not None:
            self.db_manager.append_log(self.game_id, entry)

    def _record_move(self, text):
        self.moves.append(text)
        if self.game_id is not None:
            self.db_manager.record_move(self.game_id, len(self.moves) - 1, text)

    def _erase_last_record(self):
        if self.game_id is not None:
            self.db_manager.delete_move(self.game_id, len(self.moves))

    def _finish(self, winner):
        if self.finished:
            return
        self.finished = True
        self.winner = winner
        self.undo_available = False
        if self.game_id is not None:
            winner_id = winner.player_id if winner is not None else None
            self.db_manager.finish_game(
                self.game_id, winner_id, int(time.time()), len(self.moves), ";".join(self.moves)
            )
        if winner is None:
            self._log("对局结束: 平局")
        else:
            self._log(f"对局结束: {winner.name} 获胜")

    def suspend(self):
        """Save progress of an unfinished battle (used on abnormal exit)."""
        if self.game_id is not None and not self.finished:
            self.db_manager.save_progress(self.game_id, len(self.moves))
            self._log("对局中断, 进度已保存")

    def resume(self, game_id, move_texts):
        """Restore an unfinished battle by replaying its recorded moves."""
        record = self.db_manager.get_game(game_id)
        if record is None:
            raise ValueError("battle record not found")
        self.game_id = game_id
        self.start_time = record["start_time"]
        self.moves = []
        for text in move_texts:
            if not self._apply_text(text):
                raise ValueError("invalid move in battle record")
            self.moves.append(text)
        self.undo_available = bool(self.moves)
        self._log("对局恢复")

    # ----- helpers -----
    def _other(self, player):
        return self.player2 if player is self.player1 else self.player1

    def _display_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    def undo(self):
        """Undo only the last move. Returns True on success."""
        if self.finished:
            self.notice = "对局已结束，无法悔棋。"
            return False
        if not self.undo_available or not self.moves:
            self.notice = "只能撤销上一步操作。"
            return False
        text = self.moves[-1]
        self._revert_last()
        self.moves.pop()
        self._erase_last_record()
        self.undo_available = False
        self._log(f"撤销上一步: {text}")
        self.notice = f"已撤销上一步 ({text})。"
        return True

    def forfeit(self, player=None):
        """The given player (default: current player) gives up."""
        if self.finished:
            return
        player = player or self.current_player
        winner = self._other(player)
        self._log(f"{player.name} 认输")
        self._finish(winner)
        self.notice = f"{player.name} 认输，{winner.name} 获胜。"

    def result_text(self):
        if self.winner is None:
            return "对局结束：平局。"
        return f"对局结束：{self.winner.name} 获胜！"

    def handle_common(self, raw):
        """Handle commands shared by all games. Returns True if handled."""
        lowered = raw.lower()
        if lowered in ("undo", "撤销"):
            self.undo()
            return True
        if lowered in ("giveup", "forfeit", "认输"):
            self.forfeit()
            return True
        if lowered in ("help", "帮助", "?"):
            self.notice = self.help_text()
            return True
        return False

    # ----- to be implemented by subclasses -----
    def _apply_text(self, text):
        raise NotImplementedError

    def _revert_last(self):
        raise NotImplementedError

    def render_board(self):
        raise NotImplementedError

    def status_line(self):
        raise NotImplementedError

    def help_text(self):
        raise NotImplementedError

    def handle_command(self, raw):
        raise NotImplementedError

    # ----- interactive loop -----
    def run(self, input_func=input):
        """Run the battle until it ends or the user interrupts. Returns the winner."""
        if self.game_id is None:
            self._start_record()
        try:
            while not self.finished:
                print(self.render_board())
                print(self.status_line())
                if self.notice:
                    print(self.notice)
                    self.notice = ""
                raw = input_func(self.PROMPT).strip()
                self.handle_command(raw)
        except (EOFError, KeyboardInterrupt):
            print("\n对局已暂停，进度已保存，可通过“继续对局”恢复。")
            self.suspend()
            return None
        print(self.render_board())
        if self.notice:
            print(self.notice)
            self.notice = ""
        print(self.result_text())
        return self.winner
