"""Gomoku (five-in-a-row) battle module."""
import re

from game.base import BaseGame

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SPACING = {"compact": 1, "standard": 2, "expanded": 3}
_POS_RE = re.compile(r"^([A-Oa-o])(\d{1,2})$")


class GomokuBoard:
    """15x15 board. grid[row][col] holds None, BLACK or WHITE."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError("position out of board")
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)

    # ----- coordinates -----
    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into 0-based (row, col). Returns None if invalid."""
        if not isinstance(text, str):
            return None
        match = _POS_RE.match(text.strip())
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return row, col

    @staticmethod
    def _format_position(row, col):
        return f"{chr(ord('A') + col)}{row + 1}"

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.grid[row][col] is None

    # ----- victory detection (DFS) -----
    def _dfs_run(self, row, col, dr, dc, color):
        """DFS along one direction from an own stone at (row, col).

        Returns (number of further connected own stones, last own stone position).
        """
        r, c = row + dr, col + dc
        if not self.board.in_bounds(r, c) or self.board.grid[r][c] != color:
            return 0, (row, col)
        count, end = self._dfs_run(r, c, dr, dc, color)
        return count + 1, end

    def _check_win(self, row, col):
        color = self.board.grid[row][col]
        if color is None:
            return False
        for dr, dc in DIRECTIONS:
            forward, _ = self._dfs_run(row, col, dr, dc, color)
            backward, _ = self._dfs_run(row, col, -dr, -dc, color)
            if 1 + forward + backward >= 5:
                return True
        return False

    def _is_open(self, cell, dr, dc):
        r, c = cell[0] + dr, cell[1] + dc
        return self.board.in_bounds(r, c) and self.board.grid[r][c] is None

    def _check_threats(self, row, col):
        """Pre-check lines through (row, col): four-in-a-row and open three warnings."""
        color = self.board.grid[row][col]
        has_four = False
        has_three = False
        for dr, dc in DIRECTIONS:
            fwd, fwd_end = self._dfs_run(row, col, dr, dc, color)
            bwd, bwd_end = self._dfs_run(row, col, -dr, -dc, color)
            total = 1 + fwd + bwd
            open_ends = int(self._is_open(fwd_end, dr, dc)) + int(self._is_open(bwd_end, -dr, -dc))
            if total == 4 and open_ends >= 1:
                has_four = True
            elif total == 3 and open_ends == 2:
                has_three = True
        messages = []
        if has_four:
            messages.append("警告：已形成四连，下一手可能形成五连！")
        if has_three:
            messages.append("提示：出现活三，请注意防守。")
        return messages

    # ----- BaseGame hooks -----
    def _execute(self, text):
        pos = self._parse_position(text)
        if pos is None:
            return None, "坐标格式错误或超出棋盘范围，请输入如 H8 的坐标（列A-O，行1-15）。"
        row, col = pos
        if not self._is_valid_move(row, col):
            return None, "该位置已有棋子，无法落子。"
        color = BLACK if self.current == 0 else WHITE
        self.board.place_piece(row, col, color)
        self._last_action = (row, col)
        messages = self._check_threats(row, col)
        return self._format_position(row, col), " ".join(messages)

    def _undo_board(self):
        if self._last_action is not None:
            row, col = self._last_action
            self.board.place_piece(row, col, None)

    def _check_victory(self):
        if self._last_action is None:
            return False
        row, col = self._last_action
        return self._check_win(row, col)

    def _is_draw(self):
        return self.board.is_full()

    def _help_text(self):
        return "输入坐标落子(如 H8)；u 撤销上一步；f 认输；q 暂停并保存；h 帮助"

    def render(self):
        spacing = SPACING.get(self._style(), 2)
        print()
        print(f"五子棋  第{len(self.moves)}手")
        print(f"● 黑方: {self.player1.name}    ○ 白方: {self.player2.name}")
        header = "   " + "".join(chr(ord("A") + c).ljust(spacing) for c in range(BOARD_SIZE))
        print(header.rstrip())
        for r in range(BOARD_SIZE):
            cells = "".join(
                SYMBOLS[self.board.grid[r][c]].ljust(spacing) for c in range(BOARD_SIZE)
            )
            print(f"{r + 1:>2} {cells}".rstrip())
