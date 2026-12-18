"""Gomoku (five-in-a-row) battle module on a 15x15 board."""

import re

from game.base import BaseGame, render_grid


BOARD_SIZE = 15
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
EMPTY_SYMBOL = "+"
BLACK_SYMBOL = "●"
WHITE_SYMBOL = "○"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
_POSITION_PATTERN = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")


def parse_position(text):
    """Parse coordinates such as 'A10' into 0-based (row, col). Returns None when invalid."""
    if not isinstance(text, str):
        return None
    match = _POSITION_PATTERN.match(text.strip())
    if match is None:
        return None
    col = COLUMN_LABELS.index(match.group(1).upper())
    row = int(match.group(2)) - 1
    if not 0 <= row < BOARD_SIZE:
        return None
    return row, col


def normalize_piece(piece):
    """Map accepted piece spellings to internal codes 'B' / 'W' (None = empty)."""
    if piece is None:
        return None
    if piece in ("B", "b", "black", "●"):
        return "B"
    if piece in ("W", "w", "white", "○"):
        return "W"
    raise ValueError(f"unknown gomoku piece: {piece!r}")


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of bounds: {row}, {col}")
        self.grid[row][col] = normalize_piece(piece)

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def symbol_at(self, row, col):
        piece = self.grid[row][col]
        if piece == "B":
            return BLACK_SYMBOL
        if piece == "W":
            return WHITE_SYMBOL
        return EMPTY_SYMBOL

    def render(self, style="standard"):
        cells = [
            [self.symbol_at(r, c) for c in range(self.size)]
            for r in range(self.size)
        ]
        return render_grid(
            cells,
            list(COLUMN_LABELS[: self.size]),
            [str(i + 1) for i in range(self.size)],
            style,
        )


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"
    SIDE_LABELS = ("黑●", "白○")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()

    # ------------------------------------------------------------------
    # Coordinate handling
    # ------------------------------------------------------------------
    def _parse_position(self, text):
        return parse_position(text)

    def _parse_move(self, text):
        return self._parse_position(text)

    def _format_target(self, target):
        row, col = target
        return f"{COLUMN_LABELS[col]}{row + 1}"

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    def _is_valid_target(self, target):
        return self._is_valid_move(*target)

    # ------------------------------------------------------------------
    # Move execution
    # ------------------------------------------------------------------
    def _perform(self, target):
        row, col = target
        piece = "B" if self.side_to_move == 0 else "W"
        self.board.place_piece(row, col, piece)
        return {"pos": (row, col), "piece": piece}

    def _undo_perform(self, record):
        row, col = record["pos"]
        self.board.place_piece(row, col, None)

    def _is_win(self, record):
        row, col = record["pos"]
        return self._check_win(row, col)

    def _is_draw(self):
        return self.board.is_full()

    # ------------------------------------------------------------------
    # DFS-based line analysis
    # ------------------------------------------------------------------
    def _walk(self, row, col, dr, dc, color):
        """DFS along one direction over stones of `color`.

        Returns (number of consecutive stones, 1 if the run ends on an empty cell else 0).
        """
        if not self.board.in_bounds(row, col):
            return 0, 0
        piece = self.board.get_piece(row, col)
        if color is not None and piece == color:
            count, open_end = self._walk(row + dr, col + dc, dr, dc, color)
            return count + 1, open_end
        return 0, 1 if piece is None else 0

    def _line_info(self, row, col, dr, dc):
        """Return (run length through (row, col), number of open ends)."""
        color = self.board.get_piece(row, col)
        forward_count, forward_open = self._walk(row + dr, col + dc, dr, dc, color)
        backward_count, backward_open = self._walk(row - dr, col - dc, -dr, -dc, color)
        return 1 + forward_count + backward_count, forward_open + backward_open

    def _check_win(self, row, col):
        """Five-in-a-row endgame determination for the piece at (row, col)."""
        if self.board.get_piece(row, col) is None:
            return False
        for dr, dc in DIRECTIONS:
            count, _ = self._line_info(row, col, dr, dc)
            if count >= 5:
                return True
        return False

    def _threat_warning(self, row, col):
        """Four-in-a-row / open-three advanced warning for the piece at (row, col)."""
        if self.board.get_piece(row, col) is None:
            return None
        for dr, dc in DIRECTIONS:
            count, open_ends = self._line_info(row, col, dr, dc)
            if count >= 4 and open_ends >= 1:
                return "四连预警：可能形成五连"
            if count == 3 and open_ends == 2:
                return "三连预警：活三"
        return None

    def _post_move_hint(self):
        if self.last_record is None:
            return ""
        row, col = self.last_record["pos"]
        warning = self._threat_warning(row, col)
        return f"  [{warning}]" if warning else ""

    # ------------------------------------------------------------------
    # Tips (simple threat-based suggestion)
    # ------------------------------------------------------------------
    def _find_winning_spot(self, piece):
        for row in range(self.board.size):
            for col in range(self.board.size):
                if self.board.get_piece(row, col) is not None:
                    continue
                self.board.place_piece(row, col, piece)
                wins = self._check_win(row, col)
                self.board.place_piece(row, col, None)
                if wins:
                    return row, col
        return None

    def _tip_text(self):
        mine = "B" if self.side_to_move == 0 else "W"
        theirs = "W" if mine == "B" else "B"
        spot = self._find_winning_spot(mine)
        if spot is not None:
            return f"建议在 {self._format_target(spot)} 落子形成五连"
        spot = self._find_winning_spot(theirs)
        if spot is not None:
            return f"对手即将五连，建议在 {self._format_target(spot)} 落子阻挡"
        return "暂未发现明显威胁，建议在棋盘中心附近布局"

    # ------------------------------------------------------------------
    # Messages and rendering
    # ------------------------------------------------------------------
    def _invalid_message(self, text):
        target = self._parse_move(text)
        if target is None:
            return "坐标格式错误或超出棋盘范围，请输入如 H8 的坐标（列 A-O，行 1-15）"
        if self.board.get_piece(*target) is not None:
            return "该位置已有棋子，请重新选择"
        return "无法落子，请重新输入"

    def _legend(self):
        return "图例：+ 空位  ● 黑子  ○ 白子  （输入如 H8 落子）"

    def _render_board(self, style):
        return self.board.render(style)
