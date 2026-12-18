"""Gomoku (five-in-a-row) game: 15x15 board, DFS win detection, undo and forfeit."""

import re

from game.base import BaseGame

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
EMPTY_SYMBOL = "+"
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
COORD_PATTERN = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")


class GomokuBoard:
    def __init__(self, rows=BOARD_SIZE, columns=BOARD_SIZE):
        self.rows = rows
        self.columns = columns
        self.grid = [[None] * columns for _ in range(rows)]

    def place_piece(self, row, col, piece):
        """Place a piece at 0-based (row, col). piece None clears the cell."""
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        sep = {"compact": "", "standard": " ", "expanded": "  "}.get(style, " ")
        lines = ["   " + sep.join(chr(ord("A") + c) for c in range(self.columns))]
        for r in range(self.rows):
            cells = []
            for c in range(self.columns):
                piece = self.grid[r][c]
                cells.append(EMPTY_SYMBOL if piece is None else PIECE_SYMBOLS.get(piece, "?"))
            lines.append(f"{r + 1:>2} " + sep.join(cells))
            if style == "expanded" and r < self.rows - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"
    HELP_TEXT = (
        "指令: 输入坐标落子, 列字母A-O + 行号1-15, 如 A10 | undo/悔棋 (仅可悔最后一步) | "
        "forfeit/认输 | save/退出 | help/帮助"
    )

    def _create_board(self):
        return GomokuBoard(BOARD_SIZE, BOARD_SIZE)

    def render(self):
        return self.board.render(self._display_style())

    def _side_label(self, index):
        return "黑方●" if index == 1 else "白方○"

    def _piece_for_index(self, index):
        return BLACK if index == 1 else WHITE

    @staticmethod
    def _notation(row, col):
        return f"{chr(ord('A') + col)}{row + 1}"

    # ----- coordinates and validity -----
    def _parse_position(self, text):
        """Parse 'A10' into 0-based (row, col). Returns None when invalid."""
        match = COORD_PATTERN.match((text or "").strip())
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        if not (0 <= row < self.board.rows and 0 <= col < self.board.columns):
            return False
        return self.board.grid[row][col] is None

    # ----- DFS line detection -----
    def _dfs_count(self, row, col, dr, dc, piece):
        nr, nc = row + dr, col + dc
        if not (0 <= nr < self.board.rows and 0 <= nc < self.board.columns):
            return 0
        if self.board.grid[nr][nc] != piece:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, piece)

    def _line_length(self, row, col, dr, dc):
        piece = self.board.grid[row][col]
        return 1 + self._dfs_count(row, col, dr, dc, piece) + self._dfs_count(row, col, -dr, -dc, piece)

    def _max_line_length(self, row, col):
        if self.board.grid[row][col] is None:
            return 0
        return max(self._line_length(row, col, dr, dc) for dr, dc in DIRECTIONS)

    def _check_win(self, row, col):
        if self.board.grid[row][col] is None:
            return False
        return any(self._line_length(row, col, dr, dc) >= WIN_LENGTH for dr, dc in DIRECTIONS)

    # ----- BaseGame hooks -----
    def _parse_move(self, text):
        position = self._parse_position(text)
        if position is None:
            return "坐标格式错误，请输入列字母加行号，例如 A10", None
        row, col = position
        if not self._is_valid_move(row, col):
            return "该位置不可落子（超出棋盘或已有棋子）", None
        return None, (row, col)

    def _apply(self, payload):
        row, col = payload
        self.board.place_piece(row, col, self._piece_for_index(self.current_index()))
        return self._notation(row, col), (row, col)

    def _revert(self, undo_info):
        row, col = undo_info
        self.board.place_piece(row, col, None)

    def _check_outcome(self, payload, mover):
        row, col = payload
        if self._check_win(row, col):
            return mover, "五连珠"
        if self.board.is_full():
            return None, "棋盘已满"
        if self._max_line_length(row, col) >= 4:
            print("[提示] 已形成冲四威胁，对手需立即应对!")
        return None
