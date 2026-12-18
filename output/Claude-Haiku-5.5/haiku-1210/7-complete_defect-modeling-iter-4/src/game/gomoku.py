"""Gomoku (five-in-a-row) battle module on a 15x15 board."""
import re

from game.base import BaseGame, DRAW, render_board_text

BOARD_SIZE = 15
BLACK = 1
WHITE = 2
POSITION_PATTERN = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
FOUR_LENGTH = 4
OPEN_THREE_LENGTH = 3


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_inside(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        cell_rows = []
        labels = []
        for row in range(self.size - 1, -1, -1):
            cell_rows.append(["+" if p is None else ("○" if p == WHITE else "●")
                              for p in self.grid[row]])
            labels.append(row + 1)
        cols = [chr(ord("A") + c) for c in range(self.size)]
        return render_board_text(cell_rows, labels, cols, style)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    SIDE_LABELS = ("● Black", "○ White")
    MOVE_HINT = "enter a position such as A10 (columns A-O, rows 1-15)"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)

    # ------------------------------------------------------------ rules
    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not self.board.is_inside(row, col):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self.board.is_inside(row, col) and self.board.get_piece(row, col) is None

    def _dfs_count(self, row, col, dr, dc, piece):
        """Depth-first walk counting consecutive identical pieces in one direction."""
        nr, nc = row + dr, col + dc
        if not self.board.is_inside(nr, nc) or self.board.get_piece(nr, nc) != piece:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, piece)

    def _line_info(self, row, col, dr, dc, piece):
        """Return (length of the line through (row, col), whether both ends are open)."""
        forward = self._dfs_count(row, col, dr, dc, piece)
        backward = self._dfs_count(row, col, -dr, -dc, piece)
        total = 1 + forward + backward
        end_a = (row + dr * (forward + 1), col + dc * (forward + 1))
        end_b = (row - dr * (backward + 1), col - dc * (backward + 1))
        open_ends = all(self.board.is_inside(r, c) and self.board.get_piece(r, c) is None
                        for r, c in (end_a, end_b))
        return total, open_ends

    def _check_win(self, row, col):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            total, _ = self._line_info(row, col, dr, dc, piece)
            if total >= WIN_LENGTH:
                return True
        return False

    # ------------------------------------------------------------ hooks
    def _apply_coordinate(self, text):
        pos = self._parse_position(text)
        if pos is None:
            raise ValueError("无效坐标，请使用类似 A10 的格式（列 A-O，行 1-15）。")
        row, col = pos
        if not self._is_valid_move(row, col):
            raise ValueError("该位置已有棋子。")
        piece = BLACK if self.current_index == 0 else WHITE
        self.board.place_piece(row, col, piece)
        canonical = f"{chr(ord('A') + col)}{row + 1}"
        return canonical, (row, col, piece)

    def _revert(self, undo_data):
        row, col, _ = undo_data
        self.board.place_piece(row, col, None)

    def _check_outcome(self, rec):
        row, col, _ = rec.undo_data
        if self._check_win(row, col):
            return rec.side_index
        if self.board.is_full():
            return DRAW
        return None

    def _post_move_messages(self, rec):
        row, col, piece = rec.undo_data
        messages = []
        for dr, dc in DIRECTIONS:
            total, open_ends = self._line_info(row, col, dr, dc, piece)
            if total >= WIN_LENGTH:
                continue
            if total == FOUR_LENGTH:
                messages.append("⚠ 四连警告：对方必须立即防守，否则下一步将形成五连！")
            elif total == OPEN_THREE_LENGTH and open_ends:
                messages.append("提示：形成活三，请注意防守。")
        return messages
