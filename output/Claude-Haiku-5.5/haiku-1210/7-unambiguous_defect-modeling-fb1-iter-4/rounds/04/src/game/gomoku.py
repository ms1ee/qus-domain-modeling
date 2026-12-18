"""Gomoku (five-in-a-row) battle module on a 15x15 board."""

import re

from game.base import BaseGame

BOARD_SIZE = 15
WIN_LENGTH = 5
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
SYMBOLS = {BLACK: "●", WHITE: "○", None: "+"}
_PIECE_ALIASES = {
    "B": BLACK, "b": BLACK, "X": BLACK, "x": BLACK, "black": BLACK, "Black": BLACK,
    "BLACK": BLACK, 1: BLACK, "1": BLACK, "●": BLACK,
    "W": WHITE, "w": WHITE, "O": WHITE, "o": WHITE, "white": WHITE, "White": WHITE,
    "WHITE": WHITE, 2: WHITE, "2": WHITE, "○": WHITE,
}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
POSITION_RE = re.compile(r"\s*([A-Oa-o])\s*(\d{1,2})\s*")


def normalize_piece(piece):
    """Map accepted piece notations to internal codes 'B'/'W' (None clears)."""
    if piece is None:
        return None
    try:
        return _PIECE_ALIASES[piece]
    except (KeyError, TypeError):
        raise ValueError(f"unknown gomoku piece: {piece!r}")


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.columns

    def place_piece(self, row, col, piece):
        """Place a stone; the value is stored as given (None clears the cell)."""
        if not self.in_bounds(row, col):
            raise ValueError("position outside the board")
        if piece is not None:
            normalize_piece(piece)  # validate the notation
        self.grid[row][col] = piece

    def clear(self):
        self.grid = [[None] * self.columns for _ in range(self.rows)]

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        pad = "  " if style == "expanded" else " "
        show_labels = style != "compact"
        lines = []
        if show_labels:
            header = "".join(letter + pad for letter in COLUMN_LETTERS[:self.columns])
            lines.append("    " + header.rstrip())
        for r in range(self.rows):
            cells = "".join(
                SYMBOLS.get(normalize_piece(self.grid[r][c]) if self.grid[r][c] is not None else None, "+") + pad
                for c in range(self.columns)
            ).rstrip()
            label = f"{r + 1:>3} " if show_labels else ""
            lines.append(label + cells)
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    TITLE = "五子棋"
    MOVE_HINT = "落子坐标(如 H8)"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)

    # ----- board state -------------------------------------------------------
    def reset_board(self):
        self.board = GomokuBoard(BOARD_SIZE)

    @staticmethod
    def _color_for_index(index):
        return BLACK if index % 2 == 0 else WHITE

    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        match = POSITION_RE.fullmatch(text)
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
        return self.board.in_bounds(row, col) and self.board.grid[row][col] is None

    def _apply_token(self, token):
        pos = self._parse_position(token)
        if pos is None or not self._is_valid_move(pos[0], pos[1]):
            return False
        self.board.place_piece(pos[0], pos[1], self._color_for_index(len(self.moves)))
        return True

    # ----- DFS line analysis -------------------------------------------------
    def _same_color(self, a, b):
        if a is None or b is None:
            return False
        return normalize_piece(a) == normalize_piece(b)

    def _dfs_line(self, row, col, dr, dc, color, visited):
        """Depth-first search over same-colour stones connected along one direction."""
        visited.add((row, col))
        for step in (1, -1):
            nr, nc = row + dr * step, col + dc * step
            if (self.board.in_bounds(nr, nc) and (nr, nc) not in visited
                    and self._same_color(self.board.grid[nr][nc], color)):
                self._dfs_line(nr, nc, dr, dc, color, visited)
        return visited

    def _check_win(self, row, col):
        color = self.board.grid[row][col]
        if color is None:
            return False
        for dr, dc in DIRECTIONS:
            if len(self._dfs_line(row, col, dr, dc, color, set())) >= WIN_LENGTH:
                return True
        return False

    def _threat_status(self, row, col):
        """Return (longest line length through the stone, number of open ends)."""
        color = self.board.grid[row][col]
        best_len, best_open = 0, 0
        for dr, dc in DIRECTIONS:
            line = self._dfs_line(row, col, dr, dc, color, set())
            open_ends = set()
            for r, c in line:
                for nr, nc in ((r + dr, c + dc), (r - dr, c - dc)):
                    if self.board.in_bounds(nr, nc) and self.board.grid[nr][nc] is None:
                        open_ends.add((nr, nc))
            length = len(line)
            if length > best_len or (length == best_len and len(open_ends) > best_open):
                best_len, best_open = length, len(open_ends)
        return best_len, best_open

    def _warn_threats(self, row, col):
        length, opens = self._threat_status(row, col)
        if length >= 4 and opens >= 2:
            print("注意：形成活四，对方难以同时防守！")
        elif length >= 4 and opens == 1:
            print("提示：形成冲四威胁，请注意防守。")
        elif length == 3 and opens == 2:
            print("提示：形成活三威胁。")

    # ----- display -----------------------------------------------------------
    def _show(self):
        print(f"\n== {self.TITLE}  第 {len(self.moves)} 手 ==")
        print(self.board.render(self.display_style()))
        if self.moves:
            print(f"上一手: {self.moves[-1]}")

    # ----- main loop ---------------------------------------------------------
    def run(self):
        if self.game_id is None:
            self.start_new()
        self._show()
        while not self.finished:
            mover = self.current_player()
            color = self._color_for_index(len(self.moves))
            color_name = "黑" if color == BLACK else "白"
            raw = self._read(f"[{mover.name} · {color_name}{SYMBOLS[color]}] 请输入{self.MOVE_HINT} > ")
            if raw is None:
                self._suspend()
                return
            text = raw.strip()
            if not text:
                continue
            command = self._match_command(text)
            if command == "exit":
                self._suspend()
                return
            if command == "abandon":
                self._abandon()
                return
            if command == "help":
                self._show_help()
                continue
            if command == "undo":
                self.undo_last_move()
                self._show()
                continue
            if command == "forfeit":
                self._finish_game(self.opponent_of(mover), "认输")
                break
            if command == "tip":
                print("五子棋暂不提供提示功能。")
                continue
            pos = self._parse_position(text)
            if pos is None:
                print("坐标格式错误，请输入类似 H8 的坐标（列 A-O，行 1-15）。")
                continue
            row, col = pos
            if not self._is_valid_move(row, col):
                print("该位置已有棋子，请重新选择。")
                continue
            token = self._format_position(row, col)
            self._apply_token(token)
            self._record_move(token)
            self._show()
            self._warn_threats(row, col)
            if self._check_win(row, col):
                self._finish_game(mover, "五子连珠")
                break
            if self.board.is_full():
                self._finish_game(None, "棋盘已满")
                break
