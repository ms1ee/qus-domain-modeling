"""Chinese Chess (Xiangqi) rule engine, board and battle session."""
import re
from dataclasses import dataclass

from game.base import BaseBattle, render_grid

ROWS = 10
COLS = 9
FILE_LABELS = "abcdefghi"
RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"}
PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MATE_SCORE = 100000
INF = float("inf")
TIP_PIECE_THRESHOLD = 10
MOVE_RE = re.compile(r"^\s*([a-iA-I])(\d)\s*[-\s]?\s*([a-iA-I])(\d)\s*$")


@dataclass
class SituationEvaluation:
    score: float
    depth: int
    suggestedMove: str


# ----- board geometry helpers -----
def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, red):
    rows = range(7, 10) if red else range(0, 3)
    return 3 <= col <= 5 and row in rows


def count_between(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two squares on the same row or column."""
    count = 0
    if fr == tr:
        for c in range(min(fc, tc) + 1, max(fc, tc)):
            if grid[fr][c] is not None:
                count += 1
    elif fc == tc:
        for r in range(min(fr, tr) + 1, max(fr, tr)):
            if grid[r][fc] is not None:
                count += 1
    return count


def color_of(piece):
    return "R" if piece.isupper() else "B"


def piece_symbol(piece):
    if piece is None:
        return "+"
    names = RED_NAMES if piece.isupper() else BLACK_NAMES
    return names.get(piece.upper(), "?")


# ----- movement rules -----
def pseudo_legal(grid, fr, fc, tr, tc):
    """Piece movement rules only (no check/self-check filtering)."""
    if not all(isinstance(v, int) for v in (fr, fc, tr, tc)):
        return False
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    if (fr, fc) == (tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    red = piece.isupper()
    if target is not None and target.isupper() == red:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()

    if kind == "K":
        # Flying general: kings facing on an open file may capture each other.
        if target is not None and target.upper() == "K" and dc == 0 \
                and count_between(grid, fr, fc, tr, tc) == 0:
            return True
        return in_palace(tr, tc, red) and adr + adc == 1
    if kind == "A":
        return in_palace(tr, tc, red) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if (red and tr < 5) or ((not red) and tr > 4):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if adr == 2 and adc == 1:
            leg_r, leg_c = fr + dr // 2, fc
        elif adr == 1 and adc == 2:
            leg_r, leg_c = fr, fc + dc // 2
        else:
            return False
        return grid[leg_r][leg_c] is None
    if kind == "R":
        return (dr == 0 or dc == 0) and count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if dr != 0 and dc != 0:
            return False
        between = count_between(grid, fr, fc, tr, tc)
        return between == 0 if target is None else between == 1
    if kind == "P":
        forward = -1 if red else 1
        if dr == forward and dc == 0:
            return True
        crossed = fr <= 4 if red else fr >= 5
        return crossed and dr == 0 and adc == 1
    return False


def find_king(grid, red):
    symbol = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == symbol:
                return r, c
    return None


def kings_face(grid):
    red_king = find_king(grid, True)
    black_king = find_king(grid, False)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    return count_between(grid, red_king[0], red_king[1], black_king[0], black_king[1]) == 0


def is_attacked(grid, row, col, by_red):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece.isupper() == by_red:
                if pseudo_legal(grid, r, c, row, col):
                    return True
    return False


def in_check(grid, red):
    king = find_king(grid, red)
    if king is None:
        return False
    return is_attacked(grid, king[0], king[1], not red) or kings_face(grid)


def make_move(grid, move):
    fr, fc, tr, tc = move
    captured = grid[tr][tc]
    grid[tr][tc] = grid[fr][fc]
    grid[fr][fc] = None
    return captured


def unmake_move(grid, move, captured):
    fr, fc, tr, tc = move
    grid[fr][fc] = grid[tr][tc]
    grid[tr][tc] = captured


def leaves_king_safe(grid, move, red):
    captured = make_move(grid, move)
    try:
        return not in_check(grid, red)
    finally:
        unmake_move(grid, move, captured)


def legal_moves(grid, red):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece.isupper() != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if pseudo_legal(grid, fr, fc, tr, tc):
                        move = (fr, fc, tr, tc)
                        if leaves_king_safe(grid, move, red):
                            moves.append(move)
    return moves


def move_notation(move):
    fr, fc, tr, tc = move
    return f"{FILE_LABELS[fc]}{fr}{FILE_LABELS[tc]}{tr}"


def evaluate(grid):
    """Static evaluation from Red's perspective (material plus soldier advancement)."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P":
                crossed = (piece.isupper() and r <= 4) or (piece.islower() and r >= 5)
                if crossed:
                    value += 10
            score += value if piece.isupper() else -value
    return score


def _search(grid, red, depth, alpha, beta):
    """Minimax with alpha-beta pruning. Returns the score from Red's perspective."""
    if depth <= 0:
        return evaluate(grid)
    moves = legal_moves(grid, red)
    if not moves:
        # The side that cannot move loses (stalemate counts as a loss).
        return -(MATE_SCORE + depth) if red else (MATE_SCORE + depth)
    if red:
        best = -INF
        for move in moves:
            captured = make_move(grid, move)
            value = _search(grid, False, depth - 1, alpha, beta)
            unmake_move(grid, move, captured)
            if value > best:
                best = value
            if best > alpha:
                alpha = best
            if alpha >= beta:
                break
        return best
    best = INF
    for move in moves:
        captured = make_move(grid, move)
        value = _search(grid, True, depth - 1, alpha, beta)
        unmake_move(grid, move, captured)
        if value < best:
            best = value
        if best < beta:
            beta = best
        if alpha >= beta:
            break
    return best


def best_move(grid, red, depth=2):
    """Best move for the side to move using minimax; returns SituationEvaluation or None."""
    moves = legal_moves(grid, red)
    if not moves:
        return None
    best_value = None
    best = None
    for move in moves:
        captured = make_move(grid, move)
        value = _search(grid, not red, depth - 1, -INF, INF)
        unmake_move(grid, move, captured)
        side_value = value if red else -value
        if best_value is None or side_value > best_value:
            best_value, best = side_value, move
    return SituationEvaluation(score=best_value, depth=depth, suggestedMove=move_notation(best))


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank."""

    rows = ROWS
    columns = COLS

    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        back = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for col, piece in enumerate(back):
            self.grid[9][col] = piece
            self.grid[0][col] = piece.lower()
        self.grid[7][1] = "C"
        self.grid[7][7] = "C"
        self.grid[2][1] = "c"
        self.grid[2][7] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        if in_bounds(row, col):
            return self.grid[row][col]
        return None

    def count_pieces(self):
        """Count non-king pieces on the board."""
        return sum(1 for row in self.grid for p in row if p is not None and p.upper() != "K")


class XiangqiGame(BaseBattle):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    SIDES = ("R", "B")
    SIDE_NAMES = {"R": "红方", "B": "黑方"}
    SUPPORTS_TIP = True

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        if not all(isinstance(v, int) for v in (from_row, from_col, to_row, to_col)):
            return False
        if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        if not pseudo_legal(grid, from_row, from_col, to_row, to_col):
            return False
        move = (from_row, from_col, to_row, to_col)
        return leaves_king_safe(grid, move, piece.isupper())

    def _apply_move(self, text):
        match = MOVE_RE.match(text or "")
        if not match:
            raise ValueError("走法格式无效，请输入如 b2b4 的格式（列 a-i，行 0-9）。")
        fc = FILE_LABELS.index(match.group(1).lower())
        fr = int(match.group(2))
        tc = FILE_LABELS.index(match.group(3).lower())
        tr = int(match.group(4))
        grid = self.board.grid
        if not in_bounds(fr, fc) or not in_bounds(tr, tc):
            raise ValueError("坐标超出棋盘范围。")
        piece = grid[fr][fc]
        side = self.side_to_move()
        if piece is None:
            raise ValueError("起点没有棋子。")
        if color_of(piece) != side:
            raise ValueError("这不是当前方的棋子。")
        if not self._is_valid_move(fr, fc, tr, tc):
            raise ValueError("该走法不符合规则（或会导致己方被将军或将帅照面）。")
        move = (fr, fc, tr, tc)
        captured = make_move(grid, move)
        notation = move_notation(move)
        next_side = self.SIDES[(len(self.move_history) + 1) % 2]
        if (captured is not None and captured.upper() == "K") or \
                not legal_moves(grid, next_side == "R"):
            # Capturing the king, checkmate, or stalemate: the side to move loses.
            self.finished = True
            self.winner_side = side
        return notation

    def _post_move_hint(self):
        if self.finished:
            return ""
        if in_check(self.board.grid, self.side_to_move() == "R"):
            return "将军！"
        return ""

    def _render(self):
        cells = [[piece_symbol(p) for p in row] for row in self.board.grid]
        row_labels = [str(i) for i in range(ROWS)]
        return render_grid(cells, list(FILE_LABELS), row_labels, self.display_style(), river_after=4)

    def evaluate_position(self, depth=2):
        """Minimax evaluation of the current position for the side to move."""
        return best_move(self.board.grid, self.side_to_move() == "R", depth)

    def _tip_text(self):
        if self.board.count_pieces() > TIP_PIECE_THRESHOLD:
            return f"提示功能仅在残局开放（非将帅棋子不超过 {TIP_PIECE_THRESHOLD} 枚）。"
        evaluation = self.evaluate_position(depth=2)
        if evaluation is None:
            return "当前方没有合法走法。"
        return (f"建议走法: {evaluation.suggestedMove}"
                f"（评分 {evaluation.score:+.0f}，搜索深度 {evaluation.depth}）")
