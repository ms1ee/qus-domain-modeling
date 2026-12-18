"""Gomoku (five-in-a-row) battle module."""

import re

from game.base import GameBase

BOARD_SIZE = 15
EMPTY = 0
BLACK = 1
WHITE = 2
PIECE_SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
CELL_WIDTHS = {"compact": 1, "standard": 2, "expanded": 3}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
FOUR_THREAT_LENGTH = 4
_POSITION_RE = re.compile(r"\s*([A-Za-z])\s*(\d{1,2})\s*")

_EMPTY_ALIASES = {None, 0, "0", "", "empty", "+"}
_BLACK_ALIASES = {1, "1", "black", "B", "b", "●"}
_WHITE_ALIASES = {2, "2", "white", "W", "w", "○"}

HELP_TEXT = (
    "命令: 坐标落子(如 H8) | undo 悔棋(仅上一手) | forfeit 认输 | "
    "save 保存并退出 | help 帮助\n"
    "坐标格式: 列字母 A-O + 行号 1-15，例如 A10"
)


def normalize_piece(piece):
    """Convert a piece description into EMPTY / BLACK / WHITE."""
    if piece in _EMPTY_ALIASES:
        return EMPTY
    if piece in _BLACK_ALIASES:
        return BLACK
    if piece in _WHITE_ALIASES:
        return WHITE
    raise ValueError(f"unknown gomoku piece: {piece!r}")


class GomokuBoard:
    """15x15 board; grid[row][col] holds EMPTY, BLACK or WHITE."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of bounds: {row}, {col}")
        self.grid[row][col] = normalize_piece(piece)

    def is_full(self):
        return all(cell != EMPTY for row in self.grid for cell in row)

    def render(self, style="standard"):
        width = CELL_WIDTHS.get(style, 2)
        letters = "".join(chr(ord("A") + c).ljust(width) for c in range(self.size))
        lines = ["   " + letters.rstrip()]
        for r in range(self.size):
            cells = "".join(
                PIECE_SYMBOLS[self.grid[r][c]].ljust(width) for c in range(self.size)
            )
            lines.append(f"{r + 1:>2} {cells.rstrip()}")
        return "\n".join(lines)


class GomokuGame(GameBase):
    """Two-player gomoku. Player1 plays black (first), player2 plays white."""

    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)
        self._stack = []

    # ----- coordinates -----
    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into 0-based (row, col); None if invalid."""
        if not isinstance(text, str):
            return None
        match = _POSITION_RE.fullmatch(text)
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return (row, col)

    @staticmethod
    def _format_position(row, col):
        return f"{chr(ord('A') + col)}{row + 1}"

    def _current_color(self):
        return BLACK if self.current_index() == 0 else WHITE

    def _is_valid_move(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) == EMPTY

    # ----- win detection (DFS) -----
    def _dfs_count(self, row, col, dr, dc, piece):
        """Count consecutive pieces of the same colour from (row, col) along (dr, dc)."""
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.get_piece(nr, nc) != piece:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, piece)

    def _line_length(self, row, col, dr, dc):
        piece = self.board.get_piece(row, col)
        if piece == EMPTY:
            return 0
        return (
            1
            + self._dfs_count(row, col, dr, dc, piece)
            + self._dfs_count(row, col, -dr, -dc, piece)
        )

    def max_line_length(self, row, col):
        return max(self._line_length(row, col, dr, dc) for dr, dc in DIRECTIONS)

    def _check_win(self, row, col):
        return self.max_line_length(row, col) >= WIN_LENGTH

    def _threat_warning(self, row, col):
        """Pre-check for four-in-a-row (advanced warning) and open threes."""
        if self.max_line_length(row, col) == FOUR_THREAT_LENGTH:
            return "⚠ 四连预警：该方已形成四连，下一手可能五连获胜！"
        for dr, dc in DIRECTIONS:
            if self._line_length(row, col, dr, dc) == 3:
                return "提示：已形成三连，请注意防守。"
        return ""

    # ----- move application -----
    def _apply_move(self, token):
        pos = self._parse_position(token)
        if pos is None:
            return False
        row, col = pos
        if not self._is_valid_move(row, col):
            return False
        self.board.place_piece(row, col, self._current_color())
        self._stack.append((row, col))
        return True

    def _undo_move(self):
        if self._stack:
            row, col = self._stack.pop()
            self.board.place_piece(row, col, EMPTY)

    # ----- interactive loop -----
    def run(self):
        if self.game_id is None:
            self.start_record()
        print(f"\n===== 五子棋对局 #{self.game_id} =====")
        print(f"● 黑方(先手): {self.player1.name}    ○ 白方: {self.player2.name}")
        print(HELP_TEXT)
        while not self.finished:
            print()
            print(self.board.render(self.config.get_board_style()))
            idx = self.current_index()
            player = self.players[idx]
            side = "黑 ●" if idx == 0 else "白 ○"
            raw = input(f"[{side}] {player.name} 落子: ").strip()
            if not raw:
                continue
            command = raw.lower()
            if command in ("help", "?"):
                print(HELP_TEXT)
                continue
            if command in ("save", "quit", "exit"):
                self.suspend()
                print("对局已保存，可稍后通过“继续对局”恢复。")
                return "suspended"
            if command == "undo":
                if self.undo_last():
                    print("已悔棋（撤销上一手）。")
                else:
                    print("无法悔棋：只能撤销上一手，且每手只能撤销一次。")
                continue
            if command in ("forfeit", "giveup"):
                if self._confirm("确认认输吗？(y/n): "):
                    self.finish(1 - idx, "forfeit")
                    break
                continue
            pos = self._parse_position(raw)
            if pos is None:
                print("坐标格式错误，请输入列字母+行号，例如 H8（列 A-O，行 1-15）。")
                continue
            row, col = pos
            if not self._is_valid_move(row, col):
                print("该位置不可落子（越界或已有棋子），请重新选择。")
                continue
            token = self._format_position(row, col)
            self._apply_move(token)
            self._commit(token)
            if self._check_win(row, col):
                print(f"五连！{player.name} 获胜。")
                self.finish(idx, "five_in_a_row")
                break
            warning = self._threat_warning(row, col)
            if warning:
                print(warning)
            if self.board.board_full() if hasattr(self.board, "board_full") else self.board.is_full():
                self.finish(None, "draw")
                break
        return "finished" if self.finished else "suspended"
