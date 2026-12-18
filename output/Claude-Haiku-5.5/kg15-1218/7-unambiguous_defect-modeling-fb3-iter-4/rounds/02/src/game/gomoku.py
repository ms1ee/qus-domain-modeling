"""Gomoku (five-in-a-row) battle module."""
import re

from game.base import BaseGame

BOARD_SIZE = 15
WIN_LENGTH = 5
BLACK = "B"
WHITE = "W"
EMPTY_SYMBOL = "+"
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○"}
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
CELL_SPACING = {"compact": 1, "standard": 2, "expanded": 3}
POSITION_PATTERN = re.compile(r"^([A-Oa-o])(\d{1,2})$")


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        """Place a piece; piece None clears the cell."""
        self.grid[row][col] = piece

    def is_inside(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        spacing = " " * CELL_SPACING.get(style, 2)
        lines = ["   " + spacing.join(COLUMN_LETTERS[:self.size])]
        for r in range(self.size):
            cells = [PIECE_SYMBOLS.get(cell, EMPTY_SYMBOL) for cell in self.grid[r]]
            lines.append(f"{r + 1:>2} " + spacing.join(cells))
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()

    def render(self):
        return self.board.render(self._display_style())

    def _side_piece(self):
        return BLACK if self.current_side == 0 else WHITE

    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into a 0-based (row, col), or None."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if match is None:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not 0 <= row < BOARD_SIZE:
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self.board.is_inside(row, col) and self.board.grid[row][col] is None

    def _count_direction(self, row, col, dr, dc, piece, depth=0):
        """DFS along one direction counting consecutive stones of the same piece."""
        nr, nc = row + dr, col + dc
        if depth >= WIN_LENGTH or not self.board.is_inside(nr, nc):
            return 0
        if self.board.grid[nr][nc] != piece:
            return 0
        return 1 + self._count_direction(nr, nc, dr, dc, piece, depth + 1)

    def _max_line(self, row, col):
        piece = self.board.grid[row][col]
        if piece is None:
            return 0
        best = 0
        for dr, dc in DIRECTIONS:
            length = (1 + self._count_direction(row, col, dr, dc, piece)
                      + self._count_direction(row, col, -dr, -dc, piece))
            best = max(best, length)
        return best

    def _check_win(self, row, col):
        """True when the piece at (row, col) completes a line of WIN_LENGTH or more."""
        return self._max_line(row, col) >= WIN_LENGTH

    def _check_threat(self, row, col):
        """Pre-check threatening lines: a four-in-a-row warns the next player."""
        if self._max_line(row, col) == WIN_LENGTH - 1:
            self.message = "警告：对方形成四连威胁，请立即防守！"

    def _do_move(self, row, col):
        self.board.place_piece(row, col, self._side_piece())
        self.move_notations.append(f"{COLUMN_LETTERS[col]}{row + 1}")
        self.last_move = (row, col)
        self.current_side = 1 - self.current_side

    def _revert_last_move(self):
        row, col = self.last_move
        self.board.place_piece(row, col, None)
        self.current_side = 1 - self.current_side
        return self.move_notations.pop()

    def replay_moves(self, notations):
        for text in notations:
            position = self._parse_position(text)
            if position is None or not self._is_valid_move(*position):
                raise ValueError(f"无效的历史走法: {text}")
            self._do_move(*position)

    def run(self):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start()
        while not self.finished:
            print(self.render())
            if self.message:
                print(self.message)
                self.message = ""
            player = self.current_player()
            symbol = PIECE_SYMBOLS[self._side_piece()]
            try:
                text = input(f"[{player.name} 执 {symbol}] 落子坐标(如A10) / u悔棋 / q认输 / s暂停: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                self.suspend()
                return "suspended"
            command = text.lower()
            if command == "s":
                self.suspend()
                return "suspended"
            if command == "q":
                self.forfeit()
                continue
            if command == "u":
                self.undo()
                continue
            position = self._parse_position(text)
            if position is None:
                self.message = "坐标格式错误，请输入如 A10 的坐标（列A-O，行1-15）。"
                continue
            row, col = position
            if not self._is_valid_move(row, col):
                self.message = "该位置不可落子（超出棋盘或已有棋子）。"
                continue
            self._do_move(row, col)
            self.cache.record_move(self.move_notations)
            if self._check_win(row, col):
                self.finish(player, "five_in_a_row")
            elif self.board.is_full():
                self.finish(None, "board_full")
            else:
                self._check_threat(row, col)
        print(self.render())
        print(self.result_text())
        return "finished"
