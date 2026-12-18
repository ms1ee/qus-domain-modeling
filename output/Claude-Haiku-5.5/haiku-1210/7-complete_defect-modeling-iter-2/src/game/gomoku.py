"""Gomoku (five-in-a-row) module: 15x15 board, DFS win detection, threat warnings."""

import re

from game.base import BaseBattle, DRAW

BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○", None: "+"}
_PIECE_ALIASES = {"B": BLACK, "●": BLACK, "X": BLACK, "W": WHITE, "○": WHITE, "O": WHITE}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
_COORD_RE = re.compile(r"([A-O])([0-9]{1,2})")
CELL_SPACING = {"compact": 0, "standard": 1, "expanded": 2}


def parse_position(text):
    """Parse a coordinate such as 'A10' into 0-based (row, col). Returns None if invalid."""
    if not isinstance(text, str):
        return None
    match = _COORD_RE.fullmatch(text.strip().upper())
    if not match:
        return None
    col = COLUMN_LETTERS.index(match.group(1))
    row = int(match.group(2)) - 1
    if not (0 <= row < BOARD_SIZE):
        return None
    return row, col


def format_position(row, col):
    return f"{COLUMN_LETTERS[col]}{row + 1}"


class GomokuBoard:
    """15x15 board. grid[row][col] holds 'B', 'W' or None."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        if piece is None:
            normalized = None
        else:
            if piece not in _PIECE_ALIASES:
                raise ValueError(f"invalid gomoku piece: {piece!r}")
            normalized = _PIECE_ALIASES[piece]
        self.grid[row][col] = normalized

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        spacing = CELL_SPACING.get(style, 1)
        width = spacing + 1
        header = "   " + "".join(letter.ljust(width) for letter in COLUMN_LETTERS[:self.size])
        lines = [header.rstrip()]
        for r in range(self.size):
            cells = "".join(PIECE_SYMBOLS[self.grid[r][c]].ljust(width) for c in range(self.size))
            lines.append(f"{r + 1:>2} " + cells.rstrip())
        return "\n".join(lines)


class GomokuGame(BaseBattle):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"
    SIDE_NAMES = ("黑方", "白方")
    MOVE_EXAMPLE = "H8"
    HELP_TEXT = "输入坐标如 H8 落子（列 A-O，行 1-15）；undo 悔棋；forfeit 认输；exit 保存退出"

    def _init_board(self):
        self.board = GomokuBoard(BOARD_SIZE)

    def _side_piece(self, side):
        return BLACK if side == 0 else WHITE

    def _parse_position(self, text):
        return parse_position(text)

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    def _dfs_line(self, row, col, dr, dc, piece, count):
        """Depth-first walk along one direction counting consecutive stones of `piece`."""
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.get_piece(nr, nc) != piece:
            return count
        return self._dfs_line(nr, nc, dr, dc, piece, count + 1)

    def _line_info(self, row, col, dr, dc):
        """Return (line length through (row, col) along direction, number of open ends)."""
        piece = self.board.get_piece(row, col)
        forward = self._dfs_line(row, col, dr, dc, piece, 0)
        backward = self._dfs_line(row, col, -dr, -dc, piece, 0)
        length = 1 + forward + backward
        open_ends = 0
        for sign, steps in ((1, forward), (-1, backward)):
            er = row + sign * dr * (steps + 1)
            ec = col + sign * dc * (steps + 1)
            if self.board.in_bounds(er, ec) and self.board.get_piece(er, ec) is None:
                open_ends += 1
        return length, open_ends

    def _check_win(self, row, col):
        """True when the stone at (row, col) forms five or more in a row."""
        if not self.board.in_bounds(row, col) or self.board.get_piece(row, col) is None:
            return False
        return any(self._line_info(row, col, dr, dc)[0] >= 5 for dr, dc in DIRECTIONS)

    def _threat_message(self, row, col):
        messages = []
        for dr, dc in DIRECTIONS:
            length, open_ends = self._line_info(row, col, dr, dc)
            if length == 4 and open_ends > 0:
                messages.append("警告：出现四连（冲四），请注意防守！")
            elif length == 3 and open_ends == 2:
                messages.append("提示：出现活三，对方可能形成活四。")
        return " ".join(dict.fromkeys(messages))

    # ----------------------------------------------------- rule-engine hooks
    def parse_move(self, text):
        return self._parse_position(text)

    def move_to_text(self, token):
        return format_position(token[0], token[1])

    def validate_move(self, token):
        row, col = token
        if not self.board.in_bounds(row, col):
            return "坐标超出棋盘范围（列 A-O，行 1-15）"
        if not self._is_valid_move(row, col):
            return "该位置已有棋子，无法落子"
        return None

    def make_move(self, token):
        row, col = token
        self.board.place_piece(row, col, self._side_piece(self.side))

    def after_move_message(self, token):
        return self._threat_message(token[0], token[1])

    def check_game_over(self, token, mover):
        row, col = token
        if self._check_win(row, col):
            return mover
        if self.board.is_full():
            return DRAW
        return None

    def render_board(self):
        return self.board.render(self.style)
