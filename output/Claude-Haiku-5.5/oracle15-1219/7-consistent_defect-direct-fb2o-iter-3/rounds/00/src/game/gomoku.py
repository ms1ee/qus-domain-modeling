"""Gomoku (five in a row) battle module."""
from game.base import BaseGame

BOARD_SIZE = 15
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
EMPTY_SYMBOL = "+"
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SPACING = {"compact": 1, "standard": 2, "expanded": 3}


def parse_gomoku_position(text):
    """Parse coordinates such as 'A10' into 0-based (row, col). Returns None if invalid.
    Columns are letters A-O (left to right); rows are numbers 1-15 (top to bottom)."""
    if not isinstance(text, str):
        return None
    cleaned = text.strip().upper().replace(" ", "")
    if len(cleaned) < 2 or len(cleaned) > 3:
        return None
    column = cleaned[0]
    if column not in COLUMN_LABELS:
        return None
    number_text = cleaned[1:]
    if not number_text.isdigit():
        return None
    number = int(number_text)
    if not 1 <= number <= BOARD_SIZE:
        return None
    return number - 1, COLUMN_LABELS.index(column)


class GomokuBoard:
    def __init__(self):
        self.size = BOARD_SIZE
        self.grid = [[None] * BOARD_SIZE for _ in range(BOARD_SIZE)]

    def is_inside(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if piece not in (None, BLACK, WHITE):
            raise ValueError(f"Invalid gomoku piece: {piece}")
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        spacing = " " * SPACING.get(style, 2)
        lines = ["    " + "".join(label + spacing for label in COLUMN_LABELS).rstrip()]
        for row in range(self.size):
            cells = []
            for col in range(self.size):
                piece = self.grid[row][col]
                cells.append(PIECE_SYMBOLS.get(piece, EMPTY_SYMBOL) + spacing)
            lines.append(f"{row + 1:>3} " + "".join(cells).rstrip())
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    DISPLAY_NAME = "五子棋"
    INPUT_HINT = "坐标格式错误，请输入列字母加行号，例如 H8。"

    def create_board(self):
        return GomokuBoard()

    # ----- coordinate handling -----------------------------------------------
    def _parse_position(self, text):
        return parse_gomoku_position(text)

    def _normalize_input(self, text):
        position = self._parse_position(text)
        if position is None:
            return None
        row, col = position
        return f"{COLUMN_LABELS[col]}{row + 1}"

    def _side_color(self, index):
        return BLACK if index == 0 else WHITE

    def _is_valid_move(self, row, col):
        if not self.board.is_inside(row, col):
            return False
        # Replacing an opponent's stone is allowed; repeating one's own stone is not.
        return self.board.get_piece(row, col) != self._side_color(self.turn)

    # ----- win detection (DFS) -----------------------------------------------
    def _dfs_count(self, row, col, d_row, d_col, color):
        """Depth-first walk along one direction counting consecutive stones of `color`."""
        next_row, next_col = row + d_row, col + d_col
        if not self.board.is_inside(next_row, next_col):
            return 0
        if self.board.get_piece(next_row, next_col) != color:
            return 0
        return 1 + self._dfs_count(next_row, next_col, d_row, d_col, color)

    def _line_length(self, row, col, d_row, d_col, color):
        return 1 + self._dfs_count(row, col, d_row, d_col, color) + \
            self._dfs_count(row, col, -d_row, -d_col, color)

    def _check_win(self, row, col):
        if not self.board.is_inside(row, col):
            return False
        color = self.board.get_piece(row, col)
        if color is None:
            return False
        return any(self._line_length(row, col, d_row, d_col, color) >= 5
                   for d_row, d_col in DIRECTIONS)

    def _threat_warning(self, row, col, color):
        warnings = []
        for d_row, d_col in DIRECTIONS:
            forward = self._dfs_count(row, col, d_row, d_col, color)
            backward = self._dfs_count(row, col, -d_row, -d_col, color)
            length = 1 + forward + backward
            if length < 3:
                continue
            open_ends = 0
            for step in (forward + 1, -(backward + 1)):
                r_pos, c_pos = row + d_row * step, col + d_col * step
                if self.board.is_inside(r_pos, c_pos) and self.board.get_piece(r_pos, c_pos) is None:
                    open_ends += 1
            if length >= 4 and open_ends >= 1:
                warnings.append("四连警告：下一手可能形成五连")
            elif length == 3 and open_ends == 2:
                warnings.append("活三警告：存在双向开放的三连")
        return "；".join(dict.fromkeys(warnings))

    # ----- BaseGame hooks ----------------------------------------------------
    def _apply_move(self, token):
        position = self._parse_position(token)
        if position is None:
            return False, self.INPUT_HINT
        row, col = position
        if not self.board.is_inside(row, col):
            return False, "坐标超出棋盘范围。"
        if not self._is_valid_move(row, col):
            return False, "该位置已是你的棋子，不能重复落子。"
        color = self._side_color(self.turn)
        previous = self.board.get_piece(row, col)
        self.board.place_piece(row, col, color)
        self._undo_state = (row, col, previous, self.turn)
        self._last_mover = self.turn
        self._last_cell = (row, col)
        self.turn = 1 - self.turn
        message = f"{self.players[self._last_mover].name} 落子 {token}"
        if previous is not None:
            message += "（替换了对方棋子）"
        warning = self._threat_warning(row, col, color)
        if warning:
            message += f"。{warning}"
        return True, message

    def _check_result(self):
        row, col = self._last_cell
        if self._check_win(row, col):
            return self._last_mover, "五连获胜"
        if self.board.is_full():
            return None, "棋盘已满"
        return None

    def _undo_board(self):
        row, col, previous, turn = self._undo_state
        self.board.place_piece(row, col, previous)
        self.turn = turn
        self._undo_state = None

    def _render_board(self):
        board_text = self.board.render(self._board_style())
        legend = f"黑 ●: {self.player1.name}    白 ○: {self.player2.name}"
        return board_text + "\n" + legend

    def _side_label(self, index):
        return "黑方 ●" if index == 0 else "白方 ○"
