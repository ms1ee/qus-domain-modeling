"""Gomoku (five-in-a-row) game logic."""

import re

from game.base import BaseGame

EMPTY = 0
BLACK = 1
WHITE = 2
BOARD_SIZE = 15
WIN_LENGTH = 5
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
STYLE_SPACING = {"compact": 1, "standard": 2, "expanded": 3}


class GomokuBoard:
    """15x15 board. Cells hold EMPTY (0), BLACK (1) or WHITE (2)."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = EMPTY if piece is None else piece

    def is_full(self):
        return all(cell != EMPTY for line in self.grid for cell in line)

    def render(self, style="standard", last_move=None):
        sep = " " * STYLE_SPACING.get(style, 2)
        lines = ["   " + sep.join(COLUMN_LABELS[:self.size])]
        for r in range(self.size):
            cells = [SYMBOLS[self.grid[r][c]] for c in range(self.size)]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
        return "\n".join(lines)


def format_position(row, col):
    return f"{COLUMN_LABELS[col]}{row + 1}"


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"
    SIDE_NAMES = {1: "黑方", 2: "白方"}

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)
        self.last_move = None

    # ----- coordinates and validation -----
    def _side_piece(self, side):
        return BLACK if side == 1 else WHITE

    def _parse_position(self, text):
        """Parse coordinates such as 'A10' into 0-based (row, col). Returns None if invalid."""
        if not isinstance(text, str):
            return None
        normalized = text.strip().upper().replace(" ", "")
        match = re.fullmatch(r"([A-O])(\d{1,2})", normalized)
        if not match:
            return None
        col = COLUMN_LABELS.index(match.group(1))
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    def _move_error(self, row, col):
        if self.finished:
            return "对局已经结束。"
        if not self.board.in_bounds(row, col):
            return "坐标超出棋盘范围（A1-O15）。"
        if self.board.get(row, col) != EMPTY:
            return "该位置已有棋子，请重新选择。"
        return None

    def _is_valid_move(self, row, col):
        return self._move_error(row, col) is None

    # ----- win detection (DFS) -----
    def _dfs_count(self, row, col, dr, dc, piece, visited=None):
        """Depth-first walk along one direction counting consecutive same-colour stones."""
        if visited is None:
            visited = set()
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or (nr, nc) in visited:
            return 0
        if self.board.get(nr, nc) != piece:
            return 0
        visited.add((nr, nc))
        return 1 + self._dfs_count(nr, nc, dr, dc, piece, visited)

    def _check_win(self, row, col):
        piece = self.board.get(row, col)
        if piece == EMPTY:
            return False
        for dr, dc in DIRECTIONS:
            total = 1 + self._dfs_count(row, col, dr, dc, piece) \
                + self._dfs_count(row, col, -dr, -dc, piece)
            if total >= WIN_LENGTH:
                return True
        return False

    def threat_warnings(self, row, col):
        """Advance warnings (open threes and fours) created by the stone at (row, col)."""
        piece = self.board.get(row, col)
        warnings = []
        if piece == EMPTY:
            return warnings
        for dr, dc in DIRECTIONS:
            forward = self._dfs_count(row, col, dr, dc, piece)
            backward = self._dfs_count(row, col, -dr, -dc, piece)
            total = forward + backward + 1
            end_a = (row + dr * (forward + 1), col + dc * (forward + 1))
            end_b = (row - dr * (backward + 1), col - dc * (backward + 1))
            open_ends = sum(
                1 for r, c in (end_a, end_b)
                if self.board.in_bounds(r, c) and self.board.get(r, c) == EMPTY
            )
            if total >= 4 and open_ends > 0:
                kind = "活四" if open_ends == 2 else "冲四"
                warnings.append(f"{kind}预警（{total}连）")
            elif total == 3 and open_ends == 2:
                warnings.append("活三预警")
        return warnings

    # ----- BaseGame hooks -----
    def _text_to_token(self, text):
        position = self._parse_position(text)
        if position is None:
            raise ValueError("坐标格式错误或超出棋盘范围，请输入如 H8 的坐标。")
        row, col = position
        return f"{row},{col}"

    def _apply_token(self, token):
        try:
            row_text, col_text = token.split(",")
            row, col = int(row_text), int(col_text)
        except ValueError:
            raise ValueError("无效的落子记录。")
        error = self._move_error(row, col)
        if error:
            raise ValueError(error)
        previous_last = self.last_move
        self.board.place_piece(row, col, self._side_piece(self.side_to_move))
        self.last_move = (row, col)
        win = self._check_win(row, col)
        return {"row": row, "col": col, "win": win, "prev_last": previous_last}

    def _revert(self, info):
        self.board.place_piece(info["row"], info["col"], EMPTY)
        self.last_move = info["prev_last"]

    def _check_outcome(self, info, mover):
        if info["win"]:
            return mover
        if self.board.is_full():
            return 0
        return None

    def render(self, output_func=print):
        output_func(self.board.render(self.board_style, self.last_move))
        symbol = "●" if self.side_to_move == 1 else "○"
        output_func(f"已下 {len(self.move_tokens)} 手 | 轮到: "
                    f"{self.side_name(self.side_to_move)} {symbol}")
        if self.last_move is not None:
            row, col = self.last_move
            output_func(f"上一手: {format_position(row, col)}")
            for warning in self.threat_warnings(row, col):
                output_func(f"  ⚠ {warning}")
