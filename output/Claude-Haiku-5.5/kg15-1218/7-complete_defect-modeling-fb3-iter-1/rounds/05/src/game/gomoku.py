"""Gomoku (five-in-a-row) rules, board and interaction."""
import re

from game.base_game import BaseGame

BOARD_SIZE = 15
WIN_LENGTH = 5
BLACK_PIECE = "B"
WHITE_PIECE = "W"
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
_POSITION_RE = re.compile(r"^([A-Oa-o])(\d{1,2})$")
_STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}


class GomokuBoard:
    """15x15 board; grid[row][col] holds None for empty or a piece marker."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            return False
        self.grid[row][col] = piece
        return True

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def snapshot(self):
        return [line[:] for line in self.grid]

    def restore(self, state):
        self.grid = [line[:] for line in state]

    def render(self, style="standard"):
        sep = _STYLE_SEPARATORS.get(style, " ")
        symbols = {BLACK_PIECE: "●", WHITE_PIECE: "○"}
        lines = ["   " + sep.join(COLUMN_LETTERS[:self.size])]
        for r in range(self.size):
            cells = [symbols.get(self.grid[r][c], "+") for c in range(self.size)]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
        return "\n".join(lines)


class GomokuGame(BaseGame):
    """Two-player gomoku. player1 plays black (first), player2 plays white."""

    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self.board_size = BOARD_SIZE
        self.winning_length = WIN_LENGTH

    def side_label(self, turn):
        return "黑●" if turn == 0 else "白○"

    @staticmethod
    def to_notation(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _parse_position(self, text):
        """Parse 'A10' style text into 0-based (row, col); None when invalid or out of bounds."""
        if text is None:
            return None
        match = _POSITION_RE.match(text.strip())
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    def _dfs(self, row, col, dr, dc, color):
        """Depth-first walk along one direction.

        Returns (number of consecutive same-colored pieces, whether the run ends on an empty cell).
        """
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc):
            return 0, False
        cell = self.board.get_piece(nr, nc)
        if cell == color:
            count, open_end = self._dfs(nr, nc, dr, dc, color)
            return count + 1, open_end
        return 0, cell is None

    def _line_info(self, row, col, dr, dc):
        """Return (total run length through (row, col), number of open ends)."""
        color = self.board.get_piece(row, col)
        if color is None:
            return 0, 0
        forward, forward_open = self._dfs(row, col, dr, dc, color)
        backward, backward_open = self._dfs(row, col, -dr, -dc, color)
        return 1 + forward + backward, int(forward_open) + int(backward_open)

    def _check_win(self, row, col):
        if self.board.get_piece(row, col) is None:
            return False
        return any(self._line_info(row, col, dr, dc)[0] >= self.winning_length
                   for dr, dc in DIRECTIONS)

    def _threat_messages(self, row, col):
        messages = []
        for dr, dc in DIRECTIONS:
            total, open_ends = self._line_info(row, col, dr, dc)
            if total == self.winning_length - 1 and open_ends >= 1:
                messages.append("警告：形成四连，存在五连威胁！")
            elif total == self.winning_length - 2 and open_ends == 2:
                messages.append("提示：形成活三（两端开放），注意防守。")
        return messages

    def apply_move(self, row, col):
        if self.finished:
            return False, "对局已结束"
        if not self._is_valid_move(row, col):
            return False, "无效落子：该位置已有棋子或超出棋盘范围"
        self._take_snapshot()
        piece = BLACK_PIECE if self.current_turn == 0 else WHITE_PIECE
        self.board.place_piece(row, col, piece)
        notation = self.to_notation(row, col)
        mover_turn = self.current_turn
        self._record_move(notation)
        if self._check_win(row, col):
            self._finish(mover_turn, "five_in_a_row")
            return True, f"{notation}：五连！{self._pname(self.player_for_turn(mover_turn))} 获胜"
        if self.board.is_full():
            self._finish(None, "draw")
            return True, "棋盘已满，和棋"
        messages = self._threat_messages(row, col)
        self.current_turn = 1 - mover_turn
        text = f"落子 {notation}"
        if messages:
            text += "\n" + "\n".join(messages)
        return True, text

    def apply_input(self, text):
        position = self._parse_position(text)
        if position is None:
            return False, "坐标格式错误或超出棋盘范围，请输入如 A10 的坐标（列A-O，行1-15）"
        return self.apply_move(*position)

    def help_text(self):
        return ("五子棋：输入坐标落子（如 H8，列 A-O，行 1-15）；"
                "undo/悔棋 撤销上一步；forfeit/认输；quit/暂停 保存退出。")
