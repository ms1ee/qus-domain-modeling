"""Gomoku (five-in-a-row) battle module."""
import re

from game.base import BaseGame

BOARD_SIZE = 15
EMPTY = 0
BLACK = 1
WHITE = 2
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
PIECE_SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
POSITION_PATTERN = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece if piece else EMPTY

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell != EMPTY for line in self.grid for cell in line)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self.turn = BLACK
        self.history = []  # stack of (row, col, piece)

    def current_player(self):
        return self.player1 if self.turn == BLACK else self.player2

    def _help_text(self):
        return (
            "命令：列字母+行号落子（如 H8）| undo/悔棋 | forfeit/认输 | "
            "log/日志 | exit/退出（暂存并返回菜单） | help/帮助"
        )

    # ---- position helpers
    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) == EMPTY

    def _parse_position(self, text):
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not 0 <= row < BOARD_SIZE:
            return None
        return row, col

    # ---- DFS-based line analysis
    def _dfs_count(self, row, col, d_row, d_col, color):
        next_row, next_col = row + d_row, col + d_col
        if not self.board.in_bounds(next_row, next_col):
            return 0
        if self.board.get_piece(next_row, next_col) != color:
            return 0
        return 1 + self._dfs_count(next_row, next_col, d_row, d_col, color)

    def _dfs_end(self, row, col, d_row, d_col, color):
        next_row, next_col = row + d_row, col + d_col
        if not self.board.in_bounds(next_row, next_col):
            return row, col
        if self.board.get_piece(next_row, next_col) != color:
            return row, col
        return self._dfs_end(next_row, next_col, d_row, d_col, color)

    def _line_length(self, row, col, d_row, d_col):
        color = self.board.get_piece(row, col)
        if color == EMPTY:
            return 0
        return (
            1
            + self._dfs_count(row, col, d_row, d_col, color)
            + self._dfs_count(row, col, -d_row, -d_col, color)
        )

    def _open_ends(self, row, col, d_row, d_col):
        color = self.board.get_piece(row, col)
        open_count = 0
        for sign in (1, -1):
            end_row, end_col = self._dfs_end(row, col, sign * d_row, sign * d_col, color)
            beyond_row, beyond_col = end_row + sign * d_row, end_col + sign * d_col
            if (
                self.board.in_bounds(beyond_row, beyond_col)
                and self.board.get_piece(beyond_row, beyond_col) == EMPTY
            ):
                open_count += 1
        return open_count

    def _check_win(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        if self.board.get_piece(row, col) == EMPTY:
            return False
        return any(self._line_length(row, col, dr, dc) >= 5 for dr, dc in DIRECTIONS)

    def _print_threats(self, mover, row, col):
        strongest = 0
        open_three = False
        for d_row, d_col in DIRECTIONS:
            length = self._line_length(row, col, d_row, d_col)
            strongest = max(strongest, length)
            if length == 3 and self._open_ends(row, col, d_row, d_col) == 2:
                open_three = True
        if strongest >= 4:
            print("警告：%s 形成四连，对手下一手必须防守！" % mover.name)
        elif open_three:
            print("提示：%s 形成活三，请注意防守。" % mover.name)

    # ---- hooks
    def _parse(self, text):
        position = self._parse_position(text)
        if position is None:
            return None, "格式应为列字母加行号，如 H8（列 A-O，行 1-15）"
        return position, ""

    def _validate(self, token):
        row, col = token
        if not self._is_valid_move(row, col):
            return False, "该位置已有棋子或超出棋盘"
        return True, ""

    def _apply(self, token):
        row, col = token
        piece = self.turn
        self.board.place_piece(row, col, piece)
        self.history.append((row, col, piece))
        self.turn = WHITE if piece == BLACK else BLACK
        return "%s%d" % (COLUMN_LETTERS[col], row + 1)

    def _undo(self):
        if not self.history:
            return False
        row, col, piece = self.history.pop()
        self.board.place_piece(row, col, None)
        self.turn = piece
        return True

    def _after_move(self, mover, token):
        row, col = token
        if self._check_win(row, col):
            self._finish(mover, "形成五连")
            return
        if self.board.is_full():
            self._finish(None, "棋盘已满")
            return
        self._print_threats(mover, row, col)

    # ---- rendering
    def render_board(self, style="standard"):
        size = BOARD_SIZE
        grid = self.board.grid
        if style == "compact":
            return "\n".join(
                " ".join(PIECE_SYMBOLS[grid[r][c]] for c in range(size)) for r in range(size)
            )
        if style == "expanded":
            header = "    " + "".join("%3s" % letter for letter in COLUMN_LETTERS)
            lines = [header]
            for r in range(size):
                cells = "".join("%3s" % PIECE_SYMBOLS[grid[r][c]] for c in range(size))
                lines.append("%3d %s" % (r + 1, cells))
            lines.append(header)
            return "\n".join(lines)
        header = "   " + " ".join(COLUMN_LETTERS)
        lines = [header]
        for r in range(size):
            row_text = " ".join(PIECE_SYMBOLS[grid[r][c]] for c in range(size))
            lines.append("%2d %s" % (r + 1, row_text))
        return "\n".join(lines)

    def _render(self):
        player = self.current_player()
        color_name = "黑●" if self.turn == BLACK else "白○"
        print("第 %d 手 | 轮到：%s（%s）" % (len(self.moves) + 1, player.name, color_name))
        print(self.render_board(self.config.get_board_style()))
