"""Gomoku (five-in-a-row) battle module."""

import re

from game.base import BattleBase

BOARD_SIZE = 15
BLACK_SYMBOL = "●"
WHITE_SYMBOL = "○"
EMPTY_SYMBOL = "+"
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
WIN_LENGTH = 5
WARN_LENGTH = 4
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SPACING = {"compact": "", "standard": " ", "expanded": "  "}
_POSITION_RE = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")


class GomokuBoard:
    """15x15 board. grid[row][col] holds a symbol or None."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError("坐标超出棋盘范围")
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        separator = SPACING.get(style, SPACING["standard"])
        lines = ["   " + separator.join(COLUMN_LABELS[:self.size])]
        for row in range(self.size):
            cells = [self.grid[row][col] or EMPTY_SYMBOL for col in range(self.size)]
            lines.append(f"{row + 1:>2} " + separator.join(cells))
        return "\n".join(lines)


class GomokuGame(BattleBase):
    GAME_TYPE = "gomoku"
    HELP_TEXT = ("指令说明：A10 落子 | R A10 替换已有棋子 | U 撤销上一步 | "
                 "F 认输 | Q 暂存退出 | ? 查看帮助")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)
        self.winning_line = []

    @staticmethod
    def symbol_for_index(index):
        return BLACK_SYMBOL if index == 0 else WHITE_SYMBOL

    @staticmethod
    def label_of(row, col):
        return f"{COLUMN_LABELS[col]}{row + 1}"

    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        match = _POSITION_RE.match(text.strip())
        if not match:
            return None
        col = COLUMN_LABELS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get(row, col) is None

    def _dfs_collect(self, row, col, d_row, d_col, piece):
        """Depth-first walk along one direction collecting same-colour stones."""
        found = []
        visited = set()
        stack = [(row + d_row, col + d_col)]
        while stack:
            r, c = stack.pop()
            if (r, c) in visited or not self.board.in_bounds(r, c):
                continue
            if self.board.get(r, c) != piece:
                continue
            visited.add((r, c))
            found.append((r, c))
            stack.append((r + d_row, c + d_col))
        return found

    def _line_through(self, row, col, d_row, d_col):
        piece = self.board.get(row, col)
        if piece is None:
            return []
        forward = self._dfs_collect(row, col, d_row, d_col, piece)
        backward = self._dfs_collect(row, col, -d_row, -d_col, piece)
        return [(row, col)] + forward + backward

    def _check_win(self, row, col):
        if self.board.get(row, col) is None:
            return False
        for d_row, d_col in DIRECTIONS:
            line = self._line_through(row, col, d_row, d_col)
            if len(line) >= WIN_LENGTH:
                self.winning_line = line
                return True
        return False

    def _max_line_length(self, row, col):
        return max((len(self._line_through(row, col, d_row, d_col))
                    for d_row, d_col in DIRECTIONS), default=0)

    def _threat_message(self, row, col):
        length = self._max_line_length(row, col)
        if length >= WARN_LENGTH:
            return f"；警告：己方已成{length}连，对方需立即防守"
        if length == 3:
            return "；提示：己方形成三连"
        return ""

    def make_move(self, text, replace=False):
        if self.finished:
            return False, "对局已结束"
        parsed = self._parse_position(text)
        if parsed is None:
            return False, "坐标格式错误，请输入如 A10 的坐标（列A-O，行1-15）"
        row, col = parsed
        if not self.board.in_bounds(row, col):
            return False, "坐标超出棋盘范围"
        label = self.label_of(row, col)
        occupied = self.board.get(row, col) is not None
        if occupied and not replace:
            return False, f"{label} 已有棋子；如需替换请输入 R 加坐标，例如 R {label}"
        if not occupied and not self._is_valid_move(row, col):
            return False, "无效落子"

        self._ensure_started()
        mover_index = self.current_index
        previous = self.board.get(row, col)
        self.board.place_piece(row, col, self.symbol_for_index(mover_index))
        position = label + ("!" if previous is not None else "")
        self._push_history(position, mover_index, (row, col, previous))
        self.current_index = 1 - mover_index

        mover = self.players[mover_index]
        message = f"{mover.name} 落子 {label}"
        if self._check_win(row, col):
            self.finish_battle(mover_index)
            return True, message + f"，五连成功，{mover.name} 获胜！"
        if self.board.is_full():
            self.finish_battle(None)
            return True, message + "，棋盘已满，平局"
        return True, message + self._threat_message(row, col)

    def handle_move_command(self, text):
        stripped = (text or "").strip()
        if stripped.upper().startswith("R") and len(stripped) > 1:
            return self.make_move(stripped[1:].strip(), replace=True)
        return self.make_move(stripped, replace=False)

    def _apply_position(self, position, index):
        text = str(position).rstrip("!")
        parsed = self._parse_position(text)
        if parsed is None:
            raise ValueError(f"无效的历史走法：{position}")
        row, col = parsed
        previous = self.board.get(row, col)
        self.board.place_piece(row, col, self.symbol_for_index(index))
        return (row, col, previous)

    def _undo_apply(self, entry):
        row, col, previous = entry["undo"]
        self.board.place_piece(row, col, previous)

    def _reset_board(self):
        self.board = GomokuBoard(BOARD_SIZE)
        self.winning_line = []

    def render(self):
        return self.board.render(self.display_style())

    def status_text(self):
        mover = self.current_player()
        symbol = self.symbol_for_index(self.current_index)
        return f"当前落子：{mover.name}（{symbol}）  已下 {len(self.history)} 步"
