"""Chinese Chess (Xiangqi) battle module on a 9x10 board."""

import re

from game.base import BattleSession

ROWS = 10
COLS = 9
COL_LETTERS = "ABCDEFGHI"
RED = "red"
BLACK = "black"
MIN_HINT_MOVE = 10

PIECE_CHARS = {
    "K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵",
    "k": "將", "a": "士", "e": "象", "h": "馬", "r": "車", "c": "砲", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
INF = 10 ** 7

# Row 0 is Black's back rank, row 9 is Red's back rank.
INITIAL_LAYOUT = (
    "rheakaehr",
    ".........",
    ".c.....c.",
    "p.p.p.p.p",
    ".........",
    ".........",
    "P.P.P.P.P",
    ".C.....C.",
    ".........",
    "RHEAKAEHR",
)

MOVE_PATTERN = re.compile(r"\s*([A-Ia-i])\s*(\d)\s*[-\s]?\s*([A-Ia-i])\s*(\d)\s*")
MOVE_FORMAT_HELP = ("走子格式：起点列行 + 终点列行，例如 B2-E2 或 B2 E2。"
                    "列 A-I（从左到右），行 0-9（0 为黑方底线，9 为红方底线）。"
                    "红方（大写）先行。")


# ------------------------------------------------------------ rule helpers
def color_of(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(color, row, col):
    rows = range(7, 10) if color == RED else range(0, 3)
    return row in rows and 3 <= col <= 5


def crosses_river(color, row):
    """True if a square of `color` is on the opponent's side of the river."""
    return row <= 4 if color == RED else row >= 5


def _count_between(grid, fr, fc, tr, tc):
    if fr == tr:
        lo, hi = sorted((fc, tc))
        return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
    if fc == tc:
        lo, hi = sorted((fr, tr))
        return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)
    return -1


def geometry_ok(grid, fr, fc, tr, tc):
    """Movement-pattern check for the piece at (fr, fc), ignoring self-check."""
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    piece = grid[fr][fc]
    if piece is None or (fr == tr and fc == tc):
        return False
    color = color_of(piece)
    target = grid[tr][tc]
    if target is not None and color_of(target) == color:
        return False
    dr, dc = tr - fr, tc - fc
    kind = piece.upper()

    if kind == "K":
        return in_palace(color, tr, tc) and abs(dr) + abs(dc) == 1
    if kind == "A":
        return in_palace(color, tr, tc) and abs(dr) == 1 and abs(dc) == 1
    if kind == "E":
        if abs(dr) != 2 or abs(dc) != 2:
            return False
        if crosses_river(color, tr):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if abs(dr) == 2 and abs(dc) == 1:
            leg = (fr + dr // 2, fc)
        elif abs(dr) == 1 and abs(dc) == 2:
            leg = (fr, fc + dc // 2)
        else:
            return False
        return grid[leg[0]][leg[1]] is None
    if kind == "R":
        if dr != 0 and dc != 0:
            return False
        return _count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if dr != 0 and dc != 0:
            return False
        between = _count_between(grid, fr, fc, tr, tc)
        return between == 1 if target is not None else between == 0
    if kind == "P":
        forward = -1 if color == RED else 1
        if dr == forward and dc == 0:
            return True
        if dr == 0 and abs(dc) == 1 and crosses_river(color, fr):
            return True
        return False
    return False


def find_king(grid, color):
    symbol = "K" if color == RED else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == symbol:
                return r, c
    return None


def flying_general(grid):
    red_king = find_king(grid, RED)
    black_king = find_king(grid, BLACK)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    return _count_between(grid, red_king[0], red_king[1], black_king[0], black_king[1]) == 0


def in_check(grid, color):
    king = find_king(grid, color)
    if king is None:
        return True
    kr, kc = king
    attacker = opposite(color)
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and color_of(piece) == attacker and geometry_ok(grid, r, c, kr, kc):
                return True
    return flying_general(grid)


def apply_move(grid, fr, fc, tr, tc):
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def legal_move(grid, fr, fc, tr, tc):
    if not geometry_ok(grid, fr, fc, tr, tc):
        return False
    color = color_of(grid[fr][fc])
    return not in_check(apply_move(grid, fr, fc, tr, tc), color)


def generate_legal_moves(grid, color, captures_only=False):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or color_of(piece) != color:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if captures_only and grid[tr][tc] is None:
                        continue
                    if legal_move(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def has_legal_move(grid, color):
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or color_of(piece) != color:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if legal_move(grid, fr, fc, tr, tc):
                        return True
    return False


def evaluate(grid):
    """Static material evaluation from Red's perspective (positive = Red ahead)."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            color = color_of(piece)
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P" and crosses_river(color, r):
                value += 10
            score += value if color == RED else -value
    return score


def minimax(grid, side, depth, alpha, beta):
    """Minimax with alpha-beta pruning. Returns the score from Red's perspective.

    Leaf nodes use static evaluation; the final ply only considers captures.
    """
    if depth == 0:
        return evaluate(grid)
    captures_only = depth == 1
    moves = generate_legal_moves(grid, side, captures_only)
    if not moves:
        if captures_only:
            return evaluate(grid)
        return -INF if side == RED else INF
    maximizing = side == RED
    best = -INF if maximizing else INF
    for fr, fc, tr, tc in moves:
        child = apply_move(grid, fr, fc, tr, tc)
        score = minimax(child, opposite(side), depth - 1, alpha, beta)
        if maximizing:
            best = max(best, score)
            alpha = max(alpha, best)
        else:
            best = min(best, score)
            beta = min(beta, best)
        if beta <= alpha:
            break
    return best


class XiangqiBoard:
    """9x10 board. grid[row][col]; None = empty; uppercase = Red, lowercase = Black."""

    def __init__(self):
        self.rows = ROWS
        self.cols = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        for r, line in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def in_bounds(self, row, col):
        return in_bounds(row, col)

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of board: {row}, {col}")
        self.grid[row][col] = piece

    def render(self, extra_spacing=1):
        cell_width = 2 + extra_spacing
        lines = ["    " + "".join(letter + " " * (cell_width - 1) for letter in COL_LETTERS)]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None:
                    cells.append("+" + " " * (cell_width - 1))
                else:
                    cells.append(PIECE_CHARS[piece] + " " * (cell_width - 2))
            lines.append(f"{r:>3} " + "".join(cells).rstrip())
            if r == 4:
                lines.append("    " + "楚河" + " " * (COLS * cell_width - 8) + "汉界")
        return "\n".join(lines)


class XiangqiGame(BattleSession):
    """A Chinese Chess battle. Player1 plays Red (moves first), player2 plays Black."""

    GAME_TYPE = "xiangqi"
    PLAYER_SYMBOLS = ("红", "黑")
    MOVE_FORMAT_HELP = MOVE_FORMAT_HELP

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    def render(self):
        return self.board.render(self.extra_spacing())

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality check for a move (piece rules + not leaving own king in check)."""
        return legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    def _parse_canonical(self, text):
        match = MOVE_PATTERN.fullmatch(text)
        if match is None:
            return None
        fc = COL_LETTERS.index(match.group(1).upper())
        fr = int(match.group(2))
        tc = COL_LETTERS.index(match.group(3).upper())
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def _mover_color(self):
        return RED if self.current_index == 0 else BLACK

    # ----------------------------------------------- battle hooks
    def _normalize(self, text):
        if not isinstance(text, str):
            return None, "走法格式错误，请使用如 B2-E2 的格式。"
        parsed = self._parse_canonical(text)
        if parsed is None:
            return None, "走法格式错误，请使用如 B2-E2 的格式（列 A-I，行 0-9）。"
        fr, fc, tr, tc = parsed
        return f"{COL_LETTERS[fc]}{fr}-{COL_LETTERS[tc]}{tr}", ""

    def _execute(self, canonical):
        parsed = self._parse_canonical(canonical)
        if parsed is None:
            return False, "走法格式错误。", None
        fr, fc, tr, tc = parsed
        grid = self.board.grid
        piece = grid[fr][fc]
        side = self._mover_color()
        if piece is None:
            return False, "起点没有棋子。", None
        if color_of(piece) != side:
            return False, "这不是你的棋子。", None
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "走法不符合象棋规则或会导致己方被将军。", None
        captured = grid[tr][tc]
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        message = "将军！" if in_check(self.board.grid, opposite(side)) else ""
        return True, message, (fr, fc, tr, tc, piece, captured)

    def _undo_execute(self, token):
        fr, fc, tr, tc, piece, captured = token
        self.board.place_piece(fr, fc, piece)
        self.board.place_piece(tr, tc, captured)

    def _check_outcome(self, mover_index, token):
        mover_color = RED if mover_index == 0 else BLACK
        if not has_legal_move(self.board.grid, opposite(mover_color)):
            return ("win", mover_index)
        return None

    # ----------------------------------------------------- tips
    def show_hint(self):
        """Minimax-based tip. Only offered once the battle reaches the tip window (move 10+)."""
        if len(self.history) < MIN_HINT_MOVE:
            return False, f"提示功能仅在对局进行到第 {MIN_HINT_MOVE} 步及以后可用。"
        side = self._mover_color()
        grid = self.board.grid
        moves = generate_legal_moves(grid, side)
        if not moves:
            return False, "当前没有可用走法。"
        maximizing = side == RED
        best_move = None
        best_score = -INF if maximizing else INF
        for fr, fc, tr, tc in moves:
            child = apply_move(grid, fr, fc, tr, tc)
            score = minimax(child, opposite(side), 1, -INF, INF)
            if (maximizing and score > best_score) or (not maximizing and score < best_score):
                best_score = score
                best_move = (fr, fc, tr, tc)
        fr, fc, tr, tc = best_move
        canonical = f"{COL_LETTERS[fc]}{fr}-{COL_LETTERS[tc]}{tr}"
        return True, f"提示：建议走 {canonical}（静态评估 {best_score}，正数表示红方优势）。"
