"""Gomoku (five in a row) battle module."""
import re

from game.base import BattleGame

BOARD_SIZE = 15
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
EMPTY_SYMBOL = "+"
BLACK_SYMBOL = "●"
WHITE_SYMBOL = "○"
WIN_LENGTH = 5
POSITION_RE = re.compile(r"([A-O])(\d{1,2})")
_BLACK_ALIASES = ("●", "black", "b", "x", "1", "p1")
_WHITE_ALIASES = ("○", "white", "w", "o", "2", "p2")


def normalize_piece(piece):
    """Map accepted piece spellings to the canonical '●' / '○' symbols."""
    if piece is None:
        return None
    if isinstance(piece, bool):
        raise ValueError(f"unknown gomoku piece: {piece!r}")
    if isinstance(piece, int):
        if piece in (1, -1):
            return BLACK_SYMBOL
        if piece == 2:
            return WHITE_SYMBOL
        raise ValueError(f"unknown gomoku piece: {piece!r}")
    if isinstance(piece, str):
        key = piece.strip().lower()
        if key in _BLACK_ALIASES:
            return BLACK_SYMBOL
        if key in _WHITE_ALIASES:
            return WHITE_SYMBOL
    raise ValueError(f"unknown gomoku piece: {piece!r}")


class GomokuBoard:
    """15x15 board; grid[row][col] is None, '●' or '○'. Row 0 is the top row (label 1)."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of board: {row}, {col}")
        self.grid[row][col] = normalize_piece(piece)

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        if style == "compact":
            cell_width, separator = 1, ""
        elif style == "expanded":
            cell_width, separator = 3, ""
        else:
            cell_width, separator = 1, " "
        lines = ["   " + separator.join(label.center(cell_width) for label in COLUMN_LABELS)]
        for row in range(self.size):
            cells = []
            for col in range(self.size):
                piece = self.grid[row][col]
                symbol = EMPTY_SYMBOL if piece is None else piece
                cells.append(symbol.center(cell_width))
            lines.append(f"{row + 1:>2} " + separator.join(cells))
        return "\n".join(lines)


class GomokuGame(BattleGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"
    SUPPORTS_UNDO = True
    DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)

    # ---- hooks ---------------------------------------------------------
    def _reset_board(self):
        self.board = GomokuBoard(BOARD_SIZE)

    def _side_piece(self, side):
        return BLACK_SYMBOL if side == 0 else WHITE_SYMBOL

    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into a 0-based (row, col), or None."""
        if not isinstance(text, str):
            return None
        cleaned = text.strip().upper().replace(" ", "")
        match = POSITION_RE.fullmatch(cleaned)
        if not match:
            return None
        col = COLUMN_LABELS.index(match.group(1))
        number = int(match.group(2))
        if not 1 <= number <= BOARD_SIZE:
            return None
        return number - 1, col

    @staticmethod
    def _format_position(row, col):
        return f"{COLUMN_LABELS[col]}{row + 1}"

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) is None

    def _dfs_count(self, row, col, d_row, d_col, piece):
        """Depth-first walk along one direction counting consecutive same pieces."""
        next_row, next_col = row + d_row, col + d_col
        if self.board.get_piece(next_row, next_col) != piece:
            return 0
        return 1 + self._dfs_count(next_row, next_col, d_row, d_col, piece)

    def _check_win(self, row, col):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        for d_row, d_col in self.DIRECTIONS:
            total = (1 + self._dfs_count(row, col, d_row, d_col, piece)
                     + self._dfs_count(row, col, -d_row, -d_col, piece))
            if total >= WIN_LENGTH:
                return True
        return False

    def _has_immediate_win(self, side):
        """Threat pre-check: can `side` make five with a single placement?"""
        piece = self._side_piece(side)
        for row in range(BOARD_SIZE):
            for col in range(BOARD_SIZE):
                if self.board.grid[row][col] is not None:
                    continue
                self.board.grid[row][col] = piece
                won = self._check_win(row, col)
                self.board.grid[row][col] = None
                if won:
                    return True
        return False

    def _place_notation(self, notation):
        position = self._parse_position(notation)
        if position is None or not self._is_valid_move(*position):
            return False
        self.board.place_piece(position[0], position[1], self._side_piece(self.current_side()))
        return True

    def _remove_notation(self, notation):
        position = self._parse_position(notation)
        if position is not None:
            self.board.place_piece(position[0], position[1], None)

    def prompt(self):
        player = self.current_player()
        symbol = self._side_piece(self.current_side())
        return f"[{player.name}({symbol})] 请输入落子坐标(如 A10)，U悔棋 F认输 H帮助 Q暂停: "

    def print_help(self):
        print("坐标格式: 列字母 A-O + 行号 1-15，例如 H8。")
        print("U 悔棋（仅可悔最后一步）  F 认输  Q 暂停并保存进度")

    def handle_move_input(self, text):
        position = self._parse_position(text)
        if position is None:
            print("坐标格式错误，请输入列字母加行号，例如 A10。")
            return
        row, col = position
        if not self._is_valid_move(row, col):
            if self.finished:
                print("对局已结束。")
            elif self.board.get_piece(row, col) is not None:
                print("该位置已有棋子，请重新输入。")
            else:
                print("该位置不可落子，请重新输入。")
            return
        side = self.current_side()
        self.board.place_piece(row, col, self._side_piece(side))
        self._record_move(self._format_position(row, col))
        if self._check_win(row, col):
            self._finish(side, f"{self.player_for_side(side).name} 五子连珠获胜")
            return
        if self.board.is_full():
            self._finish(None, "棋盘已满，和棋")
            return
        self._after_move()
        if self._has_immediate_win(1 - side):
            opponent = self.player_for_side(1 - side)
            print(f"⚠ 警告：{opponent.name} 下一手可以成五，请注意防守！")
