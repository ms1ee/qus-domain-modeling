"""Gomoku (five-in-a-row) battle module on a 15x15 board."""

import re

from .base import BaseBattle

BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
POSITION_PATTERN = re.compile(r"^([A-O])(\d{1,2})$")
WIN_LENGTH = 5


def normalize_piece(piece):
    """Map many piece spellings to 'B' (black), 'W' (white) or None (empty)."""
    if piece is None:
        return None
    if isinstance(piece, int):
        return {1: BLACK, 2: WHITE}.get(piece)
    text = str(piece).strip()
    if text in ("", "+", "."):
        return None
    upper = text.upper()
    if upper in ("B", "BLACK", "●", "1"):
        return BLACK
    if upper in ("W", "WHITE", "○", "2"):
        return WHITE
    raise ValueError(f"unknown gomoku piece: {piece!r}")


class GomokuBoard:
    """15x15 Gomoku board. grid[row][col] holds 'B', 'W' or None."""

    def __init__(self, size=BOARD_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = normalize_piece(piece)

    def piece_at(self, row, col):
        return self.grid[row][col]

    def in_bounds(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.columns

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        separator = {"compact": "", "expanded": "  "}.get(style, " ")
        header = "    " + separator.join(COLUMN_LETTERS[: self.columns])
        lines = [header]
        for r in range(self.rows):
            cells = separator.join(SYMBOLS[self.grid[r][c]] for c in range(self.columns))
            lines.append(f"{r + 1:>3} {cells} {r + 1}")
            if style == "expanded" and r < self.rows - 1:
                lines.append("")
        lines.append(header)
        return "\n".join(lines)


class GomokuGame(BaseBattle):
    """Five-in-a-row battle between two players. Player1 plays black."""

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager, "gomoku")
        self.board = GomokuBoard()
        self.last_move = None

    # ---------------------------------------------------- coordinates
    def _label(self, cell):
        row, col = cell
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _color_for_index(self, index):
        return BLACK if index == 0 else WHITE

    def _parse_position(self, text):
        """Parse a label such as 'A10' into a 0-based (row, col), or None if invalid."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip().upper())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1))
        number = int(match.group(2))
        if not 1 <= number <= BOARD_SIZE:
            return None
        return number - 1, col

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.piece_at(row, col) is None

    # ----------------------------------------------- win detection (DFS)
    def _line_length(self, row, col, dr, dc, color):
        """Iterative DFS over one line through (row, col) counting connected same-colour stones."""
        visited = {(row, col)}
        stack = [(row, col)]
        while stack:
            r, c = stack.pop()
            for sr, sc in ((dr, dc), (-dr, -dc)):
                nr, nc = r + sr, c + sc
                if (
                    self.board.in_bounds(nr, nc)
                    and (nr, nc) not in visited
                    and self.board.piece_at(nr, nc) == color
                ):
                    visited.add((nr, nc))
                    stack.append((nr, nc))
        return len(visited)

    def _has_five_through(self, row, col, color):
        return any(self._line_length(row, col, dr, dc, color) >= WIN_LENGTH for dr, dc in DIRECTIONS)

    def _check_win(self, row, col):
        color = self.board.piece_at(row, col)
        if color is None:
            return False
        return self._has_five_through(row, col, color)

    def find_winning_cells(self, color):
        """Pre-check: empty cells where placing `color` would complete five in a row."""
        cells = []
        for r in range(self.board.rows):
            for c in range(self.board.columns):
                if self.board.piece_at(r, c) is not None:
                    continue
                self.board.place_piece(r, c, color)
                if self._has_five_through(r, c, color):
                    cells.append((r, c))
                self.board.place_piece(r, c, None)
        return cells

    # ------------------------------------------------------- hooks
    def render(self):
        return self.board.render(self._style())

    def side_label(self, index):
        return "黑子(●)" if index == 0 else "白子(○)"

    def _pre_checks(self):
        messages = []
        me = self._color_for_index(self.current_index)
        opponent = self._color_for_index(1 - self.current_index)
        own = self.find_winning_cells(me)
        if own:
            messages.append("提示：你可以在 " + ", ".join(self._label(c) for c in own[:5]) + " 形成五连。")
        threats = self.find_winning_cells(opponent)
        if threats:
            messages.append("警告：对手存在致胜点 " + ", ".join(self._label(c) for c in threats[:5])
                            + "，请优先防守！")
        return messages

    def _try_move(self, notation):
        position = self._parse_position(notation)
        if position is None:
            return None
        row, col = position
        if not self._is_valid_move(row, col):
            return None
        self.board.place_piece(row, col, self._color_for_index(self.current_index))
        return self._label(position), (row, col)

    def _restore(self, info):
        row, col = info
        self.board.place_piece(row, col, None)
        self.last_move = None
        if self.history:
            self.last_move = self.history[-1][1]

    def _after_move(self, mover, info):
        row, col = info
        self.last_move = (row, col)
        if self._check_win(row, col):
            self.winner_index = mover
            self.victory_result = "five_in_a_row"
            self.game_over = True
        elif self.board.is_full():
            self.winner_index = None
            self.victory_result = "draw"
            self.game_over = True

    def invalid_input_message(self, command):
        if self._parse_position(command) is None:
            return "坐标格式错误，请输入如 A10 的坐标（列 A-O，行 1-15）。"
        return "该位置无效或已有棋子，请重新选择。"

    def help_text(self):
        return ("落子：输入坐标，如 H8（列 A-O，行 1-15）；undo 悔棋一步（仅最近一步）；"
                "forfeit 认输；exit 暂存并返回菜单。")
