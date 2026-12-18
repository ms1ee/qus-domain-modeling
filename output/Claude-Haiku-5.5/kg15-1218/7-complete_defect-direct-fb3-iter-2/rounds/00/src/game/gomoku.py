"""Gomoku (five in a row) board, rule checks and battle loop."""

import re

from game.base import BoardGame

BOARD_SIZE = 15
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○", None: "+"}
SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
_POS_RE = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")


class GomokuBoard:
    """15x15 board. grid[row][col] holds BLACK, WHITE or None."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError(f"坐标越界: ({row}, {col})")
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def _dfs_count(self, row, col, dr, dc, piece):
        """Depth-first count of consecutive same-colour stones in one direction."""
        if not self.in_bounds(row, col) or self.grid[row][col] != piece:
            return 0
        return 1 + self._dfs_count(row + dr, col + dc, dr, dc, piece)

    def line_length(self, row, col, dr, dc):
        """Length of the consecutive line through (row, col) along (dr, dc)."""
        piece = self.get_piece(row, col)
        if piece is None:
            return 0
        return (1
                + self._dfs_count(row + dr, col + dc, dr, dc, piece)
                + self._dfs_count(row - dr, col - dc, -dr, -dc, piece))

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COLUMN_LABELS)]
        for r in range(self.size):
            symbols = [PIECE_SYMBOLS[self.grid[r][c]] for c in range(self.size)]
            lines.append(f"{r + 1:>2} " + sep.join(symbols))
            if style == "expanded" and r < self.size - 1:
                lines.append("")
        return lines


class GomokuGame(BoardGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self._last_pos = None

    # ----------------------------------------------------------- rules
    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into 0-based (row, col), or None."""
        if not isinstance(text, str):
            return None
        match = _POS_RE.match(text.strip())
        if not match:
            return None
        col = COLUMN_LABELS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    def _check_win(self, row, col):
        if self.board.get_piece(row, col) is None:
            return False
        for dr, dc in DIRECTIONS:
            if self.board.line_length(row, col, dr, dc) >= WIN_LENGTH:
                return True
        return False

    def _color(self):
        return BLACK if self.turn == 0 else WHITE

    @staticmethod
    def _token(row, col):
        return f"{COLUMN_LABELS[col]}{row + 1}"

    # ------------------------------------------------------- BoardGame hooks
    def _reset_board(self):
        self.board = GomokuBoard()
        self._last_pos = None

    def _render_board(self):
        return self.board.render(self.config.display_style)

    def _side_label(self, index):
        return "黑 ●" if index == 0 else "白 ○"

    def _input_hint(self):
        return "输入坐标落子，例如 A10（列 A-O，行 1-15）"

    def _make_move(self, text):
        pos = self._parse_position(text)
        if pos is None:
            return None, "坐标格式错误，请输入类似 A10 的坐标（列 A-O，行 1-15）。"
        row, col = pos
        if not self._is_valid_move(row, col):
            return None, "该位置已有棋子，请重新选择。"
        self.board.place_piece(row, col, self._color())
        self._last_pos = (row, col)
        return self._token(row, col), None

    def _replay_token(self, token):
        pos = self._parse_position(token)
        if pos is None or not self._is_valid_move(*pos):
            return False
        self.board.place_piece(pos[0], pos[1], self._color())
        self._last_pos = pos
        return True

    def _undo_move(self):
        if self._last_pos is not None:
            self.board.place_piece(self._last_pos[0], self._last_pos[1], None)
            self._last_pos = None

    def _after_move(self):
        if self._last_pos is None:
            return None
        row, col = self._last_pos
        if self._check_win(row, col):
            return "win"
        if self.board.is_full():
            return "draw"
        return None

    def _warning_text(self):
        if self._last_pos is None:
            return ""
        row, col = self._last_pos
        best = max(self.board.line_length(row, col, dr, dc) for dr, dc in DIRECTIONS)
        name = self.players[self.turn].name
        if best >= 4:
            return f"警告：{name} 形成四连，下一手可能五连，请立即防守！"
        if best == 3:
            return f"提示：{name} 形成三连，请注意防守。"
        return ""
