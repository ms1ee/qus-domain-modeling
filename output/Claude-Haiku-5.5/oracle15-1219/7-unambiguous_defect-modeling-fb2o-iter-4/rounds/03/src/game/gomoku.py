"""Gomoku (five in a row) battle engine with DFS-based win detection."""

from game.base import BaseGame
from game.notation import GOMOKU_COLUMNS, GOMOKU_SIZE, gomoku_format, gomoku_parse

BLACK = "B"
WHITE = "W"
WIN_LENGTH = 5
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
SPACING = {"compact": " ", "standard": "  ", "expanded": "   "}


class GomokuBoard:
    """15x15 board. grid[row][col] holds 'B', 'W' or None."""

    def __init__(self, size=GOMOKU_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.columns

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        sep = SPACING.get(style, SPACING["standard"])
        columns = GOMOKU_COLUMNS[:self.columns]
        lines = ["    " + sep.join(columns)]
        for r in range(self.rows):
            cells = [SYMBOLS[self.grid[r][c]] for c in range(self.columns)]
            suffix = f" {r + 1}" if style == "expanded" else ""
            lines.append(f"{r + 1:>3} " + sep.join(cells) + suffix)
        if style == "expanded":
            lines.append("    " + sep.join(columns))
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()

    def current_piece(self):
        return BLACK if len(self.moves) % 2 == 0 else WHITE

    def _parse_position(self, text):
        return gomoku_parse(text)

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        return self.board.in_bounds(row, col) and self.board.get(row, col) is None

    def _run_length(self, row, col, dr, dc):
        """DFS over the same-colored line through (row, col) in both directions."""
        piece = self.board.get(row, col)
        if piece is None:
            return 0
        visited = {(row, col)}
        stack = [(row + dr, col + dc), (row - dr, col - dc)]
        while stack:
            r, c = stack.pop()
            if (r, c) in visited:
                continue
            if not self.board.in_bounds(r, c) or self.board.get(r, c) != piece:
                continue
            visited.add((r, c))
            stack.append((r + dr, c + dc))
            stack.append((r - dr, c - dc))
        return len(visited)

    def _max_run_at(self, row, col):
        return max(self._run_length(row, col, dr, dc) for dr, dc in DIRECTIONS)

    def _check_win(self, row, col):
        if self.board.get(row, col) is None:
            return False
        for dr, dc in DIRECTIONS:
            if self._run_length(row, col, dr, dc) >= WIN_LENGTH:
                return True
        return False

    def make_move_from_text(self, text):
        if self.finished:
            return False, "对局已结束。"
        position = self._parse_position(text)
        if position is None:
            return False, "坐标格式错误，请输入列字母加行号，例如 H8。"
        row, col = position
        if not self._is_valid_move(row, col):
            return False, "该位置不可落子（已有棋子）。"
        mover = self.current_player()
        piece = self.current_piece()
        self.board.place_piece(row, col, piece)
        token = gomoku_format(row, col)
        self._commit_move(token, mover, (row, col))
        message = f"{mover.name} 落子 {token}"
        if self._check_win(row, col):
            self._finish(mover, "finished")
            return True, message + f"，{mover.name} 五连获胜！"
        if self.board.is_full():
            self._finish(None, "finished")
            return True, message + "，棋盘已满，平局。"
        run = self._max_run_at(row, col)
        if run >= 4:
            message += "（形成四连，请注意防守）"
        return True, message

    def _revert_move(self, info):
        row, col = info
        self.board.place_piece(row, col, None)

    def render(self):
        title = f"【五子棋】 ● {self.player1.name}(黑)  vs  ○ {self.player2.name}(白)"
        return title + "\n" + self.board.render(self.display_style)
