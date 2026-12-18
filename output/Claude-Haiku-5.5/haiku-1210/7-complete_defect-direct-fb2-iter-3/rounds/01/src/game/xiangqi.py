"""Chinese Chess (Xiangqi) battle module on a 9x10 board."""
import re

from .base import BaseGame

ROWS = 10
COLS = 9
RED_SIDE = 0
MATE_SCORE = 100000
INF = float("inf")
PIECE_LETTERS = "KAEHRCP"
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
CELL_WIDTH = {"compact": 1, "standard": 2, "expanded": 3}


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, red):
    if not (3 <= col <= 5):
        return False
    return 7 <= row <= 9 if red else 0 <= row <= 2


def on_own_half(row, red):
    return row >= 5 if red else row <= 4


def count_between(grid, fr, fc, tr, tc):
    count = 0
    if fr == tr:
        for c in range(min(fc, tc) + 1, max(fc, tc)):
            if grid[fr][c] is not None:
                count += 1
    else:
        for r in range(min(fr, tr) + 1, max(fr, tr)):
            if grid[r][fc] is not None:
                count += 1
    return count


def pseudo_legal(grid, fr, fc, tr, tc):
    """Movement rule check ignoring whether the own king is left in check."""
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)) or (fr, fc) == (tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    red = piece.isupper()
    target = grid[tr][tc]
    if target is not None and target.isupper() == red:
        return False
    dr = tr - fr
    dc = tc - fc
    adr = abs(dr)
    adc = abs(dc)
    kind = piece.upper()

    if kind == "K":
        return adr + adc == 1 and in_palace(tr, tc, red)
    if kind == "A":
        return adr == 1 and adc == 1 and in_palace(tr, tc, red)
    if kind == "E":
        if adr != 2 or adc != 2 or not on_own_half(tr, red):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
            return False
        if adr == 2:
            leg_r, leg_c = fr + dr // 2, fc
        else:
            leg_r, leg_c = fr, fc + dc // 2
        return grid[leg_r][leg_c] is None
    if kind == "R":
        if dr != 0 and dc != 0:
            return False
        return count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if dr != 0 and dc != 0:
            return False
        between = count_between(grid, fr, fc, tr, tc)
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if red else 1
        if dr == forward and dc == 0:
            return True
        crossed = fr <= 4 if red else fr >= 5
        return crossed and dr == 0 and adc == 1
    return False


def find_king(grid, red):
    target = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def kings_facing(grid):
    red_king = find_king(grid, True)
    black_king = find_king(grid, False)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    lo, hi = sorted((red_king[0], black_king[0]))
    for r in range(lo + 1, hi):
        if grid[r][col] is not None:
            return False
    return True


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
        return True
    return is_attacked(grid, king[0], king[1], not red)


def leaves_king_safe(grid, fr, fc, tr, tc):
    piece = grid[fr][fc]
    red = piece.isupper()
    captured = grid[tr][tc]
    grid[tr][tc] = piece
    grid[fr][fc] = None
    try:
        return not in_check(grid, red) and not kings_facing(grid)
    finally:
        grid[fr][fc] = piece
        grid[tr][tc] = captured


def generate_moves(grid, red):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece.isupper() != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if pseudo_legal(grid, fr, fc, tr, tc) and leaves_king_safe(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def evaluate(grid):
    """Material plus a small river-crossing bonus, from Red's point of view."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            value = PIECE_VALUES[piece.upper()]
            if piece.upper() == "P" and on_own_half(r, not piece.isupper()) is False:
                value += 5
            if piece.isupper():
                score += value
            else:
                score -= value
    return score


def _do_move(grid, move):
    fr, fc, tr, tc = move
    captured = grid[tr][tc]
    grid[tr][tc] = grid[fr][fc]
    grid[fr][fc] = None
    return captured


def _undo_move(grid, move, captured):
    fr, fc, tr, tc = move
    grid[fr][fc] = grid[tr][tc]
    grid[tr][tc] = captured


def minimax(grid, depth, red_to_move, alpha, beta):
    if depth == 0:
        return evaluate(grid)
    moves = generate_moves(grid, red_to_move)
    if not moves:
        return -MATE_SCORE if red_to_move else MATE_SCORE
    if red_to_move:
        best = -INF
        for move in moves:
            captured = _do_move(grid, move)
            score = minimax(grid, depth - 1, False, alpha, beta)
            _undo_move(grid, move, captured)
            best = max(best, score)
            alpha = max(alpha, best)
            if alpha >= beta:
                break
        return best
    best = INF
    for move in moves:
        captured = _do_move(grid, move)
        score = minimax(grid, depth - 1, True, alpha, beta)
        _undo_move(grid, move, captured)
        best = min(best, score)
        beta = min(beta, best)
        if alpha >= beta:
            break
    return best


def best_move(grid, red, depth=2):
    """Return (move, score) chosen by minimax; (None, None) if no legal move."""
    moves = generate_moves(grid, red)
    if not moves:
        return None, None
    chosen = None
    chosen_score = None
    for move in moves:
        captured = _do_move(grid, move)
        score = minimax(grid, depth - 1, not red, -INF, INF)
        _undo_move(grid, move, captured)
        if chosen_score is None or (red and score > chosen_score) or (not red and score < chosen_score):
            chosen, chosen_score = move, score
    return chosen, chosen_score


class XiangqiBoard:
    """9 columns x 10 rows. grid[row][col]; row 0 = Black's back rank, row 9 = Red's."""

    ROWS = ROWS
    COLS = COLS

    def __init__(self, empty=False):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if not empty:
            self.setup_initial()

    def setup_initial(self):
        back = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for c, piece in enumerate(back):
            self.grid[9][c] = piece
            self.grid[0][c] = piece.lower()
        self.grid[7][1] = self.grid[7][7] = "C"
        self.grid[2][1] = self.grid[2][7] = "c"
        for c in (0, 2, 4, 6, 8):
            self.grid[6][c] = "P"
            self.grid[3][c] = "p"

    def place_piece(self, row, col, piece):
        if not in_bounds(row, col):
            raise IndexError(f"position out of range: {row}, {col}")
        if piece is None or piece == "":
            self.grid[row][col] = None
            return
        if not isinstance(piece, str) or len(piece) != 1 or piece.upper() not in PIECE_LETTERS:
            raise ValueError(f"invalid xiangqi piece: {piece!r}")
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def move_piece(self, fr, fc, tr, tc):
        self.grid[tr][tc] = self.grid[fr][fc]
        self.grid[fr][fc] = None

    def snapshot(self):
        return [list(r) for r in self.grid]

    def restore(self, snap):
        self.grid = [list(r) for r in snap]

    def render_lines(self, style="standard"):
        width = CELL_WIDTH.get(style, 2)

        def cell(piece):
            if piece is None:
                return "+" + " " * (width - 1)
            if style == "compact":
                return piece
            if style == "standard":
                return piece + " "
            return PIECE_NAMES[piece] + " "

        lines = ["   " + "".join(chr(65 + c).ljust(width) for c in range(COLS))]
        for r in range(ROWS):
            row_text = "".join(cell(self.grid[r][c]) for c in range(COLS))
            lines.append(f"{r:>2} " + row_text.rstrip())
            if r == 4:
                spaces = max(1, COLS * width - 8)
                lines.append("   " + "楚河" + " " * spaces + "汉界")
        return lines


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    TITLE = "中国象棋"
    SIDE_NAMES = ("红方", "黑方")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)

    def create_board(self):
        return XiangqiBoard()

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
            return False
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        if not pseudo_legal(grid, from_row, from_col, to_row, to_col):
            return False
        return leaves_king_safe(grid, from_row, from_col, to_row, to_col)

    # ----- BaseGame hooks -----
    def parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = re.fullmatch(r"\s*([A-Ia-i])(\d)\s*[-\s>,]*\s*([A-Ia-i])(\d)\s*", text)
        if not match:
            return None
        fc = ord(match.group(1).upper()) - ord("A")
        fr = int(match.group(2))
        tc = ord(match.group(3).upper()) - ord("A")
        tr = int(match.group(4))
        return (fr, fc, tr, tc)

    def is_legal(self, move):
        fr, fc, tr, tc = move
        piece = self.board.get_piece(fr, fc) if in_bounds(fr, fc) else None
        if piece is None:
            return False
        if piece.isupper() != (self.side == RED_SIDE):
            return False
        return self._is_valid_move(fr, fc, tr, tc)

    def apply_move(self, move, mover):
        self.board.move_piece(*move)

    def move_to_token(self, move):
        fr, fc, tr, tc = move
        return f"{chr(65 + fc)}{fr}-{chr(65 + tc)}{tr}"

    def warnings_after_move(self, move, mover):
        red_to_move = self.side == RED_SIDE
        if in_check(self.board.grid, red_to_move):
            return [f"【提示】{self.SIDE_NAMES[self.side]}被将军！"]
        return []

    def check_end(self, move, mover):
        red_to_move = self.side == RED_SIDE
        if not generate_moves(self.board.grid, red_to_move):
            return (mover, "对方被将死或困毙，无棋可走")
        return None

    def show_tip(self):
        red = self.side == RED_SIDE
        move, score = best_move(self.board.grid, red, depth=2)
        if move is None:
            print("当前无合法走法。")
            return
        token = self.move_to_token(move)
        print(f"【提示】极小化极大搜索（深度2）建议：{token}，"
              f"局面评分（红方视角）{int(score):+d}。提示仅供参考，不参与AI对战。")
