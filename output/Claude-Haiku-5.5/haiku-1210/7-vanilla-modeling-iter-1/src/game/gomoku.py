"""Gomoku (five-in-a-row) battle on a 15x15 board."""
from game.base import BaseBattle, DRAW
from utils.notation import GOMOKU_COLUMNS, GOMOKU_SIZE, gomoku_format, gomoku_parse

BLACK_STONE = "B"
WHITE_STONE = "W"
STONE_SYMBOLS = {None: "+", BLACK_STONE: "●", WHITE_STONE: "○"}
SPACING = {"compact": 1, "standard": 2, "expanded": 3}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5


class GomokuBoard:
    """15x15 board. grid[row][col] holds 'B', 'W' or None. Row 0 is the top row."""

    def __init__(self, size=GOMOKU_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError("坐标越界")
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        spacer = " " * SPACING.get(style, SPACING["standard"])
        lines = ["    " + spacer.join(GOMOKU_COLUMNS[:self.size])]
        for r in range(self.size):
            symbols = [STONE_SYMBOLS[self.grid[r][c]] for c in range(self.size)]
            lines.append(f"{self.size - r:>3} " + spacer.join(symbols))
        return "\n".join(lines)


class GomokuGame(BaseBattle):
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self.last_position = None

    def _parse_position(self, text):
        """Parse 'A10' into 0-based (row, col). Returns None when invalid."""
        return gomoku_parse(text)

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) is None

    def _scan_direction(self, row, col, dr, dc, piece):
        """Depth-first walk along one line from (row, col). Returns (run_length, last_cell)."""
        stack = [(row + dr, col + dc)]
        visited = set()
        count = 0
        last = (row, col)
        while stack:
            r, c = stack.pop()
            if (r, c) in visited:
                continue
            visited.add((r, c))
            if not self.board.in_bounds(r, c) or self.board.get_piece(r, c) != piece:
                continue
            count += 1
            last = (r, c)
            stack.append((r + dr, c + dc))
        return count, last

    def _line_info(self, row, col, dr, dc):
        """Return (total stones in the line through (row, col), number of open ends)."""
        piece = self.board.get_piece(row, col)
        if piece is None:
            return 0, 0
        forward, f_last = self._scan_direction(row, col, dr, dc, piece)
        backward, b_last = self._scan_direction(row, col, -dr, -dc, piece)
        total = 1 + forward + backward
        open_ends = 0
        fr, fc = f_last[0] + dr, f_last[1] + dc
        if self.board.in_bounds(fr, fc) and self.board.get_piece(fr, fc) is None:
            open_ends += 1
        br, bc = b_last[0] - dr, b_last[1] - dc
        if self.board.in_bounds(br, bc) and self.board.get_piece(br, bc) is None:
            open_ends += 1
        return total, open_ends

    def _check_win(self, row, col):
        """True when the stone at (row, col) forms five or more in a row."""
        if self.board.get_piece(row, col) is None:
            return False
        for dr, dc in DIRECTIONS:
            total, _ = self._line_info(row, col, dr, dc)
            if total >= WIN_LENGTH:
                return True
        return False

    def threat_warnings(self, row, col):
        """Pre-check warnings (four-in-a-row threats and open three) for the stone at (row, col)."""
        warnings = []
        if self.board.get_piece(row, col) is None:
            return warnings
        for dr, dc in DIRECTIONS:
            total, open_ends = self._line_info(row, col, dr, dc)
            if total == 4 and open_ends == 2:
                warnings.append("活四预警：下一手即可形成五连，对方需立即应对！")
            elif total == 4 and open_ends == 1:
                warnings.append("四连威胁：对方需立即封堵！")
            elif total == 3 and open_ends == 2:
                warnings.append("活三预警：下一手可能形成活四。")
        return warnings

    # ----- hooks ---------------------------------------------------------
    def normalize_move(self, text):
        if not isinstance(text, str):
            return None
        position = self._parse_position(text.strip())
        if position is None:
            return None
        return gomoku_format(*position)

    def _apply_token(self, token):
        position = self._parse_position(token)
        if position is None:
            return False, "坐标格式错误，请使用如 H8 的格式。"
        row, col = position
        if self.finished:
            return False, "对局已经结束。"
        if not self._is_valid_move(row, col):
            if not self.board.in_bounds(row, col):
                return False, "坐标超出棋盘范围。"
            return False, "该位置已有棋子，不能重复落子。"
        piece = BLACK_STONE if self.current_index == 0 else WHITE_STONE
        self.board.place_piece(row, col, piece)
        self.last_position = (row, col)
        return True, f"落子 {token}"

    def _revert_token(self, token):
        position = self._parse_position(token)
        if position is not None:
            self.board.place_piece(position[0], position[1], None)
        self.last_position = None

    def _check_outcome(self, token):
        if self.last_position is None:
            return None
        row, col = self.last_position
        if self._check_win(row, col):
            return self.last_mover
        if self.board.is_full():
            return DRAW
        return None

    def submit_move(self, text):
        ok, message = super().submit_move(text)
        if ok and not self.finished and self.last_position is not None:
            for warning in self.threat_warnings(*self.last_position):
                message += "\n" + warning
        return ok, message

    def render(self):
        style = self.board_style()
        header = (f"五子棋 | 对局 #{self.game_id} | "
                  f"● 黑子: {self.player1.name}  ○ 白子: {self.player2.name}")
        status = f"轮到: {self.current_player().name}  已走 {len(self.move_tokens)} 手"
        return f"{header}\n{self.board.render(style)}\n{status}"
