"""Gomoku (five-in-a-row) battle module."""
import re

from game.base_game import BaseGame

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
BLACK_SYMBOL = "●"
WHITE_SYMBOL = "○"
EMPTY_SYMBOL = "+"
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
CELL_WIDTH = {"compact": 2, "standard": 3, "expanded": 4}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
_EMPTY_VALUES = (0, "", ".", "+", "-", " ", "·", False)
_POSITION_RE = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")


def normalize_piece(piece):
    """Maps accepted piece representations to 'B' (black), 'W' (white) or None (empty)."""
    if piece is None:
        return None
    if piece in _EMPTY_VALUES:
        return None
    if piece in (BLACK, "b", "X", "x", BLACK_SYMBOL, 1, "black"):
        return BLACK
    if piece in (WHITE, "w", "O", "o", WHITE_SYMBOL, 2, "white"):
        return WHITE
    raise ValueError(f"无效的棋子: {piece!r}")


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        """Returns the stored piece (None if empty)."""
        return self.grid[row][col]

    def color_at(self, row, col):
        """Returns the normalized colour ('B', 'W' or None) at a cell."""
        return normalize_piece(self.grid[row][col])

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError(f"坐标越界: ({row}, {col})")
        normalized = normalize_piece(piece)
        self.grid[row][col] = None if normalized is None else piece

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        width = CELL_WIDTH.get(style, CELL_WIDTH["standard"])
        lines = ["    " + "".join(COLUMN_LETTERS[c].center(width) for c in range(self.size))]
        for r in range(self.size):
            cells = []
            for c in range(self.size):
                color = self.color_at(r, c)
                if color == BLACK:
                    symbol = BLACK_SYMBOL
                elif color == WHITE:
                    symbol = WHITE_SYMBOL
                else:
                    symbol = EMPTY_SYMBOL
                cells.append(symbol.center(width))
            lines.append(f"{r + 1:>3} " + "".join(cells))
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)

    def _create_board(self):
        return GomokuBoard(BOARD_SIZE)

    # ----- coordinates and validation -----
    @staticmethod
    def _label(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _parse_position(self, text):
        """Parses coordinates such as 'A10' into 0-based (row, col); returns None if invalid."""
        if not isinstance(text, str):
            return None
        match = _POSITION_RE.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    def _color_for_index(self, index):
        return BLACK if index == 0 else WHITE

    # ----- DFS line analysis -----
    def _dfs_count(self, row, col, dr, dc, color):
        """Depth-first walk counting consecutive same-colour stones in one direction."""
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.color_at(nr, nc) != color:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, color)

    def _scan_line(self, row, col, dr, dc):
        """Returns (line_length, open_end_a, open_end_b) through (row, col) along (dr, dc)."""
        color = self.board.color_at(row, col)
        back = self._dfs_count(row, col, -dr, -dc, color)
        fwd = self._dfs_count(row, col, dr, dc, color)
        length = 1 + back + fwd

        def is_open(r, c):
            return self.board.in_bounds(r, c) and self.board.get_piece(r, c) is None

        open_a = is_open(row + dr * (fwd + 1), col + dc * (fwd + 1))
        open_b = is_open(row - dr * (back + 1), col - dc * (back + 1))
        return length, open_a, open_b

    def _check_win(self, row, col):
        if self.board.color_at(row, col) is None:
            return False
        return any(self._scan_line(row, col, dr, dc)[0] >= WIN_LENGTH for dr, dc in DIRECTIONS)

    def _threat_warnings(self, row, col):
        messages = []
        for dr, dc in DIRECTIONS:
            length, open_a, open_b = self._scan_line(row, col, dr, dc)
            if length >= WIN_LENGTH:
                continue
            if length == 4 and (open_a or open_b):
                text = "警告：出现四连，对手必须立即防守。"
            elif length == 3 and open_a and open_b:
                text = "预警：出现活三，注意防守。"
            else:
                continue
            if text not in messages:
                messages.append(text)
        return messages

    # ----- moves -----
    def _try_move(self, text):
        if self.finished:
            return False, "对局已经结束。"
        pos = self._parse_position(text)
        if pos is None:
            return False, "坐标格式错误，请输入类似 A10 的坐标（列 A-O，行 1-15）。"
        row, col = pos
        if self.board.get_piece(row, col) is not None:
            return False, "该位置已有棋子，不能重复落子。"
        if not self._is_valid_move(row, col):
            return False, "该位置不可落子。"
        color = self._color_for_index(self.current_index)
        self.board.place_piece(row, col, color)
        label = self._label(row, col)
        mover = self.current_player

        if self._check_win(row, col):
            self.finished = True
            self.winner = mover
            self._commit_move(label, (row, col))
            return True, f"{label} 落子，五连珠！{mover.name} 获胜。"
        if self.board.is_full():
            self.finished = True
            self.draw = True
            self._commit_move(label, (row, col))
            return True, "棋盘已满，和棋。"

        self._commit_move(label, (row, col))
        msg = f"{label} 落子成功。"
        warnings = self._threat_warnings(row, col)
        if warnings:
            msg += " " + " ".join(warnings)
        return True, msg

    def _revert_move(self, info):
        row, col = info
        self.board.place_piece(row, col, None)

    # ----- display -----
    def turn_label(self):
        return "执黑●" if self.current_index == 0 else "执白○"

    def render(self):
        print()
        print(f"=== 五子棋  {self.player1.name}(●黑) vs {self.player2.name}(○白) ===")
        print(self.board.render(self._board_style()))
        if self.moves:
            print(f"上一手: {self.moves[-1]}")

    def help_text(self):
        return ("输入坐标落子（如 H8，列 A-O，行 1-15）；u 撤销最后一步；"
                "f 认输；q 保存并返回主菜单。")

    def tip_text(self):
        return "五子棋暂不提供提示。"
