"""Gomoku (five-in-a-row) battle module on a 15x15 board."""
import re

from .base import BaseGame

BLACK_PIECE = "●"
WHITE_PIECE = "○"
EMPTY_CELL = "+"
BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
POSITION_PATTERN = re.compile(r"^([A-Oa-o])(\d{1,2})$")
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
WIN_LENGTH = 5


def normalize_piece(piece):
    """Map accepted piece spellings to the canonical symbol, or None for empty."""
    if piece is None or piece == 0 or piece == "" or piece == EMPTY_CELL or piece == " ":
        return None
    if piece in (1, "B", "b", BLACK_PIECE):
        return BLACK_PIECE
    if piece in (2, "W", "w", WHITE_PIECE):
        return WHITE_PIECE
    raise ValueError(f"invalid gomoku piece: {piece!r}")


class GomokuBoard:
    """15x15 grid; grid[row][col] holds None, '●' (black) or '○' (white)."""

    SIZE = BOARD_SIZE

    def __init__(self):
        self.grid = [[None] * self.SIZE for _ in range(self.SIZE)]

    def in_bounds(self, row, col):
        return 0 <= row < self.SIZE and 0 <= col < self.SIZE

    def get_piece(self, row, col):
        return self.grid[row][col] if self.in_bounds(row, col) else None

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            return False
        self.grid[row][col] = normalize_piece(piece)
        return True

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)


class GomokuGame(BaseGame):
    """Two-player Gomoku. Player1 plays black (●) and moves first."""

    GAME_TYPE = "gomoku"
    DISPLAY_NAME = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)

    def _create_board(self):
        return GomokuBoard()

    @staticmethod
    def _piece_for_index(index):
        return BLACK_PIECE if index % 2 == 0 else WHITE_PIECE

    def _current_side_text(self):
        return "黑子●" if len(self.move_history) % 2 == 0 else "白子○"

    # ------------------------------------------------------------------ coordinates
    def _parse_position(self, text):
        """Parse 'A10' style text into 0-based (row, col); None if invalid or out of range."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not 0 <= row < BOARD_SIZE:
            return None
        return row, col

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not self.board.in_bounds(row, col):
            return False
        return self.board.grid[row][col] is None

    # ------------------------------------------------------------------ win detection (DFS)
    def _dfs_count(self, row, col, dr, dc, piece):
        next_row, next_col = row + dr, col + dc
        if not self.board.in_bounds(next_row, next_col):
            return 0
        if self.board.grid[next_row][next_col] != piece:
            return 0
        return 1 + self._dfs_count(next_row, next_col, dr, dc, piece)

    def _check_win(self, row, col):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            total = 1 + self._dfs_count(row, col, dr, dc, piece) + self._dfs_count(row, col, -dr, -dc, piece)
            if total >= WIN_LENGTH:
                return True
        return False

    def _is_empty_cell(self, row, col):
        return self.board.in_bounds(row, col) and self.board.grid[row][col] is None

    def _line_profile(self, row, col, dr, dc):
        piece = self.board.grid[row][col]
        forward = self._dfs_count(row, col, dr, dc, piece)
        backward = self._dfs_count(row, col, -dr, -dc, piece)
        total = 1 + forward + backward
        end_row, end_col = row + dr * (forward + 1), col + dc * (forward + 1)
        start_row, start_col = row - dr * (backward + 1), col - dc * (backward + 1)
        open_ends = self._is_empty_cell(end_row, end_col) and self._is_empty_cell(start_row, start_col)
        return total, open_ends

    def _threat_warnings(self, row, col):
        """Pre-check warnings: four-in-a-row alerts and open-three (3-move advance) warnings."""
        warnings = []
        for dr, dc in DIRECTIONS:
            total, open_ends = self._line_profile(row, col, dr, dc)
            if total == 4:
                warnings.append("四连警告：下一步可能形成五连，请注意防守")
            elif total == 3 and open_ends:
                warnings.append("活三提示：可能在数步内形成活四")
        return warnings

    # ------------------------------------------------------------------ moves
    def _try_move(self, text):
        position = self._parse_position(text)
        if position is None:
            return False, "坐标格式错误，请输入列字母加行号，例如 H8（列A-O，行1-15）"
        row, col = position
        if not self._is_valid_move(row, col):
            if self.board.grid[row][col] is not None:
                return False, "该位置已有棋子，无法落子"
            return False, "无效落子"

        player = self.current_player
        piece = self._piece_for_index(len(self.move_history))
        self.board.place_piece(row, col, piece)
        token = f"{COLUMN_LETTERS[col]}{row + 1}"
        self._commit_move(token, (row, col))

        if self._check_win(row, col):
            self._finish(player, "five_in_row")
            return True, f"{player.name} 形成五连，获得胜利！"
        if self.board.is_full():
            self._finish(None, "draw")
            return True, "棋盘已满，和棋"

        message = f"{player.name} 落子 {token}"
        for warning in self._threat_warnings(row, col):
            message += "\n" + warning
        return True, message

    def _undo_last_move(self, undo_info):
        row, col = undo_info
        self.board.place_piece(row, col, None)

    # ------------------------------------------------------------------ rendering
    def format_board(self, style=None):
        style = style or self._board_style()
        separator = SEPARATORS.get(style, " ")
        lines = ["   " + separator.join(COLUMN_LETTERS)]
        for row in range(BOARD_SIZE):
            cells = [self.board.grid[row][col] or EMPTY_CELL for col in range(BOARD_SIZE)]
            lines.append(f"{row + 1:>2} " + separator.join(cells))
            if style == "expanded" and row < BOARD_SIZE - 1:
                lines.append("")
        return "\n".join(lines)

    def render(self):
        print(self.format_board())
