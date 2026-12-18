"""Gomoku (five-in-a-row) battle: 15x15 board, DFS win/threat detection, undo and forfeit."""

import re

from game.battle import BattleBase


BLACK_SYMBOL = "●"
WHITE_SYMBOL = "○"
EMPTY_SYMBOL = "+"
DISPLAY_SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
COORD_PATTERN = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")


class GomokuBoard:
    def __init__(self, size=15):
        self.size = size
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        sep = DISPLAY_SEPARATORS.get(style, " ")
        letters = [chr(ord("A") + c) for c in range(self.size)]
        lines = ["   " + sep.join(letters)]
        for r in range(self.size):
            cells = [self.grid[r][c] or EMPTY_SYMBOL for c in range(self.size)]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
        return "\n".join(lines)


class GomokuGame(BattleBase):
    GAME_TYPE = "gomoku"
    BOARD_SIZE = 15
    WIN_LENGTH = 5
    THREAT_LENGTH = 4
    HELP_TEXT = (
        "命令：坐标落子（如 A10，列A-O，行1-15）| u 悔棋(仅最后一步) | "
        "f 认输 | h 帮助 | q 保存并返回菜单"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(self.BOARD_SIZE)

    @property
    def current_turn(self):
        return "black" if len(self.history) % 2 == 0 else "white"

    def _mover_symbol(self):
        return BLACK_SYMBOL if len(self.history) % 2 == 0 else WHITE_SYMBOL

    def render(self):
        return self.board.render(self.config.get_display_style())

    # ------------------------------------------------------------ rules
    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        match = COORD_PATTERN.match(text.strip())
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < self.BOARD_SIZE and 0 <= col < self.BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get(row, col) is None

    @staticmethod
    def _position_notation(row, col):
        return f"{chr(ord('A') + col)}{row + 1}"

    def _dfs_run(self, row, col, dr, dc, piece):
        """Depth-first walk along one direction counting consecutive same-colour stones."""
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.get(nr, nc) != piece:
            return 0
        return 1 + self._dfs_run(nr, nc, dr, dc, piece)

    def _line_length(self, row, col, dr, dc):
        piece = self.board.get(row, col)
        if piece is None:
            return 0
        return 1 + self._dfs_run(row, col, dr, dc, piece) + self._dfs_run(row, col, -dr, -dc, piece)

    def _check_win(self, row, col):
        if self.board.get(row, col) is None:
            return False
        return any(self._line_length(row, col, dr, dc) >= self.WIN_LENGTH for dr, dc in DIRECTIONS)

    def _threat_count(self, row, col):
        """Pre-check: number of lines through (row, col) that reach a four-stone threat."""
        count = 0
        for dr, dc in DIRECTIONS:
            length = self._line_length(row, col, dr, dc)
            if self.THREAT_LENGTH <= length < self.WIN_LENGTH:
                count += 1
        return count

    # ------------------------------------------------------------ input
    def handle_input(self, text, output_func):
        pos = self._parse_position(text)
        if pos is None:
            output_func("坐标格式错误！请输入列字母加行号，例如 A10（列 A-O，行 1-15）。")
            return
        row, col = pos
        if not self._is_valid_move(row, col):
            output_func("该位置不可落子（超出棋盘或已有棋子）。")
            return

        mover = self.current_player()
        self.board.place_piece(row, col, self._mover_symbol())
        self._record(self._position_notation(row, col), (row, col))

        if self._check_win(row, col):
            self._finish(mover)
            return
        if self.board.is_full():
            self._finish(None)
            return
        if self._threat_count(row, col) > 0:
            output_func("提示：己方形成冲四威胁，对方需立即应对。")

    def _replay_token(self, token):
        pos = self._parse_position(token)
        if pos is None or not self._is_valid_move(*pos):
            return False
        row, col = pos
        self.board.place_piece(row, col, self._mover_symbol())
        self.history.append((self._position_notation(row, col), (row, col)))
        return True

    def _revert_token(self, token, undo_info):
        row, col = undo_info
        self.board.place_piece(row, col, None)
