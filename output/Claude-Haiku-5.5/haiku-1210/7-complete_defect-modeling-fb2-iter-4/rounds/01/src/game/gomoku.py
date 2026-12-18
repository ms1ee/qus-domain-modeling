"""Gomoku (five-in-a-row) battle module."""

import re

from game.base import BaseGame
from game.render import render_grid

GOMOKU_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
EMPTY_MARK = "+"
BLACK_STONE = "●"
WHITE_STONE = "○"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
_NOTATION_PATTERN = re.compile(r"^([A-Za-z])\s*(\d{1,2})$")


def parse_gomoku_notation(text):
    """Parse a coordinate such as 'A10' into a 0-based (row, col); None if invalid."""
    if not isinstance(text, str):
        return None
    match = _NOTATION_PATTERN.match(text.strip())
    if not match:
        return None
    letter = match.group(1).upper()
    if letter not in COLUMN_LETTERS:
        return None
    row = int(match.group(2)) - 1
    col = COLUMN_LETTERS.index(letter)
    if not 0 <= row < GOMOKU_SIZE:
        return None
    return row, col


def format_gomoku_notation(row, col):
    return f"{COLUMN_LETTERS[col]}{row + 1}"


class GomokuBoard:
    """15x15 board. grid[row][col] holds a stone symbol or None."""

    def __init__(self, size=GOMOKU_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.columns

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def to_cells(self):
        return [[EMPTY_MARK if cell is None else cell for cell in line] for line in self.grid]


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager=None, game_id=None):
        super().__init__(player1, player2, db_manager, config_manager, game_id)
        self.board = GomokuBoard()
        self._stack = []
        self.last_warning = None

    @property
    def turn_piece(self):
        """Player1 plays black stones (first move), player2 plays white."""
        return BLACK_STONE if self.turn_player is self.player1 else WHITE_STONE

    def _parse_position(self, text):
        return parse_gomoku_notation(text)

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    def _count_line(self, row, col, dr, dc, piece):
        """DFS over connected identical stones through (row, col) along one axis."""
        visited = set()

        def dfs(r, c):
            if (r, c) in visited or not self.board.in_bounds(r, c):
                return 0
            if self.board.get_piece(r, c) != piece:
                return 0
            visited.add((r, c))
            return 1 + dfs(r + dr, c + dc) + dfs(r - dr, c - dc)

        return dfs(row, col)

    def _check_win(self, row, col):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        return any(self._count_line(row, col, dr, dc, piece) >= 5 for dr, dc in DIRECTIONS)

    def _line_ends(self, row, col, dr, dc, piece):
        r, c = row, col
        while self.board.in_bounds(r - dr, c - dc) and self.board.get_piece(r - dr, c - dc) == piece:
            r, c = r - dr, c - dc
        start = (r, c)
        r, c = row, col
        while self.board.in_bounds(r + dr, c + dc) and self.board.get_piece(r + dr, c + dc) == piece:
            r, c = r + dr, c + dc
        return start, (r, c)

    def _threat_warning(self, row, col):
        """Advanced warnings for fours (and open threes) through the last stone."""
        piece = self.board.get_piece(row, col)
        for dr, dc in DIRECTIONS:
            start, end = self._line_ends(row, col, dr, dc, piece)
            length = max(abs(end[0] - start[0]), abs(end[1] - start[1])) + 1
            if length >= 5:
                continue
            before = (start[0] - dr, start[1] - dc)
            after = (end[0] + dr, end[1] + dc)
            open_ends = sum(1 for r, c in (before, after)
                            if self.board.in_bounds(r, c) and self.board.get_piece(r, c) is None)
            if length == 4 and open_ends == 2:
                return "活四警告：对手下一手可能形成五连，请立即防守"
            if length == 4 and open_ends == 1:
                return "冲四警告：请注意防守"
            if length == 3 and open_ends == 2:
                return "活三提示：注意对手的进攻"
        return None

    def _place(self, row, col):
        if self.finished or not self._is_valid_move(row, col):
            return False
        piece = self.turn_piece
        self.board.place_piece(row, col, piece)
        self._stack.append((row, col))
        self.last_warning = None
        self._record_move(format_gomoku_notation(row, col))
        if self._check_win(row, col):
            self._finish(self.turn_player, "five_in_a_row")
            return True
        if self.board.is_full():
            self._finish(None, "draw")
            return True
        self.last_warning = self._threat_warning(row, col)
        self._switch_turn()
        return True

    def _handle_move_input(self, text):
        position = self._parse_position(text)
        if position is None:
            self.output_func("坐标无效：请输入列字母加行号，例如 H8（列 A-O，行 1-15）。")
            return
        row, col = position
        if not self._is_valid_move(row, col):
            self.output_func("该位置已有棋子，无法落子。")
            return
        self._place(row, col)
        if self.last_warning and not self.finished:
            self.output_func(f"【警告】{self.last_warning}")

    def _undo_last(self):
        if not self._stack:
            return False
        row, col = self._stack.pop()
        self.board.place_piece(row, col, None)
        self._switch_turn()
        return True

    def _replay_move(self, notation):
        position = self._parse_position(notation)
        if position is None:
            return False
        return self._place(*position)

    def render(self):
        labels = [str(i + 1) for i in range(GOMOKU_SIZE)]
        header = (f"五子棋 | 已下 {len(self.notations)} 手 | "
                  f"●黑 {self.player1.name} vs ○白 {self.player2.name} | "
                  f"轮到: {self.turn_player.name}")
        body = render_grid(self.board.to_cells(), list(COLUMN_LETTERS), labels, self.display_style())
        return header + "\n" + body
