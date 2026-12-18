"""Common battle logic: turns, move history, undo, forfeit, persistence and logging."""
import time


class BaseGame:
    GAME_TYPE = "base"
    CACHE_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.turn = 0  # 0 -> player1 to move, 1 -> player2 to move
        self.history = []  # list of (move_text, undo_info)
        self.messages = []  # operation log
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.result_reason = ""
        self._undo_available = False

    @property
    def current_player(self):
        return self.player1 if self.turn == 0 else self.player2

    def _other(self, player):
        return self.player2 if player is self.player1 else self.player1

    def log(self, message):
        self.messages.append(message)

    def start(self):
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
            )
        self.log("对局开始")
        return self.game_id

    def resume(self, game_id, start_time, move_texts):
        """Restore an unfinished battle from its stored move sequence."""
        self.game_id = game_id
        self.start_time = start_time
        for text in move_texts:
            ok, msg = self.play_text(text)
            if not ok:
                return False, f"恢复走法 {text} 失败：{msg}"
        self.log("对局已恢复")
        return True, "对局已恢复"

    def move_sequence(self):
        return " ".join(text for text, _ in self.history)

    def save_progress(self):
        if self.game_id is None or self.finished:
            return
        self.db_manager.update_game_progress(self.game_id, len(self.history), self.move_sequence())

    def suspend(self):
        """Persist the current state so the battle can be continued later."""
        self.save_progress()
        self.log("对局已暂存")

    def play_text(self, text):
        if self.finished:
            return False, "对局已结束"
        parsed = self._parse_move(text)
        if parsed is None:
            return False, "走法格式错误，请重新输入"
        return self._apply_parsed(parsed)

    def _record_move(self, text, undo_info):
        self.history.append((text, undo_info))
        self.turn = 1 - self.turn
        self._undo_available = True
        self.log(f"走法 {text}")
        if len(self.history) % self.CACHE_INTERVAL == 0:
            self.save_progress()

    def undo_last_move(self):
        if self.finished:
            return False, "对局已结束，无法悔棋"
        if not self._undo_available or not self.history:
            return False, "只能撤销最后一步，当前无可撤销的走法"
        text, undo_info = self.history.pop()
        self._revert_move(undo_info)
        self.turn = 1 - self.turn
        self._undo_available = False
        self.log(f"悔棋 {text}")
        self.save_progress()
        return True, f"已撤销上一步 {text}"

    def forfeit(self):
        if self.finished:
            return False, "对局已结束"
        loser = self.current_player
        winner = self._other(loser)
        self.log(f"{loser.name} 认输")
        self.finish(winner, "认输")
        return True, f"{loser.name} 认输，{winner.name} 获胜"

    def finish(self, winner, reason):
        if self.finished:
            return
        self.finished = True
        self.winner = winner
        self.result_reason = reason
        winner_id = winner.player_id if winner is not None else None
        if self.game_id is not None:
            self.db_manager.finish_game(
                self.game_id, winner_id, int(time.time()), len(self.history), self.move_sequence()
            )
        self.log(f"对局结束：{reason}")

    def result_text(self):
        if not self.finished:
            return "对局未结束"
        if self.winner is None:
            return f"对局结束：{self.result_reason}"
        return f"对局结束：{self.winner.name} 获胜（{self.result_reason}）"

    # ----- hooks for subclasses -----
    def side_name(self):
        raise NotImplementedError

    def render(self, style=None):
        raise NotImplementedError

    def _parse_move(self, text):
        raise NotImplementedError

    def _apply_parsed(self, parsed):
        raise NotImplementedError

    def _revert_move(self, undo_info):
        raise NotImplementedError
