"""Gomoku (five-in-a-row) battle module."""

import re

from game.battle_base import BattleBase

BOARD_SIZE = 15
COL_LETTERS = "ABCDEFGHIJKLMNO"
BLACK_STONE = "●"
WHITE_STONE = "○"
EMPTY_POINT = "+"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
POSITION_PATTERN = re.compile(r"\s*([A-Oa-o])\s*(\d{1,2})\s*")
SPACING = {"compact": 1, "standard": 2, "expanded": 3}


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)


class GomokuGame(BattleBase):
    game_type = "gomoku"
    SIDES = ("black", "white")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self.current_side = "black"

    # ----- helpers -----
    @staticmethod
    def _stone(side):
        return BLACK_STONE if side == "black" else WHITE_STONE

    def side_label(self, side):
        return "黑子 ●" if side == "black" else "白子 ○"

    @staticmethod
    def _format_position(row, col):
        return "%s%d" % (COL_LETTERS[col], row + 1)

    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.fullmatch(text)
        if not match:
            return None
        col = COL_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return False
        return self.board.grid[row][col] is None

    def _dfs_line(self, row, col, dr, dc, piece):
        """Depth-first walk along one direction counting consecutive same-colour stones."""
        nr, nc = row + dr, col + dc
        if 0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE and self.board.grid[nr][nc] == piece:
            return 1 + self._dfs_line(nr, nc, dr, dc, piece)
        return 0

    def _line_lengths(self, row, col):
        piece = self.board.grid[row][col]
        lengths = []
        for dr, dc in DIRECTIONS:
            length = 1 + self._dfs_line(row, col, dr, dc, piece) + self._dfs_line(row, col, -dr, -dc, piece)
            lengths.append(length)
        return lengths

    def _check_win(self, row, col):
        if self.board.grid[row][col] is None:
            return False
        return max(self._line_lengths(row, col)) >= 5

    # ----- rendering -----
    def render(self):
        style = self.config.get_display_style()
        spacing = " " * SPACING.get(style, 2)
        lines = ["   " + "".join(letter + spacing for letter in COL_LETTERS).rstrip()]
        for r in range(BOARD_SIZE):
            cells = []
            for c in range(BOARD_SIZE):
                piece = self.board.grid[r][c]
                cells.append((piece if piece else EMPTY_POINT) + spacing)
            lines.append("%2d " % (r + 1) + "".join(cells).rstrip())
        return "\n".join(lines)

    def help_text(self):
        return (
            "五子棋指令：\n"
            "  输入坐标落子，列为 A-O，行为 1-15，例如 H8\n"
            + super().help_text()
        )

    # ----- move handling -----
    def handle_move(self, text):
        pos = self._parse_position(text)
        if pos is None:
            print("坐标格式错误：请输入列字母(A-O)加行号(1-15)，例如 H8。")
            return
        row, col = pos
        if not self._is_valid_move(row, col):
            print("该位置已有棋子，请重新选择。")
            return
        side = self.current_side
        self.board.place_piece(row, col, self._stone(side))
        coordinate = self._format_position(row, col)
        record = self.record_move(coordinate, side)
        record["undo_info"] = (row, col)
        self.undo_available = True
        self.log_operation("move", coordinate)

        if self._check_win(row, col):
            self.finish(self.player_of_side(side), "五连获胜")
            return
        if self.board.is_full():
            self.finish(None, "棋盘已满")
            return
        if max(self._line_lengths(row, col)) == 4:
            print("【预警】%s 形成四连，对方需立即防守！" % self.player_of_side(side).name)
        self.current_side = self.other_side(side)

    def _replay(self, coordinate, side):
        pos = self._parse_position(coordinate)
        if pos is None or not self._is_valid_move(pos[0], pos[1]):
            return False
        self.board.place_piece(pos[0], pos[1], self._stone(side))
        self.current_side = self.other_side(side)
        return True

    def _revert_board(self, record):
        row, col = record["undo_info"]
        self.board.place_piece(row, col, None)
        self.current_side = record["side"]
