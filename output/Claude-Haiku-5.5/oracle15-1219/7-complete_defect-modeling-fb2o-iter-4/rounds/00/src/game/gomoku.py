"""Gomoku (five-in-a-row) battle module."""
import re

from game.base import BaseGame

BOARD_SIZE = 15
BLACK_STONE = "●"
WHITE_STONE = "○"
EMPTY_CELL = "+"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
_POSITION_RE = re.compile(r"^\s*([A-Oa-o])\s*(\d{1,2})\s*$")


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def in_bounds(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.columns

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"
    TURN_LABEL = "落子坐标(如 H8)"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()

    def _parse_position(self, text):
        """Parse 'A10' style coordinates (column letter A-O, row 1-15). Returns (row, col) or None."""
        if not isinstance(text, str):
            return None
        match = _POSITION_RE.match(text)
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.grid[row][col] is None

    def _dfs_count(self, row, col, dr, dc, color, depth=0):
        """Depth-first walk counting consecutive same-colour stones (capped at 4 steps)."""
        if depth >= 4 or not self.board.in_bounds(row, col):
            return 0
        if self.board.grid[row][col] != color:
            return 0
        return 1 + self._dfs_count(row + dr, col + dc, dr, dc, color, depth + 1)

    def _line_length(self, row, col, dr, dc):
        color = self.board.grid[row][col]
        forward = self._dfs_count(row + dr, col + dc, dr, dc, color)
        backward = self._dfs_count(row - dr, col - dc, -dr, -dc, color)
        return 1 + forward + backward

    def _check_win(self, row, col):
        if self.board.grid[row][col] is None:
            return False
        return any(self._line_length(row, col, dr, dc) >= 5 for dr, dc in DIRECTIONS)

    def _four_warning(self, row, col):
        """Pre-check: returns True when the stone forms a four (one move from five)."""
        return any(self._line_length(row, col, dr, dc) >= 4 for dr, dc in DIRECTIONS)

    def _try_move(self, text, index):
        pos = self._parse_position(text)
        if pos is None:
            return False, "坐标格式错误，请输入如 H8 的坐标（列A-O，行1-15）", None
        row, col = pos
        if not self._is_valid_move(row, col):
            return False, "该位置不可落子（越界或已有棋子）", None
        piece = BLACK_STONE if index == 1 else WHITE_STONE
        self.board.place_piece(row, col, piece)
        coord = f"{chr(ord('A') + col)}{row + 1}"
        entry = {
            "coordinate": coord,
            "notation": f"{'黑' if index == 1 else '白'}{coord}",
            "row": row,
            "col": col,
            "win": False,
            "draw": False,
            "warning": "",
        }
        if self._check_win(row, col):
            entry["win"] = True
        elif self._four_warning(row, col):
            entry["warning"] = "四连预警：该方已形成四连，下一手可能五连！"
        elif self.board.is_full():
            entry["draw"] = True
        return True, "", entry

    def _revert(self, entry):
        self.board.place_piece(entry["row"], entry["col"], None)

    def render(self):
        sep = self._separator()
        print()
        print("    " + sep.join(chr(ord("A") + c) for c in range(BOARD_SIZE)))
        for r in range(BOARD_SIZE):
            cells = [cell if cell else EMPTY_CELL for cell in self.board.grid[r]]
            print(f"{r + 1:>3} " + sep.join(cells))
        stone = "●黑" if self.current == 1 else "○白"
        print(f"当前回合: {self.current_player.name} ({stone})")
