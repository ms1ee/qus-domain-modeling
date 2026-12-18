"""Shared battle flow: turn loop, command handling, move bookkeeping, persistence and recovery."""

import time

HELP_TEXT = (
    "可用命令:\n"
    "  走法输入        按棋类规则输入坐标, 例如五子棋 H8, 象棋 b2e2 或 b2-e2\n"
    "  undo / 悔棋     悔掉最后一步棋 (只能悔最后一步, 且每步只能悔一次)\n"
    "  forfeit / 认输  认输并结束对局\n"
    "  tip / 提示      给出极小化极大算法的走法提示\n"
    "  save / 保存退出 保存对局并返回主菜单, 之后可通过“继续对局”恢复\n"
    "  help / 帮助     显示本帮助"
)


class MoveError(Exception):
    """Raised when a move is illegal or malformed. Carries a Chinese message for the player."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class BaseGame:
    """Common battle loop. Subclasses implement board-specific rules."""

    GAME_TYPE = ""
    GAME_NAME = ""
    SIDE_LABELS = {1: "先手", 2: "后手"}
    FLUSH_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager=None,
                 input_func=None, output_func=None):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self._input = input_func if input_func is not None else input
        self._output = output_func if output_func is not None else print
        self.board = None
        self.game_id = None
        self.start_time = None
        self.moves = []              # list of (move_number, notation, timestamp)
        self._undo_stack = []        # list of (side, undo_data)
        self.current_side = 1
        self.undo_allowed = False
        self.finished = False
        self.paused = False
        self.winner = None
        self.result = None
        self._cached_count = 0

    # ----- helpers -----------------------------------------------------
    def _say(self, text):
        self._output(text)

    def _player_of(self, side):
        return self.player1 if side == 1 else self.player2

    @staticmethod
    def _other(side):
        return 2 if side == 1 else 1

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    def _log(self, operation, description):
        if self.game_id is not None:
            self.db_manager.log_operation(self.game_id, operation, description, time.time())

    # ----- lifecycle ---------------------------------------------------
    def start(self):
        if self.game_id is not None:
            return
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE,
            self.player1.player_id,
            self.player2.player_id,
            self.start_time,
        )
        self._log("start", "开始对局: %s vs %s" % (self.player1.name, self.player2.name))

    def resume(self, game_id, start_time, move_records):
        """Rebuild the in-memory game from cached move records (move_number, notation, timestamp)."""
        self.game_id = game_id
        self.start_time = start_time
        self.moves = []
        self._undo_stack = []
        self.current_side = 1
        self.finished = False
        self.paused = False
        for _number, notation, timestamp in move_records:
            undo_data = self._replay_move(notation)
            self._record_move(notation, undo_data, self.current_side, timestamp)
        self._cached_count = len(self.moves)
        self._log("resume", "从缓存恢复对局, 已恢复 %d 手" % len(self.moves))

    def run(self):
        """Run the interactive loop. Returns True if the battle finished."""
        if self.game_id is None:
            self.start()
        self.paused = False
        self._say("")
        self._say("=== %s: %s(%s) 对阵 %s(%s) ===" % (
            self.GAME_NAME,
            self.player1.name, self.SIDE_LABELS[1],
            self.player2.name, self.SIDE_LABELS[2],
        ))
        self._say("输入 help 查看可用命令。")
        try:
            while not self.finished and not self.paused:
                self._show_board()
                prompt = "[%s %s] 请输入走法或命令: " % (
                    self.SIDE_LABELS[self.current_side],
                    self._player_of(self.current_side).name,
                )
                self._handle_input(self._input(prompt))
        except (EOFError, KeyboardInterrupt):
            self._say("\n检测到异常退出, 正在保存对局数据……")
            self._pause("异常退出")
        return self.finished

    def _show_board(self):
        self._say("")
        self._say(self.board.render(self._style()))
        self._say("第 %d 手" % (len(self.moves) + 1))

    def _handle_input(self, text):
        command = "" if text is None else str(text).strip()
        lowered = command.lower()
        if not command:
            self._say("输入不能为空, 请重新输入。")
            return
        if lowered in ("help", "帮助", "?"):
            self._say(HELP_TEXT)
        elif lowered in ("undo", "悔棋"):
            self._undo()
        elif lowered in ("forfeit", "认输"):
            self._forfeit()
        elif lowered in ("save", "exit", "保存退出", "暂停"):
            self._pause("手动保存退出")
            if self.paused:
                self._say("对局已保存, 可在主菜单选择“继续对局”恢复。")
        elif lowered in ("tip", "提示"):
            self._say(self._tip_text())
        else:
            self._play(command)

    # ----- moves -------------------------------------------------------
    def _record_move(self, notation, undo_data, side, timestamp=None):
        ts = time.time() if timestamp is None else float(timestamp)
        self.moves.append((len(self.moves) + 1, notation, ts))
        self._undo_stack.append((side, undo_data))
        self.current_side = self._other(side)
        self.undo_allowed = True

    def _flush_moves(self, force=False):
        if self.game_id is None:
            return
        pending = len(self.moves) - self._cached_count
        if pending <= 0:
            return
        if not force and pending < self.FLUSH_INTERVAL:
            return
        records = [item for item in self.moves if item[0] > self._cached_count]
        self.db_manager.cache_moves(self.game_id, records)
        self._cached_count = len(self.moves)

    def _play(self, text):
        side = self.current_side
        try:
            notation, undo_data = self._try_move(text)
        except MoveError as error:
            self._say("输入错误: %s" % error.message)
            return
        self._record_move(notation, undo_data, side)
        self._flush_moves()
        self._say("第 %d 手: %s 走 %s" % (len(self.moves), self.SIDE_LABELS[side], notation))
        outcome = self._check_end(side, undo_data)
        if outcome is not None:
            winner_side, result = outcome
            self._finish(winner_side, result)

    def _undo(self):
        if not self.moves:
            self._say("当前没有可以悔的棋。")
            return
        if not self.undo_allowed:
            self._say("只能悔最后一步棋, 且每步只能悔一次。")
            return
        number, notation, _ = self.moves.pop()
        side, undo_data = self._undo_stack.pop()
        self._undo_board(undo_data)
        self.current_side = side
        self.undo_allowed = False
        if self._cached_count > len(self.moves):
            self.db_manager.truncate_moves(self.game_id, len(self.moves))
            self._cached_count = len(self.moves)
        self._log("undo", "悔棋: 撤销第 %d 手 %s" % (number, notation))
        self._say("已悔棋: 撤销第 %d 手 %s" % (number, notation))

    def _forfeit(self):
        answer = self._input("确认认输? (y/n): ").strip().lower()
        if answer not in ("y", "yes", "是"):
            self._say("已取消认输。")
            return
        loser = self.current_side
        self._log("forfeit", "%s 认输" % self.SIDE_LABELS[loser])
        self._finish(self._other(loser), "forfeit")

    def _pause(self, reason):
        if self.finished or self.game_id is None:
            return
        self.paused = True
        self._flush_moves(force=True)
        self.db_manager.mark_unfinished(self.game_id, len(self.moves))
        self._log("pause", reason)

    def _finish(self, winner_side, result):
        self.finished = True
        self.paused = False
        self.result = result
        self.winner = self._player_of(winner_side) if winner_side else None
        end_time = time.time()
        self._flush_moves(force=True)
        sequence = [notation for _, notation, _ in self.moves]
        winner_id = self.winner.player_id if self.winner else None
        self.db_manager.finish_game(
            self.game_id, winner_id, end_time, len(self.moves), sequence, result=result
        )
        self._log("finish", "结果: %s" % result)
        if winner_side is None:
            self._say("本局和棋。")
        elif result == "forfeit":
            self._say("认输, %s 获胜。" % self.winner.name)
        elif result == "checkmate":
            self._say("将死对方, %s 获胜！" % self.winner.name)
        elif result == "stalemate":
            self._say("对方无子可动(困毙), %s 获胜！" % self.winner.name)
        else:
            self._say("%s 获胜！" % self.winner.name)

    # ----- subclass hooks ----------------------------------------------
    def _try_move(self, text):
        """Validate and apply a move typed by the player. Returns (notation, undo_data)."""
        raise NotImplementedError

    def _replay_move(self, notation):
        """Apply a stored notation without interactive checks. Returns undo_data."""
        raise NotImplementedError

    def _undo_board(self, undo_data):
        raise NotImplementedError

    def _check_end(self, side, undo_data):
        """Return None to continue or (winner_side or None, result) when the battle ends."""
        raise NotImplementedError

    def _tip_text(self):
        return "当前棋类暂不提供提示。"
