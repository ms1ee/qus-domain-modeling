"""Gomoku (five-in-a-row) battle module on a 15x15 board."""

import re

from game.session import BattleBase

BOARD_SIZE = 15
WIN_LENGTH = 5
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
_POSITION_RE = re.compile(r"([A-Oa-o])\s*(\d{1,2})")
_STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
_SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}


def normalize_piece(piece):
    """Map accepted piece spellings to 'B', 'W' or None."""
    if piece is None:
        return None
    key = str(piece).strip().upper()
    if key in ("B", "BLACK", "●"):
        return BLACK
    if key in ("W", "WHITE", "○"):
        return WHITE
    raise ValueError(f"未知棋子: {piece}")


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece ('B'/'W', or the symbols ●/○). piece None clears the cell."""
        if not self.in_bounds(row, col):
            raise ValueError("坐标越界")
        self.grid[row][col] = normalize_piece(piece)

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)


class GomokuGame(BattleBase):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"
    SIDE_LABELS = ("黑方", "白方")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)

    # ----- coordinates -----
    def _parse_position(self, text):
        """Parse 'A10' style text into 0-based (row, col). Row 1 is the bottom line."""
        if not isinstance(text, str):
            return None
        m = _POSITION_RE.fullmatch(text.strip())
        if not m:
            return None
        col = ord(m.group(1).upper()) - ord("A")
        number = int(m.group(2))
        if not 1 <= number <= BOARD_SIZE:
            return None
        return (BOARD_SIZE - number, col)

    def parse_move(self, text):
        pos = self._parse_position(text)
        if pos is None:
            return None
        row, col = pos
        return f"{COLUMN_LETTERS[col]}{BOARD_SIZE - row}"

    def _is_valid_move(self, row, col):
        return (not self.finished
                and self.board.in_bounds(row, col)
                and self.board.get(row, col) is None)

    def _is_legal_token(self, token):
        pos = self._parse_position(token)
        return pos is not None and self._is_valid_move(pos[0], pos[1])

    # ----- win detection (DFS) -----
    def _connected_count(self, row, col, dr, dc):
        """DFS over same-colour stones along one line through (row, col)."""
        color = self.board.get(row, col)
        if color is None:
            return 0
        visited = {(row, col)}
        stack = [(row, col)]
        while stack:
            r, c = stack.pop()
            for sr, sc in ((dr, dc), (-dr, -dc)):
                nr, nc = r + sr, c + sc
                if (self.board.in_bounds(nr, nc)
                        and (nr, nc) not in visited
                        and self.board.get(nr, nc) == color):
                    visited.add((nr, nc))
                    stack.append((nr, nc))
        return len(visited)

    def _max_line(self, row, col):
        return max(self._connected_count(row, col, dr, dc) for dr, dc in DIRECTIONS)

    def _check_win(self, row, col):
        if self.board.get(row, col) is None:
            return False
        return any(self._connected_count(row, col, dr, dc) >= WIN_LENGTH for dr, dc in DIRECTIONS)

    # ----- hooks -----
    def _apply_token(self, token):
        row, col = self._parse_position(token)
        piece = BLACK if self.current_side == 0 else WHITE
        self.board.place_piece(row, col, piece)
        return (row, col)

    def _revert_move(self, undo):
        row, col = undo
        self.board.place_piece(row, col, None)

    def _evaluate_end(self, mover):
        row, col = self.moves[-1][1]
        if self._check_win(row, col):
            return (mover, "win")
        if self.board.is_full():
            return (None, "draw")
        return None

    def warning_after_move(self, token):
        row, col = self.moves[-1][1]
        length = self._max_line(row, col)
        if length == 4:
            return "警告：形成冲四（四连），对手需要立即应对！"
        if length == 3:
            return "提示：形成三连，注意威胁。"
        return None

    def render(self):
        style = self.board_style()
        sep = _STYLE_SEPARATORS.get(style, " ")
        header = "   " + "".join(letter + sep for letter in COLUMN_LETTERS).rstrip()
        lines = [header]
        for row in range(BOARD_SIZE):
            cells = "".join(_SYMBOLS[self.board.get(row, col)] + sep for col in range(BOARD_SIZE)).rstrip()
            lines.append(f"{BOARD_SIZE - row:>2} {cells}")
        return "\n".join(lines)

    def help_text(self):
        return ("五子棋规则：黑方先手，先在横、竖、斜任一方向连成五子者获胜。\n"
                "落子格式：列字母A-O + 行号1-15，例如 H8。\n"
                "命令：undo 撤销上一手（仅一次）| forfeit 认输 | save 保存退出 | help 帮助")
