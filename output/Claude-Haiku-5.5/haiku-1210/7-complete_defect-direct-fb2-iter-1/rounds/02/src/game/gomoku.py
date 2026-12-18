"""Gomoku (five-in-a-row) rules: board, coordinate parsing, DFS win detection and threat warnings."""
from game.base import BaseGame, parse_int_tuple

EMPTY = 0
BLACK = 1
WHITE = 2
BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
PIECE_SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "   "}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))


def format_position(row, col):
    """Return the display label of a 0-based (row, col), e.g. (0, 0) -> 'A15'."""
    return f"{COLUMN_LETTERS[col]}{BOARD_SIZE - row}"


class GomokuBoard:
    """15x15 board. Cell values: 0 empty, 1 black, 2 white."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = EMPTY if piece is None else piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell != EMPTY for line in self.grid for cell in line)

    def render(self, style="standard"):
        separator = SEPARATORS.get(style, "  ")
        lines = ["   " + separator.join(COLUMN_LETTERS[:self.size])]
        for r in range(self.size):
            cells = separator.join(PIECE_SYMBOLS[self.grid[r][c]] for c in range(self.size))
            lines.append(f"{self.size - r:>2} " + cells)
            if style == "expanded" and r < self.size - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame(BaseGame):
    """Gomoku battle. Player 1 plays black, player 2 plays white."""

    GAME_TYPE = "gomoku"
    SIDE_LABELS = ("黑方", "白方")

    def _create_board(self):
        return GomokuBoard(BOARD_SIZE)

    # ------------------------------------------------------------------
    # Coordinates and validity
    # ------------------------------------------------------------------
    def _parse_position(self, text):
        """Parse labels like 'A10' into 0-based (row, col); None when invalid."""
        if not isinstance(text, str):
            return None
        token = text.strip().upper()
        if len(token) < 2 or len(token) > 3:
            return None
        letter, digits = token[0], token[1:]
        if letter not in COLUMN_LETTERS or not digits.isdigit():
            return None
        number = int(digits)
        if not 1 <= number <= BOARD_SIZE:
            return None
        return (BOARD_SIZE - number, COLUMN_LETTERS.index(letter))

    @staticmethod
    def _in_bounds(row, col):
        return 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE

    def _is_valid_move(self, row, col):
        return self._in_bounds(row, col) and self.board.grid[row][col] == EMPTY

    # ------------------------------------------------------------------
    # DFS based line analysis
    # ------------------------------------------------------------------
    def _dfs_count(self, row, col, dr, dc, piece):
        """Depth-first walk along one direction counting consecutive same-colour stones."""
        nr, nc = row + dr, col + dc
        if not self._in_bounds(nr, nc):
            return 0
        if self.board.grid[nr][nc] != piece:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, piece)

    def _run_info(self, row, col, dr, dc, piece):
        """Return (line length, open_end_a, open_end_b) through (row, col) along (dr, dc)."""
        grid = self.board.grid
        forward = self._dfs_count(row, col, dr, dc, piece)
        backward = self._dfs_count(row, col, -dr, -dc, piece)
        length = forward + backward + 1
        end_a = (row + (forward + 1) * dr, col + (forward + 1) * dc)
        end_b = (row - (backward + 1) * dr, col - (backward + 1) * dc)
        open_a = self._in_bounds(*end_a) and grid[end_a[0]][end_a[1]] == EMPTY
        open_b = self._in_bounds(*end_b) and grid[end_b[0]][end_b[1]] == EMPTY
        return length, open_a, open_b

    def _check_win(self, row, col):
        """True when the piece at (row, col) forms five or more in a row."""
        piece = self.board.grid[row][col]
        if piece == EMPTY:
            return False
        for dr, dc in DIRECTIONS:
            length, _, _ = self._run_info(row, col, dr, dc, piece)
            if length >= 5:
                return True
        return False

    def _threat_kind(self, row, col, piece):
        """Pre-check for four-in-a-row and open-three patterns through (row, col)."""
        for dr, dc in DIRECTIONS:
            length, open_a, open_b = self._run_info(row, col, dr, dc, piece)
            if length == 4 and open_a and open_b:
                return "活四"
            if length == 4 and (open_a or open_b):
                return "冲四"
            if length == 3 and open_a and open_b:
                return "活三"
        return None

    # ------------------------------------------------------------------
    # BaseGame hooks
    # ------------------------------------------------------------------
    def _validate_move(self, move):
        row, col = move
        if self._is_valid_move(row, col):
            return True, ""
        if not self._in_bounds(row, col):
            return False, "坐标超出棋盘范围"
        return False, "该位置已有棋子"

    def _apply_on_board(self, move, mover):
        row, col = move
        self.board.place_piece(row, col, BLACK if mover == 0 else WHITE)
        return None

    def _revert_on_board(self, move, info, mover):
        row, col = move
        self.board.place_piece(row, col, EMPTY)

    def _is_winning_move(self, move, mover):
        row, col = move
        return self._check_win(row, col)

    def _after_move_message(self, move, mover):
        row, col = move
        piece = self.board.grid[row][col]
        kind = self._threat_kind(row, col, piece)
        if kind is None:
            return ""
        side = self.SIDE_LABELS[mover]
        return f"提示：{side}形成{kind}，请注意防守。"

    def _board_full(self):
        return self.board.is_full()

    def parse_input(self, text):
        return self._parse_position(text)

    def parse_move_text(self, text):
        return parse_int_tuple(text, 2)

    def format_move(self, move):
        return f"{move[0]},{move[1]}"
