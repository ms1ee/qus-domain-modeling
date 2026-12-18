"""Gomoku (five in a row) on a 15x15 board with DFS-based win and threat checks."""
import re

from game.base import BaseGame

BLACK_STONE = "●"
WHITE_STONE = "○"
EMPTY_POINT = "+"
BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "   "}


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.columns

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, SEPARATORS["standard"])
        header = "   " + sep.join(COLUMN_LETTERS[c] for c in range(self.columns))
        lines = [header]
        for r in range(self.rows):
            cells = []
            for c in range(self.columns):
                piece = self.grid[r][c]
                cells.append(EMPTY_POINT if piece is None else piece)
            lines.append(f"{r + 1:>2} " + sep.join(cells))
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)
        self.symbols = (BLACK_STONE, WHITE_STONE)

    # ------------------------------------------------------------ coordinates
    @staticmethod
    def _parse_position(text):
        """Parse 'A10' style text into 0-based (row, col); None if invalid."""
        if not isinstance(text, str):
            return None
        match = re.fullmatch(r"\s*([A-Oa-o])\s*(\d{1,2})\s*", text)
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    @staticmethod
    def _format_position(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _is_valid_move(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) is None

    def _is_empty_cell(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    # ------------------------------------------------------------ DFS checks
    def _count_direction(self, row, col, dr, dc, color):
        """Count consecutive stones of `color` from (row, col) along (dr, dc) by DFS."""
        count = 0
        visited = set()
        stack = [(row + dr, col + dc)]
        while stack:
            r, c = stack.pop()
            if (r, c) in visited or not self.board.in_bounds(r, c):
                continue
            if self.board.get_piece(r, c) != color:
                continue
            visited.add((r, c))
            count += 1
            stack.append((r + dr, c + dc))
        return count

    def _check_win(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        color = self.board.get_piece(row, col)
        if color is None:
            return False
        for dr, dc in DIRECTIONS:
            length = (1 + self._count_direction(row, col, dr, dc, color)
                      + self._count_direction(row, col, -dr, -dc, color))
            if length >= 5:
                return True
        return False

    def _threat_warnings(self, row, col):
        """Pre-check lines through (row, col): four-in-a-row threats and open threes."""
        color = self.board.get_piece(row, col)
        warnings = []
        if color is None:
            return warnings
        for dr, dc in DIRECTIONS:
            forward = self._count_direction(row, col, dr, dc, color)
            backward = self._count_direction(row, col, -dr, -dc, color)
            length = 1 + forward + backward
            if length >= 5:
                continue
            open_forward = self._is_empty_cell(row + dr * (forward + 1), col + dc * (forward + 1))
            open_backward = self._is_empty_cell(row - dr * (backward + 1), col - dc * (backward + 1))
            if length == 4 and (open_forward or open_backward):
                warnings.append("四连警告：下一手即可成五，请立即防守！")
            elif length == 3 and open_forward and open_backward:
                warnings.append("活三提示：再走一手可形成活四。")
        return warnings

    # ------------------------------------------------------------ BaseGame hooks
    def _parse_input(self, text):
        position = self._parse_position(text)
        if position is None:
            raise ValueError("坐标格式无效，请输入如 A10 的坐标（列 A-O，行 1-15）。")
        row, col = position
        if not self._is_valid_move(row, col):
            raise ValueError("该位置超出边界或已有棋子，请重新选择。")
        return {"token": self._format_position(row, col), "row": row, "col": col}

    def _apply(self, data):
        self.board.place_piece(data["row"], data["col"], self.symbols[self.current])
        return (data["row"], data["col"])

    def _revert(self, undo_info):
        row, col = undo_info
        self.board.place_piece(row, col, None)

    def _outcome(self, data):
        if self._check_win(data["row"], data["col"]):
            return "win"
        if self.board.is_full():
            return "draw"
        return None

    def _warnings(self, data):
        return self._threat_warnings(data["row"], data["col"])

    def _render_board(self):
        return self.board.render(self.config.board_display_style)

    def _tip(self):
        return "五子棋暂不提供提示功能。"
