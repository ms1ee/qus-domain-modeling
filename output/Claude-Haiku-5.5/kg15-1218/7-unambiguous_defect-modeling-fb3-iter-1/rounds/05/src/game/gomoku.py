"""Gomoku (five in a row) on a 15x15 board."""
import re

from game.base import BaseGame

BOARD_SIZE = 15
WIN_LENGTH = 5
COL_LETTERS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
EMPTY = None
SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
STYLE_GAPS = {"compact": " ", "standard": "  ", "expanded": "   "}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
POSITION_PATTERN = re.compile(r"^([A-Oa-o])(\d{1,2})$")


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_inside(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_empty(self, row, col):
        return self.grid[row][col] is EMPTY

    def is_full(self):
        return all(cell is not EMPTY for line in self.grid for cell in line)

    def render(self, style="standard"):
        gap = STYLE_GAPS.get(style, STYLE_GAPS["standard"])
        header = "   " + gap.join(COL_LETTERS[: self.size])
        lines = [header]
        for row in range(self.size):
            label = self.size - row
            cells = gap.join(SYMBOLS[self.grid[row][col]] for col in range(self.size))
            lines.append(f"{label:>2} {cells}")
            if style == "expanded" and row < self.size - 1:
                lines.append("")
        lines.append(header)
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self.last_move = None  # (row, col, side) of the most recent move, used for undo

    # ----- coordinates -----
    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into a 0-based (row, col); None when invalid.

        Columns are letters A-O (left to right). Rows are numbers 1-15 counted from the bottom,
        so grid row 0 is the top line (label 15).
        """
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = COL_LETTERS.index(match.group(1).upper())
        number = int(match.group(2))
        if not 1 <= number <= self.board.size:
            return None
        return (self.board.size - number, col)

    @staticmethod
    def _to_token(row, col, size=BOARD_SIZE):
        return f"{COL_LETTERS[col]}{size - row}"

    def _is_valid_move(self, row, col):
        return self.board.is_inside(row, col) and self.board.is_empty(row, col)

    # ----- win detection (depth-first search along lines) -----
    def _count_line(self, row, col, dr, dc, piece):
        """DFS along one direction counting consecutive pieces of the same colour."""
        nr, nc = row + dr, col + dc
        if not self.board.is_inside(nr, nc) or self.board.get_piece(nr, nc) != piece:
            return 0
        return 1 + self._count_line(nr, nc, dr, dc, piece)

    def _check_win(self, row, col):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            total = (
                1
                + self._count_line(row, col, dr, dc, piece)
                + self._count_line(row, col, -dr, -dc, piece)
            )
            if total >= WIN_LENGTH:
                return True
        return False

    def _threat_warning(self, row, col, piece):
        """DFS-based pre-check of threatening lines created by the latest stone."""
        longest = 1
        for dr, dc in DIRECTIONS:
            length = (
                1
                + self._count_line(row, col, dr, dc, piece)
                + self._count_line(row, col, -dr, -dc, piece)
            )
            longest = max(longest, length)
        if longest >= WIN_LENGTH - 1:
            return f"警告：己方形成 {longest} 连，注意防守或即将获胜！"
        return None

    # ----- play -----
    def _side_piece(self, side):
        return BLACK if side == 1 else WHITE

    def play(self, text):
        if self.finished:
            return False, "对局已结束。"
        position = self._parse_position(text)
        if position is None:
            return False, "坐标格式错误，请输入列字母加行号，例如 A10（列 A-O，行 1-15）。"
        row, col = position
        if not self._is_valid_move(row, col):
            return False, "该位置已有棋子或超出棋盘，请重新选择。"
        side = self.current_side
        piece = self._side_piece(side)
        self.board.place_piece(row, col, piece)
        self.last_move = (row, col, side)
        token = self._to_token(row, col, self.board.size)
        self._record_move(token)
        if self._check_win(row, col):
            name = self.get_player(side).name
            self._finish(side, f"{name} 五子连珠获胜")
            return True, f"落子 {token}，{name} 获胜！"
        if self.board.is_full():
            self._finish(None, "棋盘已满，平局")
            return True, "棋盘已满，对局平局。"
        warning = self._threat_warning(row, col, piece)
        self._switch_side()
        message = f"落子 {token} 成功。"
        if warning:
            message += " " + warning
        return True, message

    def undo(self):
        """Undo only the last move."""
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if self.last_move is None:
            return False, "没有可以撤销的落子（仅支持撤销上一步）。"
        row, col, side = self.last_move
        self.board.place_piece(row, col, EMPTY)
        self.moves.pop()
        self.current_side = side
        self.last_move = None
        self._log("undo", f"撤销 {self.get_player(side).name} 的上一步落子")
        self.flush()
        return True, "已悔棋，撤销上一步落子。"

    def replay_token(self, token):
        position = self._parse_position(token)
        if position is None:
            return False
        row, col = position
        if not self._is_valid_move(row, col):
            return False
        side = self.current_side
        self.board.place_piece(row, col, self._side_piece(side))
        self.last_move = (row, col, side)
        self.moves.append(self._to_token(row, col, self.board.size))
        self._switch_side()
        return True

    def side_description(self, side):
        return "黑子(●)" if side == 1 else "白子(○)"

    def render(self):
        return self.board.render(self.display_style())
