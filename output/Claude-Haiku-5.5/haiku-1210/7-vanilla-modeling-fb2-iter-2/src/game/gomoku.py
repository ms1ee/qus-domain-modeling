"""Gomoku (five-in-a-row) board, rules and battle flow."""

import re

from game.base import BaseBattle

BOARD_SIZE = 15
WIN_LENGTH = 5
BLACK = "B"
WHITE = "W"
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
LINE_DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
COORD_PATTERN = re.compile(r"([A-Oa-o])(\d{1,2})")
BLACK_VALUES = (BLACK, "b", "X", "x", 1, "1", "black")
WHITE_VALUES = (WHITE, "w", "O", "o", 2, "2", "white")


def parse_coordinate(text, size=BOARD_SIZE):
    """Parse 'A10' into (row, col). Row label 1 is at the bottom (row index size-1).

    Returns None when the text is not a valid on-board coordinate.
    """
    if not isinstance(text, str):
        return None
    match = COORD_PATTERN.fullmatch(text.strip())
    if match is None:
        return None
    col = COLUMN_LETTERS.index(match.group(1).upper())
    label = int(match.group(2))
    if col >= size or not 1 <= label <= size:
        return None
    return size - label, col


def format_coordinate(row, col, size=BOARD_SIZE):
    return f"{COLUMN_LETTERS[col]}{size - row}"


def _symbol_for(piece):
    if piece is None:
        return "+"
    if piece in BLACK_VALUES:
        return "●"
    return "○"


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.columns

    def place_piece(self, row, col, piece):
        """Place any piece value on the board; None clears the cell."""
        if not self.in_bounds(row, col):
            raise ValueError("position out of bounds")
        self.grid[row][col] = piece


class GomokuGame(BaseBattle):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()

    # ----- rule helpers -----------------------------------------------
    def _parse_position(self, text):
        return parse_coordinate(text, BOARD_SIZE)

    def _is_valid_move(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        return self.board.grid[row][col] is None

    def _line_info(self, row, col, dr, dc, color):
        """DFS over the line through (row, col) in direction (dr, dc).

        Returns (connected stone count, number of open end points).
        """
        visited = {(row, col)}
        stack = [(row, col)]
        open_cells = set()
        while stack:
            r, c = stack.pop()
            for sign in (1, -1):
                nr, nc = r + sign * dr, c + sign * dc
                if not self.board.in_bounds(nr, nc) or (nr, nc) in visited:
                    continue
                cell = self.board.grid[nr][nc]
                if cell is not None and cell == color:
                    visited.add((nr, nc))
                    stack.append((nr, nc))
                elif cell is None:
                    open_cells.add((nr, nc))
        return len(visited), len(open_cells)

    def _check_win(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        color = self.board.grid[row][col]
        if color is None:
            return False
        for dr, dc in LINE_DIRECTIONS:
            length, _ = self._line_info(row, col, dr, dc, color)
            if length >= WIN_LENGTH:
                return True
        return False

    def _threat_warnings(self, row, col):
        color = self.board.grid[row][col]
        messages = []
        if color is None:
            return messages
        for dr, dc in LINE_DIRECTIONS:
            length, opens = self._line_info(row, col, dr, dc, color)
            if length == 4 and opens >= 1:
                messages.append("【警告】形成四连（冲四），对方需立即防守！")
            elif length == 3 and opens == 2:
                messages.append("【提示】形成活三，注意形势变化。")
        return list(dict.fromkeys(messages))

    # ----- BaseBattle hooks -------------------------------------------
    def parse_move(self, text):
        return self._parse_position(text)

    def parse_error_message(self):
        return "坐标格式错误，请输入如 A10 的坐标（列 A-O，行 1-15）。"

    def is_valid_move(self, move, side):
        return self._is_valid_move(*move)

    def apply_move(self, move, side):
        row, col = move
        self.board.place_piece(row, col, BLACK if side == 0 else WHITE)
        return None

    def undo_move_on_board(self, move, side, token):
        row, col = move
        self.board.place_piece(row, col, None)

    def format_move(self, move):
        return format_coordinate(move[0], move[1], BOARD_SIZE)

    def check_victory(self, move, side):
        return self._check_win(*move)

    def check_warnings(self, move, side):
        return self._threat_warnings(*move)

    def is_board_full(self):
        return len(self.moves) >= BOARD_SIZE * BOARD_SIZE

    def side_name(self, index):
        return "黑子" if index == 0 else "白子"

    def render_board(self):
        style = self._display_style()
        width = {"compact": 1, "standard": 2, "expanded": 4}.get(style, 2)
        lines = ["   " + "".join(COLUMN_LETTERS[c].ljust(width) for c in range(BOARD_SIZE))]
        for r in range(BOARD_SIZE):
            label = BOARD_SIZE - r
            row_text = "".join(
                _symbol_for(self.board.grid[r][c]).ljust(width) for c in range(BOARD_SIZE)
            )
            lines.append(f"{label:>2} {row_text}".rstrip())
        return "\n".join(lines)
