"""Chinese Chess (Xiangqi) module: 9x10 board, 16-piece rule engine and minimax tips."""

import re

from game.base import BaseBattle, DRAW

ROWS = 10
COLS = 9
COLUMN_LETTERS = "abcdefghi"
PIECE_NAMES = {
    "K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵",
    "k": "將", "a": "士", "e": "象", "h": "馬", "r": "車", "c": "砲", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
MATE_SCORE = 100000
TIP_PIECE_THRESHOLD = 16   # tips are offered only in the endgame (few pieces left)
TIP_DEPTH = 2
MAX_MOVES = 300            # move limit after which the game is declared a draw
CELL_WIDTHS = {"compact": 2, "standard": 3, "expanded": 4}
_MOVE_RE = re.compile(r"([a-i])([0-9])-?([a-i])([0-9])")


def parse_move_text(text):
    """Parse 'h2e2' (column a-i, row 0-9) into (from_row, from_col, to_row, to_col)."""
    if not isinstance(text, str):
        return None
    cleaned = text.strip().lower().replace(" ", "")
    match = _MOVE_RE.fullmatch(cleaned)
    if not match:
        return None
    fc = COLUMN_LETTERS.index(match.group(1))
    fr = int(match.group(2))
    tc = COLUMN_LETTERS.index(match.group(3))
    tr = int(match.group(4))
    return fr, fc, tr, tc


def format_move_text(fr, fc, tr, tc):
    return f"{COLUMN_LETTERS[fc]}{fr}{COLUMN_LETTERS[tc]}{tr}"


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, red):
    rows = (7, 8, 9) if red else (0, 1, 2)
    return row in rows and 3 <= col <= 5


def _count_between(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two squares on the same rank or file."""
    count = 0
    if fr == tr:
        step = 1 if tc > fc else -1
        for c in range(fc + step, tc, step):
            if grid[fr][c] is not None:
                count += 1
    else:
        step = 1 if tr > fr else -1
        for r in range(fr + step, tr, step):
            if grid[r][fc] is not None:
                count += 1
    return count


def is_pseudo_legal(grid, fr, fc, tr, tc):
    """Movement rule check for one piece, ignoring whether its own king is left in check."""
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    if fr == tr and fc == tc:
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    red = piece.isupper()
    if target is not None and target.isupper() == red:
        return False

    kind = piece.upper()
    dr = tr - fr
    dc = tc - fc
    adr = abs(dr)
    adc = abs(dc)

    if kind == "K":
        if adr + adc == 1 and in_palace(tr, tc, red):
            return True
        # Flying general: kings facing each other on an open file may capture.
        if adc == 0 and target is not None and target.upper() == "K":
            return _count_between(grid, fr, fc, tr, tc) == 0
        return False

    if kind == "A":
        return adr == 1 and adc == 1 and in_palace(tr, tc, red)

    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if (red and tr < 5) or ((not red) and tr > 4):
            return False  # elephants may not cross the river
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
        return _count_between(grid, fr, fc, tr, tc) == 0

    if kind == "C":
        if fr != tr and fc != tc:
            return False
        between = _count_between(grid, fr, fc, tr, tc)
        if target is None:
            return between == 0
        return between == 1

    if kind == "P":
        forward = -1 if red else 1
        if dr == forward and dc == 0:
            return True
        crossed = (fr <= 4) if red else (fr >= 5)
        return crossed and dr == 0 and adc == 1

    return False


def find_king(grid, red):
    target = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def is_in_check(grid, red):
    king = find_king(grid, red)
    if king is None:
        return True
    kr, kc = king
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece.isupper() != red and is_pseudo_legal(grid, r, c, kr, kc):
                return True
    return False


def is_legal_move(grid, fr, fc, tr, tc):
    """Legal move: obeys piece rules and does not leave the mover's own king attacked."""
    if not is_pseudo_legal(grid, fr, fc, tr, tc):
        return False
    piece = grid[fr][fc]
    red = piece.isupper()
    captured = grid[tr][tc]
    grid[tr][tc] = piece
    grid[fr][fc] = None
    try:
        return not is_in_check(grid, red)
    finally:
        grid[fr][fc] = piece
        grid[tr][tc] = captured


def generate_pseudo_moves(grid, red):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece.isupper() != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_pseudo_legal(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def has_legal_move(grid, red):
    for fr, fc, tr, tc in generate_pseudo_moves(grid, red):
        if is_legal_move(grid, fr, fc, tr, tc):
            return True
    return False


def evaluate(grid, root_red):
    """Material plus a small bonus for crossed soldiers, from root_red's point of view."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            kind = piece.upper()
            red = piece.isupper()
            value = PIECE_VALUES[kind]
            if kind == "P" and ((red and r <= 4) or ((not red) and r >= 5)):
                value += 40
            score += value if red == root_red else -value
    return score


def _minimax(grid, depth, red_to_move, root_red):
    if depth == 0:
        return evaluate(grid, root_red)
    moves = generate_pseudo_moves(grid, red_to_move)
    if not moves:
        return -MATE_SCORE if red_to_move == root_red else MATE_SCORE
    maximizing = red_to_move == root_red
    best = -float("inf") if maximizing else float("inf")
    for fr, fc, tr, tc in moves:
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        try:
            value = _minimax(grid, depth - 1, not red_to_move, root_red)
        finally:
            grid[fr][fc] = piece
            grid[tr][tc] = captured
        if maximizing:
            best = max(best, value)
        else:
            best = min(best, value)
    return best


def best_move(grid, red, depth=TIP_DEPTH):
    """Minimax search over legal root moves. Returns ((fr, fc, tr, tc) | None, score)."""
    best = None
    best_score = -float("inf")
    for fr, fc, tr, tc in generate_pseudo_moves(grid, red):
        if not is_legal_move(grid, fr, fc, tr, tc):
            continue
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        try:
            score = _minimax(grid, depth - 1, not red, red)
        finally:
            grid[fr][fc] = piece
            grid[tr][tc] = captured
        if score > best_score:
            best_score = score
            best = (fr, fc, tr, tc)
    return best, best_score


class XiangqiBoard:
    """9x10 board. grid[row][col]: row 0 = Black's back rank, row 9 = Red's back rank.
    Uppercase = Red, lowercase = Black; None = empty."""

    def __init__(self, setup=True):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        back = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for col, piece in enumerate(back):
            self.place_piece(9, col, piece)
            self.place_piece(0, col, piece.lower())
        for col in (1, 7):
            self.place_piece(7, col, "C")
            self.place_piece(2, col, "c")
        for col in (0, 2, 4, 6, 8):
            self.place_piece(6, col, "P")
            self.place_piece(3, col, "p")

    def place_piece(self, row, col, piece):
        if piece is not None and piece not in PIECE_NAMES:
            raise ValueError(f"invalid xiangqi piece code: {piece!r}")
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render(self, style="standard"):
        width = CELL_WIDTHS.get(style, 3)
        lines = ["   " + "".join(letter.ljust(width) for letter in COLUMN_LETTERS)]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                text = PIECE_NAMES[piece] if piece else "+"
                cells.append(text.ljust(width))
            lines.append(f"{r:>2} " + "".join(cells).rstrip())
            if r == 4:
                lines.append("   " + "楚河汉界".center(COLS * width))
        return "\n".join(lines)


class XiangqiGame(BaseBattle):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    SIDE_NAMES = ("红方", "黑方")
    MOVE_EXAMPLE = "h2e2"
    HELP_TEXT = ("输入走法如 h2e2（列 a-i，行 0-9，即从 h2 走到 e2）；undo 悔棋；"
                 "tip 提示（残局阶段）；forfeit 认输；exit 保存退出")

    def _init_board(self):
        self.board = XiangqiBoard(setup=True)

    @staticmethod
    def _red_for_side(side):
        return side == 0

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
            return False
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    # ----------------------------------------------------- rule-engine hooks
    def parse_move(self, text):
        return parse_move_text(text)

    def move_to_text(self, token):
        return format_move_text(*token)

    def validate_move(self, token):
        fr, fc, tr, tc = token
        piece = self.board.grid[fr][fc]
        if piece is None:
            return "起点没有棋子，请重新输入"
        if piece.isupper() != self._red_for_side(self.side):
            return "这不是你的棋子"
        if not self._is_valid_move(fr, fc, tr, tc):
            return "该走法不符合象棋规则，或会导致己方将帅被将军"
        return None

    def make_move(self, token):
        fr, fc, tr, tc = token
        grid = self.board.grid
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None

    def after_move_message(self, token):
        opponent_red = self._red_for_side(self.side)
        if is_in_check(self.board.grid, opponent_red):
            return "将军！"
        return ""

    def check_game_over(self, token, mover):
        opponent_red = self._red_for_side(1 - mover)
        if not has_legal_move(self.board.grid, opponent_red):
            return mover
        if len(self.moves) >= MAX_MOVES:
            return DRAW
        return None

    def render_board(self):
        return self.board.render(self.style)

    def tip(self):
        pieces = sum(1 for row in self.board.grid for piece in row if piece is not None)
        if pieces > TIP_PIECE_THRESHOLD:
            return f"提示功能仅在残局阶段开放（场上棋子不超过 {TIP_PIECE_THRESHOLD} 枚）"
        red = self._red_for_side(self.side)
        move, _score = best_move(self.board.grid, red, TIP_DEPTH)
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, "tip", f"第 {len(self.moves) + 1} 步请求提示")
        if move is None:
            return "当前没有合法走法"
        return f"参考走法（极小化极大搜索）：{format_move_text(*move)}"
