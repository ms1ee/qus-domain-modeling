"""Gomoku (five-in-a-row) battle module with DFS-based win and threat detection."""

import re

from game.base import BattleGame

BOARD_SIZE = 15
EMPTY = 0
BLACK = 1
WHITE = 2
SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}


class GomokuBoard:
    """15x15 board. Piece values: 0 empty, 1 black, 2 white (None clears a cell)."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        self.grid[row][col] = EMPTY if piece is None else piece

    def is_full(self):
        return all(cell != EMPTY for line in self.grid for cell in line)

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(chr(ord("A") + c) for c in range(self.size))]
        for r in range(self.size):
            cells = sep.join(SYMBOLS[self.grid[r][c]] for c in range(self.size))
            lines.append(f"{r + 1:>2} {cells}")
            if style == "expanded" and r < self.size - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame(BattleGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"

    def create_board(self):
        return GomokuBoard(BOARD_SIZE)

    def color_for_turn(self, turn):
        return BLACK if turn == 0 else WHITE

    def side_label(self, turn):
        return "黑子●" if turn == 0 else "白子○"

    def format_error_message(self):
        return "坐标格式错误，请输入列字母加行号，例如 H8（列 A-O，行 1-15）。"

    def help_text(self):
        return ("指令: 输入坐标落子(如 H8) | undo/悔棋(仅撤销上一步) | forfeit/认输 | "
                "save/保存退出 | help/帮助")

    # ------------------------------------------------------------ parsing
    def _parse_position(self, text):
        """Parse 'A10' style text into 0-based (row, col); return None if invalid."""
        if not isinstance(text, str):
            return None
        match = re.fullmatch(r"\s*([A-Oa-o])\s*(\d{1,2})\s*", text)
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return (row, col)

    def parse_input(self, text):
        return self._parse_position(text)

    def move_token(self, move):
        row, col = move
        return f"{chr(ord('A') + col)}{row + 1}"

    # ------------------------------------------------------------ rules
    def _is_valid_move(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        return self.board.grid[row][col] == EMPTY

    def is_legal(self, move):
        return self._is_valid_move(move[0], move[1])

    def apply_move(self, move):
        row, col = move
        self.board.place_piece(row, col, self.color_for_turn(self.turn))
        return None

    def revert_move(self, move, info):
        row, col = move
        self.board.place_piece(row, col, None)

    def _dfs_count(self, row, col, dr, dc, color):
        """Depth-first walk counting consecutive same-colour stones in one direction."""
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.grid[nr][nc] != color:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, color)

    def _line_length(self, row, col, dr, dc, color):
        return (1 + self._dfs_count(row, col, dr, dc, color)
                + self._dfs_count(row, col, -dr, -dc, color))

    def _open_ends(self, row, col, dr, dc, color):
        ends = 0
        grid = self.board.grid
        for sign in (1, -1):
            r, c = row, col
            while (self.board.in_bounds(r + sign * dr, c + sign * dc)
                   and grid[r + sign * dr][c + sign * dc] == color):
                r += sign * dr
                c += sign * dc
            nr, nc = r + sign * dr, c + sign * dc
            if self.board.in_bounds(nr, nc) and grid[nr][nc] == EMPTY:
                ends += 1
        return ends

    def _check_win(self, row, col):
        """True if the stone at (row, col) forms five or more in a row."""
        color = self.board.grid[row][col]
        if color == EMPTY:
            return False
        return any(self._line_length(row, col, dr, dc, color) >= 5 for dr, dc in DIRECTIONS)

    def check_victory(self, move):
        return self._check_win(move[0], move[1])

    def board_full(self):
        return self.board.is_full()

    def warnings(self, move):
        row, col = move
        color = self.board.grid[row][col]
        messages = []
        for dr, dc in DIRECTIONS:
            length = self._line_length(row, col, dr, dc, color)
            if length >= 5:
                continue
            if length == 4:
                messages.append("⚠ 冲四预警：一条直线已有四子，请立即应对！")
            elif length == 3 and self._open_ends(row, col, dr, dc, color) == 2:
                messages.append("⚠ 活三预警：对方可能形成活四，请注意防守！")
        return messages
