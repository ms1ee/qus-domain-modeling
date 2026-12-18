"""Gomoku (five in a row) board, rules, and battle state."""
import re

from game.base import BaseGame

BOARD_SIZE = 15
BLACK_STONE = "●"
WHITE_STONE = "○"
EMPTY_CELL = "+"
WIN_LENGTH = 5
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
SPACING = {"compact": " ", "standard": "  ", "expanded": "   "}


def coordinate_text(row, col):
    return "%s%d" % (chr(ord("A") + col), row + 1)


class GomokuBoard:
    """15x15 board. grid[row][col] holds '●', '○' or None."""

    def __init__(self):
        self.rows = BOARD_SIZE
        self.columns = BOARD_SIZE
        self.grid = [[None] * BOARD_SIZE for _ in range(BOARD_SIZE)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        sep = SPACING.get(style, SPACING["standard"])
        lines = ["    " + sep.join(COLUMN_LETTERS[:BOARD_SIZE])]
        for index, row in enumerate(self.grid):
            cells = [cell if cell is not None else EMPTY_CELL for cell in row]
            lines.append("%3d " % (index + 1) + sep.join(cells))
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
    PIECES = (BLACK_STONE, WHITE_STONE)

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()

    def side_label(self, index):
        return "黑方●" if index == 0 else "白方○"

    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' or 'h8'. Returns (row, col) or None."""
        if not isinstance(text, str):
            return None
        match = re.fullmatch(r"\s*([A-Oa-o])\s*(\d{1,2})\s*", text)
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return False
        return self.board.get_piece(row, col) is None

    def _dfs(self, row, col, d_row, d_col, piece):
        """Depth-first count of consecutive same-color stones in one direction."""
        next_row, next_col = row + d_row, col + d_col
        if not (0 <= next_row < BOARD_SIZE and 0 <= next_col < BOARD_SIZE):
            return 0
        if self.board.get_piece(next_row, next_col) != piece:
            return 0
        return 1 + self._dfs(next_row, next_col, d_row, d_col, piece)

    def _line_length(self, row, col, d_row, d_col):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return 0
        return (1 + self._dfs(row, col, d_row, d_col, piece)
                + self._dfs(row, col, -d_row, -d_col, piece))

    def _longest_line(self, row, col):
        return max(self._line_length(row, col, d_row, d_col) for d_row, d_col in self.DIRECTIONS)

    def _check_win(self, row, col):
        return self._longest_line(row, col) >= WIN_LENGTH

    def _threat_warning(self, row, col):
        longest = self._longest_line(row, col)
        if longest == 4:
            return "警告：出现四连，请注意防守！"
        if longest == 3:
            return "提示：出现三连，注意对方的威胁。"
        return ""

    def _apply(self, text):
        position = self._parse_position(text)
        if position is None:
            return False, "坐标格式错误，请输入列字母加行号，例如 H8（列A-O，行1-15）", None
        row, col = position
        if not self._is_valid_move(row, col):
            return False, "该位置已有棋子，请重新选择", None
        piece = self.PIECES[self.current_index]
        self.board.place_piece(row, col, piece)
        token = coordinate_text(row, col)
        self._push(token, {"row": row, "col": col})
        if self._check_win(row, col):
            self.winner = self.current_player()
            message = "%s 连成五子，获胜！" % self.winner.name
        else:
            warning = self._threat_warning(row, col)
            self._switch_turn()
            message = "落子 %s" % token
            if warning:
                message += "  " + warning
        return True, message, token

    def _revert(self, undo_info):
        self.board.place_piece(undo_info["row"], undo_info["col"], None)

    def is_draw(self):
        return self.winner is None and self.board.is_full()

    def render(self):
        return self.board.render(self.board_style)
