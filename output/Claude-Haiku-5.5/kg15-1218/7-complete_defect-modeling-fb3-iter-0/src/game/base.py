"""Shared battle engine: turn handling, move caching, operation logs,
undo/forfeit, persistence and the interactive console loop."""

import time
from dataclasses import dataclass


COMMAND_UNDO = ("undo", "悔棋")
COMMAND_FORFEIT = ("forfeit", "认输")
COMMAND_TIP = ("tip", "提示")
COMMAND_HELP = ("help", "帮助")
COMMAND_QUIT = ("quit", "exit", "退出", "保存退出")

HELP_TEXT = (
    "可用指令：走法（如 H8 / b7e7）、悔棋(undo)、认输(forfeit)、"
    "提示(tip)、帮助(help)、退出(quit，保存并返回)"
)


@dataclass
class OperationLog:
    operation_type: str
    timestamp: float
    details: str = ""


class MoveCache:
    """Counts moves not yet flushed to the database; flushes every `flush_threshold` moves."""

    def __init__(self, flush_threshold=5):
        self.flush_threshold = flush_threshold
        self._pending = []

    @property
    def pending_move_count(self):
        return len(self._pending)

    def add(self, notation):
        """Cache a move. Returns True when a flush is due."""
        self._pending.append(notation)
        return self.should_flush()

    def should_flush(self):
        return len(self._pending) >= self.flush_threshold

    def clear(self):
        self._pending = []


def render_grid(cells, col_labels, row_labels, style="standard", extra_lines=None):
    """Render a board grid in compact / standard / expanded style."""
    separator = {"compact": "", "standard": " ", "expanded": "  "}.get(style, " ")
    extra_lines = extra_lines or {}
    lines = ["   " + separator.join(col_labels)]
    last = len(cells) - 1
    for r, row in enumerate(cells):
        lines.append(f"{row_labels[r]:>2} " + separator.join(row))
        if style == "expanded" and r < last:
            lines.append("")
        if r in extra_lines:
            lines.append(extra_lines[r])
    return "\n".join(lines)


class BaseGame:
    """Common state machine for two-player board games.

    Subclasses provide board-specific hooks (parsing, rules, rendering).
    Constructing a game does not start it or read input.
    """

    GAME_TYPE = ""
    GAME_NAME = ""
    SIDE_LABELS = ("先手", "后手")
    FLUSH_THRESHOLD = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = None
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.notations = []
        self.side_to_move = 0  # 0 = player1, 1 = player2
        self.last_record = None
        self.cache = MoveCache(self.FLUSH_THRESHOLD)
        self.operation_logs = []
        self.winner = None
        self.finished = False
        self.draw = False

    # ------------------------------------------------------------------
    # Generic helpers
    # ------------------------------------------------------------------
    def player_for_side(self, side):
        return self.player1 if side == 0 else self.player2

    def move_count(self):
        return len(self.notations)

    def log(self, operation_type, details=""):
        entry = OperationLog(operation_type, time.time(), details)
        self.operation_logs.append(entry)
        if self.game_id is not None:
            self.db_manager.add_operation_log(
                self.game_id, operation_type, entry.timestamp, details
            )

    def _ensure_started(self):
        if self.game_id is None:
            if self.start_time is None:
                self.start_time = time.time()
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE,
                self.player1.player_id,
                self.player2.player_id,
                self.start_time,
            )
            self.log("start", f"{self.player1.name} vs {self.player2.name}")

    def _flush(self):
        """Persist the current move sequence (recovery point)."""
        if self.game_id is None:
            return
        self.db_manager.update_game_progress(
            self.game_id, len(self.notations), " ".join(self.notations)
        )
        self.cache.clear()

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    # ------------------------------------------------------------------
    # Hooks implemented by subclasses
    # ------------------------------------------------------------------
    def _parse_move(self, text):
        raise NotImplementedError

    def _is_valid_target(self, target):
        raise NotImplementedError

    def _perform(self, target):
        """Apply a validated move to the board and return an undo record."""
        raise NotImplementedError

    def _undo_perform(self, record):
        raise NotImplementedError

    def _format_target(self, target):
        raise NotImplementedError

    def _is_win(self, record):
        raise NotImplementedError

    def _is_draw(self):
        return False

    def _render_board(self, style):
        raise NotImplementedError

    def _legend(self):
        return ""

    def _invalid_message(self, text):
        return "走法无效，请重新输入"

    def _post_move_hint(self):
        return ""

    def _tip_text(self):
        return "暂无提示"

    # ------------------------------------------------------------------
    # Move handling
    # ------------------------------------------------------------------
    def _apply_notation(self, text):
        target = self._parse_move(text)
        if target is None or not self._is_valid_target(target):
            return False
        side = self.side_to_move
        record = self._perform(target)
        record["side"] = side
        self.notations.append(self._format_target(target))
        self.last_record = record
        if self._is_win(record):
            self.finished = True
            self.winner = self.player_for_side(side)
        elif self._is_draw():
            self.finished = True
            self.draw = True
        else:
            self.side_to_move = 1 - side
        return True

    def load_notations(self, notations):
        """Replay saved moves (used when resuming). Returns False if any move is invalid."""
        for notation in notations:
            if not self._apply_notation(notation):
                return False
        self.cache.clear()
        return True

    def submit_move(self, text):
        """Try to play a move. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束"
        self._ensure_started()
        text = (text or "").strip()
        if not self._apply_notation(text):
            return False, self._invalid_message(text)
        if self.cache.add(self.notations[-1]):
            self._flush()
        return True, "落子成功" + self._post_move_hint()

    def undo(self):
        """Undo only the last move. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束，无法悔棋"
        if self.last_record is None or not self.notations:
            return False, "当前没有可以悔棋的走法（仅支持撤销上一步）"
        record = self.last_record
        self._undo_perform(record)
        self.notations.pop()
        self.side_to_move = record["side"]
        self.last_record = None
        self.log("undo", f"side={record['side']}")
        self._flush()
        return True, "已悔棋"

    def forfeit(self):
        """Current side to move resigns. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束"
        self._ensure_started()
        loser = self.player_for_side(self.side_to_move)
        self.winner = self.player_for_side(1 - self.side_to_move)
        self.finished = True
        self.log("forfeit", f"{loser.name} 认输")
        return True, f"{loser.name} 认输，{self.winner.name} 获胜"

    def get_tip(self):
        return self._tip_text()

    # ------------------------------------------------------------------
    # Persistence helpers
    # ------------------------------------------------------------------
    def _suspend(self):
        self._ensure_started()
        self._flush()
        self.log("suspend", f"moves={len(self.notations)}")

    def _finish(self):
        self._ensure_started()
        self.end_time = time.time()
        winner_id = self.winner.player_id if self.winner is not None else None
        self.db_manager.finish_game(
            self.game_id,
            winner_id,
            self.end_time,
            len(self.notations),
            " ".join(self.notations),
        )
        self.cache.clear()
        self.log("finish", "draw" if winner_id is None else f"winner={winner_id}")

    # ------------------------------------------------------------------
    # Rendering and console loop
    # ------------------------------------------------------------------
    def render(self):
        header = (
            f"=== {self.GAME_NAME} | {self.player1.name}({self.SIDE_LABELS[0]}) vs "
            f"{self.player2.name}({self.SIDE_LABELS[1]}) | 步数: {len(self.notations)} ==="
        )
        parts = [header, self._render_board(self._style())]
        legend = self._legend()
        if legend:
            parts.append(legend)
        return "\n".join(parts)

    def run(self, input_func=input, output_func=print):
        """Interactive loop. Returns the winner Player, or None when suspended or drawn."""
        self._ensure_started()
        output_func(
            f"对局开始：{self.GAME_NAME}  {self.player1.name}（{self.SIDE_LABELS[0]}） vs "
            f"{self.player2.name}（{self.SIDE_LABELS[1]}）"
        )
        output_func(HELP_TEXT)
        try:
            while not self.finished:
                output_func(self.render())
                side = self.side_to_move
                output_func(
                    f"轮到：{self.player_for_side(side).name}（{self.SIDE_LABELS[side]}）"
                )
                try:
                    raw = input_func("> ")
                except EOFError:
                    raw = "退出"
                text = (raw or "").strip()
                if not text:
                    continue
                key = text.lower()
                if key in COMMAND_QUIT:
                    self._suspend()
                    output_func("对局已保存，可通过“继续对局”恢复。")
                    return None
                if key in COMMAND_UNDO:
                    _, message = self.undo()
                elif key in COMMAND_FORFEIT:
                    _, message = self.forfeit()
                elif key in COMMAND_TIP:
                    message = self.get_tip()
                elif key in COMMAND_HELP:
                    message = HELP_TEXT
                else:
                    _, message = self.submit_move(text)
                output_func(message)
        except KeyboardInterrupt:
            self._suspend()
            output_func("\n检测到中断，对局已保存。")
            return None

        self._finish()
        output_func(self.render())
        if self.draw:
            output_func("对局和棋。")
        elif self.winner is not None:
            output_func(f"对局结束，胜者：{self.winner.name}")
        return self.winner
