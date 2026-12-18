"""Gomoku (five-in-a-row) game module."""
import re

from game.base import BaseGame


BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
COORD_RE = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def in_bounds(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.columns

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self.history = []  # list of (row, col, piece)
        self._undo_available = False

    def side_label(self):
        return "黑方" if self.current_turn() == 1 else "白方"

    # ---------- coordinates ----------
    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        match = COORD_RE.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    def _format_position(self, row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.grid[row][col] is None

    # ---------- win detection (DFS) ----------
    def _dfs(self, row, col, dr, dc, piece, depth):
        """Count consecutive same-colour stones from (row, col) in one direction."""
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or depth > WIN_LENGTH:
            return 0
        if self.board.grid[nr][nc] != piece:
            return 0
        return 1 + self._dfs(nr, nc, dr, dc, piece, depth + 1)

    def _line_length(self, row, col, dr, dc, piece):
        return 1 + self._dfs(row, col, dr, dc, piece, 1) + self._dfs(row, col, -dr, -dc, piece, 1)

    def _open_ends(self, row, col, dr, dc, piece):
        ends = 0
        for sign in (1, -1):
            r, c = row, col
            while self.board.in_bounds(r + sign * dr, c + sign * dc) and \
                    self.board.grid[r + sign * dr][c + sign * dc] == piece:
                r += sign * dr
                c += sign * dc
            nr, nc = r + sign * dr, c + sign * dc
            if self.board.in_bounds(nr, nc) and self.board.grid[nr][nc] is None:
                ends += 1
        return ends

    def _check_win(self, row, col):
        piece = self.board.grid[row][col]
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            if self._line_length(row, col, dr, dc, piece) >= WIN_LENGTH:
                return True
        return False

    def _threat_warning(self, row, col):
        """Pre-check for four-in-a-row and open-three threats after a move."""
        piece = self.board.grid[row][col]
        advisory = None
        for dr, dc in DIRECTIONS:
            length = self._line_length(row, col, dr, dc, piece)
            ends = self._open_ends(row, col, dr, dc, piece)
            if length >= 4 and ends > 0:
                return "威胁提示：对方需立即防守（己方形成四连）"
            if length == 3 and ends == 2:
                advisory = "预警：形成活三，可能发展为活四"
        return advisory

    # ---------- moves ----------
    def _place(self, row, col):
        piece = BLACK if len(self.history) % 2 == 0 else WHITE
        self.board.place_piece(row, col, piece)
        self.history.append((row, col, piece))
        return piece

    def _apply_token(self, token):
        position = self._parse_position(token)
        if position is None or not self._is_valid_move(*position):
            return False
        self._place(*position)
        self.move_tokens.append(self._format_position(*position))
        self._undo_available = False
        return True

    def make_move(self, text):
        if self.status != "ongoing":
            return False, "对局未在进行中"
        position = self._parse_position(text)
        if position is None:
            return False, "坐标格式错误，请使用如 A10 的格式（列A-O，行1-15）"
        row, col = position
        if not self._is_valid_move(row, col):
            return False, "该位置已有棋子，请重新选择"
        mover = self.current_player()
        self._place(row, col)
        token = self._format_position(row, col)
        self._undo_available = True
        self.record_move(token)
        message = f"{mover.name} 落子 {token}"
        if self._check_win(row, col):
            self.finish(mover)
            return True, message + "，五连获胜！"
        if self.board.is_full():
            self.finish(None)
            return True, message + "，棋盘已满，和棋"
        warning = self._threat_warning(row, col)
        if warning:
            message += "；" + warning
        return True, message

    def undo(self):
        if self.status != "ongoing":
            return False, "对局未在进行中"
        if not self.history:
            return False, "当前没有可撤销的棋步"
        if not self._undo_available:
            return False, "只能撤销最后一步棋"
        row, col, _ = self.history.pop()
        self.board.place_piece(row, col, None)
        token = self.move_tokens.pop()
        self._undo_available = False
        self.log_operation("undo", f"撤销 {token}")
        return True, "已撤销最后一步"

    # ---------- display ----------
    def render(self, style=None):
        style = style or self.display_style()
        sep = {"compact": "", "standard": " ", "expanded": "  "}.get(style, " ")
        lines = ["   " + sep.join(COLUMN_LETTERS)]
        for r in range(BOARD_SIZE):
            cells = [SYMBOLS[self.board.grid[r][c]] for c in range(BOARD_SIZE)]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
            if style == "expanded" and r < BOARD_SIZE - 1:
                lines.append("")
        return "\n".join(lines)
