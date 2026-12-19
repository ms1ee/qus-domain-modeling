"""Gomoku (five-in-a-row) battle module."""

import re

from game.base import BaseGame, MoveError

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
_POSITION_RE = re.compile(r"([A-Oa-o])\s*(\d{1,2})")


class GomokuBoard:
    """15x15 grid; cells hold None, 'B' (black) or 'W' (white)."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def render(self, style="standard"):
        sep = {"compact": "", "expanded": "  "}.get(style, " ")
        letters = sep.join(chr(ord("A") + c) for c in range(self.size))
        lines = ["   " + letters]
        for r in range(self.size):
            cells = sep.join(SYMBOLS[self.grid[r][c]] for c in range(self.size))
            lines.append(f"{r + 1:>2} {cells}")
        if style == "expanded":
            lines.append("   " + letters)
        return "\n".join(lines)


class GomokuGame(BaseGame):
    """Gomoku battle: player1 plays black (●), player2 plays white (○)."""

    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)

    def render(self):
        return self.board.render(self.board_style())

    def _color_of(self, player):
        return BLACK if player is self.player1 else WHITE

    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into 0-based (row, col); None if invalid."""
        if not isinstance(text, str):
            return None
        match = _POSITION_RE.fullmatch(text.strip())
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return row, col

    def _format_position(self, row, col):
        return f"{chr(ord('A') + col)}{row + 1}"

    def _is_valid_move(self, row, col):
        """In bounds, and not already holding a piece of the moving colour.

        Placing on an opponent's piece is allowed and replaces it.
        """
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) != self._color_of(self.current_player)

    def _apply_move(self, text):
        position = self._parse_position(text)
        if position is None:
            raise MoveError("坐标格式错误，请输入类似 A10 的坐标（列 A-O，行 1-15）")
        row, col = position
        if not self._is_valid_move(row, col):
            raise MoveError("坐标越界或与同色棋子重复")
        color = self._color_of(self.current_player)
        previous = self.board.get_piece(row, col)
        if previous is not None:
            self._say("注意：本次落子覆盖了对方的棋子。")
        self.board.place_piece(row, col, color)
        return self._format_position(row, col), (row, col, previous)

    def _revert_move(self, record):
        row, col, previous = record
        self.board.place_piece(row, col, previous)

    def _is_winning_move(self, record):
        row, col, _ = record
        self._threat_warning(row, col)
        return self._check_win(row, col)

    def _dfs(self, row, col, dr, dc, color, visited):
        """Depth-first count of consecutive same-colour stones in one direction."""
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or (nr, nc) in visited:
            return 0
        if self.board.get_piece(nr, nc) != color:
            return 0
        visited.add((nr, nc))
        return 1 + self._dfs(nr, nc, dr, dc, color, visited)

    def _line_length(self, row, col, dr, dc):
        color = self.board.get_piece(row, col)
        visited = {(row, col)}
        return (
            1
            + self._dfs(row, col, dr, dc, color, visited)
            + self._dfs(row, col, -dr, -dc, color, visited)
        )

    def _threat_warning(self, row, col):
        longest = max(self._line_length(row, col, dr, dc) for dr, dc in DIRECTIONS)
        if longest == 4:
            self._say("警告：出现四连（冲四/活四），对方必须立即防守！")
        elif longest == 3:
            self._say("提示：出现三连，请留意连线威胁。")

    def _check_win(self, row, col):
        """True if the stone at (row, col) belongs to a line of five or more."""
        if self.board.get_piece(row, col) is None:
            return False
        for dr, dc in DIRECTIONS:
            if self._line_length(row, col, dr, dc) >= 5:
                return True
        return False
