"""Gomoku (five in a row) battle module."""
import re

from game.base import BaseBattle

BOARD_SIZE = 15
BLACK = 1
WHITE = 2
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
POSITION_PATTERN = re.compile(r"^([A-Oa-o])(\d{1,2})$")
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
MAX_DFS_DEPTH = 4
CELL_WIDTH = {"compact": 1, "standard": 2, "expanded": 3}


class GomokuBoard:
    """15x15 board. grid[row][col] holds BLACK, WHITE or None."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of board: ({row}, {col})")
        self.grid[row][col] = piece if piece else None

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def reset(self):
        self.grid = [[None] * self.size for _ in range(self.size)]


class GomokuGame(BaseBattle):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()

    # ------------------------------------------------------------ hooks
    def reset_board(self):
        self.board.reset()

    def intro_text(self):
        return (
            "=== 五子棋对局 ===\n"
            "黑子(●)先手，白子(○)后手。输入坐标落子，例如 H8（列 A-O，行 1-15）。\n"
            "指令: undo 悔棋(仅上一步) | forfeit 认输 | log 操作日志 | quit 保存并退出 | help 帮助"
        )

    def side_label(self, side):
        return "黑●" if side == BLACK else "白○"

    def parse_input(self, text):
        pos = self._parse_position(text)
        if pos is None:
            return None
        return self._make_token(*pos)

    def apply_token(self, token):
        pos = self._parse_position(token)
        if pos is None:
            return False, "坐标格式错误，请使用如 H8 的格式（列 A-O，行 1-15）。", None
        row, col = pos
        if not self._is_valid_move(row, col):
            if self.board.get(row, col) is not None:
                return False, f"{token} 位置已有棋子，请重新选择。", None
            return False, "落子位置无效。", None
        color = self.current_side()
        self.board.place_piece(row, col, color)
        token_text = self._make_token(row, col)
        label = self.side_label(color)
        if self._check_win(row, col):
            return True, f"{label} 在 {token_text} 形成五连，获胜！", "win"
        if self.board.is_full():
            return True, "棋盘已满，本局和棋。", "draw"
        message = f"{label} 落子 {token_text}"
        warnings = self.threat_messages(row, col)
        if warnings:
            message += "\n" + "\n".join(warnings)
        return True, message, None

    # ----------------------------------------------------------- coordinates
    @staticmethod
    def _make_token(row, col):
        return f"{COLUMN_LETTERS[col]}{BOARD_SIZE - row}"

    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into a 0-based (row, col), or None."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        number = int(match.group(2))
        if not 1 <= number <= BOARD_SIZE:
            return None
        return BOARD_SIZE - number, col

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get(row, col) is None

    # ----------------------------------------------------- win / threat logic
    def _dfs_count(self, row, col, dr, dc, color, steps=0):
        """Depth-first walk along one direction counting consecutive same-colour stones."""
        if steps >= MAX_DFS_DEPTH:
            return 0
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.get(nr, nc) != color:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, color, steps + 1)

    def _line_length(self, row, col, dr, dc, color):
        return (
            1
            + self._dfs_count(row, col, dr, dc, color)
            + self._dfs_count(row, col, -dr, -dc, color)
        )

    def _check_win(self, row, col):
        color = self.board.get(row, col)
        if color is None:
            return False
        return any(
            self._line_length(row, col, dr, dc, color) >= 5 for dr, dc in DIRECTIONS
        )

    def _open_ends(self, row, col, dr, dc, color):
        """Return (forward_open, backward_open) for the run containing (row, col)."""
        r, c = row, col
        while self.board.in_bounds(r + dr, c + dc) and self.board.get(r + dr, c + dc) == color:
            r, c = r + dr, c + dc
        forward_open = self.board.in_bounds(r + dr, c + dc) and self.board.get(r + dr, c + dc) is None
        r, c = row, col
        while self.board.in_bounds(r - dr, c - dc) and self.board.get(r - dr, c - dc) == color:
            r, c = r - dr, c - dc
        backward_open = self.board.in_bounds(r - dr, c - dc) and self.board.get(r - dr, c - dc) is None
        return forward_open, backward_open

    def threat_messages(self, row, col):
        """Advance warnings for fours (immediate threat) and open threes."""
        color = self.board.get(row, col)
        messages = []
        if color is None:
            return messages
        for dr, dc in DIRECTIONS:
            length = self._line_length(row, col, dr, dc, color)
            if length >= 5:
                continue
            open_forward, open_backward = self._open_ends(row, col, dr, dc, color)
            if length == 4 and (open_forward or open_backward):
                messages.append("【警告】形成四连，对方下一手需立即防守！")
            elif length == 3 and open_forward and open_backward:
                messages.append("【提示】形成活三，注意防守对方的成四进攻。")
        return messages

    # ---------------------------------------------------------------- render
    @staticmethod
    def _cell_symbol(piece):
        if piece == BLACK:
            return "●"
        if piece == WHITE:
            return "○"
        return "+"

    def render(self):
        style = self.config.get_board_style()
        width = CELL_WIDTH.get(style, 2)
        lines = ["    " + "".join(ch.center(width) for ch in COLUMN_LETTERS)]
        for row in range(BOARD_SIZE):
            cells = "".join(
                self._cell_symbol(self.board.get(row, col)).center(width)
                for col in range(BOARD_SIZE)
            )
            lines.append(f"{BOARD_SIZE - row:>3} {cells}")
        return "\n".join(lines)
