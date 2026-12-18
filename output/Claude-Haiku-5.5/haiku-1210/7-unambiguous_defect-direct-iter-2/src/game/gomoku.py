"""Gomoku (five-in-a-row) battle module."""
from __future__ import annotations

import re
from typing import List, Optional, Tuple

from game.base import BaseBattle

BOARD_SIZE = 15
WIN_LENGTH = 5
BLACK = "B"
WHITE = "W"
BLACK_SYMBOL = "●"
WHITE_SYMBOL = "○"
EMPTY_SYMBOL = "+"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
CELL_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
UNDO_COMMANDS = ("undo", "悔棋")
_POSITION_RE = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")
_BLACK_ALIASES = ("B", "b", 1, "X", "x", "●", "black")
_WHITE_ALIASES = ("W", "w", 2, "O", "o", "○", "white")


def normalize_piece(piece) -> Optional[str]:
    """Maps any accepted piece representation to BLACK, WHITE or None."""
    if piece is None:
        return None
    if piece in _BLACK_ALIASES:
        return BLACK
    if piece in _WHITE_ALIASES:
        return WHITE
    raise ValueError(f"unknown gomoku piece: {piece!r}")


class GomokuBoard:
    """15x15 board. grid[row][col] holds BLACK, WHITE or None."""

    SIZE = BOARD_SIZE

    def __init__(self) -> None:
        self.grid: List[List[Optional[str]]] = [[None] * self.SIZE for _ in range(self.SIZE)]

    def place_piece(self, row: int, col: int, piece) -> None:
        self.grid[row][col] = normalize_piece(piece)

    def is_full(self) -> bool:
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style: str = "standard") -> str:
        sep = CELL_SEPARATORS.get(style, " ")
        header = "    " + sep.join(chr(ord("A") + c) for c in range(self.SIZE))
        lines = [f"五子棋 ({self.SIZE}x{self.SIZE})  黑 {BLACK_SYMBOL}  白 {WHITE_SYMBOL}  空 {EMPTY_SYMBOL}",
                 header]
        for r in range(self.SIZE):
            cells = []
            for c in range(self.SIZE):
                piece = self.grid[r][c]
                if piece is None:
                    cells.append(EMPTY_SYMBOL)
                elif piece == BLACK:
                    cells.append(BLACK_SYMBOL)
                else:
                    cells.append(WHITE_SYMBOL)
            lines.append(f"{r + 1:>3} " + sep.join(cells))
        return "\n".join(lines)


class GomokuGame(BaseBattle):
    """Two-player Gomoku. Player 1 plays black and moves first."""

    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager) -> None:
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self._positions: List[Tuple[int, int]] = []
        self._undo_available = False

    # ----------------------------------------------------------- coordinates
    @staticmethod
    def _parse_position(text) -> Optional[Tuple[int, int]]:
        """Parses 'A10' style coordinates into 0-based (row, col)."""
        if not isinstance(text, str):
            return None
        match = _POSITION_RE.match(text.strip())
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return (row, col)

    @staticmethod
    def _format_position(row: int, col: int) -> str:
        return f"{chr(ord('A') + col)}{row + 1}"

    # ------------------------------------------------------------- validity
    def _is_valid_move(self, row: int, col: int) -> bool:
        if self.finished:
            return False
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return False
        return self.board.grid[row][col] is None

    # ------------------------------------------------------- win detection
    def _dfs_count(self, row: int, col: int, dr: int, dc: int, piece: str, depth: int) -> int:
        """Depth-first walk counting consecutive same-colour stones in one direction."""
        nr, nc = row + dr, col + dc
        if depth >= BOARD_SIZE:
            return 0
        if not (0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE):
            return 0
        if self.board.grid[nr][nc] != piece:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, piece, depth + 1)

    def _check_win(self, row: int, col: int) -> bool:
        piece = self.board.grid[row][col]
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            total = 1 + self._dfs_count(row, col, dr, dc, piece, 0) \
                + self._dfs_count(row, col, -dr, -dc, piece, 0)
            if total >= WIN_LENGTH:
                return True
        return False

    def _line_profile(self, row: int, col: int, dr: int, dc: int) -> Tuple[int, int]:
        """Returns (run length, number of open ends) of the line through (row, col)."""
        piece = self.board.grid[row][col]
        forward = self._dfs_count(row, col, dr, dc, piece, 0)
        backward = self._dfs_count(row, col, -dr, -dc, piece, 0)
        open_ends = 0
        for steps, sign in ((forward, 1), (backward, -1)):
            r = row + sign * dr * (steps + 1)
            c = col + sign * dc * (steps + 1)
            if 0 <= r < BOARD_SIZE and 0 <= c < BOARD_SIZE and self.board.grid[r][c] is None:
                open_ends += 1
        return 1 + forward + backward, open_ends

    def _threat_warnings(self, row: int, col: int) -> List[str]:
        """Pre-check of threatening lines created by the stone at (row, col)."""
        warnings = []
        for dr, dc in DIRECTIONS:
            length, open_ends = self._line_profile(row, col, dr, dc)
            if length >= WIN_LENGTH:
                continue
            if length == 4 and open_ends == 2:
                warnings.append("活四：下一手可连五")
            elif length == 4 and open_ends == 1:
                warnings.append("冲四：需立即防守")
            elif length == 3 and open_ends == 2:
                warnings.append("活三：注意防守")
        return warnings

    # ------------------------------------------------------------- moves
    def apply_move_token(self, token: str) -> bool:
        pos = self._parse_position(token)
        if pos is None:
            return False
        row, col = pos
        if not self._is_valid_move(row, col):
            return False
        color = BLACK if self.current_index == 0 else WHITE
        self.board.place_piece(row, col, color)
        self._positions.append((row, col))
        self.moves.append(self._format_position(row, col))
        self.switch_turn()
        return True

    def try_move(self, text: str) -> Tuple[bool, str]:
        pos = self._parse_position(text)
        if pos is None:
            return False, "输入格式错误，请输入列字母加行号，例如 A10 (列 A-O，行 1-15)。"
        row, col = pos
        if not self._is_valid_move(row, col):
            return False, "该位置已有棋子或不可落子，请重新选择。"
        token = self._format_position(row, col)
        mover = self.current_player
        self.apply_move_token(token)
        self.record_move(token)
        self._undo_available = True
        self.log_operation(f"{mover.name} 落子 {token}")
        if self._check_win(row, col):
            self.finish(mover)
            return True, f"{token} 形成五连，{mover.name} 获胜！"
        if self.board.is_full():
            self.finish(None)
            return True, "棋盘已满，和棋。"
        warnings = self._threat_warnings(row, col)
        message = f"{mover.name} 落子 {token}"
        if warnings:
            message += " | " + "；".join(warnings)
        return True, message

    def undo_last_move(self) -> Tuple[bool, str]:
        """Undoes only the last move, and only once per move."""
        if not self.moves or not self._undo_available:
            return False, "当前无法悔棋（仅可撤销上一步，且每步只能悔棋一次）。"
        token = self.moves.pop()
        row, col = self._positions.pop()
        self.board.place_piece(row, col, None)
        self.switch_turn()
        self._undo_available = False
        self.resync_moves()
        self.log_operation(f"悔棋: 撤销 {token}")
        return True, f"已悔棋，撤销上一步落子 {token}。"

    def handle_extra(self, command: str, output_func) -> bool:
        if command in UNDO_COMMANDS:
            _, message = self.undo_last_move()
            output_func(message)
            return True
        return False

    # ------------------------------------------------------------- display
    def render(self) -> str:
        return self.board.render(self.display_style())

    def status_line(self) -> str:
        return (f"第 {len(self.moves) + 1} 手 | 黑 {BLACK_SYMBOL} {self.player1.name} "
                f"vs 白 {WHITE_SYMBOL} {self.player2.name} | 轮到: {self.current_player.name} "
                f"| 指令: 坐标落子 / undo悔棋 / forfeit认输 / save保存")
