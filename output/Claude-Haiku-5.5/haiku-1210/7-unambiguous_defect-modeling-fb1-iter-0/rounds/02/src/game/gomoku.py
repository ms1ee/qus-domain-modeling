"""Gomoku (five in a row) on a 15x15 board."""
from game.base import BattleGame

BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
WIN_LENGTH = 5
THREAT_LENGTH = 4
BLACK = "B"
WHITE = "W"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))

_BLACK_ALIASES = {"B", "b", "black", "BLACK", "X", "x", 1, "1", "●"}
_WHITE_ALIASES = {"W", "w", "white", "WHITE", "O", "o", 2, "2", "○"}


def _normalize_piece(piece):
    """Map accepted piece representations onto 'B' (black) or 'W' (white); None clears."""
    if piece is None:
        return None
    if piece in _BLACK_ALIASES:
        return BLACK
    if piece in _WHITE_ALIASES:
        return WHITE
    raise ValueError("非法棋子")


def parse_gomoku_position(text):
    """Parse a coordinate such as 'A10' into a 0-based (row, col). Returns None if invalid."""
    if not isinstance(text, str):
        return None
    cleaned = text.strip().upper()
    if len(cleaned) < 2 or len(cleaned) > 3:
        return None
    letter = cleaned[0]
    number = cleaned[1:]
    if letter not in COLUMN_LETTERS or not number.isdigit():
        return None
    value = int(number)
    if not 1 <= value <= BOARD_SIZE:
        return None
    return (value - 1, COLUMN_LETTERS.index(letter))


def format_gomoku_position(row, col):
    return f"{COLUMN_LETTERS[col]}{row + 1}"


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def is_inside(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a black or white stone at (row, col); piece None clears the cell."""
        if not self.is_inside(row, col):
            raise ValueError("坐标超出棋盘范围")
        self.grid[row][col] = _normalize_piece(piece)


class GomokuGame(BattleGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"
    MOVE_HINT = "如 A10，列 A-O，行 1-15"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.current_color = BLACK
        self.moves = []

    def _create_board(self):
        return GomokuBoard()

    def _player_for_color(self, color):
        return self.player1 if color == BLACK else self.player2

    def current_player(self):
        return self._player_for_color(self.current_color)

    def _turn_text(self):
        side = "黑方" if self.current_color == BLACK else "白方"
        return f"当前轮到：{self.current_player().name}（{side}）"

    def _render_board(self):
        from utils.display import render_gomoku_board
        return render_gomoku_board(self.board.grid, self._display_style(), COLUMN_LETTERS)

    def _parse_position(self, text):
        return parse_gomoku_position(text)

    def _is_valid_move(self, row, col):
        return self.board.is_inside(row, col) and self.board.get_piece(row, col) is None

    def _line_length_dfs(self, row, col, dr, dc, color):
        """Depth-first search along one line direction over connected same-colour stones."""
        visited = {(row, col)}
        stack = [(row, col)]
        while stack:
            r, c = stack.pop()
            for sign in (1, -1):
                nr, nc = r + sign * dr, c + sign * dc
                if (nr, nc) in visited or not self.board.is_inside(nr, nc):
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
            if self._line_length_dfs(row, col, dr, dc, color) >= WIN_LENGTH:
                return True
        return False

    def _threat_warning(self, row, col, color, mover_name):
        longest = max(self._line_length_dfs(row, col, dr, dc, color) for dr, dc in DIRECTIONS)
        if longest >= THREAT_LENGTH:
            return f"{mover_name} 形成 {longest} 连威胁"
        return None

    def _try_move(self, text):
        position = self._parse_position(text)
        if position is None:
            return False, "坐标格式错误，请输入类似 A10 的坐标（列 A-O，行 1-15）。", None
        row, col = position
        if not self._is_valid_move(row, col):
            return False, "该位置不可落子（已有棋子或超出棋盘）。", None
        color = self.current_color
        mover = self._player_for_color(color)
        self.board.place_piece(row, col, color)
        self.moves.append((row, col, color))
        notation = format_gomoku_position(row, col)
        self.notations.append(notation)
        if self._check_win(row, col):
            return True, f"{mover.name} 落子 {notation}，五子连珠，获胜！", mover
        self.current_color = WHITE if color == BLACK else BLACK
        message = f"{mover.name} 落子 {notation}"
        threat = self._threat_warning(row, col, color, mover.name)
        if threat:
            message += "；" + threat
        return True, message, None

    def _revert_last(self):
        row, col, color = self.moves.pop()
        self.board.place_piece(row, col, None)
        self.current_color = color
