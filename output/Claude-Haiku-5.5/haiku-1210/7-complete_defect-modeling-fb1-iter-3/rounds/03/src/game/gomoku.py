"""Gomoku (five-in-a-row) rules, board and battle flow."""

from game.base_game import BaseGame
from game.display import render_grid

BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
DIGITS = "0123456789"


def parse_gomoku_coordinate(text, size=BOARD_SIZE):
    """Parse a coordinate such as 'A10' into a 0-based (row, col), or None."""
    if not isinstance(text, str):
        return None
    token = text.strip().upper()
    if not 2 <= len(token) <= 3:
        return None
    letter, digits = token[0], token[1:]
    if letter not in COLUMN_LETTERS[:size]:
        return None
    if not digits or any(ch not in DIGITS for ch in digits):
        return None
    row = int(digits) - 1
    if not 0 <= row < size:
        return None
    return row, COLUMN_LETTERS.index(letter)


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)


class GomokuGame(BaseGame):
    game_type = "gomoku"
    command_help = (
        "命令: 输入坐标落子（如 H8） | undo 撤销上一手 | forfeit 认输 | "
        "save 保存并退出 | help 帮助"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)

    # ----------------------------------------------------------- basics
    def side_name(self, side):
        return "黑方(●)" if side == 0 else "白方(○)"

    def render(self):
        size = self.board.size
        cells = [
            [SYMBOLS[self.board.grid[r][c]] for c in range(size)] for r in range(size)
        ]
        row_labels = [str(r + 1) for r in range(size)]
        col_labels = list(COLUMN_LETTERS[:size])
        return render_grid(cells, row_labels, col_labels, style=self.display_style)

    def _parse_position(self, text):
        return parse_gomoku_coordinate(text, self.board.size)

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    # --------------------------------------------------- win detection (DFS)
    def _dfs_count(self, row, col, dr, dc, piece, count):
        """Depth-first walk counting consecutive same-colour stones in one direction."""
        r, c = row + dr, col + dc
        if not self.board.in_bounds(r, c) or self.board.get_piece(r, c) != piece:
            return count
        return self._dfs_count(r, c, dr, dc, piece, count + 1)

    def _scan_line(self, row, col, dr, dc, piece):
        """Return (run length, number of open ends) through (row, col) along a direction."""
        forward = self._dfs_count(row, col, dr, dc, piece, 0)
        backward = self._dfs_count(row, col, -dr, -dc, piece, 0)
        length = 1 + forward + backward
        open_ends = 0
        end_r, end_c = row + (forward + 1) * dr, col + (forward + 1) * dc
        if self.board.in_bounds(end_r, end_c) and self.board.get_piece(end_r, end_c) is None:
            open_ends += 1
        end_r, end_c = row - (backward + 1) * dr, col - (backward + 1) * dc
        if self.board.in_bounds(end_r, end_c) and self.board.get_piece(end_r, end_c) is None:
            open_ends += 1
        return length, open_ends

    def _check_win(self, row, col):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            forward = self._dfs_count(row, col, dr, dc, piece, 0)
            backward = self._dfs_count(row, col, -dr, -dc, piece, 0)
            if 1 + forward + backward >= WIN_LENGTH:
                return True
        return False

    def _threat_messages(self, row, col):
        """Advance warnings (open four, closed four, open three) for the opponent."""
        piece = self.board.get_piece(row, col)
        messages = []
        for dr, dc in DIRECTIONS:
            length, open_ends = self._scan_line(row, col, dr, dc, piece)
            if length >= 4 and open_ends == 2:
                text = "警告：形成活四，对手无法同时防守两端，需立即应对！"
            elif length == 4 and open_ends == 1:
                text = "提示：形成冲四，对手必须立即防守！"
            elif length == 3 and open_ends == 2:
                text = "提示：形成活三，再下两手即可成五，请注意防范！"
            else:
                continue
            if text not in messages:
                messages.append(text)
        return messages

    # ------------------------------------------------------------- moves
    def try_move_text(self, text):
        position = self._parse_position(text)
        if position is None:
            return False, "坐标格式错误，请输入列字母加行号，例如 A10（列 A-O，行 1-15）。"
        row, col = position
        if not self.board.in_bounds(row, col):
            return False, "坐标超出棋盘边界（列 A-O，行 1-15）。"
        if not self._is_valid_move(row, col):
            return False, "该位置已有棋子，请重新选择。"
        mover = self.side
        self.board.place_piece(row, col, BLACK if mover == 0 else WHITE)
        self._commit_move(f"{COLUMN_LETTERS[col]}{row + 1}", (row, col), mover)
        if self._check_win(row, col):
            self._finish(mover, "five_in_a_row")
            return True, f"五连！{self.players[mover].name} 获胜。"
        if self.board.is_full():
            self._finish(None, "draw")
            return True, "棋盘已满，和棋。"
        return True, "\n".join(self._threat_messages(row, col))

    def revert_move(self, undo_data):
        row, col = undo_data
        self.board.place_piece(row, col, None)
