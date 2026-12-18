"""Shared battle flow (turn handling, caching, persistence, commands) for all board games."""

import time


class BaseGame:
    """Common behaviour of a two-player battle.

    Constructing a game does not start it and does not read input.
    run() starts (or resumes) the battle and processes commands until it ends
    or the player suspends it.
    """

    GAME_TYPE = ""
    CACHE_INTERVAL = 5
    HELP_TEXT = ("操作说明: 输入走法落子 | u 撤销上一手 | f 认输 | "
                 "t 提示 | s 保存并返回菜单 | h 帮助")
    RESULT_TEXT = {
        "five_in_a_row": "五连获胜",
        "checkmate": "将死获胜",
        "stalemate": "困毙获胜",
        "forfeit": "对方认输",
        "draw": "和棋",
    }

    def __init__(self, player1, player2, db_manager, config_manager=None, game_id=None):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = game_id
        self.turn_player = player1
        self.notations = []
        self.start_time = None
        self.started = False
        self.finished = False
        self.suspended = False
        self.winner = None
        self.result = None
        self.input_func = input
        self.output_func = print
        self._unsaved = 0
        self._can_undo = False

    # ----- helpers -----
    def opponent_of(self, player):
        return self.player2 if player is self.player1 else self.player1

    def _switch_turn(self):
        self.turn_player = self.opponent_of(self.turn_player)

    def display_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    def prompt(self):
        return f"[{self.turn_player.name}] 请输入: "

    def _ensure_started(self):
        if self.started:
            return
        self.started = True
        if self.game_id is None:
            self.start_time = time.time()
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time)
            self._log("START", f"{self.player1.name} vs {self.player2.name}")
        else:
            self._log("RESUME", "恢复对局")

    def _log(self, operation_type, details=""):
        if self.game_id is None:
            return
        self.db_manager.log_operation(self.game_id, operation_type, details)

    def _save_progress(self):
        if self.game_id is None:
            return
        self.db_manager.update_game_progress(
            self.game_id, len(self.notations), " ".join(self.notations))
        self._unsaved = 0

    def _record_move(self, notation):
        """Append a move; the move list is flushed to the database every CACHE_INTERVAL moves."""
        self._ensure_started()
        self.notations.append(notation)
        self._can_undo = True
        self._unsaved += 1
        if self._unsaved >= self.CACHE_INTERVAL:
            self._save_progress()

    def _finish(self, winner, result):
        if self.finished:
            return
        self.finished = True
        self.winner = winner
        self.result = result
        if self.game_id is not None:
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner else None,
                time.time(),
                len(self.notations),
                " ".join(self.notations),
                result=result,
            )
            self._unsaved = 0
        self._log("FINISH", f"result={result}, winner={winner.name if winner else '平局'}")

    def result_message(self):
        if self.winner is None:
            return "对局结束：平局。"
        reason = self.RESULT_TEXT.get(self.result, "")
        return f"对局结束：{self.winner.name} 获胜（{reason}）。"

    # ----- commands -----
    def undo(self):
        """Undo only the last move, and only once in a row."""
        if self.finished:
            return
        if not self.notations or not self._can_undo:
            self.output_func("只能撤销刚刚下的一手，且不能连续撤销。")
            return
        if not self._undo_last():
            self.output_func("当前无法撤销。")
            return
        removed = self.notations.pop()
        self._can_undo = False
        self._save_progress()
        self._log("UNDO", f"撤销 {removed}")
        self.output_func(f"已撤销上一手 {removed}。")

    def forfeit(self):
        if self.finished:
            return
        answer = self.input_func("确认认输？(y/n): ").strip().lower()
        if answer not in ("y", "yes", "是"):
            self.output_func("已取消认输。")
            return
        loser = self.turn_player
        self._log("FORFEIT", f"{loser.name} 认输")
        self._finish(self.opponent_of(loser), "forfeit")

    def suspend(self):
        if self.finished:
            return
        self._save_progress()
        self._log("SUSPEND", "保存并返回菜单")
        self.suspended = True

    def tip(self):
        self.output_func("本游戏暂不提供提示功能。")

    def handle_input(self, text):
        text = (text or "").strip()
        lowered = text.lower()
        if not lowered:
            return
        if lowered in ("q", "s", "quit", "exit", "save"):
            self.suspend()
        elif lowered == "u":
            self.undo()
        elif lowered == "f":
            self.forfeit()
        elif lowered == "h":
            self.output_func(self.HELP_TEXT)
        elif lowered == "t":
            self.tip()
        else:
            self._handle_move_input(text)

    def load_notations(self, notations):
        """Restore an unfinished battle by replaying its saved moves."""
        for notation in notations:
            if self.finished or not self._replay_move(notation):
                return False
        self._save_progress()
        return True

    def run(self):
        """Start or resume the battle. Returns 'finished' or 'suspended'."""
        self._ensure_started()
        self.output_func(self.HELP_TEXT)
        while not self.finished and not self.suspended:
            self.output_func(self.render())
            try:
                text = self.input_func(self.prompt())
            except (EOFError, KeyboardInterrupt):
                self.output_func("")
                text = "s"
            self.handle_input(text)
        if self.finished:
            self.output_func(self.render())
            self.output_func(self.result_message())
            return "finished"
        self.output_func("对局已保存，可在『继续对局』中恢复。")
        return "suspended"

    # ----- hooks for subclasses -----
    def render(self):
        raise NotImplementedError

    def _handle_move_input(self, text):
        raise NotImplementedError

    def _undo_last(self):
        raise NotImplementedError

    def _replay_move(self, notation):
        raise NotImplementedError
