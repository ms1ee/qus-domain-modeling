"""Gomoku (five-in-a-row) battle module."""
import re

from game.base import BaseGame

BLACK = "B"
WHITE = "W"
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○"}
EMPTY_SYMBOL = "+"
BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
POSITION_PATTERN = re.compile(r"^([A-Oa-o])(\d{1,2})$")


def render_board(grid, style="standard"):
    """Render the board as ASCII text in compact, standard or expanded style."""
    size = len(grid)
    if style == "compact":
        sep = ""
    elif style == "expanded":
        sep = "   "
    else:
        sep = " "
    lines = ["   " + sep.join(COLUMN_LETTERS[:size])]
    for r in range(size):
        cells = []
        for c in range(size):
            piece = grid[r][c]
            cells.append(EMPTY_SYMBOL if piece is None else PIECE_SYMBOLS[piece])
        lines.append(f"{r + 1:>2} " + sep.join(cells))
        if style == "expanded" and r < size - 1:
            lines.append("")
    return "\n".join(lines)


class GomokuBoard:
    """15x15 board; grid[row][col] holds None, BLACK or WHITE."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get(self, row, col):
        return self.grid[row][col]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)


class GomokuGame(BaseGame):
    """Two-player gomoku. Player1 plays black and moves first."""

    GAME_TYPE = "gomoku"
    TITLE = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self._last_move = None

    # ------------------------------------------------------------------ helpers
    def piece_of(self, player):
        return BLACK if player.player_id == self.player1.player_id else WHITE

    def side_name(self, player):
        return "黑方(●)" if self.piece_of(player) == BLACK else "白方(○)"

    def help_text(self):
        return ("指令说明: 输入坐标落子（如 H8，列A-O，行1-15）；undo 悔棋（仅最后一步）；"
                "forfeit 认输；quit 暂存并返回主菜单；help 帮助。")

    def render(self, output):
        output(render_board(self.board.grid, self._style()))

    def _parse_position(self, text):
        """Parse 'A10' style text into 0-based (row, col); None when invalid or out of bounds."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not self.board.in_bounds(row, col):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get(row, col) is None

    def _dfs_count(self, row, col, dr, dc, piece, depth=0):
        """Depth-first walk along one direction counting consecutive same-colour stones."""
        nr, nc = row + dr, col + dc
        if depth >= 4 or not self.board.in_bounds(nr, nc):
            return 0
        if self.board.get(nr, nc) != piece:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, piece, depth + 1)

    def _line_info(self, row, col, dr, dc, piece):
        """Return (line length, number of open ends) for one direction through (row, col)."""
        forward = self._dfs_count(row, col, dr, dc, piece)
        backward = self._dfs_count(row, col, -dr, -dc, piece)
        length = 1 + forward + backward
        open_ends = 0
        for step in (forward + 1, -(backward + 1)):
            r, c = row + dr * step, col + dc * step
            if self.board.in_bounds(r, c) and self.board.get(r, c) is None:
                open_ends += 1
        return length, open_ends

    def _check_win(self, row, col):
        piece = self.board.get(row, col)
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            length, _ = self._line_info(row, col, dr, dc, piece)
            if length >= 5:
                return True
        return False

    def _advanced_warning(self, row, col, piece):
        """Pre-check lines through the stone: four-in-a-row and three-in-a-row warnings."""
        for dr, dc in DIRECTIONS:
            length, open_ends = self._line_info(row, col, dr, dc, piece)
            if length == 4 and open_ends == 2:
                return "警告：形成活四，对手必须立即防守！"
            if length == 4 and open_ends == 1:
                return "提示：形成冲四，对手需要防守。"
            if length == 3 and open_ends == 2:
                return "提示：形成活三（3步预警）。"
        return None

    # ------------------------------------------------------------------ hooks
    def _apply_move_text(self, text):
        pos = self._parse_position(text)
        if pos is None:
            return False, "坐标格式错误或超出棋盘，请输入如 H8 的格式（列A-O，行1-15）。", None
        row, col = pos
        if not self._is_valid_move(row, col):
            return False, "该位置不可落子（已有棋子）。", None
        piece = self.piece_of(self.current_player)
        self.board.place_piece(row, col, piece)
        self._last_move = (row, col)
        self._undo_snapshot = (row, col)
        canon = f"{COLUMN_LETTERS[col]}{row + 1}"
        warning = self._advanced_warning(row, col, piece)
        return True, warning or "落子成功。", canon

    def _restore_snapshot(self):
        row, col = self._undo_snapshot
        self.board.place_piece(row, col, None)
        if self.move_history:
            self._last_move = self._parse_position(self.move_history[-1])
        else:
            self._last_move = None

    def _check_outcome(self, mover):
        if self._last_move is None:
            return None
        row, col = self._last_move
        if self._check_win(row, col):
            return (mover, "五连获胜")
        if self.board.is_full():
            return (None, "棋盘已满")
        return None
