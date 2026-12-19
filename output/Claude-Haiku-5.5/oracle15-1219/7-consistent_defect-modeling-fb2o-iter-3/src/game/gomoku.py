"""Gomoku (five-in-a-row) battle module."""

import re

from game.base import BaseBattle

BOARD_SIZE = 15
BLACK_STONE = "●"
WHITE_STONE = "○"
EMPTY_CELL = "+"
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
WIN_LENGTH = 5
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
_STONE_ALIASES = {
    "●": BLACK_STONE, "B": BLACK_STONE, "b": BLACK_STONE, "black": BLACK_STONE,
    "○": WHITE_STONE, "W": WHITE_STONE, "w": WHITE_STONE, "white": WHITE_STONE,
}
_POSITION_PATTERN = re.compile(r"([A-Oa-o])(\d{1,2})")


def normalize_stone(piece):
    """Map accepted spellings to the canonical stone symbol (None clears)."""
    if piece is None:
        return None
    if isinstance(piece, str) and piece.strip() in _STONE_ALIASES:
        return _STONE_ALIASES[piece.strip()]
    return piece


def parse_gomoku_position(text):
    """Parse a coordinate such as 'A10' into a 0-based (row, col), or None."""
    if not isinstance(text, str):
        return None
    match = _POSITION_PATTERN.fullmatch(text.strip())
    if not match:
        return None
    col = ord(match.group(1).upper()) - ord("A")
    number = int(match.group(2))
    if not 1 <= number <= BOARD_SIZE:
        return None
    return (number - 1, col)


class GomokuBoard:
    """15x15 board. grid[row][col] holds a stone symbol or None."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        self.grid[row][col] = normalize_stone(piece)

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def _dfs_count(self, row, col, dr, dc, color):
        """Depth-first walk counting consecutive stones of `color` from (row, col)."""
        if not self.in_bounds(row, col) or self.grid[row][col] != color:
            return 0
        return 1 + self._dfs_count(row + dr, col + dc, dr, dc, color)

    def line_length(self, row, col, dr, dc):
        """Length of the same-colour line through (row, col) along (dr, dc)."""
        color = self.grid[row][col]
        if color is None:
            return 0
        return (1 + self._dfs_count(row + dr, col + dc, dr, dc, color)
                + self._dfs_count(row - dr, col - dc, -dr, -dc, color))

    def render(self, style="standard"):
        sep = {"compact": " ", "standard": "  ", "expanded": "   "}.get(style, "  ")
        lines = ["   " + sep.join(COLUMN_LETTERS[:self.size])]
        for row in range(self.size):
            cells = sep.join(EMPTY_CELL if cell is None else cell for cell in self.grid[row])
            lines.append(f"{row + 1:>2} {cells}")
            if style == "expanded" and row < self.size - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame(BaseBattle):
    """Two-player Gomoku. Player 1 plays black (first), player 2 plays white."""

    GAME_TYPE = "gomoku"
    TITLE = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)
        self.last_move = None

    # ----- helpers -----------------------------------------------------------------
    def _color_for(self, index):
        return BLACK_STONE if index == 1 else WHITE_STONE

    def _parse_position(self, text):
        return parse_gomoku_position(text)

    def _is_valid_move(self, row, col):
        """Move is valid when the coordinate is on the board and the cell is empty.

        Occupied cells are rejected, so a move can never repeat an existing stone.
        """
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    def _check_win(self, row, col):
        """DFS five-in-a-row check for the stone at (row, col)."""
        if self.board.get_piece(row, col) is None:
            return False
        return any(self.board.line_length(row, col, dr, dc) >= WIN_LENGTH
                   for dr, dc in DIRECTIONS)

    def _four_warning(self, row, col):
        """True when the stone at (row, col) forms a four (must be blocked)."""
        return any(self.board.line_length(row, col, dr, dc) == WIN_LENGTH - 1
                   for dr, dc in DIRECTIONS)

    def _place(self, row, col, stone):
        self.board.place_piece(row, col, stone)

    @staticmethod
    def _notation(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    # ----- move handling -------------------------------------------------------------
    def handle_input(self, text):
        position = self._parse_position(text)
        if position is None:
            print("坐标格式错误，请使用“字母+数字”格式，例如 H8（列 A-O，行 1-15）。")
            return
        row, col = position
        if not self.board.in_bounds(row, col):
            print("坐标超出棋盘范围。")
            return
        if self.board.get_piece(row, col) is not None:
            print("该位置已有棋子，不能重复落子。")
            return
        notation = self._notation(row, col)
        self._place(row, col, self._color_for(self.current))
        self.last_move = {"row": row, "col": col, "previous": None,
                          "player": self.current, "notation": notation}
        self.record_move(notation)
        if self._check_win(row, col):
            self.finish(self.current, "五连获胜")
            return
        if self.board.is_full():
            self.finish(None, "棋盘已满")
            return
        if self._four_warning(row, col):
            print(f"警告：{self.current_player().name} 已形成四连，对手必须立即阻挡！")
        self.current = 3 - self.current

    def apply_notation(self, notation):
        position = self._parse_position(notation)
        if position is None or not self._is_valid_move(*position):
            return False
        row, col = position
        canonical = self._notation(row, col)
        self._place(row, col, self._color_for(self.current))
        self.last_move = {"row": row, "col": col, "previous": None,
                          "player": self.current, "notation": canonical}
        self.moves.append(canonical)
        self.current = 3 - self.current
        return True

    def undo(self):
        """Undo only the most recent move."""
        if self.last_move is None:
            print("只能撤销最后一步，当前没有可撤销的落子。")
            return
        last = self.last_move
        self.board.place_piece(last["row"], last["col"], None)
        self.moves.pop()
        self.current = last["player"]
        self.last_move = None
        self.flush()
        self._log("UNDO", f"撤销 {last['notation']}")
        print(f"已撤销 {last['notation']}。")

    # ----- rendering -------------------------------------------------------------------
    def prompt(self):
        stone = BLACK_STONE if self.current == 1 else WHITE_STONE
        return (f"[{self.current_player().name} 执{stone}] 请输入坐标(如 H8)，"
                f"或输入 undo悔棋 / forfeit认输 / quit保存退出: ")

    def render(self):
        style = self.config.get_board_style()
        header = (f"=== 五子棋 对局ID {self.game_id or '-'} ===\n"
                  f"● 黑方: {self.player1.name}   ○ 白方: {self.player2.name}   "
                  f"已走步数: {len(self.moves)}")
        return header + "\n" + self.board.render(style)
