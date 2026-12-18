"""Gomoku (five-in-a-row) battle module with DFS-based line detection."""

import re

from game.base_game import BaseGame, MoveError

SIZE = 15
COL_LETTERS = "ABCDEFGHIJKLMNO"
BLACK_SYMBOL = "●"
WHITE_SYMBOL = "○"
EMPTY_SYMBOL = "+"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
_POSITION_RE = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")
_PIECE_ALIASES = {"B": "B", "●": "B", "X": "B", "W": "W", "○": "W", "O": "W"}


class GomokuBoard:
    """15x15 board. grid[row][col] holds 'B' (black), 'W' (white) or None. Row 0 is the bottom line."""

    def __init__(self, size=SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError("position out of range")
        if piece is None:
            self.grid[row][col] = None
            return
        if not isinstance(piece, str) or piece not in _PIECE_ALIASES:
            raise ValueError("unknown piece: %r" % (piece,))
        self.grid[row][col] = _PIECE_ALIASES[piece]

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        width = {"compact": 1, "expanded": 3}.get(style, 2)
        symbols = {None: EMPTY_SYMBOL, "B": BLACK_SYMBOL, "W": WHITE_SYMBOL}
        lines = ["   " + "".join(COL_LETTERS[c].ljust(width) for c in range(self.size)).rstrip()]
        for row in range(self.size - 1, -1, -1):
            cells = "".join(symbols[self.grid[row][c]].ljust(width) for c in range(self.size))
            lines.append(("%2d " % (row + 1)) + cells.rstrip())
            if style == "expanded" and row > 0:
                lines.append("")
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"
    SIDE_LABELS = {1: "黑●", 2: "白○"}

    def __init__(self, player1, player2, db_manager, config_manager=None,
                 input_func=None, output_func=None):
        super().__init__(player1, player2, db_manager, config_manager, input_func, output_func)
        self.board = GomokuBoard(SIZE)

    # ----- coordinates -------------------------------------------------
    def _parse_position(self, text):
        """Parse 'A10' style text into 0-based (row, col). Returns None when invalid."""
        if not isinstance(text, str):
            return None
        match = _POSITION_RE.match(text.strip())
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < SIZE and 0 <= col < SIZE):
            return None
        return row, col

    @staticmethod
    def _format_position(row, col):
        return "%s%d" % (COL_LETTERS[col], row + 1)

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) is None

    # ----- DFS line analysis ------------------------------------------
    def _line_length(self, row, col, dr, dc, color):
        """Depth-first search along one line direction, counting connected stones of colour."""
        visited = {(row, col)}
        stack = [(row, col)]
        while stack:
            cur_row, cur_col = stack.pop()
            for sign in (1, -1):
                nr = cur_row + sign * dr
                nc = cur_col + sign * dc
                if (nr, nc) in visited or not self.board.in_bounds(nr, nc):
                    continue
                if self.board.get_piece(nr, nc) == color:
                    visited.add((nr, nc))
                    stack.append((nr, nc))
        return len(visited)

    def _check_win(self, row, col):
        color = self.board.get_piece(row, col)
        if color is None:
            return False
        for dr, dc in DIRECTIONS:
            if self._line_length(row, col, dr, dc, color) >= 5:
                return True
        return False

    def _threat_count(self, row, col, color):
        """Number of directions where the stone at (row, col) forms a line of four or more."""
        return sum(1 for dr, dc in DIRECTIONS if self._line_length(row, col, dr, dc, color) >= 4)

    # ----- BaseGame hooks ----------------------------------------------
    def _side_piece(self, side):
        return "B" if side == 1 else "W"

    def _try_move(self, text):
        position = self._parse_position(text)
        if position is None:
            raise MoveError("坐标格式错误, 请输入类似 H8 的坐标 (列 A-O, 行 1-15)。")
        row, col = position
        if not self._is_valid_move(row, col):
            raise MoveError("该位置不可落子 (越界或已有棋子)。")
        self.board.place_piece(row, col, self._side_piece(self.current_side))
        return self._format_position(row, col), (row, col)

    def _replay_move(self, notation):
        position = self._parse_position(notation)
        if position is None or not self._is_valid_move(*position):
            raise MoveError("对局记录损坏: %s" % notation)
        row, col = position
        self.board.place_piece(row, col, self._side_piece(self.current_side))
        return row, col

    def _undo_board(self, undo_data):
        row, col = undo_data
        self.board.place_piece(row, col, None)

    def _check_end(self, side, undo_data):
        row, col = undo_data
        if self._check_win(row, col):
            return side, "win"
        if self.board.is_full():
            return None, "draw"
        threats = self._threat_count(row, col, self.board.get_piece(row, col))
        if threats:
            self._say("提示: 该落子形成了冲四威胁。")
        return None

    def _tip_text(self):
        own = self._side_piece(self.current_side)
        opp = "W" if own == "B" else "B"
        best = None
        best_score = -1
        best_own = best_opp = 0
        for row in range(SIZE):
            for col in range(SIZE):
                if self.board.get_piece(row, col) is not None:
                    continue
                own_len = max(self._line_length(row, col, dr, dc, own) for dr, dc in DIRECTIONS)
                opp_len = max(self._line_length(row, col, dr, dc, opp) for dr, dc in DIRECTIONS)
                score = own_len * 10 + opp_len
                if score > best_score:
                    best_score = score
                    best = (row, col)
                    best_own, best_opp = own_len, opp_len
        if best is None:
            return "棋盘已满, 无可用提示。"
        return "提示: 建议落子 %s (进攻评分 %d, 防守评分 %d)" % (
            self._format_position(*best), best_own, best_opp
        )
