"""Gomoku (five-in-a-row) battle module."""
import re

from game.base import BoardGame

SIZE = 15
WIN_LENGTH = 5
COLUMNS = "ABCDEFGHIJKLMNO"
BLACK = 1
WHITE = 2
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
_COORD_RE = re.compile(r"^([A-Oa-o])(\d{1,2})$")
_SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
_SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}


class GomokuBoard:
    """15x15 board. grid[row][col] holds None (empty), BLACK or WHITE; row 0 is the top line (label 1)."""

    def __init__(self, size=SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        if not self.is_inside(row, col):
            raise ValueError("坐标超出棋盘范围")
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col] if self.is_inside(row, col) else None

    def is_inside(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_empty(self, row, col):
        return self.is_inside(row, col) and self.grid[row][col] is None

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        sep = _SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COLUMNS[:self.size])]
        for r in range(self.size):
            cells = sep.join(_SYMBOLS.get(self.grid[r][c], "+") for c in range(self.size))
            lines.append(f"{r + 1:>2} {cells}")
        return "\n".join(lines)


class GomokuGame(BoardGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(SIZE)

    # ------------------------------------------------------------ coordinates
    def _parse_position(self, text):
        """Parse 'A10' style text into 0-based (row, col); None if invalid."""
        if not isinstance(text, str):
            return None
        match = _COORD_RE.match(text.strip())
        if not match:
            return None
        col = COLUMNS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < SIZE):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        return self.board.is_inside(row, col) and self.board.is_empty(row, col)

    def color_of(self, player):
        return BLACK if player.player_id == self.player1.player_id else WHITE

    # ------------------------------------------------------------ DFS line analysis
    def _dfs_count(self, row, col, dr, dc, piece):
        """Count consecutive same-colour stones from (row, col) along (dr, dc), excluding the start."""
        nr, nc = row + dr, col + dc
        if not self.board.is_inside(nr, nc) or self.board.grid[nr][nc] != piece:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, piece)

    def _line_info(self, row, col, piece, dr, dc):
        forward = self._dfs_count(row, col, dr, dc, piece)
        backward = self._dfs_count(row, col, -dr, -dc, piece)
        total = 1 + forward + backward
        end_a = (row + dr * (forward + 1), col + dc * (forward + 1))
        end_b = (row - dr * (backward + 1), col - dc * (backward + 1))
        open_a = self.board.is_empty(*end_a)
        open_b = self.board.is_empty(*end_b)
        return total, open_a, open_b

    def _check_win(self, row, col):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            total, _, _ = self._line_info(row, col, piece, dr, dc)
            if total >= WIN_LENGTH:
                return True
        return False

    # ------------------------------------------------------------ rule hooks
    def check_move(self, text):
        pos = self._parse_position(text)
        if pos is None:
            return None, "坐标格式错误，请输入列字母+行号，如 H8（列 A-O，行 1-15）"
        row, col = pos
        if not self._is_valid_move(row, col):
            return None, "该位置已有棋子，请重新选择"
        return pos, None

    def apply_move(self, move):
        row, col = move
        self.board.place_piece(row, col, self.color_of(self.current_player))
        return None

    def revert_move(self, record):
        row, col = record.move
        self.board.place_piece(row, col, None)

    def format_move(self, move):
        row, col = move
        return f"{COLUMNS[col]}{row + 1}"

    def check_outcome(self, move):
        row, col = move
        if self._check_win(row, col):
            return (self.current_player, "五连珠获胜")
        if self.board.is_full():
            return (None, "棋盘已满，和棋")
        return None

    def describe_move_effects(self, move):
        """Threat pre-check: report lines of four created by the last move (DFS based)."""
        row, col = move
        piece = self.board.get_piece(row, col)
        labels = []
        for dr, dc in DIRECTIONS:
            total, open_a, open_b = self._line_info(row, col, piece, dr, dc)
            if total == 4:
                labels.append("活四" if open_a and open_b else "冲四")
        if not labels:
            return ""
        return "威胁提示: 形成" + "、".join(labels)

    def render(self):
        style = self.board_style()
        header = (f"{self.GAME_NAME} 对局 #{self.game_id}  "
                  f"黑(●): {self.player1.name}  白(○): {self.player2.name}")
        return (f"{header}\n{self.board.render(style)}\n"
                f"当前执子: {self.current_player.name}（第 {len(self.history) + 1} 手）")
