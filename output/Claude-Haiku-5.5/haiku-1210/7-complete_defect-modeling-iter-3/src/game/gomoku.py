"""Gomoku (five-in-a-row) game: 15x15 board, DFS based win and threat detection."""

import re

from game.base_game import BaseGame, render_grid

BOARD_SIZE = 15
BLACK = 1
WHITE = 2
WIN_LENGTH = 5
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
POSITION_PATTERN = re.compile(r"([A-O])(\d{1,2})")


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.columns

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a stone (BLACK/WHITE). None clears the cell."""
        self.grid[row][col] = piece

    def is_empty(self, row, col):
        return self.grid[row][col] is None

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"
    EXAMPLE_MOVE = "H8"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self._move_stack = []

    # ----- coordinates ---------------------------------------------------------
    def _in_bounds(self, row, col):
        return self.board.in_bounds(row, col)

    def _parse(self, text):
        return self._parse_position(text)

    def _parse_position(self, text):
        """Parse 'A10' style coordinates (column A-O, row 1-15) into 0-based (row, col)."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.fullmatch(text.strip().upper())
        if match is None:
            return None
        col = COLUMN_LETTERS.index(match.group(1))
        row = int(match.group(2)) - 1
        if not self._in_bounds(row, col):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self._in_bounds(row, col) and self.board.is_empty(row, col)

    def _check_move(self, move):
        if move is None:
            return "坐标格式无效，请输入如 H8 的坐标（列 A-O，行 1-15）。"
        row, col = move
        if not self._in_bounds(row, col):
            return "坐标超出棋盘范围。"
        if not self.board.is_empty(row, col):
            return "该位置已有棋子。"
        return None

    # ----- win and threat detection (DFS) ---------------------------------------
    def _dfs_run(self, row, col, dr, dc, color, length=0):
        """Depth-first walk along one direction counting consecutive stones of `color`.
        Returns (run length, last position of the run); the start cell is excluded."""
        nr, nc = row + dr, col + dc
        if not self._in_bounds(nr, nc) or self.board.get_piece(nr, nc) != color:
            return length, (row, col)
        return self._dfs_run(nr, nc, dr, dc, color, length + 1)

    def _line_stats(self, row, col, dr, dc, color):
        """Return (total stones in the line through (row, col), number of open ends)."""
        forward, fend = self._dfs_run(row, col, dr, dc, color)
        backward, bend = self._dfs_run(row, col, -dr, -dc, color)
        total = 1 + forward + backward
        open_ends = 0
        for r, c in ((fend[0] + dr, fend[1] + dc), (bend[0] - dr, bend[1] - dc)):
            if self._in_bounds(r, c) and self.board.is_empty(r, c):
                open_ends += 1
        return total, open_ends

    def _check_win(self, row, col):
        color = self.board.get_piece(row, col)
        if color is None:
            return False
        for dr, dc in DIRECTIONS:
            total, _ = self._line_stats(row, col, dr, dc, color)
            if total >= WIN_LENGTH:
                return True
        return False

    def _threat_messages(self, row, col):
        """Three-move advanced warnings after a stone is placed at (row, col)."""
        color = self.board.get_piece(row, col)
        name = "黑方" if color == BLACK else "白方"
        messages = []
        for dr, dc in DIRECTIONS:
            total, opens = self._line_stats(row, col, dr, dc, color)
            if total == 4 and opens >= 1:
                messages.append(f"【预警】{name}出现四连（冲四），下一手可能形成五连！")
            elif total == 3 and opens == 2:
                messages.append(f"【预警】{name}出现活三，可能发展为活四。")
        return messages

    @staticmethod
    def _shape_score(total, opens):
        if total >= WIN_LENGTH:
            return 100000
        if total == 4:
            return 10000 if opens >= 1 else 500
        if total == 3:
            return 1000 if opens == 2 else (100 if opens == 1 else 0)
        if total == 2 and opens == 2:
            return 50
        return 0

    def _position_score(self, row, col, color):
        self.board.place_piece(row, col, color)
        try:
            return sum(self._shape_score(*self._line_stats(row, col, dr, dc, color))
                       for dr, dc in DIRECTIONS)
        finally:
            self.board.place_piece(row, col, None)

    # ----- rules and state -------------------------------------------------------
    def _current_color(self):
        return BLACK if self.turn_index == 0 else WHITE

    def _apply(self, move):
        row, col = move
        color = self._current_color()
        self.board.place_piece(row, col, color)
        self._move_stack.append((row, col))
        self.pending_messages.extend(self._threat_messages(row, col))
        if self._check_win(row, col):
            return "win"
        if self.board.is_full():
            return "draw"
        return None

    def _undo(self):
        row, col = self._move_stack.pop()
        self.board.place_piece(row, col, None)
        return True

    def _notation(self, move):
        row, col = move
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _side_label(self, index):
        return "黑●" if index == 0 else "白○"

    # ----- presentation -----------------------------------------------------------
    def _render(self):
        cells = [[SYMBOLS[self.board.grid[r][c]] for c in range(BOARD_SIZE)]
                 for r in range(BOARD_SIZE)]
        labels = [str(i + 1) for i in range(BOARD_SIZE)]
        return render_grid(list(COLUMN_LETTERS), labels, cells, self._style())

    def _tip(self):
        color = self._current_color()
        enemy = WHITE if color == BLACK else BLACK
        best = None
        best_score = None
        for row in range(BOARD_SIZE):
            for col in range(BOARD_SIZE):
                if not self.board.is_empty(row, col):
                    continue
                score = (self._position_score(row, col, color)
                         + 0.9 * self._position_score(row, col, enemy)
                         - 0.01 * (abs(row - 7) + abs(col - 7)))
                if best_score is None or score > best_score:
                    best, best_score = (row, col), score
        if best is None:
            return "棋盘已满，无可用提示。"
        return f"建议落子 {self._notation(best)}（攻防综合评分 {best_score:.0f}）"
