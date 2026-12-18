"""Gomoku (five-in-a-row) battle module on a 15x15 board."""

import re

from game.base import BattleSession

BOARD_SIZE = 15
COLUMNS = "ABCDEFGHIJKLMNO"
EMPTY = 0
BLACK = 1
WHITE = 2
PIECE_SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
POSITION_PATTERN = re.compile(r"\s*([A-Oa-o])\s*(\d{1,2})\s*")
MOVE_FORMAT_HELP = "落子格式：列字母 + 行号，例如 H8（列 A-O，行 1-15）。黑子 ●（先手），白子 ○（后手）。"


class GomokuBoard:
    """15x15 grid. grid[row][col] holds EMPTY, BLACK or WHITE; row 0 is board row 1."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of board: {row}, {col}")
        self.grid[row][col] = EMPTY if piece is None else piece

    def is_full(self):
        return all(cell != EMPTY for row in self.grid for cell in row)

    def render(self, extra_spacing=1):
        spacing = " " * (1 + extra_spacing)
        lines = ["    " + "".join(column + spacing for column in COLUMNS[:self.size])]
        for row in range(self.size - 1, -1, -1):
            cells = "".join(PIECE_SYMBOLS[self.grid[row][col]] + spacing
                            for col in range(self.size))
            lines.append(f"{row + 1:>3} {cells}")
        return "\n".join(lines)


class GomokuGame(BattleSession):
    """A Gomoku battle between two players. Black (●) moves first."""

    GAME_TYPE = "gomoku"
    PLAYER_SYMBOLS = ("●", "○")
    MOVE_FORMAT_HELP = MOVE_FORMAT_HELP

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)

    def render(self):
        return self.board.render(self.extra_spacing())

    # ----------------------------------------------------- coordinates
    def _parse_position(self, text):
        """Parse 'A10' style text into 0-based (row, col). Returns None if invalid."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.fullmatch(text)
        if match is None:
            return None
        col = COLUMNS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        """Inside the board and the intersection is empty."""
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) == EMPTY

    # ------------------------------------------------ DFS line analysis
    def _dfs_count(self, row, col, dr, dc, color):
        """Depth-first walk in one direction counting consecutive stones of `color`."""
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.get_piece(nr, nc) != color:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, color)

    def _line_length(self, row, col, dr, dc, color):
        return 1 + self._dfs_count(row, col, dr, dc, color) + self._dfs_count(row, col, -dr, -dc, color)

    def _check_win(self, row, col):
        """True if the stone at (row, col) forms five or more in a row."""
        if not self.board.in_bounds(row, col):
            return False
        color = self.board.get_piece(row, col)
        if color == EMPTY:
            return False
        return any(self._line_length(row, col, dr, dc, color) >= 5 for dr, dc in DIRECTIONS)

    def _open_end_count(self, row, col, dr, dc, color):
        """Number of empty cells at both ends of the consecutive run through (row, col)."""
        count = 0
        for sign in (1, -1):
            r, c = row, col
            while (self.board.in_bounds(r + sign * dr, c + sign * dc)
                   and self.board.get_piece(r + sign * dr, c + sign * dc) == color):
                r += sign * dr
                c += sign * dc
            nr, nc = r + sign * dr, c + sign * dc
            if self.board.in_bounds(nr, nc) and self.board.get_piece(nr, nc) == EMPTY:
                count += 1
        return count

    def _analyze_threat(self, row, col):
        """Pre-check for four-in-a-row and open-three threats after a move."""
        color = self.board.get_piece(row, col)
        messages = []
        for dr, dc in DIRECTIONS:
            length = self._line_length(row, col, dr, dc, color)
            open_ends = self._open_end_count(row, col, dr, dc, color)
            if length >= 4 and open_ends >= 1:
                messages.append("四连预警：对方必须立即防守，否则将形成五连！")
            elif length == 3 and open_ends == 2:
                messages.append("活三预警：己方可能在数步内形成活四，请注意防守。")
        return " ".join(dict.fromkeys(messages))

    # ----------------------------------------------- battle hooks
    def _normalize(self, text):
        if not isinstance(text, str):
            return None, "坐标格式错误，请使用如 H8 的格式（列 A-O，行 1-15）。"
        match = POSITION_PATTERN.fullmatch(text)
        if match is None:
            return None, "坐标格式错误，请使用如 H8 的格式（列 A-O，行 1-15）。"
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None, "坐标超出棋盘范围，行号必须在 1-15 之间。"
        col = COLUMNS.index(match.group(1).upper())
        return f"{COLUMNS[col]}{row + 1}", ""

    def _execute(self, canonical):
        position = self._parse_position(canonical)
        if position is None:
            return False, "坐标无效。", None
        row, col = position
        if not self._is_valid_move(row, col):
            return False, "该位置已有棋子，请重新选择。", None
        color = BLACK if self.current_index == 0 else WHITE
        self.board.place_piece(row, col, color)
        return True, self._analyze_threat(row, col), (row, col)

    def _undo_execute(self, token):
        row, col = token
        self.board.place_piece(row, col, EMPTY)

    def _check_outcome(self, mover_index, token):
        row, col = token
        if self._check_win(row, col):
            return ("win", mover_index)
        if self.board.is_full():
            return ("draw", None)
        return None
