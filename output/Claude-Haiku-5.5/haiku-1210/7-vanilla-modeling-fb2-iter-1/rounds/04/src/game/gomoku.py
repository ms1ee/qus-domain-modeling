"""Gomoku (five-in-a-row) battle module on a 15x15 board."""

import re

from game.base import RESULT_DRAW, RESULT_WIN, BattleBase

BOARD_SIZE = 15
EMPTY, BLACK, WHITE = 0, 1, 2
PIECE_SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
_POSITION_RE = re.compile(r"^([A-Oa-o])(\d{1,2})$")
_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
_BLACK_ALIASES = {1, "B", "b", "X", "x", "●"}
_WHITE_ALIASES = {2, "W", "w", "O", "o", "○"}


def normalize_piece(piece):
    """Convert piece input (ints or symbols) to EMPTY / BLACK / WHITE."""
    if piece is None or piece == "" or piece == 0:
        return EMPTY
    if piece in _BLACK_ALIASES:
        return BLACK
    if piece in _WHITE_ALIASES:
        return WHITE
    return EMPTY


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError(f"position out of range: ({row}, {col})")
        self.grid[row][col] = normalize_piece(piece)

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell != EMPTY for row in self.grid for cell in row)

    def snapshot(self):
        return [row[:] for row in self.grid]

    def restore(self, snapshot):
        self.grid = [row[:] for row in snapshot]


class GomokuGame(BattleBase):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"
    SIDE_LABELS = ("黑方●", "白方○")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)
        self._last_move_pos = None

    # ------------------------------------------------------------------
    # coordinate and validity helpers
    # ------------------------------------------------------------------
    def _parse_position(self, text):
        """Parse 'A10' style text into 0-based (row, col); None when invalid."""
        if not isinstance(text, str):
            return None
        cleaned = text.strip().replace(" ", "")
        match = _POSITION_RE.match(cleaned)
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) == EMPTY

    # ------------------------------------------------------------------
    # DFS based line analysis
    # ------------------------------------------------------------------
    def _dfs_count(self, row, col, d_row, d_col, color):
        next_row, next_col = row + d_row, col + d_col
        if not self.board.in_bounds(next_row, next_col):
            return 0
        if self.board.get_piece(next_row, next_col) != color:
            return 0
        return 1 + self._dfs_count(next_row, next_col, d_row, d_col, color)

    def _line_count(self, row, col, d_row, d_col, color):
        return (
            1
            + self._dfs_count(row, col, d_row, d_col, color)
            + self._dfs_count(row, col, -d_row, -d_col, color)
        )

    def _is_open_line(self, row, col, d_row, d_col, color):
        """True when both ends of the consecutive run are empty on the board."""
        ends = []
        for sign in (1, -1):
            cur_row, cur_col = row + d_row * sign, col + d_col * sign
            while self.board.in_bounds(cur_row, cur_col) and self.board.get_piece(cur_row, cur_col) == color:
                cur_row += d_row * sign
                cur_col += d_col * sign
            ends.append(
                self.board.in_bounds(cur_row, cur_col)
                and self.board.get_piece(cur_row, cur_col) == EMPTY
            )
        return all(ends)

    def _check_win(self, row, col):
        color = self.board.get_piece(row, col)
        if color == EMPTY:
            return False
        return any(
            self._line_count(row, col, d_row, d_col, color) >= 5
            for d_row, d_col in DIRECTIONS
        )

    def _threat_warning(self, row, col, color):
        """Four-in-a-row alert and open-three (3-move advance) warning."""
        message = ""
        for d_row, d_col in DIRECTIONS:
            count = self._line_count(row, col, d_row, d_col, color)
            if count >= 4:
                return "警告：形成冲四，对方必须立即防守！"
            if count == 3 and self._is_open_line(row, col, d_row, d_col, color):
                message = "提示：形成活三，请注意防守。"
        return message

    # ------------------------------------------------------------------
    # BattleBase hooks
    # ------------------------------------------------------------------
    def render_board(self, style="standard"):
        sep = _SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COLUMN_LETTERS)]
        for row in range(BOARD_SIZE):
            cells = [PIECE_SYMBOLS[self.board.get_piece(row, col)] for col in range(BOARD_SIZE)]
            lines.append(f"{row + 1:>2} " + sep.join(cells))
        return "\n".join(lines)

    def _apply_move(self, text):
        position = self._parse_position(text)
        if position is None:
            return None, "坐标格式错误，请输入列字母加行号，例如 H8（列 A-O，行 1-15）。"
        row, col = position
        if not self._is_valid_move(row, col):
            return None, "该位置已有棋子，请重新选择。"
        color = BLACK if self.side_to_move() == 0 else WHITE
        self.board.place_piece(row, col, color)
        self._last_move_pos = (row, col)
        token = f"{COLUMN_LETTERS[col]}{row + 1}"
        warning = self._threat_warning(row, col, color)
        return token, warning

    def _evaluate_end(self):
        if self._last_move_pos is None:
            return None
        row, col = self._last_move_pos
        mover = (len(self.move_tokens) - 1) % 2
        if self._check_win(row, col):
            return mover, RESULT_WIN
        if self.board.is_full():
            return None, RESULT_DRAW
        return None

    def _snapshot(self):
        return (self.board.snapshot(), self._last_move_pos)

    def _restore(self, snapshot):
        board_snapshot, last_pos = snapshot
        self.board.restore(board_snapshot)
        self._last_move_pos = last_pos

    def help_text(self):
        return (
            "走法格式: 列字母+行号，如 H8（列 A-O，行 1-15，行 1 在最上方）。\n"
            + super().help_text()
        )
