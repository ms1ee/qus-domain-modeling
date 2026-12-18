"""Gomoku (five-in-a-row) battle module on a 15x15 board."""

import re

from game.base import BaseGame

BOARD_SIZE = 15
WIN_LENGTH = 5
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○", None: "+"}
SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
_BLACK_ALIASES = {"b", "black", "x", "●", "1", 1}
_WHITE_ALIASES = {"w", "white", "o", "○", "2", 2}


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    @staticmethod
    def normalize_piece(piece):
        if piece is None:
            return None
        key = piece.strip().lower() if isinstance(piece, str) else piece
        if key in _BLACK_ALIASES:
            return BLACK
        if key in _WHITE_ALIASES:
            return WHITE
        raise ValueError(f"unknown piece: {piece!r}")

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        self.grid[row][col] = self.normalize_piece(piece)

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_empty(self, row, col):
        return self.grid[row][col] is None

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, SEPARATORS["standard"])
        lines = ["   " + sep.join(COLUMN_LETTERS[:self.size])]
        for r in range(self.size):
            cells = [PIECE_SYMBOLS[self.grid[r][c]] for c in range(self.size)]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
            if style == "expanded" and r < self.size - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"
    SIDE_NAMES = ("黑方●", "白方○")
    HELP_TEXT = "落子格式如 H8（列 A-O，行 1-15）。" + " " + "指令: undo/悔棋  forfeit/认输  save/退出  help/帮助"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)

    # ----- coordinates ---------------------------------------------------
    def _parse_position(self, text):
        """Parse 'A10' style text into 0-based (row, col); None if invalid."""
        if not isinstance(text, str):
            return None
        match = re.fullmatch(r"\s*([A-Oa-o])\s*(\d{1,2})\s*", text)
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        return self.board.in_bounds(row, col) and self.board.is_empty(row, col)

    # ----- DFS line detection -------------------------------------------
    def _dfs_count(self, row, col, dr, dc, color):
        """Depth-first walk from (row, col) in one direction over stones of `color`."""
        count = 0
        visited = set()
        stack = [(row + dr, col + dc)]
        while stack:
            r, c = stack.pop()
            if (r, c) in visited or not self.board.in_bounds(r, c):
                continue
            visited.add((r, c))
            if self.board.grid[r][c] != color:
                continue
            count += 1
            stack.append((r + dr, c + dc))
        return count

    def _line_length(self, row, col, dr, dc):
        color = self.board.grid[row][col]
        if color is None:
            return 0
        return 1 + self._dfs_count(row, col, dr, dc, color) + self._dfs_count(row, col, -dr, -dc, color)

    def _check_win(self, row, col):
        if self.board.grid[row][col] is None:
            return False
        return any(self._line_length(row, col, dr, dc) >= WIN_LENGTH for dr, dc in DIRECTIONS)

    def _has_open_threat(self, row, col):
        """Pre-check: the stone at (row, col) forms a line of four (one move from five)."""
        if self.board.grid[row][col] is None:
            return False
        return any(self._line_length(row, col, dr, dc) >= WIN_LENGTH - 1 for dr, dc in DIRECTIONS)

    # ----- hooks ---------------------------------------------------------
    def _side_piece(self, index):
        return BLACK if index == 0 else WHITE

    def parse_move(self, text):
        pos = self._parse_position(text)
        if pos is None:
            raise ValueError("坐标格式错误，请输入如 A10 的坐标（列 A-O，行 1-15）。")
        return pos

    def is_legal(self, move):
        return self._is_valid_move(move[0], move[1])

    def illegal_reason(self, move):
        row, col = move
        if self.finished:
            return "对局已结束。"
        if not self.board.in_bounds(row, col):
            return "坐标超出棋盘范围。"
        if not self.board.is_empty(row, col):
            return "该位置已有棋子。"
        return "非法走法。"

    def describe_move(self, move):
        row, col = move
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _do_move(self, move):
        row, col = move
        self.board.place_piece(row, col, self._side_piece(self.current_index))
        return None

    def _undo_move(self, move, undo_info):
        row, col = move
        self.board.place_piece(row, col, None)

    def check_outcome(self, move, mover_index):
        row, col = move
        if self._check_win(row, col):
            self.finish(mover_index, "五子连线")
        elif self.board.is_full():
            self.finish(None, "棋盘已满")

    def post_move_hint(self, move):
        row, col = move
        if self._has_open_threat(row, col):
            return "提示: 该子形成连四威胁，对方需立即应对。"
        return ""

    def render(self):
        style = self.display_style()
        last = self.history[-1]["coord"] if self.history else "无"
        return "\n".join([
            f"五子棋  黑方●: {self.player1.name}   白方○: {self.player2.name}",
            self.board.render(style),
            f"上一手: {last}   已进行 {len(self.history)} 手",
        ])
