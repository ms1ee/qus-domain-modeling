"""Gomoku (five-in-a-row) battle module on a 15x15 board."""

from game.base import BaseGame

BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
EMPTY_SYMBOL = "+"
SYMBOLS = {"B": "●", "W": "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        """Place 'B' / 'W' at (row, col); None clears the cell."""
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    FIRST_SIDE = "B"
    SECOND_SIDE = "W"
    SIDE_LABELS = {"B": "黑", "W": "白"}
    EXAMPLE_MOVE = "H8"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)

    # ----- coordinates -----
    def _parse_position(self, text):
        """Parse 'A10' style coordinates into 0-based (row, col); None if invalid."""
        if not isinstance(text, str):
            return None
        token = text.strip().upper()
        if len(token) < 2 or len(token) > 3:
            return None
        letter = token[0]
        if letter not in COLUMN_LETTERS:
            return None
        digits = token[1:]
        if not digits.isdigit():
            return None
        number = int(digits)
        if not 1 <= number <= BOARD_SIZE:
            return None
        return number - 1, COLUMN_LETTERS.index(letter)

    def _inside(self, row, col):
        return 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE

    def _is_valid_move(self, row, col):
        if not self._inside(row, col):
            return False
        return self.board.get_piece(row, col) is None

    # ----- victory detection (DFS) -----
    def _dfs_count(self, row, col, dr, dc, piece, limit):
        """Depth-first walk counting consecutive same-colour stones in one direction."""
        nr, nc = row + dr, col + dc
        if limit <= 0 or not self._inside(nr, nc) or self.board.get_piece(nr, nc) != piece:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, piece, limit - 1)

    def _line_length(self, row, col):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return 0
        best = 0
        for dr, dc in DIRECTIONS:
            total = (1 + self._dfs_count(row, col, dr, dc, piece, 4)
                     + self._dfs_count(row, col, -dr, -dc, piece, 4))
            best = max(best, total)
        return best

    def _check_win(self, row, col):
        """True if the piece at (row, col) forms five or more in a row."""
        return self._line_length(row, col) >= 5

    def _check_four_warning(self, row, col):
        """Pre-check: four-in-a-row threat that must be blocked."""
        return self._line_length(row, col) == 4

    # ----- move handling -----
    def _try_move(self, text):
        position = self._parse_position(text)
        if position is None:
            return False, "坐标格式错误，请输入列字母加行号，例如 H8（列 A-O，行 1-15）。"
        row, col = position
        if not self._inside(row, col):
            return False, "坐标超出棋盘范围。"
        if not self._is_valid_move(row, col):
            return False, "该位置已有棋子。"
        side = self.side_to_move()
        self.board.place_piece(row, col, side)
        token = f"{COLUMN_LETTERS[col]}{row + 1}"
        self.history.append({"row": row, "col": col, "side": side, "token": token})
        return True, ""

    def _revert_last(self, move):
        self.board.place_piece(move["row"], move["col"], None)

    def _check_end(self):
        move = self.history[-1]
        row, col = move["row"], move["col"]
        mover = self.player_for_side(move["side"])
        if self._check_win(row, col):
            self._declare_result(mover, "finished")
            print(f"恭喜 {mover.name} 五连获胜！")
        elif self.board.is_full():
            self._declare_result(None, "finished")
            print("棋盘已满，和棋。")
        elif self._check_four_warning(row, col):
            print(f"警告：{mover.name} 形成四连，对方必须立即防守！")

    def render(self):
        style = self.config.get_display_style()
        width = self.CELL_WIDTHS.get(style, 2)
        print(f"五子棋  黑(●) {self.player1.name}  vs  白(○) {self.player2.name}  显示风格:{style}")
        header = "   " + "".join(letter.ljust(width) for letter in COLUMN_LETTERS)
        print(header.rstrip())
        for row in range(BOARD_SIZE):
            cells = []
            for col in range(BOARD_SIZE):
                piece = self.board.get_piece(row, col)
                symbol = SYMBOLS[piece] if piece else EMPTY_SYMBOL
                cells.append(symbol.ljust(width))
            print(f"{row + 1:>2} " + "".join(cells).rstrip())
        if self.history:
            last = self.history[-1]
            print(f"上一步: {last['token']} ({self.player_for_side(last['side']).name})")
