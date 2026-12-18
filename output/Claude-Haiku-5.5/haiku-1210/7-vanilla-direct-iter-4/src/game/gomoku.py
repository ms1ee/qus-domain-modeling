"""Gomoku (five-in-a-row) battle module."""
import re

from game.base import BoardGame, DRAW

EMPTY = 0
BLACK = 1
WHITE = 2
SIZE = 15
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}


class GomokuBoard:
    def __init__(self, size=SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = EMPTY if piece is None else piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_full(self):
        return all(cell != EMPTY for row in self.grid for cell in row)


class GomokuGame(BoardGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"
    SIDE_NAMES = ("黑方", "白方")
    HELP_TEXT = (
        "走法格式: 列字母+行号, 如 H8 (A-O, 1-15)。\n"
        "命令: undo/悔棋 | forfeit/认输 | save/退出 | log/日志 | help/帮助"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(SIZE)

    # ----- coordinate handling -----
    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        match = re.fullmatch(r"\s*([A-Oa-o])\s*(\d{1,2})\s*", text)
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not self.board.in_bounds(row, col):
            return None
        return (row, col)

    @staticmethod
    def _format_position(row, col):
        return f"{chr(ord('A') + col)}{row + 1}"

    def _parse_move(self, text):
        return self._parse_position(text)

    def _format_move(self, parsed):
        return self._format_position(parsed[0], parsed[1])

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) == EMPTY

    def _move_error(self, parsed):
        row, col = parsed
        if not self.board.in_bounds(row, col):
            return "坐标超出棋盘范围 (A1-O15)。"
        if self.board.get_piece(row, col) != EMPTY:
            return "该位置已有棋子，请重新选择。"
        return None

    # ----- win detection (DFS) -----
    def _dfs_count(self, row, col, dr, dc, piece, depth=0):
        if depth >= 4:
            return 0
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.get_piece(nr, nc) != piece:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, piece, depth + 1)

    def _line_status(self, row, col, dr, dc):
        """Returns (length of same-colour line through (row, col), number of open ends)."""
        piece = self.board.get_piece(row, col)
        forward = self._dfs_count(row, col, dr, dc, piece)
        backward = self._dfs_count(row, col, -dr, -dc, piece)
        total = 1 + forward + backward
        open_ends = 0
        for step in (forward + 1, -(backward + 1)):
            r, c = row + step * dr, col + step * dc
            if self.board.in_bounds(r, c) and self.board.get_piece(r, c) == EMPTY:
                open_ends += 1
        return total, open_ends

    def _check_win(self, row, col):
        if self.board.get_piece(row, col) == EMPTY:
            return False
        for dr, dc in DIRECTIONS:
            total, _ = self._line_status(row, col, dr, dc)
            if total >= 5:
                return True
        return False

    # ----- BoardGame hooks -----
    def _apply_move(self, parsed):
        row, col = parsed
        piece = BLACK if self.turn_index == 0 else WHITE
        self.board.place_piece(row, col, piece)
        return None

    def _revert_move(self, parsed, token):
        row, col = parsed
        self.board.place_piece(row, col, None)

    def _outcome_after_move(self, parsed):
        row, col = parsed
        if self._check_win(row, col):
            return 1 - self.turn_index
        if self.board.is_full():
            return DRAW
        return None

    def _warnings_after_move(self, parsed):
        row, col = parsed
        warnings = []
        if self.board.get_piece(row, col) == EMPTY:
            return warnings
        for dr, dc in DIRECTIONS:
            total, open_ends = self._line_status(row, col, dr, dc)
            if total >= 5:
                continue
            if total == 4 and open_ends >= 1:
                message = "【四连预警】对方必须立即防守！"
            elif total == 3 and open_ends == 2:
                message = "【活三预警】请注意防范连成活四。"
            else:
                continue
            if message not in warnings:
                warnings.append(message)
        return warnings

    # ----- rendering -----
    def render(self):
        style = self.board_style
        gap = {"compact": "", "standard": " ", "expanded": "  "}.get(style, " ")
        lines = ["   " + "".join(chr(ord("A") + c) + gap for c in range(SIZE)).rstrip()]
        for r in range(SIZE):
            cells = "".join(SYMBOLS[self.board.get_piece(r, c)] + gap for c in range(SIZE))
            lines.append(f"{r + 1:>2} " + cells.rstrip())
        return "\n".join(lines)
