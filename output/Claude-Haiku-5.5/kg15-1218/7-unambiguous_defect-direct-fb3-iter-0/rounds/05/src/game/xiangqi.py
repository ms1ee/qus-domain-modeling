"""Chinese chess (xiangqi) on a 9x10 board with full piece rules and special endgame rules."""
import re

from game.base_game import BaseBattle

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
INF = float("inf")
MATE_SCORE = 100000

RED_NAMES = {"K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵"}
BLACK_NAMES = {"k": "將", "a": "士", "e": "象", "h": "馬", "r": "車", "c": "砲", "p": "卒"}
PIECE_NAMES = {**RED_NAMES, **BLACK_NAMES}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 50, "P": 10}
SPACING = {"compact": "", "standard": " ", "expanded": "  "}

# Row 0 is Black's back rank (top), row 9 is Red's back rank (bottom).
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

_MOVE_RE = re.compile(r"\s*([a-iA-I])\s*(\d)\s*[-\s>]*\s*([a-iA-I])\s*(\d)\s*")


# ---------------- pure rule engine ----------------
def color_of(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opponent(color):
    return BLACK if color == RED else RED


def in_board(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, color):
    if not 3 <= col <= 5:
        return False
    return 0 <= row <= 2 if color == BLACK else 7 <= row <= 9


def on_own_side(row, color):
    return row >= 5 if color == RED else row <= 4


def crossed_river(row, color):
    return row <= 4 if color == RED else row >= 5


def count_between(grid, from_row, from_col, to_row, to_col):
    """Number of pieces strictly between two squares on the same row or column."""
    count = 0
    if from_row == to_row:
        step = 1 if to_col > from_col else -1
        for c in range(from_col + step, to_col, step):
            if grid[from_row][c] is not None:
                count += 1
    elif from_col == to_col:
        step = 1 if to_row > from_row else -1
        for r in range(from_row + step, to_row, step):
            if grid[r][from_col] is not None:
                count += 1
    return count


def find_piece(grid, code):
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == code:
                return r, c
    return None


def kings_face(grid):
    red_king = find_piece(grid, "K")
    black_king = find_piece(grid, "k")
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    return count_between(grid, red_king[0], red_king[1], black_king[0], black_king[1]) == 0


def pseudo_legal(grid, from_row, from_col, to_row, to_col):
    """Movement rule for the piece on (from_row, from_col), ignoring self-check."""
    if not (in_board(from_row, from_col) and in_board(to_row, to_col)):
        return False
    if (from_row, from_col) == (to_row, to_col):
        return False
    piece = grid[from_row][from_col]
    if piece is None:
        return False
    target = grid[to_row][to_col]
    color = color_of(piece)
    if target is not None and color_of(target) == color:
        return False
    d_row = to_row - from_row
    d_col = to_col - from_col
    abs_r, abs_c = abs(d_row), abs(d_col)
    kind = piece.upper()

    if kind == "K":
        return in_palace(to_row, to_col, color) and abs_r + abs_c == 1
    if kind == "A":
        return in_palace(to_row, to_col, color) and abs_r == 1 and abs_c == 1
    if kind == "E":
        if abs_r != 2 or abs_c != 2:
            return False
        if not on_own_side(to_row, color):
            return False
        return grid[from_row + d_row // 2][from_col + d_col // 2] is None
    if kind == "H":
        if not ((abs_r == 2 and abs_c == 1) or (abs_r == 1 and abs_c == 2)):
            return False
        if abs_r == 2:
            leg = (from_row + d_row // 2, from_col)
        else:
            leg = (from_row, from_col + d_col // 2)
        return grid[leg[0]][leg[1]] is None
    if kind == "R":
        if d_row != 0 and d_col != 0:
            return False
        return count_between(grid, from_row, from_col, to_row, to_col) == 0
    if kind == "C":
        if d_row != 0 and d_col != 0:
            return False
        between = count_between(grid, from_row, from_col, to_row, to_col)
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if color == RED else 1
        if d_row == forward and d_col == 0:
            return True
        if crossed_river(from_row, color) and d_row == 0 and abs_c == 1:
            return True
        return False
    return False


def is_attacked(grid, row, col, by_color):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and color_of(piece) == by_color and pseudo_legal(grid, r, c, row, col):
                return True
    return False


def in_check(grid, color):
    pos = find_piece(grid, "K" if color == RED else "k")
    if pos is None:
        return False
    return is_attacked(grid, pos[0], pos[1], opponent(color))


def copy_grid(grid):
    return [row[:] for row in grid]


def apply_on_copy(grid, from_row, from_col, to_row, to_col):
    new_grid = copy_grid(grid)
    new_grid[to_row][to_col] = new_grid[from_row][from_col]
    new_grid[from_row][from_col] = None
    return new_grid


def is_legal_move(grid, from_row, from_col, to_row, to_col):
    if not pseudo_legal(grid, from_row, from_col, to_row, to_col):
        return False
    color = color_of(grid[from_row][from_col])
    new_grid = apply_on_copy(grid, from_row, from_col, to_row, to_col)
    return not in_check(new_grid, color) and not kings_face(new_grid)


def iter_legal_moves(grid, color):
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or color_of(piece) != color:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if pseudo_legal(grid, fr, fc, tr, tc) and is_legal_move(grid, fr, fc, tr, tc):
                        yield (fr, fc), (tr, tc)


def evaluate(grid, root_color):
    """Static evaluation: material plus small positional bonuses, from root_color's perspective."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            color = color_of(piece)
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P" and crossed_river(r, color):
                value += 15
            if kind in ("H", "C", "R") and 2 <= c <= 6:
                value += 3
            score += value if color == RED else -value
    return score if root_color == RED else -score


def minimax(grid, depth, side, root_color, alpha=-INF, beta=INF):
    """Minimax with alpha-beta pruning. Used only to produce tips, never as an opponent."""
    if depth == 0:
        return evaluate(grid, root_color)
    maximizing = side == root_color
    best = -INF if maximizing else INF
    has_move = False
    for (fr, fc), (tr, tc) in iter_legal_moves(grid, side):
        has_move = True
        child = apply_on_copy(grid, fr, fc, tr, tc)
        value = minimax(child, depth - 1, opponent(side), root_color, alpha, beta)
        if maximizing:
            best = max(best, value)
            alpha = max(alpha, best)
        else:
            best = min(best, value)
            beta = min(beta, best)
        if alpha >= beta:
            break
    if not has_move:
        return -MATE_SCORE if maximizing else MATE_SCORE
    return best


def best_move(grid, color, depth=2):
    best = None
    best_score = -INF
    for move in iter_legal_moves(grid, color):
        (fr, fc), (tr, tc) = move
        child = apply_on_copy(grid, fr, fc, tr, tc)
        score = minimax(child, depth - 1, opponent(color), color)
        if best is None or score > best_score:
            best, best_score = move, score
    if best is None:
        return None
    return best, best_score


# ---------------- board ----------------
class XiangqiBoard:
    def __init__(self, empty=False):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if not empty:
            self.setup_initial()

    def setup_initial(self):
        self.grid = [[None if ch == "." else ch for ch in line] for line in INITIAL_LAYOUT]

    def place_piece(self, row, col, piece):
        if piece is not None and piece not in PIECE_NAMES:
            raise ValueError(f"未知棋子代码: {piece!r}")
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render(self, style="standard"):
        sep = SPACING.get(style, " ")
        use_names = style != "compact"
        lines = ["    " + sep.join("abcdefghi")]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None:
                    cells.append("+")
                elif use_names:
                    cells.append(PIECE_NAMES[piece])
                else:
                    cells.append(piece)
            lines.append(f"{r:>3} " + sep.join(cells))
            if r == 4:
                lines.append("    ～～～～ 楚河   汉界 ～～～～")
        return "\n".join(lines)


# ---------------- game ----------------
class XiangqiGame(BaseBattle):
    game_type = "xiangqi"
    format_hint = "走子格式错误，请输入如 b2-b4（列a-i，行0-9）"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    @staticmethod
    def _coords(canon):
        """Returns (from_row, from_col, to_row, to_col) for a canonical move such as 'b2-b4'."""
        return int(canon[1]), ord(canon[0]) - ord("a"), int(canon[4]), ord(canon[3]) - ord("a")

    @staticmethod
    def _format(from_row, from_col, to_row, to_col):
        return f"{chr(ord('a') + from_col)}{from_row}-{chr(ord('a') + to_col)}{to_row}"

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    def is_in_check(self, color):
        """color: 'red' or 'black'."""
        return in_check(self.board.grid, color)

    def kings_facing(self):
        return kings_face(self.board.grid)

    def has_legal_moves(self, color):
        return any(True for _ in iter_legal_moves(self.board.grid, color))

    # ---- BaseBattle hooks ----
    def side_name(self, index):
        return "红方" if index == 0 else "黑方"

    def render_board(self, style="standard"):
        return self.board.render(style)

    def _normalize(self, text):
        if not isinstance(text, str):
            return None
        match = _MOVE_RE.fullmatch(text)
        if not match:
            return None
        return (f"{match.group(1).lower()}{match.group(2)}-"
                f"{match.group(3).lower()}{match.group(4)}")

    def _apply(self, canon, mover):
        from_row, from_col, to_row, to_col = self._coords(canon)
        grid = self.board.grid
        mover_color = RED if mover == 0 else BLACK
        piece = grid[from_row][from_col]
        if piece is None:
            return False, "起点没有棋子", None
        if color_of(piece) != mover_color:
            return False, "只能移动己方棋子", None
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False, "不符合走子规则，或会导致己方将帅被攻击/将帅照面", None
        captured = grid[to_row][to_col]
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        side = opponent(mover_color)
        name = self.player_by_index(mover).name
        if captured is not None and captured.upper() == "K":
            return True, f"{name} 吃掉将帅，获胜", "win"
        if not self.has_legal_moves(side):
            if in_check(grid, side):
                return True, f"{name} 将死对方，获胜", "win"
            return True, f"对方无子可动（困毙），{name} 获胜", "win"
        message = f"{name} 走 {canon}"
        if in_check(grid, side):
            message += "，将军！"
        return True, message, None

    def _snapshot(self):
        return copy_grid(self.board.grid)

    def _restore(self, snapshot):
        self.board.grid = copy_grid(snapshot)

    def get_warning(self):
        if self.finished:
            return ""
        color = RED if self.turn == 0 else BLACK
        if in_check(self.board.grid, color):
            king = "帥" if color == RED else "將"
            return f"警告：你的{king}正被攻击！"
        return ""

    def get_tip(self):
        """Tip computed with minimax (depth 2). Only used for hints, never as an AI player."""
        if self.finished:
            return ""
        color = RED if self.turn == 0 else BLACK
        result = best_move(self.board.grid, color, depth=2)
        if result is None:
            return "没有可行走法"
        (fr, fc), (tr, tc) = result[0]
        return f"提示（极小化极大搜索，深度2）：建议走 {self._format(fr, fc, tr, tc)}"
