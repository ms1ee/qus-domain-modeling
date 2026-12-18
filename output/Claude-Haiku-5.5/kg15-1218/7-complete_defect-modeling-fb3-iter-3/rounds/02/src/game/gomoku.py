"""Gomoku (five-in-a-row) battle module with DFS-based line detection."""

import re

from .base_game import BaseGame

BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
EMPTY_SYMBOL = "+"
BLACK_SYMBOL = "●"
WHITE_SYMBOL = "○"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
POSITION_PATTERN = re.compile(r"^\s*([A-Oa-o])\s*(\d{1,2})\s*$")
SPACING = {"compact": " ", "standard": "  ", "expanded": "   "}


def normalize_piece(piece):
    """Normalize piece input to 'B' (black), 'W' (white) or None (empty)."""
    if piece is None:
        return None
    if piece in ("B", "b", "black", "BLACK", "●", 1):
        return "B"
    if piece in ("W", "w", "white", "WHITE", "○", 2):
        return "W"
    raise ValueError(f"unknown gomoku piece: {piece!r}")


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = normalize_piece(piece)

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_inside(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def _dfs(self, row, col, dr, dc, color):
        """Depth-first walk along one direction; returns (count, end_row, end_col)."""
        nr, nc = row + dr, col + dc
        if not self.is_inside(nr, nc) or self.grid[nr][nc] != color:
            return 0, nr, nc
        count, er, ec = self._dfs(nr, nc, dr, dc, color)
        return count + 1, er, ec

    def line_info(self, row, col, dr, dc):
        """Return (line length, both ends open) for the stone at (row, col)."""
        color = self.grid[row][col]
        fwd_count, fr, fc = self._dfs(row, col, dr, dc, color)
        back_count, br, bc = self._dfs(row, col, -dr, -dc, color)
        length = 1 + fwd_count + back_count
        open_ends = all(
            self.is_inside(r, c) and self.grid[r][c] is None
            for r, c in ((fr, fc), (br, bc))
        )
        return length, open_ends

    def check_win(self, row, col):
        if not self.is_inside(row, col) or self.grid[row][col] is None:
            return False
        return any(self.line_info(row, col, dr, dc)[0] >= 5 for dr, dc in DIRECTIONS)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()

    def side_color(self, side):
        return "B" if side == 0 else "W"

    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into 0-based (row, col), or None."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text)
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        if not self.board.is_inside(row, col):
            return False
        return self.board.grid[row][col] is None

    def _check_win(self, row, col):
        return self.board.check_win(row, col)

    # ----- hooks -----
    def _parse_move(self, text):
        position = self._parse_position(text)
        if position is None:
            raise ValueError("坐标格式错误，应为列字母+行号，如 A10（列 A-O，行 1-15）")
        row, col = position
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _validate(self, notation):
        position = self._parse_position(notation)
        if position is None or not self._is_valid_move(*position):
            return "该位置已有棋子或超出棋盘"
        return None

    def _apply(self, notation):
        row, col = self._parse_position(notation)
        self.board.place_piece(row, col, self.side_color(self.turn))
        return {"row": row, "col": col}

    def _revert(self, undo, notation):
        self.board.place_piece(undo["row"], undo["col"], None)

    def _check_result(self, record):
        row, col = record["undo"]["row"], record["undo"]["col"]
        if self._check_win(row, col):
            return record["side"], f"{self.players[record['side']].name} 五连获胜"
        if self.board.is_full():
            return None, "棋盘已满，和棋"
        return None

    def _warnings(self, record):
        row, col = record["undo"]["row"], record["undo"]["col"]
        messages = []
        for dr, dc in DIRECTIONS:
            length, open_ends = self.board.line_info(row, col, dr, dc)
            if length == 4:
                messages.append("警告：形成四连，对方需立即防守！")
            elif length == 3 and open_ends:
                messages.append("提示：形成活三，注意局势变化。")
        return messages

    def render(self):
        sep = SPACING.get(self.config.display_mode, SPACING["standard"])
        symbols = {"B": BLACK_SYMBOL, "W": WHITE_SYMBOL}
        lines = ["   " + sep.join(COLUMN_LETTERS)]
        for r in range(BOARD_SIZE):
            cells = [symbols.get(self.board.grid[r][c], EMPTY_SYMBOL) for c in range(BOARD_SIZE)]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
        return "\n".join(lines)
