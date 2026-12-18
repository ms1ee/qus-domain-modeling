"""Gomoku (five-in-a-row) battle module with DFS based win and threat detection."""
import re

from game.base import BaseBattle
from utils.display import render_board

BOARD_SIZE = 15
WIN_LENGTH = 5
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
EMPTY_SYMBOL = "+"
BLACK_SYMBOL = "●"
WHITE_SYMBOL = "○"
_POSITION_PATTERN = re.compile(r"\s*([A-Oa-o])\s*(\d{1,2})\s*")


def normalize_piece(piece):
    """Map accepted piece spellings to internal codes 'B' (black) and 'W' (white)."""
    if piece is None:
        return None
    text = str(piece).strip()
    upper = text.upper()
    if upper in ("B", "X", "1", "BLACK") or text == BLACK_SYMBOL:
        return "B"
    if upper in ("W", "O", "2", "WHITE") or text == WHITE_SYMBOL:
        return "W"
    raise ValueError(f"unknown gomoku piece: {piece!r}")


class GomokuBoard:
    """15x15 board; grid[row][col] holds 'B', 'W' or None."""

    def __init__(self, size=BOARD_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        if not (0 <= row < self.rows and 0 <= col < self.columns):
            raise ValueError("position out of range")
        self.grid[row][col] = normalize_piece(piece)


class GomokuGame(BaseBattle):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()

    def side_label(self, is_first):
        return "黑" if is_first else "白"

    # ------------------------------------------------------------ coordinates
    @staticmethod
    def _in_bounds(row, col):
        return 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE

    @staticmethod
    def _parse_position(text):
        """Parse a coordinate such as 'A10' into a 0-based (row, col), or None."""
        if not isinstance(text, str):
            return None
        match = _POSITION_PATTERN.fullmatch(text)
        if match is None:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return row, col

    @staticmethod
    def _format_position(row, col):
        return f"{chr(ord('A') + col)}{row + 1}"

    def _is_valid_move(self, row, col):
        if not self._in_bounds(row, col):
            return False
        return self.board.grid[row][col] is None

    def _current_color(self):
        return "B" if len(self.history) % 2 == 0 else "W"

    # ------------------------------------------------------------ win detection
    def _dfs_count(self, row, col, d_row, d_col, color):
        """Depth-first walk counting consecutive stones of `color` in one direction."""
        next_row, next_col = row + d_row, col + d_col
        if not self._in_bounds(next_row, next_col):
            return 0
        if self.board.grid[next_row][next_col] != color:
            return 0
        return 1 + self._dfs_count(next_row, next_col, d_row, d_col, color)

    def _run_info(self, row, col, d_row, d_col, color):
        """Return (run length, number of open ends) for the line through (row, col)."""
        forward = self._dfs_count(row, col, d_row, d_col, color)
        backward = self._dfs_count(row, col, -d_row, -d_col, color)
        length = 1 + forward + backward
        open_ends = 0
        for sign, steps in ((1, forward), (-1, backward)):
            end_row = row + sign * d_row * (steps + 1)
            end_col = col + sign * d_col * (steps + 1)
            if self._in_bounds(end_row, end_col) and self.board.grid[end_row][end_col] is None:
                open_ends += 1
        return length, open_ends

    def _check_win(self, row, col):
        if not self._in_bounds(row, col):
            return False
        color = self.board.grid[row][col]
        if color is None:
            return False
        for d_row, d_col in DIRECTIONS:
            length, _ = self._run_info(row, col, d_row, d_col, color)
            if length >= WIN_LENGTH:
                return True
        return False

    def _threat_message(self, row, col):
        """Advance warning: four-in-a-row (one move from five) or open three."""
        color = self.board.grid[row][col]
        if color is None:
            return ""
        open_three = False
        for d_row, d_col in DIRECTIONS:
            length, open_ends = self._run_info(row, col, d_row, d_col, color)
            if length == 4 and open_ends >= 1:
                return "警告：已形成冲四，下一手可能五连，请立即防守！"
            if length == 3 and open_ends == 2:
                open_three = True
        if open_three:
            return "提示：已形成活三，注意防范。"
        return ""

    # ------------------------------------------------------------ moves
    def try_move(self, text):
        position = self._parse_position(text)
        if position is None:
            return False, "坐标格式错误，请输入列字母加行号，例如 H8（列 A-O，行 1-15）。"
        row, col = position
        if not self._is_valid_move(row, col):
            return False, "该位置已有棋子，请重新选择。"
        mover = self.current_player()
        self.board.place_piece(row, col, self._current_color())
        notation = self._format_position(row, col)
        self._commit(notation, (row, col))
        if self._check_win(row, col):
            self.finish(mover, "five_in_row")
            return True, f"{mover.name} 连成五子，获胜！"
        if len(self.history) >= BOARD_SIZE * BOARD_SIZE:
            self.finish(None, "draw")
            return True, "棋盘已满，和棋。"
        warning = self._threat_message(row, col)
        return True, warning or f"{notation} 落子成功。"

    def _apply_notation(self, notation):
        position = self._parse_position(notation)
        if position is None:
            raise ValueError(f"invalid notation: {notation!r}")
        row, col = position
        if not self._is_valid_move(row, col):
            raise ValueError(f"illegal replayed move: {notation!r}")
        self.board.place_piece(row, col, self._current_color())
        return row, col

    def _revert_move(self, info):
        row, col = info
        self.board.place_piece(row, col, None)

    # ------------------------------------------------------------ display
    def _cell_symbol(self, value):
        if value is None:
            return EMPTY_SYMBOL
        return BLACK_SYMBOL if value == "B" else WHITE_SYMBOL

    def render(self):
        cells = [[self._cell_symbol(value) for value in line] for line in self.board.grid]
        row_labels = [str(index) for index in range(1, BOARD_SIZE + 1)]
        col_labels = [chr(ord("A") + index) for index in range(BOARD_SIZE)]
        return render_board(row_labels, col_labels, cells, self._display_style())

    def tip_text(self):
        return "五子棋不提供 AI 提示，请依据警告信息进行判断。"
