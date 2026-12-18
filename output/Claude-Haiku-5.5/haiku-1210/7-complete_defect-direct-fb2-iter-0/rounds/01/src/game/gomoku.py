"""Gomoku (five-in-a-row) battle module on a 15x15 board."""
import re

from game.base import BaseGame

BOARD_SIZE = 15
EMPTY = 0
BLACK = 1
WHITE = 2
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
EMPTY_SYMBOL = "+"
BLACK_SYMBOL = "●"
WHITE_SYMBOL = "○"
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
POSITION_PATTERN = re.compile(r"^([A-Za-z])\s*(\d{1,2})$")
WIN_LENGTH = 5


def normalize_piece(piece):
    """Map accepted piece representations to EMPTY / BLACK / WHITE."""
    if piece is None or piece == EMPTY or piece in ("", ".", "+"):
        return EMPTY
    if piece in (BLACK, "B", "b", "X", "x", "●", "black"):
        return BLACK
    if piece in (WHITE, "W", "w", "O", "o", "○", "white"):
        return WHITE
    raise ValueError(f"Unknown gomoku piece: {piece!r}")


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError("position out of board")
        self.grid[row][col] = normalize_piece(piece)

    def is_full(self):
        return all(cell != EMPTY for row in self.grid for cell in row)

    def clear(self):
        self.grid = [[EMPTY] * self.size for _ in range(self.size)]

    def render_lines(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        symbols = {EMPTY: EMPTY_SYMBOL, BLACK: BLACK_SYMBOL, WHITE: WHITE_SYMBOL}
        lines = ["   " + sep.join(COLUMN_LETTERS[:self.size])]
        for r in range(self.size):
            cells = [symbols[self.grid[r][c]] for c in range(self.size)]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
        return lines


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_TITLE = "Gomoku"
    SIDE_LABELS = ("Black ●", "White ○")
    HELP_TEXT = (
        "Enter a coordinate such as H8 (column A-O, row 1-15).\n"
        "Commands: undo (last move only) | forfeit | log | help | quit (save & exit)"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)

    # ----- coordinate handling -----
    def _parse_position(self, text):
        """Parse 'A10' style text into 0-based (row, col). Returns None if invalid."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.find(match.group(1).upper())
        row = int(match.group(2)) - 1
        if col < 0 or not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) == EMPTY

    # ----- win / threat detection (DFS) -----
    def _dfs_run(self, row, col, dr, dc, color):
        """Depth-first walk counting consecutive stones of `color` in one direction."""
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.get_piece(nr, nc) != color:
            return 0
        return 1 + self._dfs_run(nr, nc, dr, dc, color)

    def _line_info(self, row, col, dr, dc, color):
        """Return (run length through (row, col), number of open ends)."""
        forward = self._dfs_run(row, col, dr, dc, color)
        backward = self._dfs_run(row, col, -dr, -dc, color)
        length = 1 + forward + backward
        open_ends = 0
        end_f = (row + dr * (forward + 1), col + dc * (forward + 1))
        end_b = (row - dr * (backward + 1), col - dc * (backward + 1))
        for r, c in (end_f, end_b):
            if self.board.in_bounds(r, c) and self.board.get_piece(r, c) == EMPTY:
                open_ends += 1
        return length, open_ends

    def _check_win(self, row, col):
        color = self.board.get_piece(row, col)
        if color == EMPTY:
            return False
        return any(self._line_info(row, col, dr, dc, color)[0] >= WIN_LENGTH
                   for dr, dc in DIRECTIONS)

    def _threat_level(self, row, col):
        """Pre-check: 'four' for a four with an open end, 'three' for an open three."""
        color = self.board.get_piece(row, col)
        level = None
        for dr, dc in DIRECTIONS:
            length, open_ends = self._line_info(row, col, dr, dc, color)
            if length >= 4 and open_ends >= 1:
                return "four"
            if length == 3 and open_ends == 2:
                level = "three"
        return level

    # ----- BaseGame hooks -----
    def _apply_move(self, text):
        position = self._parse_position(text)
        if position is None:
            return False, "坐标格式错误或超出棋盘范围（示例：H8，列 A-O，行 1-15）。", None, None
        row, col = position
        if not self._is_valid_move(row, col):
            return False, "该位置已有棋子，无法落子。", None, None
        color = BLACK if self.side == 0 else WHITE
        self.board.place_piece(row, col, color)
        notation = f"{COLUMN_LETTERS[col]}{row + 1}"
        record = {"row": row, "col": col, "color": color, "side": self.side}
        message = f"{notation} placed."
        threat = self._threat_level(row, col)
        if threat == "four":
            message += " Warning: four-in-a-row threat!"
        elif threat == "three":
            message += " Advisory: open three."
        return True, message, notation, record

    def _revert(self, record):
        self.board.place_piece(record["row"], record["col"], EMPTY)

    def _winner_after_move(self, record):
        if self._check_win(record["row"], record["col"]):
            return record["side"]
        return None

    def _is_draw(self):
        return self.board.is_full()

    def render(self):
        for line in self.board.render_lines(self.display_style()):
            print(line)
