"""Chinese chess (xiangqi) battle module on a 9x10 board."""

import re
import unicodedata

from game.base import BaseBattle

ROWS = 10
COLS = 9
FILES = "abcdefghi"
RED_NAMES = {"K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵"}
BLACK_NAMES = {"k": "將", "a": "士", "e": "象", "h": "馬", "r": "車", "c": "砲", "p": "卒"}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
WIN_SCORE = 10 **6
TIP_PIECE_LIMIT = 10

INITIAL_LAYOUT = [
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
]

_MOVE_RE = re.compile(r"^([a-i])(\d)([a-i])(\d)$")


# ----- rule helpers (operate on a plain grid) -----
def side_of(piece):
    if piece is None:
        return None
    return "red" if piece.isupper() else "black"


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(side, row, col):
    if not (3 <= col <= 5):
        return False
    return 7 <= row <= 9 if side == "red" else 0 <= row <= 2


def in_own_half(side, row):
    return row >= 5 if side == "red" else row <= 4


def count_between(grid, r1, c1, r2, c2):
    if r1 == r2:
        lo, hi = sorted((c1, c2))
        return sum(1 for c in range(lo + 1, hi) if grid[r1][c] is not None)
    lo, hi = sorted((r1, r2))
    return sum(1 for r in range(lo + 1, hi) if grid[r][c1] is not None)


def pattern_ok(grid, fr, fc, tr, tc):
    """Check the move against the moving piece's own movement pattern only."""
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    if fr == tr and fc == tc:
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    side = side_of(piece)
    target = grid[tr][tc]
    if target is not None and side_of(target) == side:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()
    if kind == "K":
        return (in_palace(side, fr, fc) and in_palace(side, tr, tc)
                and adr + adc == 1)
    if kind == "A":
        return (in_palace(side, fr, fc) and in_palace(side, tr, tc)
                and adr == 1 and adc == 1)
    if kind == "E":
        if adr != 2 or adc != 2 or not in_own_half(side, tr):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if (adr, adc) == (2, 1):
            leg_r, leg_c = fr + dr // 2, fc
        elif (adr, adc) == (1, 2):
            leg_r, leg_c = fr, fc + dc // 2
        else:
            return False
        return grid[leg_r][leg_c] is None
    if kind == "R":
        if fr != tr and fc != tc:
            return False
        return count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if fr != tr and fc != tc:
            return False
        between = count_between(grid, fr, fc, tr, tc)
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        if adr + adc != 1:
            return False
        forward = -1 if side == "red" else 1
        if dr == forward and dc == 0:
            return True
        crossed = fr <= 4 if side == "red" else fr >= 5
        return crossed and dr == 0
    return False


def find_king(grid, side):
    target = "K" if side == "red" else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def kings_face(grid):
    """True if both generals are on one file with no piece between them."""
    red = find_king(grid, "red")
    black = find_king(grid, "black")
    if red is None or black is None or red[1] != black[1]:
        return False
    lo, hi = sorted((red[0], black[0]))
    return all(grid[r][red[1]] is None for r in range(lo + 1, hi))


def is_legal(grid, fr, fc, tr, tc):
    """Pattern-legal move that does not make the generals face each other."""
    if not pattern_ok(grid, fr, fc, tr, tc):
        return False
    trial = [row[:] for row in grid]
    trial[tr][tc] = trial[fr][fc]
    trial[fr][fc] = None
    return not kings_face(trial)


def generate_moves(grid, side):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or side_of(piece) != side:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_legal(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def evaluate(grid):
    """Material score from Red's perspective."""
    score = 0
    for row in grid:
        for piece in row:
            if piece is None:
                continue
            value = PIECE_VALUES[piece.upper()]
            score += value if piece.isupper() else -value
    return score


def _try_move(grid, side, move, depth):
    fr, fc, tr, tc = move
    piece = grid[fr][fc]
    captured = grid[tr][tc]
    grid[tr][tc] = piece
    grid[fr][fc] = None
    try:
        if captured is not None and captured.upper() == "K":
            score = WIN_SCORE if side == "red" else -WIN_SCORE
        else:
            other = "black" if side == "red" else "red"
            score = _minimax(grid, other, depth - 1)
    finally:
        grid[fr][fc] = piece
        grid[tr][tc] = captured
    return score


def _minimax(grid, side, depth):
    if depth <= 0:
        return evaluate(grid)
    moves = generate_moves(grid, side)
    if not moves:
        # Stalemate (no legal move): the side to move loses.
        return -WIN_SCORE if side == "red" else WIN_SCORE
    maximizing = side == "red"
    best = None
    for move in moves:
        score = _try_move(grid, side, move, depth)
        if best is None or (maximizing and score > best) or (not maximizing and score < best):
            best = score
    return best


def best_move(grid, side, depth=2):
    """Minimax search. Returns ((fr, fc, tr, tc), score) or None."""
    moves = generate_moves(grid, side)
    if not moves:
        return None
    maximizing = side == "red"
    best, best_score = None, None
    for move in moves:
        score = _try_move(grid, side, move, depth)
        if best_score is None or (maximizing and score > best_score) or \
                (not maximizing and score < best_score):
            best, best_score = move, score
    return best, best_score


def parse_move(text):
    """Parse 'b2e2' (also accepts 'b2-e2' or 'b2 e2') into (fr, fc, tr, tc)."""
    if not isinstance(text, str):
        return None
    compact = re.sub(r"[\s\-,]", "", text).lower()
    match = _MOVE_RE.match(compact)
    if not match:
        return None
    fc = FILES.index(match.group(1))
    fr = int(match.group(2))
    tc = FILES.index(match.group(3))
    tr = int(match.group(4))
    return fr, fc, tr, tc


def format_move(fr, fc, tr, tc):
    return f"{FILES[fc]}{fr}{FILES[tc]}{tr}"


def _display_width(text):
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)


def _pad(text, width):
    return text + " " * max(0, width - _display_width(text))


class XiangqiBoard:
    """10x9 grid. grid[0] is Black's back rank, grid[9] is Red's back rank.
    Uppercase codes are Red, lowercase are Black; None is an empty cell."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        for r, line in enumerate(INITIAL_LAYOUT):
            self.grid[r] = [None if ch == "." else ch for ch in line]

    def place_piece(self, row, col, piece):
        if not in_bounds(row, col):
            raise ValueError("position out of bounds")
        self.grid[row][col] = piece if piece else None

    def get_piece(self, row, col):
        return self.grid[row][col]


class XiangqiGame(BaseBattle):
    """Xiangqi battle. Player1 plays Red (moves first), player2 plays Black."""

    GAME_TYPE = "xiangqi"
    TITLE = "中国象棋"
    HELP_TEXT = ("输入走法：起点列行+终点列行，如 b2e2（列 a-i，行 0-9）；"
                 "tip/提示 残局提示；undo/悔棋；forfeit/认输；save/保存退出；help/帮助")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self._last_grid = None

    # ----- turn and validation -----
    def side_to_move(self):
        return "red" if len(self.moves) % 2 == 0 else "black"

    def _player_of_side(self, side):
        return self.player1 if side == "red" else self.player2

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Movement-pattern legality (including the flying-general rule)."""
        return is_legal(self.board.grid, from_row, from_col, to_row, to_col)

    def _do_move(self, fr, fc, tr, tc):
        grid = self.board.grid
        self._last_grid = [row[:] for row in grid]
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        return captured

    def _apply_text(self, text):
        parsed = parse_move(text)
        if parsed is None:
            return False
        fr, fc, tr, tc = parsed
        piece = self.board.grid[fr][fc]
        if piece is None or side_of(piece) != self.side_to_move():
            return False
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        self._do_move(fr, fc, tr, tc)
        return True

    def _restore_last_state(self):
        for r in range(ROWS):
            self.board.grid[r] = list(self._last_grid[r])
        self._last_grid = None

    def process_input(self, text):
        if text.strip().lower() in ("tip", "提示"):
            return self._show_tip()
        parsed = parse_move(text)
        if parsed is None:
            return "走法格式错误，请输入如 b2e2（列 a-i，行 0-9，先起点后终点）"
        fr, fc, tr, tc = parsed
        side = self.side_to_move()
        piece = self.board.grid[fr][fc]
        if piece is None:
            return "起点没有棋子"
        if side_of(piece) != side:
            return "这不是你的棋子"
        if not self._is_valid_move(fr, fc, tr, tc):
            return "该棋子不能这样走（违反走法规则或导致将帅照面）"
        mover = self._player_of_side(side)
        captured = self._do_move(fr, fc, tr, tc)
        self._commit_move(format_move(fr, fc, tr, tc))
        if captured is not None and captured.upper() == "K":
            self._finish(mover, f"{mover.name} 吃掉对方将/帅获胜")
            return None
        opponent_side = "black" if side == "red" else "red"
        if not generate_moves(self.board.grid, opponent_side):
            self._finish(mover, f"{self._player_of_side(opponent_side).name} 无棋可动（困毙），"
                                f"{mover.name} 获胜")
        return None

    def _show_tip(self):
        pieces = sum(1 for row in self.board.grid for p in row if p is not None)
        if pieces > TIP_PIECE_LIMIT:
            return (f"提示仅在残局阶段可用（当前棋子数 {pieces}，需不超过 "
                    f"{TIP_PIECE_LIMIT}）")
        result = best_move(self.board.grid, self.side_to_move(), depth=2)
        if result is None:
            return "当前无可行走法"
        move, score = result
        print(f"【提示】建议走法: {format_move(*move)}（局面评估 {score:+d}，红方视角）")
        return None

    # ----- rendering -----
    def side_label(self):
        return "红方" if self.side_to_move() == "red" else "黑方"

    def render_board(self, style=None):
        style = self._resolve_style(style)
        width = {"compact": 2, "expanded": 4}.get(style, 3)
        lines = ["   " + "".join(_pad(ch, width) for ch in FILES)]
        for r in range(ROWS):
            if r == 5:
                lines.append("   " + "=" * (width * COLS) + "  楚河 漢界")
            cells = []
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is None:
                    text = "+"
                else:
                    text = RED_NAMES.get(piece) or BLACK_NAMES.get(piece, "?")
                cells.append(_pad(text, width))
            lines.append(f"{r:>2} " + "".join(cells).rstrip())
        return "\n".join(lines)
