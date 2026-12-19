"""Gomoku (five in a row) on a 15x15 board with DFS-based win and threat detection."""

import re

from game.base import BaseBoardGame

EMPTY = 0
BLACK = 1
WHITE = 2
SIZE = 15
PIECE_SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
POSITION_RE = re.compile(r"^\s*([A-Oa-o])\s*(\d{1,2})\s*$")
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))


class GomokuBoard:
    def __init__(self, size=SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece (EMPTY clears the cell). Returns the previous content."""
        previous = self.grid[row][col]
        self.grid[row][col] = piece
        return previous

    def is_full(self):
        return all(cell != EMPTY for row in self.grid for cell in row)

    def render(self, style="standard"):
        symbols = [[PIECE_SYMBOLS[cell] for cell in row] for row in self.grid]
        if style == "compact":
            return "\n".join("".join(row) for row in symbols)
        if style == "expanded":
            header = "     " + "".join(f"{ch:<4}" for ch in COLUMN_LETTERS[:self.size]).rstrip()
            lines = [header]
            for r, row in enumerate(symbols):
                lines.append(f"{r + 1:>3}  " + "   ".join(row))
            return "\n".join(lines)
        header = "    " + " ".join(COLUMN_LETTERS[:self.size])
        lines = [header]
        for r, row in enumerate(symbols):
            lines.append(f"{r + 1:>2}  " + " ".join(row))
        return "\n".join(lines)


class GomokuGame(BaseBoardGame):
    GAME_TYPE = "gomoku"
    SIDE_NAMES = ("黑子(●)", "白子(○)")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()

    # ----------------------------------------------------------- helpers
    def _color_of_turn(self):
        return BLACK if self.turn_index == 0 else WHITE

    def render(self):
        return self.board.render(self.config_manager.get_board_style())

    def _parse_position(self, text):
        """Parse 'A10' style coordinates into 0-based (row, col), or None if invalid."""
        if not isinstance(text, str):
            return None
        match = POSITION_RE.match(text)
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not self.board.in_bounds(row, col):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        """A move is valid only inside the board and on an empty cell.

        Any occupied position (including one holding the opponent's piece) is a
        duplicate placement and is rejected.
        """
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) == EMPTY

    def _is_empty_cell(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) == EMPTY

    def _dfs(self, row, col, dr, dc, piece):
        """Depth-first walk from (row, col) along (dr, dc) over cells holding `piece`.

        Returns (run_length, last_row, last_col) where last is the furthest matching cell
        (or the start cell when nothing matches).
        """
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.get_piece(nr, nc) != piece:
            return 0, row, col
        length, lr, lc = self._dfs(nr, nc, dr, dc, piece)
        return 1 + length, lr, lc

    def _line_info(self, row, col, dr, dc, piece=None):
        """Return (total run length through (row, col), number of open ends)."""
        if piece is None:
            piece = self.board.get_piece(row, col)
        fwd, fr_, fc_ = self._dfs(row, col, dr, dc, piece)
        back, br, bc = self._dfs(row, col, -dr, -dc, piece)
        total = 1 + fwd + back
        open_ends = 0
        if self._is_empty_cell(fr_ + dr, fc_ + dc):
            open_ends += 1
        if self._is_empty_cell(br - dr, bc - dc):
            open_ends += 1
        return total, open_ends

    def _check_win(self, row, col):
        """True when the piece at (row, col) completes five or more in a row."""
        piece = self.board.get_piece(row, col)
        if piece == EMPTY:
            return False
        for dr, dc in DIRECTIONS:
            total, _ = self._line_info(row, col, dr, dc, piece)
            if total >= 5:
                return True
        return False

    def _four_warning(self, row, col):
        """Pre-check for four-in-a-row threats created by the piece at (row, col)."""
        for dr, dc in DIRECTIONS:
            total, open_ends = self._line_info(row, col, dr, dc)
            if total == 4 and open_ends == 2:
                return "【活四预警】下一手可形成五连!"
            if total == 4 and open_ends == 1:
                return "【冲四预警】注意防守!"
        return None

    # --------------------------------------------------------- engine hooks
    def _try_move(self, text):
        position = self._parse_position(text)
        if position is None:
            return False, "坐标格式错误，请输入列字母加行号，例如 H8。", None
        row, col = position
        if not self._is_valid_move(row, col):
            return False, "无效落子：该位置已有棋子或超出边界，请重新选择。", None
        color = self._color_of_turn()
        previous = self.board.place_piece(row, col, color)
        canonical = f"{COLUMN_LETTERS[col]}{row + 1}"
        undo = {
            "text": canonical,
            "row": row,
            "col": col,
            "previous": previous,
            "color": color,
        }
        message = f"{self.current_player.name} 落子 {canonical}"
        warning = self._four_warning(row, col)
        if warning:
            message += "  " + warning
        return True, message, undo

    def _undo_move(self, undo):
        self.board.place_piece(undo["row"], undo["col"], undo["previous"])

    def _is_winning_state(self, undo):
        return self._check_win(undo["row"], undo["col"])

    def _is_draw(self):
        return self.board.is_full()
