"""Gomoku (five in a row) rules, board and battle flow."""

import re

from game.base_battle import BaseBattle

BOARD_SIZE = 15
WIN_LENGTH = 5
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
BLACK_PIECE = "●"
WHITE_PIECE = "○"
EMPTY_CELL = "+"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
POSITION_PATTERN = re.compile(r"^\s*([A-Oa-o])\s*(\d{1,2})\s*$")
_BLACK_ALIASES = {"●", "black", "b"}
_WHITE_ALIASES = {"○", "white", "w"}


def normalize_piece(piece):
    if piece is None:
        return None
    key = str(piece).strip().lower()
    if key in _BLACK_ALIASES:
        return BLACK_PIECE
    if key in _WHITE_ALIASES:
        return WHITE_PIECE
    raise ValueError(f"unknown gomoku piece: {piece!r}")


class GomokuBoard:
    """15x15 board; grid[row][col] holds None, '●' or '○'. Row 0 is the top row (labelled 1)."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of board: {row}, {col}")
        self.grid[row][col] = normalize_piece(piece)

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_empty(self, row, col):
        return self.grid[row][col] is None

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COLUMN_LABELS[:self.size])]
        for r in range(self.size):
            cells = [cell if cell else EMPTY_CELL for cell in self.grid[r]]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
        return lines


class GomokuGame(BaseBattle):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()

    # ------------------------------------------------------------------
    # Coordinate handling and validation
    # ------------------------------------------------------------------
    def _parse_position(self, text):
        match = POSITION_PATTERN.match(text or "")
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not self.board.in_bounds(row, col):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.is_empty(row, col)

    # ------------------------------------------------------------------
    # Victory detection (DFS along each line direction)
    # ------------------------------------------------------------------
    def _line_length(self, row, col, dr, dc):
        """Depth-first search over same-colour stones connected along one axis."""
        color = self.board.get_piece(row, col)
        visited = {(row, col)}
        stack = [(row, col)]
        while stack:
            r, c = stack.pop()
            for sr, sc in ((dr, dc), (-dr, -dc)):
                nr, nc = r + sr, c + sc
                if (self.board.in_bounds(nr, nc) and (nr, nc) not in visited
                        and self.board.get_piece(nr, nc) == color):
                    visited.add((nr, nc))
                    stack.append((nr, nc))
        return len(visited)

    def _threat_length(self, row, col):
        """Longest same-colour line through (row, col); used for threat pre-checks."""
        if self.board.get_piece(row, col) is None:
            return 0
        return max(self._line_length(row, col, dr, dc) for dr, dc in DIRECTIONS)

    def _check_win(self, row, col):
        if self.board.get_piece(row, col) is None:
            return False
        return any(self._line_length(row, col, dr, dc) >= WIN_LENGTH for dr, dc in DIRECTIONS)

    # ------------------------------------------------------------------
    # BaseBattle hooks
    # ------------------------------------------------------------------
    def _try_move(self, text):
        position = self._parse_position(text)
        if position is None:
            raise ValueError("坐标格式错误，请输入列字母加行号，例如 A10（列 A-O，行 1-15）")
        row, col = position
        if not self._is_valid_move(row, col):
            raise ValueError("该位置不可落子（已有棋子）")
        piece = BLACK_PIECE if self.current_index == 0 else WHITE_PIECE
        self.board.place_piece(row, col, piece)
        length = self._threat_length(row, col)
        if length >= 4:
            self.notice = "形成四连威胁，对方需立即防守！"
        elif length == 3:
            self.notice = "形成三连，注意局势变化。"
        coordinate = f"{COLUMN_LABELS[col]}{row + 1}"
        return coordinate, (row, col)

    def _revert(self, undo):
        row, col = undo
        self.board.place_piece(row, col, None)

    def _outcome(self, record):
        row, col = record["undo"]
        if self._check_win(row, col):
            return True, record["player_index"]
        if self.board.is_full():
            return True, None
        return False, None

    def render(self):
        style = self._style()
        header = (f"五子棋  黑(●): {self.player1.name}  白(○): {self.player2.name}  "
                  f"步数: {len(self.history)}")
        return "\n".join([header] + self.board.render(style))
