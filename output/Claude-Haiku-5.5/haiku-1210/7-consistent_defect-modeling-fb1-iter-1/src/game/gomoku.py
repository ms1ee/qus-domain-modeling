"""Gomoku (five-in-a-row) battle module on a 15x15 board."""
import re

from game.base import BaseGame

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
EMPTY_SYMBOL = "+"
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○"}
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SPACING = {"compact": " ", "standard": "  ", "expanded": "   "}
_POSITION_RE = re.compile(r"([A-Oa-o])\s*(\d{1,2})")


class GomokuBoard:
    """15x15 grid. grid[row][col] holds 'B', 'W' or None.

    Coordinates are 0-based: row 0 corresponds to label 1 (bottom line),
    row 14 to label 15 (top line); col 0 is column 'A'.
    """

    def __init__(self, size=BOARD_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None for _ in range(size)] for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def in_bounds(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.columns

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)
        self.last_move = None
        self.undo_available = False
        self.warning = ""

    # ------------------------------------------------------------ coordinates
    @staticmethod
    def _color_for_side(side):
        return BLACK if side == 0 else WHITE

    def _parse_position(self, text):
        """Parse 'A10' style coordinates to a 0-based (row, col), or None."""
        if not isinstance(text, str):
            return None
        match = _POSITION_RE.fullmatch(text.strip())
        if not match:
            return None
        label = int(match.group(2))
        if not 1 <= label <= BOARD_SIZE:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = label - 1
        return (row, col)

    def _is_valid_move(self, row, col):
        """Coordinate validity: inside the board and not already occupied (non-repeated move)."""
        if not self.board.in_bounds(row, col):
            return False
        return self.board.grid[row][col] is None

    def _is_placeable(self, row, col):
        """Placement rule used during play: empty cells, or a cell holding the opponent's
        piece (which is replaced). Placing on one's own piece is not allowed."""
        if not self.board.in_bounds(row, col):
            return False
        return self.board.grid[row][col] != self._color_for_side(self.current_side)

    # ---------------------------------------------------- win determination
    def _dfs_line(self, row, col, dr, dc, color, visited):
        """Depth-first walk along one direction counting connected stones of one color."""
        if not self.board.in_bounds(row, col) or (row, col) in visited:
            return 0
        if self.board.grid[row][col] != color:
            return 0
        visited.add((row, col))
        return 1 + self._dfs_line(row + dr, col + dc, dr, dc, color, visited)

    def _line_length(self, row, col, dr, dc):
        color = self.board.grid[row][col]
        if color is None:
            return 0
        visited = {(row, col)}
        forward = self._dfs_line(row + dr, col + dc, dr, dc, color, visited)
        backward = self._dfs_line(row - dr, col - dc, -dr, -dc, color, visited)
        return 1 + forward + backward

    def _line_beyond(self, row, col, dr, dc, color):
        """Return the first cell past the run of `color` stones starting at (row, col)."""
        r, c = row, col
        while self.board.in_bounds(r + dr, c + dc) and self.board.grid[r + dr][c + dc] == color:
            r += dr
            c += dc
        return r + dr, c + dc

    def _check_win(self, row, col):
        """True if the piece at (row, col) completes five or more in a row."""
        if self.board.grid[row][col] is None:
            return False
        return any(self._line_length(row, col, dr, dc) >= 5 for dr, dc in DIRECTIONS)

    def _has_open_four(self, row, col):
        """Pre-check: a four-in-a-row with at least one open end (five is threatened)."""
        color = self.board.grid[row][col]
        if color is None:
            return False
        for dr, dc in DIRECTIONS:
            if self._line_length(row, col, dr, dc) != 4:
                continue
            for sr, sc in ((dr, dc), (-dr, -dc)):
                r, c = self._line_beyond(row, col, sr, sc, color)
                if self.board.in_bounds(r, c) and self.board.grid[r][c] is None:
                    return True
        return False

    # ------------------------------------------------------------- move flow
    def _parse_move(self, text):
        position = self._parse_position(text)
        if position is None:
            return None
        row, col = position
        return "%s%d" % (COLUMN_LETTERS[col], row + 1)

    def _apply_token(self, token):
        position = self._parse_position(token)
        if position is None:
            return "坐标格式错误，请输入类似 H8 的坐标。"
        row, col = position
        if not self._is_placeable(row, col):
            return "该位置无法落子（超出棋盘或已是己方棋子）。"
        side = self.current_side
        previous = self.board.grid[row][col]
        self.board.place_piece(row, col, self._color_for_side(side))
        self.last_move = {"row": row, "col": col, "previous": previous,
                          "side": side, "token": token}
        self.undo_available = True
        self.warning = ""
        return None

    def _after_move(self, token):
        move = self.last_move
        row, col, side = move["row"], move["col"], move["side"]
        if self._check_win(row, col):
            self._finish(side, "五连获胜")
            return
        if self.board.is_full():
            self._finish(None, "平局")
            return
        if self._has_open_four(row, col):
            self.warning = "警告：%s 形成四连，对方需立即防守！" % self.players[side].name
        else:
            self.warning = ""

    def undo_last_move(self):
        """Undo only the most recent move (once)."""
        if self.finished:
            return False
        if not self.undo_available or self.last_move is None:
            self.output_func("只能撤销最近一步，且每步只能撤销一次。")
            return False
        move = self.last_move
        self.board.place_piece(move["row"], move["col"], move["previous"])
        self.move_tokens.pop()
        self.last_move = None
        self.undo_available = False
        self.warning = ""
        self.log_operation("undo", "撤销第 %d 手 %s" % (self.move_count + 1, move["token"]))
        self.flush()
        return True

    # ---------------------------------------------------------------- output
    def render(self):
        out = self.output_func
        spacing = SPACING[self.display_style]
        out("")
        out("=== 五子棋 第 %d 手 ===  ●黑: %s  ○白: %s"
            % (self.move_count, self.player1.name, self.player2.name))
        out("   " + spacing.join(COLUMN_LETTERS))
        for row in range(BOARD_SIZE - 1, -1, -1):
            cells = spacing.join(
                PIECE_SYMBOLS.get(cell, EMPTY_SYMBOL) for cell in self.board.grid[row]
            )
            out("%2d %s" % (row + 1, cells))
        if not self.finished:
            symbol = PIECE_SYMBOLS[self._color_for_side(self.current_side)]
            out("当前回合: %s (%s)" % (self.current_player.name, symbol))
        if self.last_move:
            out("上一步: %s" % self.last_move["token"])
        if self.warning:
            out(self.warning)

    def prompt_text(self):
        return "请输入落子坐标(如 H8)，或输入 悔棋/undo、认输/forfeit、退出/exit、帮助/help: "

    def help_text(self):
        return ("坐标格式: 列字母 A-O + 行号 1-15，例如 H8。\n"
                "命令: 悔棋/undo 撤销上一步(仅一步)；认输/forfeit 投降；"
                "退出/exit 保存并返回；提示/tip 不可用于五子棋。")
