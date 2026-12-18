"""Shared battle flow (state, persistence, undo, forfeit, command loop) for all board games."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from utils.config import DISPLAY_STYLE_NAMES

REASON_NAMES = {
    "five": "五连",
    "checkmate": "吃将/帅",
    "forfeit": "认输",
    "stalemate": "困毙",
    "draw": "和棋",
}


@dataclass
class MoveRecord:
    notation: str
    player_index: int
    timestamp: float
    undo_data: dict[str, Any] = field(default_factory=dict)


class BattleBase:
    """Common battle logic. Subclasses implement board rules."""

    GAME_TYPE = ""
    TITLE = ""
    FLUSH_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.players = (player1, player2)
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.history = []
        self.pending_moves = 0
        self.flush_threshold = self.FLUSH_INTERVAL
        self.operation_logs = []
        self.finished = False
        self.winner_index = None
        self.end_reason = ""
        self.can_undo = False
        self._replaying = False

    # ----- state helpers ---------------------------------------------------
    @property
    def total_moves(self):
        return len(self.history)

    def current_player_index(self):
        """0 means player1 (moves first); alternates with each move."""
        return len(self.history) % 2

    def current_player(self):
        return self.players[self.current_player_index()]

    def move_sequence(self):
        return " ".join(record.notation for record in self.history)

    def display_style(self):
        if self.config is None:
            return "standard"
        return self.config.display_style

    def _can_persist(self):
        return self.db is not None and self.game_id is not None

    # ----- lifecycle -------------------------------------------------------
    def start(self):
        """Create the battle record in the database (once)."""
        if self.game_id is None and self.db is not None:
            self.start_time = time.time()
            self.game_id = self.db.create_game_record(
                self.GAME_TYPE,
                self.player1.player_id,
                self.player2.player_id,
                self.start_time,
            )
            self.log_operation("开始", f"{self.TITLE}对局开始")
        return self.game_id

    def record_move(self, notation, player_index, undo_data=None):
        """Append a validated move and flush the cache every FLUSH_INTERVAL moves."""
        self.history.append(
            MoveRecord(notation, player_index, time.time(), dict(undo_data or {}))
        )
        self.can_undo = True
        self.pending_moves += 1
        if not self._replaying and self.pending_moves >= self.flush_threshold:
            self.flush()

    def flush(self):
        """Write cached progress (move count and key move sequence) to the database."""
        if self._can_persist():
            self.db.update_progress(self.game_id, len(self.history), self.move_sequence())
        self.pending_moves = 0

    def log_operation(self, operation_type, detail=""):
        timestamp = time.time()
        self.operation_logs.append((operation_type, timestamp, detail))
        if self._can_persist():
            self.db.add_operation_log(self.game_id, operation_type, timestamp, detail)

    def undo(self):
        """Undo only the last move."""
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self.history:
            return False, "当前没有可以悔的棋。"
        if not self.can_undo:
            return False, "只能悔上一步棋。"
        record = self.history.pop()
        self._undo_board(record)
        self.can_undo = False
        self.flush()
        self.log_operation("悔棋", f"撤销第 {len(self.history) + 1} 手 {record.notation}")
        return True, f"已悔棋，撤销 {record.notation}。"

    def forfeit(self):
        if self.finished:
            return False, "对局已结束。"
        loser = self.current_player_index()
        winner = 1 - loser
        self.log_operation("认输", f"{self.players[loser].name} 认输")
        self.finish(winner, "forfeit")
        return True, f"{self.players[loser].name} 认输，{self.players[winner].name} 获胜。"

    def finish(self, winner_index, reason):
        """Finalize the battle. winner_index None means a draw."""
        if self.finished:
            return
        self.finished = True
        self.winner_index = winner_index
        self.end_reason = reason
        self.end_time = time.time()
        if self._can_persist():
            winner_id = self.players[winner_index].player_id if winner_index is not None else None
            self.db.finish_game(
                self.game_id, winner_id, self.end_time, len(self.history),
                self.move_sequence(), reason,
            )
            self.pending_moves = 0
            self.log_operation("结束", REASON_NAMES.get(reason, reason))

    def suspend(self):
        """Save progress so the battle can be continued later."""
        if self._can_persist() and not self.finished:
            self.flush()
            self.log_operation("暂停", "对局暂存退出")

    def load_moves(self, tokens):
        """Replay saved move tokens to restore a battle. Returns True on success."""
        self._replaying = True
        try:
            for token in tokens:
                if not token:
                    continue
                ok, _ = self.execute_move(token)
                if not ok:
                    return False
        finally:
            self._replaying = False
        self.flush()
        return True

    # ----- interaction loop ------------------------------------------------
    def run(self, input_func=input, output_func=print):
        """Run the interactive battle loop. Returns 'finished' or 'suspended'."""
        self.start()
        try:
            output_func(self.help_text())
            while not self.finished:
                output_func(self.render())
                output_func(self.status_line())
                try:
                    text = input_func(f"[{self.current_player().name}] 请输入走法或指令: ")
                except (EOFError, KeyboardInterrupt):
                    output_func("")
                    self.suspend()
                    output_func("对局已暂存，可通过『继续对局』恢复。")
                    return "suspended"
                text = (text or "").strip()
                if not text:
                    continue
                command = text.lower()
                if command == "q":
                    self.suspend()
                    output_func("对局已暂存，可通过『继续对局』恢复。")
                    return "suspended"
                if command == "u":
                    _, message = self.undo()
                    output_func(message)
                    continue
                if command == "f":
                    confirm = (input_func("确认认输？(y/n): ") or "").strip().lower()
                    if confirm == "y":
                        _, message = self.forfeit()
                        output_func(message)
                    else:
                        output_func("已取消认输。")
                    continue
                if command == "h":
                    output_func(self.tip_text())
                    continue
                if command == "s":
                    self._switch_style(output_func)
                    continue
                if command in ("?", "help"):
                    output_func(self.help_text())
                    continue
                _, message = self.execute_move(text)
                output_func(message)
            output_func(self.render())
            output_func(self.result_text())
            return "finished"
        finally:
            self.flush()

    def _switch_style(self, output_func):
        if self.config is None:
            return
        style = self.config.cycle_display_style()
        output_func(f"已切换显示样式为: {DISPLAY_STYLE_NAMES.get(style, style)}")

    def result_text(self):
        if self.winner_index is None:
            return "对局结束：和棋。"
        winner = self.players[self.winner_index]
        reason = REASON_NAMES.get(self.end_reason, self.end_reason)
        return f"对局结束：{winner.name} 获胜（{reason}）。"

    def status_line(self):
        return f"第 {len(self.history) + 1} 手 | 当前走子: {self.current_player().name}"

    # ----- hooks for subclasses -------------------------------------------
    def render(self):
        raise NotImplementedError

    def execute_move(self, text):
        raise NotImplementedError

    def _undo_board(self, record):
        raise NotImplementedError

    def tip_text(self):
        return "暂无提示。"

    def help_text(self):
        return "指令: 走法 | u 悔棋 | f 认输 | h 提示 | s 切换显示样式 | q 保存并返回主菜单"
