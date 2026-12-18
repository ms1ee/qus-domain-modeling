"""Gomoku (five-in-a-row) battle module on a 15x15 board."""

import re

from game.base import BaseBattle

EMPTY = 0
BLACK = 1
WHITE = 2
BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
PIECE_SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
_POSITION_RE = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")


class GomokuBoard:
    """15x15 grid; grid[row][col] holds EMPTY, BLACK or WHITE."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece (BLACK/WHITE). None or 0 clears the cell."""
        if not self.in_bounds(row, col):
            raise ValueError("position out of bounds")
        self.grid[row][col] = piece if piece else EMPTY

    def is_full(self):
        return all(cell != EMPTY for row in self.grid for cell in row)


class GomokuGame(BaseBattle):
    """Gomoku battle. Player1 plays black (first), player2 plays white."""

    GAME_TYPE = "gomoku"
    TITLE = "五子棋"
    HELP_TEXT = ("输入坐标落子（如 H8，列 A-O，行 1-15）；"
                 "undo/悔棋 撤销上一步；forfeit/认输；save/保存退出；help/帮助")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)
        self._undo_info = None

    # ----- coordinates and validation -----
    def _current_piece(self):
        return BLACK if self.current_player_index() == 0 else WHITE

    def _parse_position(self, text):
        """Parse 'A10' style text into 0-based (row, col), or None if invalid."""
        if not isinstance(text, str):
            return None
        match = _POSITION_RE.match(text.strip())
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
        """Valid only inside the board and on an empty cell (no repeated or
        overlapping moves)."""
        if not self.board.in_bounds(row, col):
            return False
        return self.board.grid[row][col] == EMPTY

    # ----- win detection (DFS along each line direction) -----
    def _line_info(self, row, col, dr, dc, piece):
        """DFS over same-colour stones connected along one direction.
        Returns (segment length, number of distinct open empty ends)."""
        grid = self.board.grid
        visited = {(row, col)}
        stack = [(row, col)]
        open_ends = set()
        while stack:
            r, c = stack.pop()
            for sr, sc in ((dr, dc), (-dr, -dc)):
                nr, nc = r + sr, c + sc
                if not self.board.in_bounds(nr, nc):
                    continue
                value = grid[nr][nc]
                if value == piece and (nr, nc) not in visited:
                    visited.add((nr, nc))
                    stack.append((nr, nc))
                elif value == EMPTY:
                    open_ends.add((nr, nc))
        return len(visited), len(open_ends)

    def _check_win(self, row, col):
        """True if the piece at (row, col) forms five or more in a row."""
        piece = self.board.grid[row][col]
        if piece == EMPTY:
            return False
        for dr, dc in DIRECTIONS:
            length, _ = self._line_info(row, col, dr, dc, piece)
            if length >= 5:
                return True
        return False

    def _check_four(self, row, col):
        """Four-in-a-row warning: a segment of exactly four with an open end."""
        piece = self.board.grid[row][col]
        if piece == EMPTY:
            return False
        for dr, dc in DIRECTIONS:
            length, opens = self._line_info(row, col, dr, dc, piece)
            if length == 4 and opens > 0:
                return True
        return False

    # ----- moves -----
    def _place(self, row, col):
        prev = self.board.grid[row][col]
        self.board.place_piece(row, col, self._current_piece())
        self._undo_info = (row, col, prev)

    def process_input(self, text):
        pos = self._parse_position(text)
        if pos is None:
            return "坐标格式错误，请输入列字母加行数字，例如 A10（列 A-O，行 1-15）"
        row, col = pos
        if not self.board.in_bounds(row, col):
            return "坐标越界"
        if not self._is_valid_move(row, col):
            return "该位置已有棋子，不能重复落子"
        mover = self.current_player()
        label = self._format_position(row, col)
        self._place(row, col)
        self._commit_move(label)
        if self._check_win(row, col):
            self._finish(mover, f"{mover.name} 五子连珠获胜")
            return None
        if self.board.is_full():
            self._finish(None, "棋盘已满，和棋")
            return None
        if self._check_four(row, col):
            print(f"【提示】{mover.name} 形成冲四，请注意防守！")
        return None

    def _apply_text(self, text):
        pos = self._parse_position(text)
        if pos is None:
            return False
        row, col = pos
        if not self._is_valid_move(row, col):
            return False
        self._place(row, col)
        return True

    def _restore_last_state(self):
        row, col, prev = self._undo_info
        self.board.place_piece(row, col, prev)

    # ----- rendering -----
    def side_label(self):
        return "黑方●" if self.current_player_index() == 0 else "白方○"

    def render_board(self, style=None):
        """Compact: no spacing; standard: one space; expanded: two spaces."""
        style = self._resolve_style(style)
        spacing = {"compact": 0, "expanded": 2}.get(style, 1)
        step = 1 + spacing
        lines = ["   " + "".join(ch.ljust(step) for ch in COLUMN_LETTERS).rstrip()]
        for r in range(BOARD_SIZE):
            cells = "".join(PIECE_SYMBOLS[v].ljust(step) for v in self.board.grid[r])
            lines.append(f"{r + 1:>2} {cells.rstrip()}")
        return "\n".join(lines)
