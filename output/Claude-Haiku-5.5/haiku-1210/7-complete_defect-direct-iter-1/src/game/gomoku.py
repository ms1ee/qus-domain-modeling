"""Gomoku (five-in-a-row) battle module."""
import re

from game.base import BaseGame

BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
PIECE_SYMBOLS = {"B": "●", "W": "○"}
CELL_WIDTH = {"compact": 2, "standard": 3, "expanded": 4}
_POSITION_RE = re.compile(r"\s*([A-Oa-o])\s*(\d{1,2})\s*")


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place piece ('B', 'W') or clear the cell with None. Returns success flag."""
        if not self.in_bounds(row, col):
            return False
        self.grid[row][col] = piece
        return True

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"
    INPUT_HINT = "例如 H8"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)

    # ----- board hooks -----
    def _create_board(self):
        return GomokuBoard(BOARD_SIZE)

    def _side_text(self, index):
        return "黑方(●)" if index == 0 else "白方(○)"

    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        match = _POSITION_RE.fullmatch(text)
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return row, col

    def _parse_move(self, text):
        return self._parse_position(text)

    def _parse_token(self, token):
        return self._parse_position(token)

    def _token(self, move):
        row, col = move
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    def _is_valid_move_obj(self, move):
        return self._is_valid_move(move[0], move[1])

    def _invalid_message(self, move):
        return "该位置超出棋盘或已有棋子，请重新选择。"

    def _apply(self, move):
        row, col = move
        self.board.place_piece(row, col, "B" if self.current == 0 else "W")
        return None

    def _revert(self, move, undo_info):
        row, col = move
        self.board.place_piece(row, col, None)

    def _dfs_line(self, row, col, dr, dc, color, visited):
        """Depth-first search counting connected same-colour stones along one axis."""
        visited.add((row, col))
        total = 1
        for step in (1, -1):
            nr, nc = row + dr * step, col + dc * step
            if (self.board.in_bounds(nr, nc)
                    and (nr, nc) not in visited
                    and self.board.grid[nr][nc] == color):
                total += self._dfs_line(nr, nc, dr, dc, color, visited)
        return total

    def _is_open_line(self, row, col, dr, dc, color):
        """True if both ends of the connected line are empty cells."""
        ends = []
        for step in (1, -1):
            r, c = row, col
            while (self.board.in_bounds(r + dr * step, c + dc * step)
                   and self.board.grid[r + dr * step][c + dc * step] == color):
                r += dr * step
                c += dc * step
            nr, nc = r + dr * step, c + dc * step
            ends.append(self.board.in_bounds(nr, nc) and self.board.grid[nr][nc] is None)
        return all(ends)

    def _check_win(self, row, col):
        color = self.board.get_piece(row, col)
        if color is None:
            return False
        for dr, dc in DIRECTIONS:
            if self._dfs_line(row, col, dr, dc, color, set()) >= 5:
                return True
        return False

    def _threat_message(self, row, col):
        color = self.board.get_piece(row, col)
        warnings = []
        for dr, dc in DIRECTIONS:
            count = self._dfs_line(row, col, dr, dc, color, set())
            if count >= 4:
                warnings.append("四连威胁，请注意防守！")
                break
            if count == 3 and self._is_open_line(row, col, dr, dc, color):
                warnings.append("活三提示，请注意对方防守！")
                break
        return " ".join(warnings)

    def _check_end(self, move, mover):
        row, col = move
        if self._check_win(row, col):
            return mover, "五连获胜"
        if self.board.is_full():
            return None, "棋盘已满，平局"
        return None

    def _extra_message(self, move):
        row, col = move
        text = self._threat_message(row, col)
        return text

    # ----- rendering -----
    def render(self):
        style = self._style()
        width = CELL_WIDTH.get(style, 3)
        lines = ["   " + "".join(COLUMN_LETTERS[c].center(width) for c in range(BOARD_SIZE))]
        for r in range(BOARD_SIZE):
            cells = []
            for c in range(BOARD_SIZE):
                piece = self.board.grid[r][c]
                symbol = PIECE_SYMBOLS.get(piece, "+")
                cells.append(symbol.center(width))
            lines.append(f"{r + 1:>2} " + "".join(cells))
            if style == "expanded":
                lines.append("")
        return "\n".join(lines)
