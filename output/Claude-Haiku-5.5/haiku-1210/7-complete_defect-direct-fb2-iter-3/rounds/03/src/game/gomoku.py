"""Gomoku (five-in-a-row) battle module on a 15x15 board."""
import re

from .base import BaseGame

BOARD_SIZE = 15
EMPTY = 0
BLACK = 1
WHITE = 2
PIECE_SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}


def normalize_piece(piece):
    """Convert various piece notations to EMPTY / BLACK / WHITE."""
    if piece is None:
        return EMPTY
    if isinstance(piece, bool):
        raise ValueError(f"invalid gomoku piece: {piece!r}")
    if isinstance(piece, int):
        if piece in (EMPTY, BLACK, WHITE):
            return piece
    elif isinstance(piece, str):
        key = piece.strip().lower()
        if key in ("", "0", "empty", "+"):
            return EMPTY
        if key in ("1", "b", "black", "x", "●"):
            return BLACK
        if key in ("2", "w", "white", "o", "○"):
            return WHITE
    raise ValueError(f"invalid gomoku piece: {piece!r}")


class GomokuBoard:
    """15x15 board. grid[row][col] holds EMPTY, BLACK or WHITE."""

    SIZE = BOARD_SIZE

    def __init__(self):
        self.grid = [[EMPTY] * self.SIZE for _ in range(self.SIZE)]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of range: {row}, {col}")
        self.grid[row][col] = normalize_piece(piece)

    def get_piece(self, row, col):
        return self.grid[row][col]

    @classmethod
    def in_bounds(cls, row, col):
        return 0 <= row < cls.SIZE and 0 <= col < cls.SIZE

    def is_full(self):
        return all(cell != EMPTY for row in self.grid for cell in row)

    def snapshot(self):
        return [list(r) for r in self.grid]

    def restore(self, snap):
        self.grid = [list(r) for r in snap]

    def render_lines(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        lines = ["   " + "".join(chr(65 + c) + " " * len(sep) for c in range(self.SIZE))]
        for r in range(self.SIZE):
            cells = "".join(PIECE_SYMBOLS[self.grid[r][c]] + sep for c in range(self.SIZE))
            lines.append(f"{r + 1:>2} " + cells.rstrip())
        return lines


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    TITLE = "五子棋"
    SIDE_NAMES = ("黑方", "白方")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)

    def create_board(self):
        return GomokuBoard()

    # ----- coordinates and validation -----
    def _parse_position(self, text):
        """Parse 'A10' style text into 0-based (row, col); None if invalid."""
        if not isinstance(text, str):
            return None
        match = re.fullmatch(r"\s*([A-Oa-o])\s*(\d{1,2})\s*", text)
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) == EMPTY

    # ----- DFS line analysis -----
    def _line_run(self, row, col, dr, dc):
        """DFS over the contiguous same-colour run through (row, col) along a line."""
        piece = self.board.get_piece(row, col)
        visited = {(row, col)}
        stack = [(row, col)]
        while stack:
            r, c = stack.pop()
            for sr, sc in ((dr, dc), (-dr, -dc)):
                nr, nc = r + sr, c + sc
                if ((nr, nc) not in visited and self.board.in_bounds(nr, nc)
                        and self.board.get_piece(nr, nc) == piece):
                    visited.add((nr, nc))
                    stack.append((nr, nc))
        return visited

    def _open_ends(self, run, dr, dc):
        open_count = 0
        for r, c in run:
            for sr, sc in ((dr, dc), (-dr, -dc)):
                nr, nc = r + sr, c + sc
                if ((nr, nc) not in run and self.board.in_bounds(nr, nc)
                        and self.board.get_piece(nr, nc) == EMPTY):
                    open_count += 1
        return open_count

    def _check_win(self, row, col):
        if self.board.get_piece(row, col) == EMPTY:
            return False
        for dr, dc in DIRECTIONS:
            if len(self._line_run(row, col, dr, dc)) >= 5:
                return True
        return False

    # ----- BaseGame hooks -----
    def parse_move(self, text):
        return self._parse_position(text)

    def is_legal(self, move):
        return self._is_valid_move(move[0], move[1])

    def apply_move(self, move, mover):
        row, col = move
        self.board.place_piece(row, col, BLACK if mover == 0 else WHITE)

    def move_to_token(self, move):
        row, col = move
        return f"{chr(65 + col)}{row + 1}"

    def warnings_after_move(self, move, mover):
        row, col = move
        messages = []
        side_name = self.SIDE_NAMES[mover]
        for dr, dc in DIRECTIONS:
            run = self._line_run(row, col, dr, dc)
            length = len(run)
            if length >= 5:
                continue
            open_ends = self._open_ends(run, dr, dc)
            if length == 4 and open_ends >= 1:
                msg = f"【警告】{side_name}形成四子连线，下一手可能五连！"
            elif length == 3 and open_ends == 2:
                msg = f"【提示】{side_name}形成活三，注意防守。"
            else:
                continue
            if msg not in messages:
                messages.append(msg)
        return messages

    def check_end(self, move, mover):
        row, col = move
        if self._check_win(row, col):
            return (mover, "五子连珠")
        if self.board.is_full():
            return (None, "棋盘已满")
        return None
