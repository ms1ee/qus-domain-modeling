"""Gomoku (five-in-a-row) game: 15x15 board, DFS win/threat detection, undo and forfeit."""

import re

from game.base import BaseGame
from ui.display import render_board

BOARD_SIZE = 15
EMPTY = 0
BLACK = 1
WHITE = 2
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
FOUR_THREAT = 4
OPEN_THREE = 3

_POSITION_RE = re.compile(r"^([A-Oa-o])([0-9]{1,2})$")


def parse_gomoku_position(text):
    """Parse coordinates such as 'A10' into 0-based (row, col), or None if invalid."""
    if not isinstance(text, str):
        return None
    match = _POSITION_RE.match(text.strip())
    if not match:
        return None
    col = COLUMN_LETTERS.index(match.group(1).upper())
    row = int(match.group(2)) - 1
    if not (0 <= row < BOARD_SIZE):
        return None
    return row, col


def format_gomoku_position(row, col):
    return f"{COLUMN_LETTERS[col]}{row + 1}"


class GomokuBoard:
    """15x15 grid. 0 = empty, otherwise the piece value of the owner."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError("position outside the board")
        self.grid[row][col] = EMPTY if piece is None else piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_empty(self, row, col):
        return self.in_bounds(row, col) and self.grid[row][col] == EMPTY

    def is_full(self):
        return all(cell != EMPTY for row in self.grid for cell in row)

    def _dfs(self, row, col, dr, dc, color):
        """Depth-first count of consecutive same-colour stones starting at (row, col)."""
        if not self.in_bounds(row, col) or self.grid[row][col] != color:
            return 0
        return 1 + self._dfs(row + dr, col + dc, dr, dc, color)

    def line_length(self, row, col):
        """Longest consecutive line through (row, col) in any of the four directions."""
        color = self.grid[row][col]
        if color == EMPTY:
            return 0
        best = 0
        for dr, dc in DIRECTIONS:
            forward = self._dfs(row + dr, col + dc, dr, dc, color)
            backward = self._dfs(row - dr, col - dc, -dr, -dc, color)
            best = max(best, 1 + forward + backward)
        return best


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋 Gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)
        self._last_move = None

    # ------------------------------------------------------------------
    # rule helpers
    # ------------------------------------------------------------------
    def _parse_position(self, text):
        return parse_gomoku_position(text)

    def _is_valid_move(self, row, col):
        return self.board.is_empty(row, col)

    def _check_win(self, row, col):
        """True if the piece at (row, col) forms five or more in a row."""
        return self.board.line_length(row, col) >= WIN_LENGTH

    def _current_piece(self):
        return BLACK if self.current_side == 0 else WHITE

    # ------------------------------------------------------------------
    # BaseGame hooks
    # ------------------------------------------------------------------
    def _execute_move(self, text):
        pos = self._parse_position(text)
        if pos is None:
            return "坐标格式错误，请输入类似 A10 的坐标（列 A-O，行 1-15）。"
        row, col = pos
        if not self._is_valid_move(row, col):
            return "该位置已有棋子，不能重复落子。"

        mover = self.current_player()
        token = format_gomoku_position(row, col)
        self.board.place_piece(row, col, self._current_piece())
        self.moves.append(token)
        self._last_move = (row, col)
        self._log(f"{mover.name} 落子 {token}")

        if self._check_win(row, col):
            self._finish(mover, "five in a row")
            return None
        if self.board.is_full():
            self._finish(None, "draw: board is full")
            return None

        length = self.board.line_length(row, col)
        if length >= FOUR_THREAT:
            print("⚠ 四连威胁: 对手下一步可能形成五连，请注意防守！")
        elif length == OPEN_THREE:
            print("提示: 出现三连，请注意对手的进攻。")

        self.current_side ^= 1
        return None

    def _undo_last(self):
        if self._last_move is None:
            return "没有可以撤销的步骤（只能撤销上一步）。"
        row, col = self._last_move
        self.board.place_piece(row, col, None)
        self.moves.pop()
        self._last_move = None
        self.current_side ^= 1
        self._log("撤销上一步")
        return None

    def _render_board(self):
        cells = [[SYMBOLS[cell] for cell in row] for row in self.board.grid]
        row_labels = [str(i + 1) for i in range(BOARD_SIZE)]
        col_labels = list(COLUMN_LETTERS)
        return render_board(cells, row_labels, col_labels, self._style())
