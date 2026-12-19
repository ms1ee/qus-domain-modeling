"""Gomoku (five-in-a-row) battle module."""

import re

from game.base import BaseBattle

BOARD_SIZE = 15
WIN_LENGTH = 5
BLACK = "black"
WHITE = "white"
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
EMPTY_SYMBOL = "+"
SYMBOLS = {BLACK: "●", WHITE: "○"}


def parse_gomoku_notation(text):
    """Parse a coordinate such as 'A10' into a 0-based (row, col), or None."""
    if not isinstance(text, str):
        return None
    match = re.fullmatch(r"\s*([A-Oa-o])\s*(\d{1,2})\s*", text)
    if not match:
        return None
    col = COLUMN_LETTERS.index(match.group(1).upper())
    row = int(match.group(2)) - 1
    if not 0 <= row < BOARD_SIZE:
        return None
    return row, col


def format_gomoku_notation(row, col):
    return "%s%d" % (COLUMN_LETTERS[col], row + 1)


class GomokuBoard:
    """15x15 Gomoku board. grid[row][col] holds 'black', 'white' or None."""

    def __init__(self, size=BOARD_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.columns

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def is_empty(self, row, col):
        return self.in_bounds(row, col) and self.grid[row][col] is None

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        separator = {"compact": "", "expanded": "  "}.get(style, " ")
        letters = COLUMN_LETTERS[: self.columns]
        lines = ["   " + separator.join(letters)]
        for row in range(self.rows):
            cells = [SYMBOLS.get(self.grid[row][col], EMPTY_SYMBOL) for col in range(self.columns)]
            lines.append("%2d " % (row + 1) + separator.join(cells))
        return "\n".join(lines)


class GomokuGame(BaseBattle):
    """Gomoku battle. Constructing the game neither starts it nor reads input."""

    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"
    SIDES = (BLACK, WHITE)
    SIDE_NAMES = {BLACK: "黑方(●)", WHITE: "白方(○)"}

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)

    def _create_board(self):
        return GomokuBoard()

    def _parse_position(self, text):
        return parse_gomoku_notation(text)

    def _parse_move(self, text):
        return self._parse_position(text)

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not isinstance(row, int) or not isinstance(col, int):
            return False
        return self.board.is_empty(row, col)

    def _check_move(self, payload, side):
        row, col = payload
        if not self._is_valid_move(row, col):
            return "该位置已有棋子或对局已结束"
        return None

    def _payload_to_notation(self, payload):
        return format_gomoku_notation(payload[0], payload[1])

    def _apply_notation(self, notation, side):
        parsed = parse_gomoku_notation(notation)
        if parsed is None:
            return
        self.board.place_piece(parsed[0], parsed[1], side)

    def _after_move(self, payload, side):
        row, col = payload
        if self._check_win(row, col):
            return side, "win"
        if self.board.is_full():
            return None, "draw"
        threats = self._immediate_threats(self.opponent(side))
        if threats:
            names = ", ".join(format_gomoku_notation(r, c) for r, c in threats)
            print("警告: 对方在 %s 处可形成五连，请注意防守!" % names)
        return None

    def _dfs_count(self, row, col, d_row, d_col, piece, visited):
        """Depth-first walk along one direction counting consecutive same-colour stones."""
        next_row, next_col = row + d_row, col + d_col
        if (next_row, next_col) in visited:
            return 0
        if self.board.get_piece(next_row, next_col) != piece:
            return 0
        visited.add((next_row, next_col))
        return 1 + self._dfs_count(next_row, next_col, d_row, d_col, piece, visited)

    def _check_win(self, row, col):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        for d_row, d_col in DIRECTIONS:
            visited = {(row, col)}
            count = 1
            count += self._dfs_count(row, col, d_row, d_col, piece, visited)
            count += self._dfs_count(row, col, -d_row, -d_col, piece, visited)
            if count >= WIN_LENGTH:
                return True
        return False

    def _immediate_threats(self, side):
        """Pre-check: empty cells where the given side would complete five in a row."""
        threats = []
        for row in range(BOARD_SIZE):
            for col in range(BOARD_SIZE):
                if not self.board.is_empty(row, col):
                    continue
                self.board.place_piece(row, col, side)
                try:
                    if self._check_win(row, col):
                        threats.append((row, col))
                finally:
                    self.board.place_piece(row, col, None)
        return threats
