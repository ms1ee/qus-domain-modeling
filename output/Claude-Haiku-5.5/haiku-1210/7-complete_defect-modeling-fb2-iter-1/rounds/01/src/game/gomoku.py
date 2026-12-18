"""Gomoku (five-in-a-row) game: 15x15 board, DFS-based win and threat checks."""

import re

from game.base import BaseGame, render_grid

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
PIECE_SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
_POSITION_RE = re.compile(r"^([A-Oa-o])(\d{1,2})$")


def parse_gomoku_notation(text):
    """Parse a coordinate like 'A10' into a 0-based (row, col); None if invalid."""
    if not isinstance(text, str):
        return None
    match = _POSITION_RE.match(text.strip())
    if not match:
        return None
    col = COLUMN_LABELS.index(match.group(1).upper())
    row = int(match.group(2)) - 1
    if not 0 <= row < BOARD_SIZE:
        return None
    return row, col


def format_gomoku_notation(row, col):
    return f"{COLUMN_LABELS[col]}{row + 1}"


def _normalize_piece(piece):
    if piece is None:
        return None
    if piece in (BLACK, "black", "BLACK", "●", 1):
        return BLACK
    if piece in (WHITE, "white", "WHITE", "○", 2):
        return WHITE
    raise ValueError(f"unknown gomoku piece: {piece!r}")


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of board: ({row}, {col})")
        self.grid[row][col] = _normalize_piece(piece)

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"
    SUPPORTS_TIPS = False
    MOVE_HINT = "如 A10"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()

    # ------------------------------------------------------------------
    def _parse_position(self, text):
        return parse_gomoku_notation(text)

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.grid[row][col] is None

    def _dfs(self, row, col, dr, dc, color, visited):
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or (nr, nc) in visited:
            return
        if self.board.grid[nr][nc] != color:
            return
        visited.add((nr, nc))
        self._dfs(nr, nc, dr, dc, color, visited)

    def _collect_run(self, row, col, dr, dc, color):
        """DFS along one line (both directions) collecting connected same-colour stones."""
        run = {(row, col)}
        self._dfs(row, col, dr, dc, color, run)
        self._dfs(row, col, -dr, -dc, color, run)
        return run

    def _check_win(self, row, col):
        color = self.board.grid[row][col]
        if color is None:
            return False
        for dr, dc in DIRECTIONS:
            if len(self._collect_run(row, col, dr, dc, color)) >= WIN_LENGTH:
                return True
        return False

    def _threat_warnings(self, row, col):
        color = self.board.grid[row][col]
        warnings = []
        if color is None:
            return warnings
        grid = self.board.grid
        for dr, dc in DIRECTIONS:
            run = self._collect_run(row, col, dr, dc, color)
            open_ends = set()
            for r, c in run:
                for sr, sc in ((dr, dc), (-dr, -dc)):
                    nr, nc = r + sr, c + sc
                    if (self.board.in_bounds(nr, nc) and (nr, nc) not in run
                            and grid[nr][nc] is None):
                        open_ends.add((nr, nc))
            if len(run) == 4 and open_ends:
                warnings.append("警告：出现四连，对手需立即防守！")
            elif len(run) == 3 and len(open_ends) >= 2:
                warnings.append("预警：出现活三，请注意防守。")
        return warnings

    # ------------------------------------------------------------------
    def _apply_token(self, token):
        pos = parse_gomoku_notation(token)
        if pos is None or not self._is_valid_move(*pos):
            return None
        color = BLACK if len(self.moves) % 2 == 0 else WHITE
        self.board.place_piece(pos[0], pos[1], color)
        notation = format_gomoku_notation(*pos)
        self.moves.append(notation)
        return notation

    def _undo_last(self):
        row, col = parse_gomoku_notation(self.moves[-1])
        self.board.place_piece(row, col, None)

    def _invalid_reason(self, text):
        pos = parse_gomoku_notation(text)
        if pos is None:
            return "坐标格式错误，请输入列字母加行号，如 A10（列A-O，行1-15）。"
        if self.board.grid[pos[0]][pos[1]] is not None:
            return "该位置已有棋子，请重新选择。"
        return "该位置不可落子。"

    def _check_game_over(self, mover):
        row, col = parse_gomoku_notation(self.moves[-1])
        if self._check_win(row, col):
            return True, mover
        if self.board.is_full():
            return True, None
        for warning in self._threat_warnings(row, col):
            print(warning)
        return False, None

    def render_board(self, style):
        grid = self.board.grid
        return render_grid(
            BOARD_SIZE, BOARD_SIZE,
            lambda r, c: PIECE_SYMBOLS[grid[r][c]],
            lambda r: str(r + 1),
            lambda c: COLUMN_LABELS[c],
            style,
        )
