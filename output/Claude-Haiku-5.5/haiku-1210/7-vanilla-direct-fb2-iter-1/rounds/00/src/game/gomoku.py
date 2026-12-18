"""Gomoku (five-in-a-row) battle module."""
import re

from game.base import BaseBattle

BOARD_SIZE = 15
COLUMNS = "ABCDEFGHIJKLMNO"
EMPTY = 0
BLACK = 1
WHITE = 2
SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
POSITION_PATTERN = re.compile(r"^([A-Oa-o])(\d{1,2})$")
CELL_WIDTH = {"compact": 1, "standard": 2, "expanded": 3}


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        """Place a piece (1 black, 2 white). None or 0 clears the cell."""
        self.grid[row][col] = piece if piece else EMPTY

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_full(self):
        return all(cell != EMPTY for line in self.grid for cell in line)


class GomokuGame(BaseBattle):
    GAME_TYPE = "gomoku"
    GAME_LABEL = "五子棋"
    SIDE_LABELS = {1: "黑●", 2: "白○"}
    PARSE_ERROR = "坐标格式错误，请输入列字母加行号，例如 H8（列 A-O，行 1-15）"
    HELP_TEXT = (
        "命令说明:\n"
        "  H8        落子（列字母A-O + 行号1-15）\n"
        "  undo      悔棋（仅可悔最后一步，一次）\n"
        "  forfeit   认输\n"
        "  tip       提示（五子棋不提供）\n"
        "  log       查看操作日志\n"
        "  exit      保存并返回主菜单\n"
        "规则: 先连成五子者获胜；落子后会给出四连/活三预警。"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()

    # ----- coordinates and validity --------------------------------------
    def _parse_position(self, text):
        """Parse 'A10' into (row, col), 0-based. Returns None when invalid."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if match is None:
            return None
        col = COLUMNS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not 0 <= row < BOARD_SIZE:
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.grid[row][col] == EMPTY

    def validate_move(self, params):
        row, col = params
        if not self.board.in_bounds(row, col):
            return "坐标超出棋盘范围"
        if self.board.grid[row][col] != EMPTY:
            return "该位置已有棋子，不能重复落子"
        return None

    def parse_move(self, text):
        return self._parse_position(text)

    def format_move(self, params):
        row, col = params
        return f"{COLUMNS[col]}{row + 1}"

    # ----- win detection (DFS) ---------------------------------------------
    def _dfs_count(self, row, col, d_row, d_col, color):
        """Depth-first walk along one direction counting consecutive stones of color."""
        next_row, next_col = row + d_row, col + d_col
        if not self.board.in_bounds(next_row, next_col):
            return 0
        if self.board.grid[next_row][next_col] != color:
            return 0
        return 1 + self._dfs_count(next_row, next_col, d_row, d_col, color)

    def _line_length(self, row, col, d_row, d_col):
        color = self.board.grid[row][col]
        return (1 + self._dfs_count(row, col, d_row, d_col, color)
                + self._dfs_count(row, col, -d_row, -d_col, color))

    def _line_end(self, row, col, d_row, d_col, color):
        r, c = row, col
        while (self.board.in_bounds(r + d_row, c + d_col)
               and self.board.grid[r + d_row][c + d_col] == color):
            r += d_row
            c += d_col
        return r, c

    def _count_open_ends(self, row, col, d_row, d_col, color):
        open_ends = 0
        for sign in (1, -1):
            end_r, end_c = self._line_end(row, col, sign * d_row, sign * d_col, color)
            nr, nc = end_r + sign * d_row, end_c + sign * d_col
            if self.board.in_bounds(nr, nc) and self.board.grid[nr][nc] == EMPTY:
                open_ends += 1
        return open_ends

    def _check_win(self, row, col):
        """True if the piece at (row, col) forms five or more in a row."""
        if not self.board.in_bounds(row, col) or self.board.grid[row][col] == EMPTY:
            return False
        return any(self._line_length(row, col, d_row, d_col) >= 5
                   for d_row, d_col in DIRECTIONS)

    def _threat_message(self, row, col):
        """Four-in-a-row pre-check and open-three (3-move) advance warning."""
        color = self.board.grid[row][col]
        if color == EMPTY:
            return ""
        messages = []
        for d_row, d_col in DIRECTIONS:
            length = self._line_length(row, col, d_row, d_col)
            if length < 3:
                continue
            open_ends = self._count_open_ends(row, col, d_row, d_col, color)
            if length >= 4 and open_ends >= 1:
                messages.append("【四连预警】该方向已形成四连，请注意封堵")
            elif length == 3 and open_ends == 2:
                messages.append("【活三预警】该方向可能发展为活四")
        return "；".join(messages)

    # ----- rules hooks ---------------------------------------------------
    def apply_move(self, params):
        row, col = params
        color = BLACK if self.current == 1 else WHITE
        self.board.place_piece(row, col, color)
        return (row, col)

    def revert_move(self, info):
        row, col = info
        self.board.place_piece(row, col, EMPTY)

    def check_result(self, params, mover):
        row, col = params
        if self._check_win(row, col):
            return mover
        if self.board.is_full():
            return 0
        return None

    def after_move_message(self, params, mover):
        row, col = params
        return self._threat_message(row, col)

    # ----- display -------------------------------------------------------
    def render(self):
        style = self.config.get_board_style()
        width = CELL_WIDTH.get(style, 2)
        lines = [
            f"五子棋 (风格: {style})  {self.SIDE_LABELS[1]}: {self.player1.name}  "
            f"{self.SIDE_LABELS[2]}: {self.player2.name}",
            "    " + "".join(COLUMNS[c].ljust(width) for c in range(BOARD_SIZE)).rstrip(),
        ]
        for r in range(BOARD_SIZE):
            cells = "".join(SYMBOLS[self.board.grid[r][c]].ljust(width)
                            for c in range(BOARD_SIZE)).rstrip()
            lines.append(f"{r + 1:>3} {cells}")
        print("\n".join(lines))
