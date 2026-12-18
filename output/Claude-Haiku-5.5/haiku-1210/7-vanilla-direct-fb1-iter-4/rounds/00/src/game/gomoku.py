"""Gomoku (five-in-a-row) battle module on a 15x15 board."""
import re

from game.base import BaseBattle
from utils.display import render_board

BOARD_SIZE = 15
COLUMNS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
SYMBOLS = {BLACK: "●", WHITE: "○", None: "+"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
POSITION_PATTERN = re.compile(r"\s*([A-Oa-o])\s*(\d{1,2})\s*")


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def render(self, style):
        cells = [[SYMBOLS[self.grid[r][c]] for c in range(self.size)]
                 for r in range(self.size)]
        return render_board(cells, [str(r + 1) for r in range(self.size)],
                            list(COLUMNS[:self.size]), style=style, cell_width=1)


class GomokuGame(BaseBattle):
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self.current_color = BLACK

    # ----- coordinate handling -----
    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.fullmatch(text)
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return (row, col)

    @staticmethod
    def _format_cell(row, col):
        return "%s%d" % (COLUMNS[col], row + 1)

    def _in_bounds(self, row, col):
        return 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not self._in_bounds(row, col):
            return False
        return self.board.grid[row][col] is None

    # ----- win detection -----
    def _dfs_count(self, row, col, dr, dc, color):
        """Count consecutive same-colour stones starting from (row, col) in one direction."""
        r, c = row + dr, col + dc
        if self._in_bounds(r, c) and self.board.grid[r][c] == color:
            return 1 + self._dfs_count(r, c, dr, dc, color)
        return 0

    def _check_win(self, row, col):
        color = self.board.grid[row][col]
        if color is None:
            return False
        for dr, dc in DIRECTIONS:
            length = 1 + self._dfs_count(row, col, dr, dc, color) \
                + self._dfs_count(row, col, -dr, -dc, color)
            if length >= 5:
                return True
        return False

    def _analyze_line(self, row, col, color):
        """Pre-check lines through (row, col): returns "five", "four", "three" or None."""
        result = None
        for dr, dc in DIRECTIONS:
            fwd = self._dfs_count(row, col, dr, dc, color)
            back = self._dfs_count(row, col, -dr, -dc, color)
            length = 1 + fwd + back
            if length >= 5:
                return "five"
            open_ends = 0
            for step in (fwd + 1, -(back + 1)):
                r, c = row + dr * step, col + dc * step
                if self._in_bounds(r, c) and self.board.grid[r][c] is None:
                    open_ends += 1
            if length == 4 and open_ends >= 1:
                result = "four"
            elif length == 3 and open_ends == 2 and result is None:
                result = "three"
        return result

    def _winning_cells(self, color):
        """Empty cells where `color` would complete five in a row."""
        cells = []
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                if self.board.grid[r][c] is None:
                    self.board.grid[r][c] = color
                    win = self._check_win(r, c)
                    self.board.grid[r][c] = None
                    if win:
                        cells.append((r, c))
        return cells

    # ----- BaseBattle hooks -----
    def current_player(self):
        return self.player1 if self.current_color == BLACK else self.player2

    def side_label(self, player):
        return "黑●" if player is self.player1 else "白○"

    def board_text(self, style):
        return self.board.render(style)

    def parse_move(self, text):
        return self._parse_position(text)

    def validate_move(self, move):
        return self._is_valid_move(*move)

    def execute_move(self, move):
        row, col = move
        self.board.place_piece(row, col, self.current_color)
        self.current_color = WHITE if self.current_color == BLACK else BLACK

    def revert_move(self, move):
        row, col = move
        color = self.board.grid[row][col]
        self.board.place_piece(row, col, None)
        self.current_color = color

    def move_token(self, move):
        row, col = move
        return self._format_cell(row, col)

    def token_to_move(self, token):
        return self._parse_position(token)

    def check_outcome(self):
        row, col = self.move_stack[-1]
        color = self.board.grid[row][col]
        if self._check_win(row, col):
            return self.player1 if color == BLACK else self.player2
        if len(self.move_stack) >= BOARD_SIZE * BOARD_SIZE:
            return "draw"
        return None

    def after_move_hint(self):
        hints = []
        row, col = self.move_stack[-1]
        mover = self.board.grid[row][col]
        pattern = self._analyze_line(row, col, mover)
        if pattern == "four":
            hints.append("提示: 己方形成冲四，对方必须立即应对。")
        elif pattern == "three":
            hints.append("提示: 己方形成活三，注意后续进攻。")
        threats = self._winning_cells(self.current_color)
        if threats:
            spots = ", ".join(self._format_cell(r, c) for r, c in threats[:5])
            hints.append("警告: 对方下一手可连成五子，必须防守，关键点: %s" % spots)
        return hints
