"""Gomoku (five in a row) on a 15x15 board."""
import re

from game.base import BaseGame

BOARD_SIZE = 15
WIN_LENGTH = 5
EMPTY = 0
BLACK = 1
WHITE = 2
PIECE_SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SPACING = {"compact": " ", "standard": "  ", "expanded": "   "}
_POSITION_PATTERN = re.compile(r"^([A-Oa-o])(\d{1,2})$")
_EMPTY_ALIASES = (0, None, "", "+", ".")
_BLACK_ALIASES = (1, "B", "b", "X", "x", "black", "BLACK", "●")
_WHITE_ALIASES = (2, "W", "w", "O", "o", "white", "WHITE", "○")


def normalize_piece(piece):
    """Map a piece description to EMPTY, BLACK or WHITE."""
    if piece is None or any(piece is alias or piece == alias for alias in _EMPTY_ALIASES):
        return EMPTY
    if any(piece == alias for alias in _BLACK_ALIASES):
        return BLACK
    if any(piece == alias for alias in _WHITE_ALIASES):
        return WHITE
    raise ValueError(f"无效棋子: {piece!r}")


class GomokuBoard:
    """15x15 grid. grid[row][col] holds EMPTY, BLACK or WHITE; row 0 is the top line."""

    def __init__(self):
        self.size = BOARD_SIZE
        self.grid = [[EMPTY] * BOARD_SIZE for _ in range(BOARD_SIZE)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError("坐标越界")
        self.grid[row][col] = normalize_piece(piece)

    def is_full(self):
        return all(cell != EMPTY for line in self.grid for cell in line)

    def render(self, style="standard"):
        sep = SPACING.get(style, SPACING["standard"])
        lines = ["   " + sep.join(COLUMN_LETTERS)]
        for row in range(self.size):
            cells = [PIECE_SYMBOLS[self.grid[row][col]] for col in range(self.size)]
            lines.append(f"{row + 1:>2} " + sep.join(cells))
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    TITLE = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()

    # ------------------------------------------------------ coordinates
    def _parse_position(self, text):
        """Parse e.g. 'A10' into 0-based (row, col). Returns None if invalid."""
        if not isinstance(text, str):
            return None
        match = _POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not 0 <= row < BOARD_SIZE:
            return None
        return row, col

    def _is_valid_move(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        return self.board.grid[row][col] == EMPTY

    # ----------------------------------------------------- DFS checks
    def _dfs_count(self, row, col, d_row, d_col, color):
        """Count consecutive stones of `color` from (row, col) along one direction (DFS)."""
        next_row, next_col = row + d_row, col + d_col
        if not self.board.in_bounds(next_row, next_col):
            return 0
        if self.board.grid[next_row][next_col] != color:
            return 0
        return 1 + self._dfs_count(next_row, next_col, d_row, d_col, color)

    def _line_length(self, row, col, d_row, d_col, color):
        return (1 + self._dfs_count(row, col, d_row, d_col, color)
                + self._dfs_count(row, col, -d_row, -d_col, color))

    def _open_ends(self, row, col, d_row, d_col, color):
        """Number of empty cells that terminate the line at both ends (0-2)."""
        ends = 0
        for sign in (1, -1):
            r, c = row + sign * d_row, col + sign * d_col
            while self.board.in_bounds(r, c) and self.board.grid[r][c] == color:
                r += sign * d_row
                c += sign * d_col
            if self.board.in_bounds(r, c) and self.board.grid[r][c] == EMPTY:
                ends += 1
        return ends

    def _check_win(self, row, col):
        """True if the stone at (row, col) forms five or more in a line."""
        color = self.board.grid[row][col]
        if color == EMPTY:
            return False
        for d_row, d_col in DIRECTIONS:
            if self._line_length(row, col, d_row, d_col, color) >= WIN_LENGTH:
                return True
        return False

    # ---------------------------------------------------- rule hooks
    def parse_move(self, text):
        return self._parse_position(text)

    def validate_and_apply(self, move):
        if move is None:
            return None
        row, col = move
        if not self._is_valid_move(row, col):
            return None
        color = BLACK if self._is_player1_turn() else WHITE
        self.board.place_piece(row, col, color)
        return {"row": row, "col": col, "color": color}

    def revert_move(self, record):
        self.board.place_piece(record["row"], record["col"], EMPTY)

    def format_move(self, record):
        return f"{COLUMN_LETTERS[record['col']]}{record['row'] + 1}"

    def is_win(self, record):
        return self._check_win(record["row"], record["col"])

    def is_draw(self):
        return self.board.is_full()

    def side_label(self, player):
        return "黑子" if self._is_player1(player) else "白子"

    def after_move(self, record):
        row, col, color = record["row"], record["col"], record["color"]
        warning = None
        for d_row, d_col in DIRECTIONS:
            length = self._line_length(row, col, d_row, d_col, color)
            if length >= WIN_LENGTH - 1:
                warning = "【四连警告】出现四连，请注意防守！"
                break
            if (length == WIN_LENGTH - 2
                    and self._open_ends(row, col, d_row, d_col, color) == 2):
                warning = "【三连预警】出现活三，对方需要及时防守。"
        if warning:
            print(warning)

    def render(self):
        return self.board.render(self._style())
