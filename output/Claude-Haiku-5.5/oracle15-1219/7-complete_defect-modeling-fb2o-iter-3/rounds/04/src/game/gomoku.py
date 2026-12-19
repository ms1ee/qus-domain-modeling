"""Gomoku (five-in-a-row) battle module."""

import re

from game.base import BaseGame

BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
BLACK_STONE = "●"
WHITE_STONE = "○"
EMPTY_MARK = "+"
WIN_LENGTH = 5
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
CELL_SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "   "}
COORD_PATTERN = re.compile(r"\s*([A-Oa-o])\s*(\d{1,2})\s*")


class GomokuBoard:
    """15x15 board. grid[row][col] holds None or a stone symbol."""

    def __init__(self, size=BOARD_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None for _ in range(size)] for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.columns

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        separator = CELL_SEPARATORS.get(style, CELL_SEPARATORS["standard"])
        lines = ["    " + separator.join(COLUMN_LETTERS[:self.columns])]
        for row in range(self.rows):
            cells = [EMPTY_MARK if cell is None else cell for cell in self.grid[row]]
            lines.append(f"{row + 1:>3} " + separator.join(cells))
        return "\n".join(lines)


class GomokuGame(BaseGame):
    """Gomoku battle. Player 1 plays black (●), player 2 plays white (○)."""

    GAME_TYPE = "gomoku"
    SIDE_LABELS = {1: "黑 ●", 2: "白 ○"}
    SIDE_STONES = {1: BLACK_STONE, 2: WHITE_STONE}

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)

    # ------------------------------------------------------------------
    # Coordinates and validity
    # ------------------------------------------------------------------
    def _parse_position(self, text):
        """Parse 'A10' style input into 0-based (row, col); None when invalid or out of range."""
        if not isinstance(text, str):
            return None
        match = COORD_PATTERN.fullmatch(text)
        if match is None:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not self.board.in_bounds(row, col):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    def _coordinate(self, row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    # ------------------------------------------------------------------
    # DFS based win and threat detection
    # ------------------------------------------------------------------
    def _dfs_run(self, row, col, d_row, d_col, piece):
        """Walk from (row, col) in one direction; return (same-colour run length, open ends)."""
        next_row, next_col = row + d_row, col + d_col
        if not self.board.in_bounds(next_row, next_col):
            return 0, 0
        cell = self.board.get_piece(next_row, next_col)
        if cell == piece:
            count, open_ends = self._dfs_run(next_row, next_col, d_row, d_col, piece)
            return count + 1, open_ends
        if cell is None:
            return 0, 1
        return 0, 0

    def _line_info(self, row, col, d_row, d_col, piece):
        forward_count, forward_open = self._dfs_run(row, col, d_row, d_col, piece)
        backward_count, backward_open = self._dfs_run(row, col, -d_row, -d_col, piece)
        return 1 + forward_count + backward_count, forward_open + backward_open

    def _check_win(self, row, col):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        return any(
            self._line_info(row, col, d_row, d_col, piece)[0] >= WIN_LENGTH
            for d_row, d_col in DIRECTIONS
        )

    def _threat_warning(self, row, col):
        """Pre-check for four-in-a-row (advance warning) and open three."""
        piece = self.board.get_piece(row, col)
        if piece is None:
            return None
        warning = None
        for d_row, d_col in DIRECTIONS:
            length, open_ends = self._line_info(row, col, d_row, d_col, piece)
            if length >= 4 and open_ends >= 1:
                return "【四连预警】对方必须立即防守，否则下一手可能形成五连"
            if length == 3 and open_ends == 2:
                warning = "【三连提示】出现活三，注意防范"
        return warning

    # ------------------------------------------------------------------
    # Moves
    # ------------------------------------------------------------------
    def apply_move_text(self, text):
        if self.finished:
            return False, "对局已结束"
        position = self._parse_position(text)
        if position is None:
            return False, "坐标无效：请输入列字母 A-O 加行号 1-15，例如 A10"
        row, col = position
        if not self._is_valid_move(row, col):
            return False, "该位置已有棋子或超出棋盘，请重新选择"

        side = self.current_side
        self.board.place_piece(row, col, self.SIDE_STONES[side])
        self._commit_move({"token": self._coordinate(row, col), "side": side,
                           "row": row, "col": col})

        if self._check_win(row, col):
            self._finish(side)
            return True, f"{self.player_of(side).name} 五连获胜！"
        if self.board.is_full():
            self._finish(None)
            return True, "棋盘已满，和棋"

        warning = self._threat_warning(row, col)
        self._switch_side()
        return True, warning or ""

    def _revert_board(self, entry):
        self.board.place_piece(entry["row"], entry["col"], None)
