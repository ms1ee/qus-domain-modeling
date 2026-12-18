"""Chinese Chess (Xiangqi) battle module on a 9x10 board.

Rows: row 0 is Black's back rank, row 9 is Red's back rank.
Columns: 0..8 labelled a..i.
Pieces: uppercase = Red, lowercase = Black.
K king, A advisor, E elephant, H horse, R chariot, C cannon, P soldier.
"""

import re
from dataclasses import dataclass

from game.base import BaseGame, render_grid


ROWS = 10
COLS = 9
FILE_LABELS = "abcdefghi"
RED_PIECES = "KAEHRCP"
BLACK_PIECES = "kaehrcp"
VALID_PIECES = frozenset(RED_PIECES + BLACK_PIECES)
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
WIN_SCORE = 100000.0
MAX_MOVES = 300
TIP_MIN_MOVES = 10
MOVE_PATTERN = re.compile(r"^([a-iA-I])\s*(\d)\s*-?\s*([a-iA-I])\s*(\d)$")


@dataclass
class MinimaxEvaluation:
    score: float
    tip_text: str


# ----------------------------------------------------------------------
# Pure helpers operating on a grid (list of lists)
# ----------------------------------------------------------------------
def is_red(piece):
    return piece is not None and piece.isupper()


def in_board(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, red):
    if not (3 <= col <= 5):
        return False
    return 7 <= row <= 9 if red else 0 <= row <= 2


def on_own_side(row, red):
    return row >= 5 if red else row <= 4


def crossed_river(row, red):
    return row <= 4 if red else row >= 5


def parse_move(text):
    """Parse 'b7e7' (or 'b7 e7' / 'b7-e7') into (from_row, from_col, to_row, to_col)."""
    if not isinstance(text, str):
        return None
    match = MOVE_PATTERN.match(text.strip())
    if match is None:
        return None
    from_col = FILE_LABELS.index(match.group(1).lower())
    from_row = int(match.group(2))
    to_col = FILE_LABELS.index(match.group(3).lower())
    to_row = int(match.group(4))
    return from_row, from_col, to_row, to_col


def count_between(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two squares on the same row or column."""
    count = 0
    if fr == tr:
        step = 1 if tc > fc else -1
        for col in range(fc + step, tc, step):
            if grid[fr][col] is not None:
                count += 1
    elif fc == tc:
        step = 1 if tr > fr else -1
        for row in range(fr + step, tr, step):
            if grid[row][fc] is not None:
                count += 1
    return count


def piece_can_move(grid, fr, fc, tr, tc):
    """Movement rule engine for all piece types (no king-safety check)."""
    if not (in_board(fr, fc) and in_board(tr, tc)):
        return False
    piece = grid[fr][fc]
    if piece is None or (fr, fc) == (tr, tc):
        return False
    target = grid[tr][tc]
    red = is_red(piece)
    if target is not None and is_red(target) == red:
        return False

    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()

    if kind == "K":
        return in_palace(tr, tc, red) and adr + adc == 1
    if kind == "A":
        return in_palace(tr, tc, red) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2 or not on_own_side(tr, red):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if (adr, adc) == (2, 1):
            leg_row, leg_col = fr + dr // 2, fc
        elif (adr, adc) == (1, 2):
            leg_row, leg_col = fr, fc + dc // 2
        else:
            return False
        return grid[leg_row][leg_col] is None
    if kind == "R":
        if dr != 0 and dc != 0:
            return False
        return count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if dr != 0 and dc != 0:
            return False
        between = count_between(grid, fr, fc, tr, tc)
        return between == 0 if target is None else between == 1
    if kind == "P":
        forward = -1 if red else 1
        if dr == forward and dc == 0:
            return True
        return dr == 0 and adc == 1 and crossed_river(fr, red)
    return False


def find_king(grid, red):
    target = "K" if red else "k"
    for row in range(ROWS):
        for col in range(COLS):
            if grid[row][col] == target:
                return row, col
    return None


def is_in_check(grid, red):
    """True when the king of `red` side is attacked (including the flying-general rule)."""
    king = find_king(grid, red)
    if king is None:
        return False
    kr, kc = king
    enemy_king = find_king(grid, not red)
    if enemy_king is not None and enemy_king[1] == kc:
        if count_between(grid, enemy_king[0], enemy_king[1], kr, kc) == 0:
            return True
    for row in range(ROWS):
        for col in range(COLS):
            piece = grid[row][col]
            if piece is not None and is_red(piece) != red:
                if piece_can_move(grid, row, col, kr, kc):
                    return True
    return False


def apply_move(grid, fr, fc, tr, tc):
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def is_valid_move(grid, fr, fc, tr, tc):
    """Full legality check: movement rules plus leaving own king safe."""
    if not (in_board(fr, fc) and in_board(tr, tc)):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    if not piece_can_move(grid, fr, fc, tr, tc):
        return False
    new_grid = apply_move(grid, fr, fc, tr, tc)
    return not is_in_check(new_grid, is_red(piece))


def _iter_legal_moves(grid, red):
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or is_red(piece) != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_valid_move(grid, fr, fc, tr, tc):
                        yield fr, fc, tr, tc


def legal_moves(grid, red):
    return list(_iter_legal_moves(grid, red))


def has_legal_move(grid, red):
    return next(_iter_legal_moves(grid, red), None) is not None


def evaluate(grid):
    """Material evaluation from Red's perspective (positive favours Red)."""
    score = 0.0
    for row in grid:
        for piece in row:
            if piece is None:
                continue
            value = PIECE_VALUES[piece.upper()]
            score += value if is_red(piece) else -value
    return score


def minimax(grid, depth, red_to_move):
    """Plain minimax search over legal moves with a material evaluation."""
    if depth <= 0:
        return evaluate(grid)
    moves = legal_moves(grid, red_to_move)
    if not moves:
        return -WIN_SCORE if red_to_move else WIN_SCORE
    values = [
        minimax(apply_move(grid, fr, fc, tr, tc), depth - 1, not red_to_move)
        for fr, fc, tr, tc in moves
    ]
    return max(values) if red_to_move else min(values)


def best_move(grid, red, depth=2):
    """Return ((fr, fc, tr, tc), score) for the best move, or (None, None)."""
    best = None
    best_score = None
    for move in legal_moves(grid, red):
        score = minimax(apply_move(grid, *move), depth - 1, not red)
        if best_score is None or (red and score > best_score) or (not red and score < best_score):
            best, best_score = move, score
    return best, best_score


# ----------------------------------------------------------------------
# Board and game
# ----------------------------------------------------------------------
class XiangqiBoard:
    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial_layout()

    def setup_initial_layout(self):
        back_rank = "rheakaehr"
        for col, piece in enumerate(back_rank):
            self.grid[0][col] = piece
            self.grid[9][col] = piece.upper()
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not in_board(row, col):
            raise IndexError(f"position out of bounds: {row}, {col}")
        if piece is not None and piece not in VALID_PIECES:
            raise ValueError(f"unknown xiangqi piece: {piece!r}")
        self.grid[row][col] = piece

    def render(self, style="standard"):
        cells = [
            ["·" if self.grid[r][c] is None else self.grid[r][c] for c in range(COLS)]
            for r in range(ROWS)
        ]
        extra = {4: "          楚 河                汉 界"}
        return render_grid(cells, list(FILE_LABELS), [str(i) for i in range(ROWS)], style, extra)


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    SIDE_LABELS = ("红方", "黑方")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ------------------------------------------------------------------
    # Rules
    # ------------------------------------------------------------------
    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return is_valid_move(self.board.grid, from_row, from_col, to_row, to_col)

    def _parse_move(self, text):
        return parse_move(text)

    def _is_valid_target(self, target):
        fr, fc, tr, tc = target
        piece = self.board.get_piece(fr, fc)
        if piece is None or is_red(piece) != (self.side_to_move == 0):
            return False
        return self._is_valid_move(fr, fc, tr, tc)

    def _format_target(self, target):
        fr, fc, tr, tc = target
        return f"{FILE_LABELS[fc]}{fr}{FILE_LABELS[tc]}{tr}"

    # ------------------------------------------------------------------
    # Move execution
    # ------------------------------------------------------------------
    def _perform(self, target):
        fr, fc, tr, tc = target
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        return {"from": (fr, fc), "to": (tr, tc), "piece": piece, "captured": captured}

    def _undo_perform(self, record):
        fr, fc = record["from"]
        tr, tc = record["to"]
        grid = self.board.grid
        grid[fr][fc] = record["piece"]
        grid[tr][tc] = record["captured"]

    def _is_win(self, record):
        mover_red = record["side"] == 0
        grid = self.board.grid
        opponent_red = not mover_red
        if find_king(grid, opponent_red) is None:
            return True
        return not has_legal_move(grid, opponent_red)

    def _is_draw(self):
        return len(self.notations) >= MAX_MOVES

    def _post_move_hint(self):
        if self.last_record is None:
            return ""
        mover_red = self.last_record["side"] == 0
        if is_in_check(self.board.grid, not mover_red):
            return "  将军！"
        return ""

    # ------------------------------------------------------------------
    # Tips (minimax, only once the game has reached the tip window)
    # ------------------------------------------------------------------
    def get_tip_evaluation(self):
        """Minimax-based tip. Tips are enabled once TIP_MIN_MOVES moves have been played."""
        if len(self.notations) < TIP_MIN_MOVES:
            return MinimaxEvaluation(
                0.0,
                f"提示功能在对局进行到第{TIP_MIN_MOVES}步后启用（当前{len(self.notations)}步）",
            )
        red = self.side_to_move == 0
        move, score = best_move(self.board.grid, red, depth=2)
        if move is None:
            return MinimaxEvaluation(0.0, "当前无合法走法")
        notation = self._format_target(move)
        return MinimaxEvaluation(
            score,
            f"建议走法：{notation}（局面评分 {score:+.0f}，正值对红方有利）",
        )

    def _tip_text(self):
        return self.get_tip_evaluation().tip_text

    # ------------------------------------------------------------------
    # Messages and rendering
    # ------------------------------------------------------------------
    def _invalid_message(self, text):
        target = self._parse_move(text)
        if target is None:
            return "走法格式错误，请输入如 b7e7（列 a-i，行 0-9，起点后接终点）"
        fr, fc, _, _ = target
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            return "起点没有棋子"
        if is_red(piece) != (self.side_to_move == 0):
            return "该棋子不属于当前走棋方"
        return "该走法不符合规则，或会使己方将帅陷入被攻击状态"

    def _legend(self):
        return (
            "图例：大写=红方 小写=黑方 ·=空位 | K帅/将 A仕/士 E相/象 H马 R车 C炮 P兵/卒"
            " | 走法如 b7e7（起点列行 + 终点列行）"
        )

    def _render_board(self, style):
        return self.board.render(style)
