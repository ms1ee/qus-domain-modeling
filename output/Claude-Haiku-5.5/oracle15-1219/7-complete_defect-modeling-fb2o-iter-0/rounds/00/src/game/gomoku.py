"""Gomoku (five-in-a-row) battle module on a 15x15 board."""

import re

from game.base import BaseGame

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
PIECE_SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
CELL_WIDTH = {"COMPACT": 1, "STANDARD": 2, "EXPANDED": 3}
_PIECE_ALIASES = {
    "B": BLACK,
    "●": BLACK,
    "BLACK": BLACK,
    "W": WHITE,
    "○": WHITE,
    "WHITE": WHITE,
}


def normalize_piece(piece):
    """Convert piece input (B/W, ●/○) to the internal codes 'B'/'W' or None."""
    if piece is None:
        return None
    key = str(piece).strip().upper()
    if key in ("", "NONE", "EMPTY", "+"):
        return None
    if key not in _PIECE_ALIASES:
        raise ValueError("未知棋子: %s" % piece)
    return _PIECE_ALIASES[key]


class GomokuBoard:
    """15x15 board; grid[row][col] is None, 'B' or 'W'. Row 0 is the top row."""

    def __init__(self, size=BOARD_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = normalize_piece(piece)

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="STANDARD"):
        style = (style or "STANDARD").upper()
        width = CELL_WIDTH.get(style, 2)
        header = "    " + "".join(letter.center(width) for letter in COLUMN_LETTERS[:self.columns])
        lines = [header]
        for row in range(self.rows):
            cells = "".join(
                PIECE_SYMBOLS[self.grid[row][col]].center(width) for col in range(self.columns)
            )
            lines.append(("%3d " % (row + 1) + cells).rstrip())
        return "\n".join(lines)


class GomokuGame(BaseGame):
    """Five-in-a-row battle. Player 1 plays black (first), player 2 plays white."""

    GAME_TYPE = "gomoku"
    SIDE_LABELS = ("黑方 ●", "白方 ○")
    SUPPORTS_HINT = False

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)

    def _create_board(self):
        return GomokuBoard(BOARD_SIZE)

    @staticmethod
    def _in_bounds(row, col):
        return 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE

    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into 0-based (row, col), or None."""
        if not isinstance(text, str):
            return None
        match = re.fullmatch(r"\s*([A-Oa-o])\s*(\d{1,2})\s*", text)
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not self._in_bounds(row, col):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        if not isinstance(row, int) or not isinstance(col, int):
            return False
        if not self._in_bounds(row, col):
            return False
        return self.board.grid[row][col] is None

    def _dfs_count(self, row, col, d_row, d_col, piece):
        """Depth-first walk counting consecutive stones of `piece` from (row, col)."""
        next_row, next_col = row + d_row, col + d_col
        if not self._in_bounds(next_row, next_col):
            return 0
        if self.board.grid[next_row][next_col] != piece:
            return 0
        return 1 + self._dfs_count(next_row, next_col, d_row, d_col, piece)

    def _line_info(self, row, col, d_row, d_col):
        """Return (line length, number of open ends) through (row, col) along a direction."""
        piece = self.board.grid[row][col]
        forward = self._dfs_count(row, col, d_row, d_col, piece)
        backward = self._dfs_count(row, col, -d_row, -d_col, piece)
        open_ends = 0
        for steps, sign in ((forward, 1), (backward, -1)):
            end_row = row + sign * d_row * (steps + 1)
            end_col = col + sign * d_col * (steps + 1)
            if self._in_bounds(end_row, end_col) and self.board.grid[end_row][end_col] is None:
                open_ends += 1
        return 1 + forward + backward, open_ends

    def _check_win(self, row, col):
        if not self._in_bounds(row, col) or self.board.grid[row][col] is None:
            return False
        for d_row, d_col in DIRECTIONS:
            length, _ = self._line_info(row, col, d_row, d_col)
            if length >= 5:
                return True
        return False

    # ----- BaseGame hooks -----

    def _parse_move(self, text):
        return self._parse_position(text)

    def _format_move(self, move):
        row, col = move
        return "%s%d" % (COLUMN_LETTERS[col], row + 1)

    def _is_legal(self, move):
        return self._is_valid_move(move[0], move[1])

    def _apply(self, move):
        row, col = move
        piece = BLACK if self.current_side == 0 else WHITE
        self.board.place_piece(row, col, piece)
        return None

    def _revert(self, move, captured):
        row, col = move
        self.board.place_piece(row, col, None)

    def _warnings(self, move, mover):
        row, col = move
        messages = []
        prefix = "[%s] " % self._side_name(mover)
        for d_row, d_col in DIRECTIONS:
            length, open_ends = self._line_info(row, col, d_row, d_col)
            if length == 4:
                messages.append(prefix + "冲四预警：已形成四连，注意防守五连。")
            elif length == 3 and open_ends == 2:
                messages.append(prefix + "活三预警：两端开放，下一步可能形成活四。")
        return messages

    def _check_end(self, move, mover):
        row, col = move
        if self._check_win(row, col):
            return True, mover
        if self.board.is_full():
            return True, None
        return False, None
