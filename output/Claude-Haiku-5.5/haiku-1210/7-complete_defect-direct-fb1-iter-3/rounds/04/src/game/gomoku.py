"""Gomoku (five-in-a-row) battle module on a 15x15 board."""
import re

from game.base import BaseGame
from game.render import render_grid

BOARD_SIZE = 15
EMPTY, BLACK, WHITE = 0, 1, 2
SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
POSITION_PATTERN = re.compile(r"^([A-Za-z])\s*(\d{1,2})$")
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
PIECE_ALIASES = {
    None: EMPTY, 0: EMPTY, "": EMPTY, "empty": EMPTY, ".": EMPTY,
    1: BLACK, "b": BLACK, "x": BLACK, "black": BLACK, "●": BLACK,
    2: WHITE, "w": WHITE, "o": WHITE, "white": WHITE, "○": WHITE,
}


def _normalize_piece(piece):
    """Map common stone markers to the internal codes.

    Unrecognized non-empty markers are stored unchanged and compared by equality,
    so any consistent marker works for line detection.
    """
    if piece is None:
        return EMPTY
    if isinstance(piece, str):
        key = piece.strip().lower()
        if key in PIECE_ALIASES:
            return PIECE_ALIASES[key]
        return piece
    try:
        if piece in PIECE_ALIASES:
            return PIECE_ALIASES[piece]
    except TypeError:
        pass
    return piece


class GomokuBoard:
    """15x15 grid: 0 empty, 1 black, 2 white. Row 0 is the top row (label 1)."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        self.grid[row][col] = _normalize_piece(piece)

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render_cells(self):
        return [[SYMBOLS.get(cell, "?") if isinstance(cell, int) else "?" for cell in row]
                for row in self.grid]


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    TITLE = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self.current_color = BLACK
        self.history = []

    # ---- players -----------------------------------------------------------
    def player_for_color(self, color):
        return self.player1 if color == BLACK else self.player2

    def current_player(self):
        return self.player_for_color(self.current_color)

    # ---- coordinates -------------------------------------------------------
    @staticmethod
    def _format_position(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _parse_position(self, text):
        """Parse 'A10' style text into 0-based (row, col), or None if invalid."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        letter = match.group(1).upper()
        if letter not in COLUMN_LETTERS:
            return None
        col = COLUMN_LETTERS.index(letter)
        row = int(match.group(2)) - 1
        if not 0 <= row < BOARD_SIZE:
            return None
        return row, col

    def _is_valid_move(self, row, col):
        if not isinstance(row, int) or not isinstance(col, int):
            return False
        if not self.board.in_bounds(row, col):
            return False
        return self.board.grid[row][col] == EMPTY

    # ---- win detection (DFS) -----------------------------------------------
    def _dfs_line(self, row, col, dr, dc, color):
        """Depth-first walk along one direction counting consecutive same-colour stones."""
        if not self.board.in_bounds(row, col) or self.board.grid[row][col] != color:
            return 0
        return 1 + self._dfs_line(row + dr, col + dc, dr, dc, color)

    def _line_length(self, row, col, dr, dc):
        color = self.board.grid[row][col]
        forward = self._dfs_line(row + dr, col + dc, dr, dc, color)
        backward = self._dfs_line(row - dr, col - dc, -dr, -dc, color)
        return 1 + forward + backward

    def _check_win(self, row, col):
        if not self.board.in_bounds(row, col) or self.board.grid[row][col] == EMPTY:
            return False
        return any(self._line_length(row, col, dr, dc) >= 5 for dr, dc in DIRECTIONS)

    def _threat_level(self, row, col):
        """Longest line through (row, col); 4 means a four-threat, 3 an open-three."""
        return max(self._line_length(row, col, dr, dc) for dr, dc in DIRECTIONS)

    # ---- moves -------------------------------------------------------------
    def _apply_move_text(self, text, record):
        if self.finished:
            return False, "对局已结束"
        pos = self._parse_position(text)
        if pos is None:
            return False, "坐标格式错误，请输入如 A10 的坐标（列 A-O，行 1-15）"
        row, col = pos
        if not self._is_valid_move(row, col):
            return False, "该位置已有棋子，请重新选择"
        player = self.current_player()
        color = self.current_color
        self.board.place_piece(row, col, color)
        self.history.append((row, col, color))
        self._last_move_undoable = True
        coord = self._format_position(row, col)
        self._log(f"{player.name} 落子 {coord}")
        if record:
            self.recorder.record_move(coord, player.player_id)
        if self._check_win(row, col):
            self._finish(player, "win")
            return True, f"{player.name} 落子 {coord}，五连获胜！"
        self.current_color = WHITE if color == BLACK else BLACK
        message = f"{player.name} 落子 {coord}"
        level = self._threat_level(row, col)
        if level >= 4:
            message += "  警告：出现冲四，请注意防守！"
        elif level == 3:
            message += "  提示：出现活三。"
        return True, message

    def _undo_board_state(self):
        if not self.history:
            return False
        row, col, color = self.history.pop()
        self.board.place_piece(row, col, None)
        self.current_color = color
        return True

    # ---- presentation ------------------------------------------------------
    def render(self):
        return render_grid(
            self.board.render_cells(),
            list(COLUMN_LETTERS),
            [str(i + 1) for i in range(BOARD_SIZE)],
            self._style(),
        )

    def _help_text(self):
        return "输入坐标落子(如 H8)；命令: undo悔棋 / forfeit认输 / quit保存退出"
