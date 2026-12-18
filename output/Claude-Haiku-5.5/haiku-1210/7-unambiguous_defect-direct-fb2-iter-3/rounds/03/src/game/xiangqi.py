"""Chinese Chess (Xiangqi) battle module with rule engine and minimax tips."""
import re

from game.base import BaseGame

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COLUMN_LETTERS = "ABCDEFGHI"
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
CROSSED_BONUS = 15
MATE_SCORE = 100000
INF = float("inf")
TIP_DEPTH = 2
TIP_MIN_MOVES = 10
MOVE_PATTERN = re.compile(r"^([A-Ia-i])([0-9])\s*-?\s*([A-Ia-i])([0-9])$")


# ---------------------------------------------------------------- helpers
def parse_move(text):
    """Parse 'B2-B4' (or 'B2 B4') into (from_row, from_col, to_row, to_col)."""
    if not isinstance(text, str):
        return None
    m = MOVE_PATTERN.match(text.strip())
    if not m:
        return None
    fc = COLUMN_LETTERS.index(m.group(1).upper())
    fr = int(m.group(2))
    tc = COLUMN_LETTERS.index(m.group(3).upper())
    tr = int(m.group(4))
    return fr, fc, tr, tc


def format_move(fr, fc, tr, tc):
    return f"{COLUMN_LETTERS[fc]}{fr}-{COLUMN_LETTERS[tc]}{tr}"


def color_of(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def in_bounds(r, c):
    return 0 <= r < ROWS and 0 <= c < COLS


def in_palace(color, r, c):
    if not (3 <= c <= 5):
        return False
    return 7 <= r <= 9 if color == RED else 0 <= r <= 2


def own_side(color, r):
    return r >= 5 if color == RED else r <= 4


def crossed_river(color, r):
    return r <= 4 if color == RED else r >= 5


def count_between(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two squares on the same line (-1 if not aligned)."""
    if fr == tr:
        lo, hi = sorted((fc, tc))
        return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
    if fc == tc:
        lo, hi = sorted((fr, tr))
        return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)
    return -1


def pseudo_legal(grid, fr, fc, tr, tc):
    """Movement rule check ignoring whether the mover's own king ends up attacked."""
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    piece = grid[fr][fc]
    if piece is None or (fr, fc) == (tr, tc):
        return False
    color = color_of(piece)
    target = grid[tr][tc]
    if target is not None and color_of(target) == color:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()

    if kind == "K":
        return in_palace(color, tr, tc) and adr + adc == 1
    if kind == "A":
        return in_palace(color, tr, tc) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2 or not own_side(color, tr):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if (adr, adc) == (2, 1):
            leg = (fr + dr // 2, fc)
        elif (adr, adc) == (1, 2):
            leg = (fr, fc + dc // 2)
        else:
            return False
        return grid[leg[0]][leg[1]] is None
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
        forward = -1 if color == RED else 1
        if dr == forward and dc == 0:
            return True
        return crossed_river(color, fr) and dr == 0 and adc == 1
    return False


def find_king(grid, color):
    target = "K" if color == RED else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def kings_face(grid):
    red_king = find_king(grid, RED)
    black_king = find_king(grid, BLACK)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    lo, hi = sorted((red_king[0], black_king[0]))
    return all(grid[r][red_king[1]] is None for r in range(lo + 1, hi))


def is_attacked(grid, r, c, by_color):
    for pr in range(ROWS):
        for pc in range(COLS):
            p = grid[pr][pc]
            if p is not None and color_of(p) == by_color and pseudo_legal(grid, pr, pc, r, c):
                return True
    return False


def in_check(grid, color):
    king = find_king(grid, color)
    if king is None:
        return False
    return is_attacked(grid, king[0], king[1], opposite(color))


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


def safe_after(grid, move, color):
    """True if after the move the mover's king is not attacked and kings do not face."""
    fr, fc, tr, tc = move
    captured = make_move(grid, move)
    try:
        return not in_check(grid, color) and not kings_face(grid)
    finally:
        unmake_move(grid, move, captured)


def legal_moves(grid, color):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or color_of(piece) != color:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if pseudo_legal(grid, fr, fc, tr, tc):
                        move = (fr, fc, tr, tc)
                        if safe_after(grid, move, color):
                            moves.append(move)
    # captures first for better alpha-beta pruning
    moves.sort(key=lambda m: grid[m[2]][m[3]] is None)
    return moves


def evaluate(grid, color):
    """Material-and-advancement score from `color`'s perspective."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            p = grid[r][c]
            if p is None:
                continue
            kind = p.upper()
            value = PIECE_VALUES[kind]
            if kind == "P" and crossed_river(color_of(p), r):
                value += CROSSED_BONUS
            score += value if color_of(p) == color else -value
    return score


def minimax(grid, depth, to_move, root, alpha=-INF, beta=INF):
    """Minimax with alpha-beta pruning. Used only for tips, never for AI moves."""
    if depth == 0:
        return evaluate(grid, root)
    moves = legal_moves(grid, to_move)
    if not moves:
        return -MATE_SCORE if to_move == root else MATE_SCORE
    if to_move == root:
        best = -INF
        for move in moves:
            captured = make_move(grid, move)
            score = minimax(grid, depth - 1, opposite(to_move), root, alpha, beta)
            unmake_move(grid, move, captured)
            best = max(best, score)
            alpha = max(alpha, score)
            if alpha >= beta:
                break
        return best
    best = INF
    for move in moves:
        captured = make_move(grid, move)
        score = minimax(grid, depth - 1, opposite(to_move), root, alpha, beta)
        unmake_move(grid, move, captured)
        best = min(best, score)
        beta = min(beta, score)
        if alpha >= beta:
            break
    return best


# ------------------------------------------------------------------ board
class XiangqiBoard:
    """10x9 board. grid[row][col]: row 0 = Black's back rank, row 9 = Red's back rank.
    Uppercase = Red, lowercase = Black, None = empty."""

    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial_position()

    def setup_initial_position(self):
        back_black = "rheakaehr"
        back_red = "RHEAKAEHR"
        for c, piece in enumerate(back_black):
            self.grid[0][c] = piece
        self.grid[2][1] = "c"
        self.grid[2][7] = "c"
        for c in (0, 2, 4, 6, 8):
            self.grid[3][c] = "p"
            self.grid[6][c] = "P"
        self.grid[7][1] = "C"
        self.grid[7][7] = "C"
        for c, piece in enumerate(back_red):
            self.grid[9][c] = piece

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render(self, style="standard"):
        gap = {"compact": " ", "standard": "  ", "expanded": "   "}.get(style, "  ")
        lines = ["  " + gap.join(f"{letter} " for letter in COLUMN_LETTERS)]
        for r in range(ROWS):
            cells = [PIECE_NAMES[p] if p else "+ " for p in self.grid[r]]
            lines.append(f"{r} " + gap.join(cells))
            if r == 4:
                lines.append("     楚 河          汉 界")
            if style == "expanded" and r < ROWS - 1:
                lines.append("")
        return "\n".join(lines)


# ------------------------------------------------------------------- game
class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    def current_color(self):
        return RED if len(self.move_history) % 2 == 0 else BLACK

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        piece = grid[from_row][from_col] if in_bounds(from_row, from_col) else None
        if piece is None:
            return False
        move = (from_row, from_col, to_row, to_col)
        if not pseudo_legal(grid, from_row, from_col, to_row, to_col):
            return False
        return safe_after(grid, move, color_of(piece))

    def _apply_move(self, text):
        move = parse_move(text)
        if move is None:
            return None
        fr, fc, tr, tc = move
        piece = self.board.grid[fr][fc]
        if piece is None or color_of(piece) != self.current_color():
            return None
        if not self._is_valid_move(fr, fc, tr, tc):
            return None
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        return format_move(fr, fc, tr, tc)

    def render_text(self):
        return self.board.render(self._style())

    def help_text(self):
        return ("指令: 走法（如 B2-B4，列A-I，行0-9）| tip 提示(最后阶段) | "
                "board 显示棋盘 | resign 认输 | quit 保存退出")

    def suggest_moves(self, top_n=3):
        """Minimax-based suggestions for the side to move: list of (score, move text)."""
        grid = self.board.grid
        root = self.current_color()
        results = []
        for move in legal_moves(grid, root):
            captured = make_move(grid, move)
            score = minimax(grid, TIP_DEPTH - 1, opposite(root), root)
            unmake_move(grid, move, captured)
            results.append((score, format_move(*move)))
        results.sort(key=lambda item: item[0], reverse=True)
        return results[:top_n]

    def handle_command(self, cmd):
        if cmd in ("tip", "提示"):
            self.show_tips()
            return True
        if cmd in ("board", "棋盘"):
            self.render_board()
            return True
        return False

    def show_tips(self):
        if len(self.move_history) < TIP_MIN_MOVES:
            print(f"提示功能仅在对局进行到最后阶段（已走满{TIP_MIN_MOVES}步后）启用，"
                  f"当前已走 {len(self.move_history)} 步。")
            return
        suggestions = self.suggest_moves()
        if not suggestions:
            print("当前无可走步。")
            return
        print("提示（基于极小极大搜索的局势评估）：")
        for score, text in suggestions:
            print(f"  推荐 {text}  评估分 {score}")

    def handle_move_input(self, text):
        if self.finished:
            return
        if parse_move(text) is None:
            print("输入错误：走法格式应为 起点-终点，例如 B2-B4（列A-I，行0-9）。")
            return
        mover = self.current_player()
        canonical = self._apply_move(text)
        if canonical is None:
            print("走法不合法：请检查棋子归属与走子规则，以及是否导致己方将帅被攻击或照面。")
            return
        self._commit(canonical)
        print(f"{mover.name} 走子 {canonical}")
        self.render_board()
        grid = self.board.grid
        opp = self.current_color()
        if not legal_moves(grid, opp):
            kind = "checkmate" if in_check(grid, opp) else "stalemate"
            self._finish(mover, kind)
        elif in_check(grid, opp):
            print("将军！")
