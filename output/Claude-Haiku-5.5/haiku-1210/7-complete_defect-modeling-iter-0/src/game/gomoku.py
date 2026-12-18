"""Gomoku (five-in-a-row) rules, DFS win detection and warnings."""
import re

from .base import BaseGame

BOARD_SIZE = 15
COLUMNS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
DIRECTION_NAMES = {(0, 1): "横向", (1, 0): "纵向", (1, 1): "主对角", (1, -1): "副对角"}
BLACK = "B"
WHITE = "W"
BLACK_ALIASES = ("B", "black", "●", 1)
WHITE_ALIASES = ("W", "white", "○", 2)


def _symbol(piece):
    if piece is None:
        return "+"
    if piece in BLACK_ALIASES:
        return "●"
    if piece in WHITE_ALIASES:
        return "○"
    return "?"


class GomokuBoard:
    """15x15 board; grid[row][col], None means empty."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get(self, row, col):
        return self.grid[row][col] if self.in_bounds(row, col) else None

    def render(self, style="standard"):
        gap = {"compact": "", "standard": " ", "expanded": "  "}.get(style, " ")
        lines = ["    " + gap.join(COLUMNS[:self.size])]
        for r in range(self.size):
            cells = gap.join(_symbol(self.grid[r][c]) for c in range(self.size))
            lines.append(f"{r + 1:>3} {cells}")
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"
    SIDE_NAMES = ("黑方(●)", "白方(○)")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)
        self._last_move = None

    # ----- board / coordinates -----
    def reset_board(self):
        self.board = GomokuBoard(BOARD_SIZE)
        self._last_move = None

    def _parse_position(self, text):
        """Parse 'A10'-style text into 0-based (row, col); None when invalid."""
        if not isinstance(text, str):
            return None
        match = re.fullmatch(r"\s*([A-Oa-o])\s*(\d{1,2})\s*", text)
        if not match:
            return None
        row = int(match.group(2)) - 1
        col = COLUMNS.index(match.group(1).upper())
        if not 0 <= row < BOARD_SIZE:
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.grid[row][col] is None

    def validate_input(self, text):
        pos = self._parse_position(text)
        if pos is None:
            return None, "坐标格式错误，请输入列字母A-O加行号1-15，例如 H8"
        row, col = pos
        if not self._is_valid_move(row, col):
            return None, "该位置超出棋盘或已有棋子"
        return f"{COLUMNS[col]}{row + 1}", None

    def apply_token(self, token, mover_index):
        pos = self._parse_position(token)
        row, col = pos
        color = BLACK if mover_index == 0 else WHITE
        self.board.place_piece(row, col, color)
        self._last_move = (row, col, color)

    def render_board(self):
        return self.board.render(self._style())

    # ----- DFS win detection -----
    def _count_dir(self, row, col, dr, dc, color):
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.grid[nr][nc] != color:
            return 0
        return 1 + self._count_dir(nr, nc, dr, dc, color)

    def _line_length(self, row, col, dr, dc):
        color = self.board.grid[row][col]
        return 1 + self._count_dir(row, col, dr, dc, color) + self._count_dir(row, col, -dr, -dc, color)

    def _check_win(self, row, col):
        """True when the piece at (row, col) forms five or more in a line."""
        if self.board.get(row, col) is None:
            return False
        return any(self._line_length(row, col, dr, dc) >= 5 for dr, dc in DIRECTIONS)

    def _run_end(self, row, col, dr, dc, color):
        r, c = row, col
        while self.board.in_bounds(r + dr, c + dc) and self.board.grid[r + dr][c + dc] == color:
            r += dr
            c += dc
        return r + dr, c + dc

    def _open_ends(self, row, col, dr, dc, color):
        count = 0
        for sign in (1, -1):
            er, ec = self._run_end(row, col, dr * sign, dc * sign, color)
            if self.board.in_bounds(er, ec) and self.board.grid[er][ec] is None:
                count += 1
        return count

    def warnings_after_move(self):
        if self._last_move is None:
            return []
        row, col, color = self._last_move
        messages = []
        for dr, dc in DIRECTIONS:
            length = self._line_length(row, col, dr, dc)
            if length >= 5:
                continue
            open_ends = self._open_ends(row, col, dr, dc, color)
            name = DIRECTION_NAMES[(dr, dc)]
            if length == 4 and open_ends > 0:
                messages.append(f"【四连预警】{name}方向已成四连，对方需立即防守！")
            elif length == 3 and open_ends == 2:
                messages.append(f"【活三提示】{name}方向双端开放，注意防守。")
        return messages

    def is_win_after_move(self):
        if self._last_move is None:
            return False
        row, col, _ = self._last_move
        return self._check_win(row, col)
