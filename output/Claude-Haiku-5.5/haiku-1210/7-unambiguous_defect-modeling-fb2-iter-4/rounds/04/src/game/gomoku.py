"""Gomoku (five in a row) battle module."""
import re

from game.base import BaseGame, GAP_BY_STYLE, pad_text, render_grid

BOARD_SIZE = 15
WIN_LENGTH = 5
BLACK = "B"
WHITE = "W"
SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))


class GomokuBoard:
    """15x15 board. grid[row][col] holds None, 'B' or 'W'."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"
    SIDE_LABELS = ("黑子", "白子")
    HELP_TEXT = ("落子请输入坐标（列A-O，行1-15，例如 A10）；undo 悔棋（仅可悔最近一步），"
                 "giveup 认输，save 保存并返回菜单，help 查看帮助。")

    def __init__(self, player1, player2, db_manager, config_manager,
                 input_func=None, output_func=None):
        super().__init__(player1, player2, db_manager, config_manager, input_func, output_func)
        self.board = GomokuBoard()

    # --------------------------------------------------------- coordinates
    @staticmethod
    def _parse_position(text):
        """Parses coordinates like 'A10' into 0-based (row, col); None if invalid."""
        if not isinstance(text, str):
            return None
        m = re.fullmatch(r"\s*([A-Oa-o])\s*(\d{1,2})\s*", text)
        if not m:
            return None
        col = ord(m.group(1).upper()) - ord("A")
        row = int(m.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return row, col

    @staticmethod
    def _format_position(row, col):
        return f"{chr(ord('A') + col)}{row + 1}"

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    @staticmethod
    def _color_of_side(side):
        return BLACK if side == 0 else WHITE

    # ----------------------------------------------------- win detection (DFS)
    def _dfs_line_length(self, row, col, dr, dc, color):
        """Depth-first search over same-colored stones along one line direction."""
        visited = {(row, col)}
        stack = [(row, col)]
        while stack:
            r, c = stack.pop()
            for sr, sc in ((dr, dc), (-dr, -dc)):
                nr, nc = r + sr, c + sc
                if (nr, nc) in visited or not self.board.in_bounds(nr, nc):
                    continue
                if self.board.get_piece(nr, nc) == color:
                    visited.add((nr, nc))
                    stack.append((nr, nc))
        return len(visited)

    def _check_win(self, row, col):
        color = self.board.get_piece(row, col)
        if color is None:
            return False
        for dr, dc in DIRECTIONS:
            if self._dfs_line_length(row, col, dr, dc, color) >= WIN_LENGTH:
                return True
        return False

    def _detect_threats(self, row, col, color):
        """Pre-check of threatening lines created by the stone at (row, col)."""
        messages = []
        for dr, dc in DIRECTIONS:
            run = self._dfs_line_length(row, col, dr, dc, color)
            if run >= 4:
                messages.append("【威胁】形成四连，对方需立即应对！")
            elif run == 3:
                messages.append("【提示】形成三连，注意潜在威胁。")
        return list(dict.fromkeys(messages))

    # ------------------------------------------------------------- moves
    def process_input(self, text):
        pos = self._parse_position(text)
        if pos is None:
            self._out("输入格式错误，请使用类似 A10 的坐标（列A-O，行1-15）。")
            return False
        row, col = pos
        if not self._is_valid_move(row, col):
            self._out("该位置已有棋子，请重新落子。")
            return False
        side = self.current_side
        color = self._color_of_side(side)
        self.board.place_piece(row, col, color)
        token = self._format_position(row, col)
        win = self._check_win(row, col)
        threats = self._detect_threats(row, col, color)
        self._commit_move(token, (row, col, color))
        for message in threats:
            self._out(message)
        if win:
            self._finish(side, "五连珠")
        elif self.board.is_full():
            self._finish(None, "棋盘已满")
        return True

    def _apply_token(self, token):
        pos = self._parse_position(token)
        if pos is None:
            raise ValueError(f"invalid move token: {token}")
        row, col = pos
        color = self._color_of_side(self.current_side)
        self.board.place_piece(row, col, color)
        return row, col, color

    def _revert_move(self, info):
        row, col, _ = info
        self.board.place_piece(row, col, None)

    # ------------------------------------------------------------- render
    def render_board(self):
        cells = []
        for r in range(BOARD_SIZE):
            row_cells = [pad_text(SYMBOLS[self.board.get_piece(r, c)]) for c in range(BOARD_SIZE)]
            cells.append(row_cells)
        row_labels = [str(r + 1) for r in range(BOARD_SIZE)]
        col_labels = [chr(ord("A") + c) for c in range(BOARD_SIZE)]
        return render_grid(cells, row_labels, col_labels, GAP_BY_STYLE.get(self._style(), 1))
