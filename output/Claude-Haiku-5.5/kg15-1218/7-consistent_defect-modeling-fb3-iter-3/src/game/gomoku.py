"""Gomoku (five-in-a-row) battle module on a 15x15 board."""
import re

from game.base import BaseGame
from utils.config import DISPLAY_SEPARATORS

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○"}
EMPTY_SYMBOL = "+"
_PIECE_ALIASES = {"B": BLACK, "W": WHITE, "●": BLACK, "○": WHITE}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
_COORD_RE = re.compile(r"^\s*([A-Oa-o])\s*(\d{1,2})\s*$")
HELP_TEXT = (
    "坐标格式：列字母 A-O + 行号 1-15，例如 H8。\n"
    "命令：u=悔棋(仅可撤销上一步)  f=认输  s=保存并退出  h=帮助"
)


def parse_gomoku_coordinate(text):
    """Parse a coordinate such as 'A10' into a 0-based (row, col), or None if invalid."""
    if not isinstance(text, str):
        return None
    match = _COORD_RE.match(text)
    if not match:
        return None
    col = ord(match.group(1).upper()) - ord("A")
    row = int(match.group(2)) - 1
    if 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE:
        return row, col
    return None


def coordinate_to_text(row, col):
    return f"{chr(ord('A') + col)}{row + 1}"


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece (replacing any existing one). piece None clears the cell.

        Accepts 'B'/'W' or '●'/'○'. Returns the previous content of the cell.
        """
        if piece is None:
            value = None
        else:
            value = _PIECE_ALIASES.get(piece)
            if value is None:
                raise ValueError(f"unknown gomoku piece: {piece!r}")
        previous = self.grid[row][col]
        self.grid[row][col] = value
        return previous

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        separator = DISPLAY_SEPARATORS.get(style, " ")
        letters = separator.join(chr(ord("A") + c) for c in range(self.size))
        lines = ["   " + letters]
        for r in range(self.size):
            cells = separator.join(
                PIECE_SYMBOLS.get(self.grid[r][c], EMPTY_SYMBOL) for c in range(self.size)
            )
            lines.append(f"{r + 1:>2} " + cells)
            if style == "expanded" and r < self.size - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)
        self.moves = []
        self.can_undo = False

    # ---------------- turn helpers ----------------
    def move_count(self):
        return len(self.moves)

    def current_color(self):
        return BLACK if len(self.moves) % 2 == 0 else WHITE

    def current_player(self):
        return self.player1 if self.current_color() == BLACK else self.player2

    # ---------------- coordinate and validity ----------------
    def _parse_position(self, text):
        return parse_gomoku_coordinate(text)

    def _is_valid_move(self, row, col):
        """In bounds, game still running, and the cell does not already hold the
        current player's own piece (a repeated move). Opponent pieces may be replaced."""
        if self.finished or not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) != self.current_color()

    def place_move(self, row, col):
        if not self._is_valid_move(row, col):
            return False
        color = self.current_color()
        previous = self.board.place_piece(row, col, color)
        self.moves.append({"row": row, "col": col, "color": color, "previous": previous})
        self.can_undo = True
        self.log_operation("MOVE", f"{color} 落子 {coordinate_to_text(row, col)}")
        return True

    def undo_last_move(self):
        """Undo only the most recent move (one level)."""
        if not self.moves or not self.can_undo:
            return False
        last = self.moves.pop()
        self.board.place_piece(last["row"], last["col"], last["previous"])
        self.can_undo = False
        self.log_operation(
            "UNDO", f"撤销 {coordinate_to_text(last['row'], last['col'])}")
        return True

    # ---------------- DFS win detection ----------------
    def _count_direction(self, row, col, dr, dc, color):
        """Depth-first walk from (row, col) in one direction over pieces of `color`."""
        count = 0
        stack = [(row + dr, col + dc)]
        visited = set()
        while stack:
            r, c = stack.pop()
            if (r, c) in visited or not self.board.in_bounds(r, c):
                continue
            visited.add((r, c))
            if self.board.get_piece(r, c) != color:
                continue
            count += 1
            stack.append((r + dr, c + dc))
        return count

    def _line_length(self, row, col):
        color = self.board.get_piece(row, col)
        if color is None:
            return 0
        best = 0
        for dr, dc in DIRECTIONS:
            length = (1 + self._count_direction(row, col, dr, dc, color)
                      + self._count_direction(row, col, -dr, -dc, color))
            best = max(best, length)
        return best

    def _check_win(self, row, col):
        """True when the piece at (row, col) completes five in a row."""
        return self._line_length(row, col) >= 5

    def _check_four_warning(self, row, col):
        """Pre-check: four in a line means one move away from victory."""
        return self._line_length(row, col) == 4

    # ---------------- persistence hooks ----------------
    def move_tokens(self):
        return [coordinate_to_text(m["row"], m["col"]) for m in self.moves]

    def _serialize_moves(self):
        return [[m["row"], m["col"], m["color"]] for m in self.moves]

    def _restore_state(self, state):
        self.board = GomokuBoard(BOARD_SIZE)
        self.moves = []
        for row, col, color in state.get("moves", []):
            previous = self.board.place_piece(row, col, color)
            self.moves.append({"row": row, "col": col, "color": color, "previous": previous})
        self.can_undo = bool(self.moves)

    def render_board(self, style):
        return self.board.render(style)

    # ---------------- interactive loop ----------------
    def play(self):
        if self.game_id is None:
            self.start()
        if self.finished:
            return "finished"
        print(HELP_TEXT)
        while True:
            self.show_board()
            mover = self.current_player()
            mark = PIECE_SYMBOLS[self.current_color()]
            raw = input(f"[{mover.name}]({mark}) 请输入落子坐标: ").strip()
            if not raw:
                continue
            command = raw.lower()
            if command == "h":
                print(HELP_TEXT)
                continue
            if command == "s":
                self.suspend()
                print("对局已保存，可通过『继续对局』恢复。")
                return "suspended"
            if command == "f":
                self.forfeit()
                print(f"{mover.name} 认输。")
                return "finished"
            if command == "u":
                if self.undo_last_move():
                    print("已悔棋。")
                else:
                    print("当前无法悔棋（只能撤销上一步，且需在落子之后）。")
                continue
            pos = self._parse_position(raw)
            if pos is None:
                print("坐标格式错误，请输入列字母加行号，例如 H8。")
                continue
            row, col = pos
            if not self._is_valid_move(row, col):
                print("落子无效：该位置已有己方棋子（重复落子）。")
                continue
            self.place_move(row, col)
            if self._check_win(row, col):
                self.show_board()
                print(f"{mover.name} 五子连珠，获得胜利！")
                self.finish(mover)
                return "finished"
            if self._check_four_warning(row, col):
                print(f"警告：{mover.name} 已形成四子连线，对手需立即防守！")
            if self.board.is_full():
                print("棋盘已满，本局和棋。")
                self.finish(None)
                return "finished"
            self._cache_if_needed()
