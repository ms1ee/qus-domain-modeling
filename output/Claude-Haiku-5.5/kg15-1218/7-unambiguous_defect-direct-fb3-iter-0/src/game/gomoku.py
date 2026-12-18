"""Gomoku (five in a row) on a 15x15 board."""
import re

from game.base_game import BaseBattle

BOARD_SIZE = 15
WIN_LENGTH = 5
EMPTY, BLACK, WHITE = 0, 1, 2
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
PIECE_SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
SPACING = {"compact": "", "standard": " ", "expanded": "  "}
_POSITION_RE = re.compile(r"([A-Oa-o])\s*(\d{1,2})")


def parse_position(text):
    """Parses a coordinate such as 'A10' into 0-based (row, col). Returns None if invalid."""
    if not isinstance(text, str):
        return None
    match = _POSITION_RE.fullmatch(text.strip())
    if not match:
        return None
    col = COLUMN_LETTERS.index(match.group(1).upper())
    row = int(match.group(2)) - 1
    if not 0 <= row < BOARD_SIZE:
        return None
    return row, col


def format_position(row, col):
    return f"{COLUMN_LETTERS[col]}{row + 1}"


def _normalize_piece(piece):
    if piece in (None, EMPTY, "", "+", "·"):
        return EMPTY
    if piece in (BLACK, "B", "b", "●", "black"):
        return BLACK
    if piece in (WHITE, "W", "w", "○", "white"):
        return WHITE
    raise ValueError(f"未知棋子: {piece!r}")


class GomokuBoard:
    def __init__(self):
        self.size = BOARD_SIZE
        self.grid = [[EMPTY] * BOARD_SIZE for _ in range(BOARD_SIZE)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = _normalize_piece(piece)

    def is_full(self):
        return all(cell != EMPTY for row in self.grid for cell in row)

    def render(self, style="standard"):
        sep = SPACING.get(style, " ")
        lines = ["    " + sep.join(COLUMN_LETTERS)]
        for r in range(BOARD_SIZE):
            cells = [PIECE_SYMBOLS[cell] for cell in self.grid[r]]
            lines.append(f"{r + 1:>3} " + sep.join(cells))
        return "\n".join(lines)


class GomokuGame(BaseBattle):
    game_type = "gomoku"
    format_hint = "坐标格式错误，请输入列字母加行号，例如 H8"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()

    # ---- coordinate handling ----
    def _parse_position(self, text):
        return parse_position(text)

    def _is_valid_move(self, row, col):
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return False
        return self.board.grid[row][col] == EMPTY

    # ---- victory detection (DFS) ----
    def _dfs_count(self, row, col, d_row, d_col, color):
        """Depth-first walk along one direction counting consecutive stones of `color`."""
        next_row, next_col = row + d_row, col + d_col
        if not (0 <= next_row < BOARD_SIZE and 0 <= next_col < BOARD_SIZE):
            return 0
        if self.board.grid[next_row][next_col] != color:
            return 0
        return 1 + self._dfs_count(next_row, next_col, d_row, d_col, color)

    def _line_length(self, row, col, color, d_row, d_col):
        return (1 + self._dfs_count(row, col, d_row, d_col, color)
                + self._dfs_count(row, col, -d_row, -d_col, color))

    def _check_win(self, row, col):
        color = self.board.grid[row][col]
        if color == EMPTY:
            return False
        return any(self._line_length(row, col, color, d_row, d_col) >= WIN_LENGTH
                   for d_row, d_col in DIRECTIONS)

    def winning_points(self, color):
        """Pre-check of threatening lines: empty points where `color` would make five in a row."""
        points = []
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                if self.board.grid[r][c] != EMPTY:
                    continue
                self.board.grid[r][c] = color
                if self._check_win(r, c):
                    points.append((r, c))
                self.board.grid[r][c] = EMPTY
        return points

    # ---- BaseBattle hooks ----
    def side_name(self, index):
        return "黑子" if index == 0 else "白子"

    def render_board(self, style="standard"):
        return self.board.render(style)

    def _normalize(self, text):
        pos = parse_position(text)
        if pos is None:
            return None
        return format_position(*pos)

    def _apply(self, canon, mover):
        pos = parse_position(canon)
        if pos is None:
            return False, self.format_hint, None
        row, col = pos
        if not self._is_valid_move(row, col):
            return False, "该位置已有棋子或超出棋盘", None
        color = BLACK if mover == 0 else WHITE
        self.board.place_piece(row, col, color)
        name = self.player_by_index(mover).name
        if self._check_win(row, col):
            return True, f"{canon} 落子，{name} 五连获胜！", "win"
        if self.board.is_full():
            return True, "棋盘已满，本局平局", "draw"
        return True, f"{name} 落子于 {canon}", None

    def _snapshot(self):
        return [row[:] for row in self.board.grid]

    def _restore(self, snapshot):
        self.board.grid = [row[:] for row in snapshot]

    def get_warning(self):
        if self.finished:
            return ""
        opponent = WHITE if self.turn == 0 else BLACK
        points = self.winning_points(opponent)
        if points:
            coords = "、".join(format_position(r, c) for r, c in points[:5])
            return f"警告：对方可在 {coords} 形成五连，请立即阻挡！"
        return ""

    def get_tip(self):
        if self.finished:
            return ""
        mine = BLACK if self.turn == 0 else WHITE
        opponent = WHITE if mine == BLACK else BLACK
        wins = self.winning_points(mine)
        if wins:
            return f"提示：{format_position(*wins[0])} 可直接五连获胜"
        blocks = self.winning_points(opponent)
        if blocks:
            return f"提示：请在 {format_position(*blocks[0])} 处阻挡对方"
        best, best_score = None, -1
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                if self.board.grid[r][c] != EMPTY:
                    continue
                score = 0
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        nr, nc = r + dr, c + dc
                        if (dr or dc) and 0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE:
                            cell = self.board.grid[nr][nc]
                            score += 2 if cell == mine else (1 if cell == opponent else 0)
                if score > best_score:
                    best, best_score = (r, c), score
        if best is None:
            return "棋盘已满，无可推荐落点"
        return f"提示：推荐落子 {format_position(*best)}"
