"""Gomoku (five-in-a-row) battle implementation on a 15x15 board."""
import re

from game.common import BaseBattle, format_grid

BOARD_SIZE = 15
COLUMNS = "ABCDEFGHIJKLMNO"
BLACK_PIECE = "●"
WHITE_PIECE = "○"
EMPTY_CELL = "+"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
_POSITION_RE = re.compile(r"^\s*([A-Za-z])\s*(\d{1,2})\s*$")


class GomokuBoard:
    """15x15 board. grid[row][col] holds a piece symbol or None; row 0 is the top line."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def is_inside(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.is_inside(row, col):
            raise IndexError(f"position ({row}, {col}) is outside the board")
        self.grid[row][col] = piece

    def render(self, style="standard"):
        cells = [[piece if piece else EMPTY_CELL for piece in line] for line in self.grid]
        row_labels = [str(i + 1) for i in range(self.size)]
        col_labels = list(COLUMNS[: self.size])
        return format_grid(cells, row_labels, col_labels, style)


class GomokuGame(BaseBattle):
    GAME_TYPE = "gomoku"
    TITLE = "五子棋"
    SIDE_NAMES = ("黑方", "白方")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)
        self.last_move = None
        self.undo_available = False

    def help_text(self):
        return ("输入坐标落子（如 H8，列 A-O，行 1-15）；undo 悔棋（仅限上一手）；"
                "forfeit 认输；quit 暂存对局并返回菜单；help 查看帮助。")

    def render_board(self, style):
        return self.board.render(style)

    # ----- coordinates and validation ---------------------------------------
    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into a 0-based (row, col), or None."""
        if not isinstance(text, str):
            return None
        match = _POSITION_RE.match(text)
        if not match:
            return None
        col = COLUMNS.find(match.group(1).upper())
        row = int(match.group(2)) - 1
        if col < 0 or not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self.board.is_inside(row, col) and self.board.get_piece(row, col) is None

    def parse_input(self, text):
        pos = self._parse_position(text)
        if pos is None:
            return None
        row, col = pos
        return f"{COLUMNS[col]}{row + 1}"

    # ----- win detection (DFS) ----------------------------------------------
    def _dfs_count(self, row, col, d_row, d_col, piece):
        """Depth-first walk along one direction counting consecutive same pieces."""
        next_row, next_col = row + d_row, col + d_col
        if not self.board.is_inside(next_row, next_col):
            return 0
        if self.board.get_piece(next_row, next_col) != piece:
            return 0
        return 1 + self._dfs_count(next_row, next_col, d_row, d_col, piece)

    def _check_win(self, row, col):
        """True if the piece at (row, col) completes five or more in a line."""
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        for d_row, d_col in DIRECTIONS:
            total = (1
                     + self._dfs_count(row, col, d_row, d_col, piece)
                     + self._dfs_count(row, col, -d_row, -d_col, piece))
            if total >= WIN_LENGTH:
                return True
        return False

    def _warnings(self, row, col):
        """Pre-check lines through (row, col): four-in-a-row (one move from five) and three."""
        piece = self.board.get_piece(row, col)
        messages = []
        for d_row, d_col in DIRECTIONS:
            total = (1
                     + self._dfs_count(row, col, d_row, d_col, piece)
                     + self._dfs_count(row, col, -d_row, -d_col, piece))
            if total == WIN_LENGTH - 1:
                messages.append("警告：已形成四连，下一手即可五连获胜！")
            elif total == WIN_LENGTH - 2:
                messages.append("提示：已形成三连，注意防守。")
        return sorted(set(messages))

    # ----- move handling -----------------------------------------------------
    def apply_token(self, token):
        pos = self._parse_position(token)
        if pos is None:
            return False
        row, col = pos
        if not self._is_valid_move(row, col):
            return False
        piece = BLACK_PIECE if len(self.moves) % 2 == 0 else WHITE_PIECE
        self.board.place_piece(row, col, piece)
        self.last_move = (row, col)
        return True

    def check_end_after_move(self, mover):
        row, col = self.last_move
        if self._check_win(row, col):
            return "five_in_row"
        self.undo_available = True
        for message in self._warnings(row, col):
            print(message)
        return None

    def handle_command(self, command):
        if command == "undo":
            self._undo()
            return True
        return False

    def _undo(self):
        """Undo only the most recent move."""
        if not self.moves or not self.undo_available or self.last_move is None:
            print("只能悔棋上一手，当前无法悔棋。")
            return
        row, col = self.last_move
        token = self.moves.pop()
        self.board.place_piece(row, col, None)
        self.last_move = None
        self.undo_available = False
        self._flush()
        self.db.add_operation_log(self.game_id, "undo", f"removed {token}")
        print(f"已悔棋：撤销 {token}")
