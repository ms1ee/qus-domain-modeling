"""Gomoku (five-in-a-row) on a 15x15 board with DFS-based win and threat detection."""

import re

from game.common import BaseGame

BOARD_SIZE = 15
BLACK_PIECE = "●"
WHITE_PIECE = "○"
EMPTY_CELL = "+"
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}


def dfs_line(grid, row, col, d_row, d_col, piece):
    """Depth-first walk from (row, col) along one direction.

    Returns (number of consecutive same-colour stones beyond (row, col),
             whether the run ends on an empty cell).
    """
    next_row, next_col = row + d_row, col + d_col
    size = len(grid)
    if not (0 <= next_row < size and 0 <= next_col < size):
        return 0, False
    cell = grid[next_row][next_col]
    if cell == piece:
        count, open_end = dfs_line(grid, next_row, next_col, d_row, d_col, piece)
        return count + 1, open_end
    return 0, cell is None


class ThreatDetector:
    """Detects five-in-a-row, four-in-a-row (one move from winning) and open-three warnings."""

    def __init__(self, search_algorithm="DFS", win_length=5, warning_length=4):
        self.search_algorithm = search_algorithm
        self.win_length = win_length
        self.warning_length = warning_length

    def line_stats(self, grid, row, col, d_row, d_col):
        piece = grid[row][col]
        if piece is None:
            return 0, 0
        forward, forward_open = dfs_line(grid, row, col, d_row, d_col, piece)
        backward, backward_open = dfs_line(grid, row, col, -d_row, -d_col, piece)
        return 1 + forward + backward, int(forward_open) + int(backward_open)

    def check_win(self, grid, row, col):
        if grid[row][col] is None:
            return False
        for d_row, d_col in DIRECTIONS:
            total, _ = self.line_stats(grid, row, col, d_row, d_col)
            if total >= self.win_length:
                return True
        return False

    def analyze(self, grid, row, col):
        """Returns 'five', 'four', 'open_three' or 'none' for the stone at (row, col)."""
        if grid[row][col] is None:
            return "none"
        result = "none"
        for d_row, d_col in DIRECTIONS:
            total, open_ends = self.line_stats(grid, row, col, d_row, d_col)
            if total >= self.win_length:
                return "five"
            if total >= self.warning_length and open_ends >= 1:
                result = "four"
            elif total == 3 and open_ends == 2 and result == "none":
                result = "open_three"
        return result


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Places a piece (None clears the cell). Returns the piece previously stored there."""
        previous = self.grid[row][col]
        self.grid[row][col] = piece
        return previous

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COLUMN_LETTERS[:self.size])]
        for r in range(self.size):
            cells = [self.grid[r][c] or EMPTY_CELL for c in range(self.size)]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    SIDE_LABELS = ("黑 ●", "白 ○")
    COORD_RE = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)
        self.board_size = BOARD_SIZE
        self.threat_warning_enabled = True
        self.threat_detector = ThreatDetector("DFS", 5, 4)

    def current_symbol(self):
        return BLACK_PIECE if self.current_index == 0 else WHITE_PIECE

    def render_board(self, style=None):
        if style is None:
            style = self.config_manager.board_style if self.config_manager else "standard"
        return self.board.render(style)

    @staticmethod
    def format_position(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        match = self.COORD_RE.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < self.board_size):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        if not (0 <= row < self.board_size and 0 <= col < self.board_size):
            return False
        # Placing over an opponent piece is allowed (replacement); repeating your own is not.
        return self.board.get_piece(row, col) != self.current_symbol()

    def _check_win(self, row, col):
        return self.threat_detector.check_win(self.board.grid, row, col)

    def play_move(self, text):
        if self.is_finished:
            return False, "对局已结束"
        position = self._parse_position(text)
        if position is None:
            return False, "坐标格式错误，请输入如 A10 的坐标（列 A-O，行 1-15）"
        row, col = position
        if not self._is_valid_move(row, col):
            return False, "该位置不可落子（不能重复落在自己的棋子上）"
        return True, self._apply_move(row, col)

    def apply_notation(self, notation):
        if self.is_finished:
            return False
        position = self._parse_position(notation)
        if position is None or not self._is_valid_move(*position):
            return False
        self._apply_move(*position)
        return True

    def _apply_move(self, row, col):
        mover_index = self.current_index
        mover = self.players[mover_index]
        symbol = self.current_symbol()
        previous = self.board.place_piece(row, col, symbol)
        notation = self.format_position(row, col)
        self.record_move(notation, "", notation, (row, col, previous))

        messages = [f"{mover.name} 落子 {notation}"]
        if previous is not None:
            messages.append("（覆盖了原有棋子）")
        if self._check_win(row, col):
            self.finish(mover, "five in a row")
            messages.append(f"五连珠！{mover.name} 获胜")
        elif self.board.is_full():
            self.finish(None, "board full")
            messages.append("棋盘已满，平局")
        elif self.threat_warning_enabled:
            level = self.threat_detector.analyze(self.board.grid, row, col)
            if level == "four":
                messages.append(f"警告：{mover.name} 已形成四连，对方需立即防守！")
            elif level == "open_three":
                messages.append("提示：形成活三（双端开放），注意防范")
        return " ".join(messages)

    def _restore(self, undo_info):
        row, col, previous = undo_info
        self.board.place_piece(row, col, previous)
