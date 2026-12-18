"""Gomoku (five-in-a-row) battle module on a 15x15 board."""
from game.base_game import BaseBattle

BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
BLACK = 1
WHITE = 2
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}


def parse_gomoku_position(text):
    """Parse a coordinate like 'A10' into 0-based (row, col); return None if invalid."""
    if not isinstance(text, str):
        return None
    s = text.strip().upper().replace(" ", "")
    if len(s) < 2 or s[0] not in COLUMN_LETTERS:
        return None
    digits = s[1:]
    if not digits.isdigit():
        return None
    row = int(digits) - 1
    col = COLUMN_LETTERS.index(s[0])
    if not (0 <= row < BOARD_SIZE):
        return None
    return row, col


def format_gomoku_position(row, col):
    return f"{COLUMN_LETTERS[col]}{row + 1}"


def _symbol(piece):
    if piece == BLACK:
        return "●"
    if piece == WHITE:
        return "○"
    return "+"


class GomokuBoard:
    """15x15 grid; cells hold None (empty), 1 (black) or 2 (white)."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render(self, style="standard"):
        separator = STYLE_SEPARATORS.get(style, " ")
        labels = style != "compact"
        step = 1 + len(separator)
        lines = []
        if labels:
            header = "".join(letter.ljust(step) for letter in COLUMN_LETTERS[:self.size])
            lines.append("    " + header.rstrip())
        for r in range(self.size):
            cells = "".join(_symbol(self.grid[r][c]) + separator for c in range(self.size)).rstrip()
            label = f"{r + 1:>3} " if labels else ""
            lines.append(label + cells)
        return "\n".join(lines)


class GomokuGame(BaseBattle):
    """Five-in-a-row battle between two players (player1 = black, player2 = white)."""

    GAME_TYPE = "gomoku"
    GAME_TITLE = "五子棋"
    SIDE_LABELS = {BLACK: "黑方●", WHITE: "白方○"}

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self.last_move = None

    # ----- coordinate and rule checks -----------------------------------
    def _parse_position(self, text):
        return parse_gomoku_position(text)

    def _is_valid_move(self, row, col):
        """In bounds, and the cell does not already hold the current player's own piece.

        Placing on an opponent's piece is allowed and replaces it.
        """
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) != self.current

    def _dfs_count(self, row, col, dr, dc, piece):
        """Depth-first count of consecutive same-colour pieces in one direction."""
        r, c = row + dr, col + dc
        if not self.board.in_bounds(r, c) or self.board.get_piece(r, c) != piece:
            return 0
        return 1 + self._dfs_count(r, c, dr, dc, piece)

    def _check_win(self, row, col):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            length = 1 + self._dfs_count(row, col, dr, dc, piece) + self._dfs_count(row, col, -dr, -dc, piece)
            if length >= 5:
                return True
        return False

    def _is_empty(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    def _threat_messages(self, row, col):
        """Pre-check the line through (row, col): four-in-a-row warning and open-three hint."""
        piece = self.board.get_piece(row, col)
        messages = []
        for dr, dc in DIRECTIONS:
            forward = self._dfs_count(row, col, dr, dc, piece)
            backward = self._dfs_count(row, col, -dr, -dc, piece)
            length = 1 + forward + backward
            if length == 4:
                messages.append("警告：己方形成四连，对方需立即阻挡！")
            elif length == 3:
                end_a = (row + (forward + 1) * dr, col + (forward + 1) * dc)
                end_b = (row - (backward + 1) * dr, col - (backward + 1) * dc)
                if self._is_empty(*end_a) and self._is_empty(*end_b):
                    messages.append("提示：形成活三，注意进攻机会。")
        return messages

    # ----- moves ---------------------------------------------------------
    def apply_move(self, text):
        if self.finished:
            return False, "对局已结束"
        pos = self._parse_position(text)
        if pos is None:
            return False, "坐标格式错误，请输入如 A10 的坐标（列 A-O，行 1-15）"
        row, col = pos
        if not self._is_valid_move(row, col):
            return False, "该位置不可落子（重复落子或超出范围）"
        side = self.current
        previous = self.board.get_piece(row, col)
        self.board.place_piece(row, col, side)
        self.undo_info = (row, col, previous)
        self.last_move = (row, col)
        token = format_gomoku_position(row, col)
        mover = self.current_player()
        self._record_move(token)
        message = f"{mover.name} 落子 {token}"
        if self._check_win(row, col):
            self.finish(side, "five")
            message += f"\n五连成功！{mover.name} 获胜！"
        else:
            for warning in self._threat_messages(row, col):
                message += "\n" + warning
            self._switch_turn()
        return True, message

    def _undo_last(self):
        row, col, previous = self.undo_info
        self.board.place_piece(row, col, previous)
        self.last_move = None

    def _replay_token(self, token):
        pos = self._parse_position(token)
        if pos is None:
            return False
        row, col = pos
        if self.board.get_piece(row, col) == self.current:
            return False
        self.board.place_piece(row, col, self.current)
        self.last_move = (row, col)
        self._switch_turn()
        return True

    # ----- display -------------------------------------------------------
    def render(self):
        style = self.config_manager.get_board_style()
        print(self.board.render(style))
        if self.last_move is not None:
            print(f"上一步：{format_gomoku_position(*self.last_move)}")
