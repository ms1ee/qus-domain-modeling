"""Gomoku (five-in-a-row) battle module on a 15x15 board."""
import re

from game.base import BattleBase

SIZE = 15
BLACK = "black"
WHITE = "white"
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
WARNING_LENGTH = 4
POSITION_RE = re.compile(r"^\s*([A-Oa-o])\s*(\d{1,2})\s*$")
SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}

GOMOKU_HELP = (
    "指令：落子格式如 H8（列 A-O，行 1-15；重复落子将替换该位置棋子）\n"
    "      u=悔棋(仅上一步)  f=认输  q=保存并返回  h=帮助"
)


class GomokuBoard:
    """15x15 grid; cells hold None, BLACK or WHITE."""

    def __init__(self, size=SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError("position out of board")
        self.grid[row][col] = piece

    def render(self, style="standard"):
        if style not in STYLE_SEPARATORS:
            style = "standard"
        sep = STYLE_SEPARATORS[style]
        lines = ["    " + sep.join(COLUMN_LABELS)]
        for r in range(self.size):
            cells = sep.join(SYMBOLS[self.grid[r][c]] for c in range(self.size))
            lines.append(f"{r + 1:>3} {cells}")
        return "\n".join(lines)


class GomokuGame(BattleBase):
    GAME_TYPE = "gomoku"
    FIRST_SIDE = BLACK
    SECOND_SIDE = WHITE
    HELP_TEXT = GOMOKU_HELP

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()

    def side_name(self, side):
        return "黑●" if side == BLACK else "白○"

    def render_board(self, style="standard"):
        return self.board.render(style)

    # ----- coordinates ---------------------------------------------------
    def _parse_position(self, text):
        m = POSITION_RE.match(text or "")
        if not m:
            return None
        col = COLUMN_LABELS.index(m.group(1).upper())
        row = int(m.group(2)) - 1
        if not self.board.in_bounds(row, col):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) != self.current_side

    # ----- DFS line analysis --------------------------------------------
    def _dfs(self, row, col, dr, dc, piece):
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.get_piece(nr, nc) != piece:
            return 0
        return 1 + self._dfs(nr, nc, dr, dc, piece)

    def _line_length(self, row, col, dr, dc):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return 0
        return 1 + self._dfs(row, col, dr, dc, piece) + self._dfs(row, col, -dr, -dc, piece)

    def _check_win(self, row, col):
        if self.board.get_piece(row, col) is None:
            return False
        return any(self._line_length(row, col, dr, dc) >= WIN_LENGTH for dr, dc in DIRECTIONS)

    def _check_warning(self, row, col):
        if self.board.get_piece(row, col) is None:
            return False
        for dr, dc in DIRECTIONS:
            length = self._line_length(row, col, dr, dc)
            if WARNING_LENGTH <= length < WIN_LENGTH:
                return True
        return False

    # ----- moves ---------------------------------------------------------
    def make_move(self, text):
        if self.finished:
            return False, "对局已结束，无法继续落子"
        pos = self._parse_position(text)
        if pos is None:
            return False, "坐标格式错误！请输入如 A10 的坐标（列 A-O，行 1-15）"
        row, col = pos
        if not self._is_valid_move(row, col):
            return False, "该位置已是你的棋子，不能重复落子"
        side = self.current_side
        previous = self.board.get_piece(row, col)
        self.board.place_piece(row, col, side)
        token = f"{COLUMN_LABELS[col]}{row + 1}"
        self.history.append({"token": token, "row": row, "col": col,
                             "side": side, "previous": previous})
        self.current_side = self.opposite_side(side)
        self._after_move()
        msg = f"{self.side_name(side)} 落子 {token}"
        if self._check_win(row, col):
            self._finish(self.side_players[side])
            return True, msg + "，五连珠！获胜"
        if self._check_warning(row, col):
            msg += " ⚠ 警告：形成四连，对手需立即防守"
        return True, msg

    def _revert(self, entry):
        self.board.place_piece(entry["row"], entry["col"], entry["previous"])
