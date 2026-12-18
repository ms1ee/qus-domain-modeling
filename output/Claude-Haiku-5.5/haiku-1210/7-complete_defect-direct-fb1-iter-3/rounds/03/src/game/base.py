"""Shared battle flow used by every board game (turn handling, undo, forfeit, run loop)."""
import time

from game.recorder import BattleRecorder


class BaseGame:
    GAME_TYPE = ""
    TITLE = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.recorder = BattleRecorder(db_manager, config_manager,
                                       self.GAME_TYPE, player1, player2)
        self.started = False
        self.finished = False
        self.winner = None
        self.result_type = None
        self.operation_log = []
        self._last_move_undoable = False

    # ---- hooks implemented by subclasses -----------------------------------
    def current_player(self):
        raise NotImplementedError

    def render(self):
        raise NotImplementedError

    def _apply_move_text(self, text, record):
        raise NotImplementedError

    def _undo_board_state(self):
        raise NotImplementedError

    def _help_text(self):
        return ""

    def tip(self):
        return "该棋种暂不提供提示。"

    # ---- common helpers ----------------------------------------------------
    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.board_style

    def opponent_of(self, player):
        return self.player2 if player is self.player1 else self.player1

    def _log(self, text):
        self.operation_log.append(f"[{time.strftime('%H:%M:%S')}] {text}")

    def start(self, game_id=None, start_time=None):
        if self.started:
            return
        self.recorder.start(game_id=game_id, start_time=start_time)
        self.started = True
        self._log("对局开始")

    def make_move(self, text):
        if self.finished:
            return False, "对局已结束"
        if not self.started:
            self.start()
        return self._apply_move_text(text, record=True)

    def replay(self, moves):
        """Silently re-apply previously recorded moves when resuming a battle."""
        if not self.started:
            self.start()
        self.recorder.load_moves(moves)
        for text in moves:
            ok, msg = self._apply_move_text(text, record=False)
            if not ok:
                return False, f"恢复失败: {msg}"
        return True, "对局已恢复"

    def undo(self):
        if self.finished:
            return False, "对局已结束，无法悔棋"
        if not self._last_move_undoable or not self.recorder.moves:
            return False, "只能悔棋上一步"
        if not self._undo_board_state():
            return False, "没有可悔的棋"
        self.recorder.undo_last()
        self._last_move_undoable = False
        self._log("悔棋")
        return True, "已悔棋到上一步"

    def forfeit(self, player=None):
        if self.finished:
            return False, "对局已结束"
        loser = player or self.current_player()
        winner = self.opponent_of(loser)
        self._log(f"{loser.name} 认输")
        self._finish(winner, "forfeit")
        return True, f"{loser.name} 认输，{winner.name} 获胜！"

    def _finish(self, winner, result_type):
        self.finished = True
        self.winner = winner
        self.result_type = result_type
        self.recorder.finish(winner.player_id if winner else None, result_type)
        self._log(f"对局结束，胜者: {winner.name if winner else '无'} ({result_type})")

    def run(self):
        """Interactive command loop. Returns 'finished' or 'suspended'."""
        if not self.started:
            self.start()
        print(f"===== {self.TITLE}: {self.player1.name} (先手) vs {self.player2.name} =====")
        while not self.finished:
            print(self.render())
            print(f"当前行棋: {self.current_player().name}")
            print(self._help_text())
            try:
                text = input("> ").strip()
            except EOFError:
                text = "quit"
            lowered = text.lower()
            if lowered in ("quit", "q", "save", "保存退出"):
                self.recorder.flush()
                self.recorder.save_state()
                print("对局已保存，可在主菜单选择\"继续对局\"恢复。")
                return "suspended"
            if lowered in ("undo", "悔棋"):
                _, msg = self.undo()
            elif lowered in ("forfeit", "认输"):
                _, msg = self.forfeit()
            elif lowered in ("tip", "提示"):
                print(self.tip())
                continue
            elif lowered in ("help", "帮助", ""):
                if not lowered:
                    print("请输入走子内容或命令。")
                continue
            else:
                _, msg = self.make_move(text)
            print(msg)
        print(self.render())
        print(f"对局结束，胜者: {self.winner.name if self.winner else '无'}")
        return "finished"
