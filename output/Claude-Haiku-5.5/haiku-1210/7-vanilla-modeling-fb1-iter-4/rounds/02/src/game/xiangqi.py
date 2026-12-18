"""Chinese Chess (Xiangqi) game module with rule engine and minimax tips."""
import re

from game.base import BaseGame


ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"}
VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
FILES = "abcdefghi"
TOKEN_RE = re.compile(r"^([a-i])([0-9])([a-i])([0-9])$")
HINT_MIN_MOVES = 30
MATE_SCORE = 100000

# row 0 = Black's back rank, row 9 = Red's back rank. Lowercase = Black, uppercase = Red.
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


def side_of(piece):
    return RED if piece.isupper() else BLACK


def opposite(side):
    return BLACK if side == RED else RED


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(side, row, col):
    if not 3 <= col <= 5:
        return False
    if side == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def crossed_river(side, row):
    return row <= 4 if side == RED else row >= 5


def count_between(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two squares on the same row or column."""
    count = 0
    if fr == tr:
        step = 1 if tc > fc else -1
        for c in range(fc + step, tc, step):
            if grid[fr][c] is not None:
                count += 1
    elif fc == tc:
        step = 1 if tr > fr else -1
        for r in range(fr + step, tr, step):
            if grid[r][fc] is not None:
                count += 1
    return count


def pure_move_ok(grid, fr, fc, tr, tc):
    """Movement rule of each piece, ignoring check/king-facing consequences."""
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    if (fr, fc) == (tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    side = side_of(piece)
    if target is not None and side_of(target) == side:
        return False
    dr = tr - fr
    dc = tc - fc
    adr = abs(dr)
    adc = abs(dc)
    kind = piece.upper()

    if kind == "K":
        return in_palace(side, tr, tc) and adr + adc == 1
    if kind == "A":
        return in_palace(side, tr, tc) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if (side == RED and tr < 5) or (side == BLACK and tr > 4):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None  # blocked eye
    if kind == "H":
        if adr == 2 and adc == 1:
            leg = (fr + dr // 2, fc)
        elif adr == 1 and adc == 2:
            leg = (fr, fc + dc // 2)
        else:
            return False
        return grid[leg[0]][leg[1]] is None  # blocked leg
    if kind == "R":
        return (dr == 0 or dc == 0) and count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if dr != 0 and dc != 0:
            return False
        between = count_between(grid, fr, fc, tr, tc)
        return between == 0 if target is None else between == 1
    if kind == "P":
        forward = -1 if side == RED else 1
        if dr == forward and dc == 0:
            return True
        return dr == 0 and adc == 1 and crossed_river(side, fr)
    return False


def find_king(grid, side):
    target = "K" if side == RED else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def kings_face(grid):
    """True when the two generals face each other on an open file."""
    red = find_king(grid, RED)
    black = find_king(grid, BLACK)
    if red is None or black is None or red[1] != black[1]:
        return False
    col = red[1]
    return all(grid[r][col] is None for r in range(black[0] + 1, red[0]))


def is_attacked(grid, row, col, by_side):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and side_of(piece) == by_side and pure_move_ok(grid, r, c, row, col):
                return True
    return False


def in_check(grid, side):
    """A side without a general on the board cannot be in check."""
    king = find_king(grid, side)
    if king is None:
        return False
    return is_attacked(grid, king[0], king[1], opposite(side))


def apply_move(grid, fr, fc, tr, tc):
    new_grid = [line[:] for line in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def _leaves_safe(grid, side, fr, fc, tr, tc):
    new_grid = apply_move(grid, fr, fc, tr, tc)
    return not kings_face(new_grid) and not in_check(new_grid, side)


def legal_move(grid, side, fr, fc, tr, tc):
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    piece = grid[fr][fc]
    if piece is None or side_of(piece) != side:
        return False
    if not pure_move_ok(grid, fr, fc, tr, tc):
        return False
    return _leaves_safe(grid, side, fr, fc, tr, tc)


def generate_moves(grid, side, legal=True):
    moves = []
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or side_of(piece) != side:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if not pure_move_ok(grid, r, c, tr, tc):
                        continue
                    if not legal or _leaves_safe(grid, side, r, c, tr, tc):
                        moves.append((r, c, tr, tc))
    return moves


def has_legal_move(grid, side):
    return bool(generate_moves(grid, side, legal=True))


def evaluate(grid):
    """Material evaluation from Red's perspective."""
    score = 0
    for line in grid:
        for piece in line:
            if piece is None:
                continue
            value = VALUES[piece.upper()]
            score += value if piece.isupper() else -value
    return score


def search(grid, side, depth):
    """Minimax search. `side` is the side to move."""
    if depth <= 0:
        return evaluate(grid)
    moves = generate_moves(grid, side, legal=True)
    if not moves:
        return -MATE_SCORE if side == RED else MATE_SCORE
    scores = [search(apply_move(grid, *move), opposite(side), depth - 1) for move in moves]
    return max(scores) if side == RED else min(scores)


def best_move(grid, side, depth=2):
    best = None
    best_score = None
    for move in generate_moves(grid, side, legal=True):
        score = search(apply_move(grid, *move), opposite(side), depth - 1)
        if best is None or (side == RED and score > best_score) or (side == BLACK and score < best_score):
            best = move
            best_score = score
    return best, best_score


class XiangqiBoard:
    def __init__(self):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def init_standard_layout(self):
        for r, line in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def render(self, style="standard"):
        sep = {"compact": "", "standard": " ", "expanded": "  "}.get(style, " ")
        lines = ["   " + sep.join(FILES)]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None:
                    cells.append("·")
                elif piece.isupper():
                    cells.append(RED_NAMES[piece])
                else:
                    cells.append(BLACK_NAMES[piece.upper()])
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("    楚 河" + "      " + "汉 界")
            if style == "expanded" and r < ROWS - 1:
                lines.append("")
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.board.init_standard_layout()

    def current_side(self):
        return RED if len(self.move_tokens) % 2 == 0 else BLACK

    def side_label(self):
        return "红方" if self.current_turn() == 1 else "黑方"

    # ---------- coordinates ----------
    def _parse_token(self, text):
        if not isinstance(text, str):
            return None
        match = TOKEN_RE.match(text.strip().lower())
        if not match:
            return None
        fc = FILES.index(match.group(1))
        fr = int(match.group(2))
        tc = FILES.index(match.group(3))
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def _format_token(self, fr, fc, tr, tc):
        return f"{FILES[fc]}{fr}{FILES[tc]}{tr}"

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Validate a move for the piece standing on the source square (its own side)."""
        piece = self.board.get_piece(from_row, from_col) if in_bounds(from_row, from_col) else None
        if piece is None:
            return False
        return legal_move(self.board.grid, side_of(piece), from_row, from_col, to_row, to_col)

    def _execute(self, fr, fc, tr, tc):
        piece = self.board.get_piece(fr, fc)
        self.board.place_piece(fr, fc, None)
        self.board.place_piece(tr, tc, piece)

    def _apply_token(self, token):
        parsed = self._parse_token(token)
        if parsed is None or not self._is_valid_move(*parsed):
            return False
        if side_of(self.board.get_piece(parsed[0], parsed[1])) != self.current_side():
            return False
        self._execute(*parsed)
        self.move_tokens.append(self._format_token(*parsed))
        return True

    # ---------- moves ----------
    def make_move(self, text):
        if self.status != "ongoing":
            return False, "对局未在进行中"
        parsed = self._parse_token(text)
        if parsed is None:
            return False, "坐标格式错误，请使用如 h2e2 的格式（列a-i，行0-9，先列后行）"
        piece = self.board.get_piece(parsed[0], parsed[1])
        if piece is None:
            return False, "起点没有棋子"
        side = self.current_side()
        if side_of(piece) != side:
            return False, "这不是你的棋子，尚未轮到对方走棋"
        if not self._is_valid_move(*parsed):
            return False, "非法走法，请检查棋子规则或是否会导致己方被将军"
        mover = self.current_player()
        captured = self.board.get_piece(parsed[2], parsed[3])
        self._execute(*parsed)
        token = self._format_token(*parsed)
        self.record_move(token)
        message = f"{mover.name} 走子 {token}"
        if captured is not None and captured.upper() == "K":
            self.finish(mover)
            return True, message + "，吃掉对方将帅，获胜！"
        opponent = opposite(side)
        if not has_legal_move(self.board.grid, opponent):
            self.finish(mover)
            return True, message + "，对方无棋可走，判对方负！"
        if in_check(self.board.grid, opponent):
            message += "，将军！"
        return True, message

    def render(self, style=None):
        style = style or self.display_style()
        return self.board.render(style)

    # ---------- minimax tips ----------
    def get_hint(self):
        if self.status != "ongoing":
            return None, "对局已结束"
        if len(self.move_tokens) < HINT_MIN_MOVES:
            return None, f"提示功能仅在对局后期（第 {HINT_MIN_MOVES} 手之后）开放"
        side = self.current_side()
        move, score = best_move(self.board.grid, side, depth=2)
        if move is None:
            return None, "当前无合法走法"
        token = self._format_token(*move)
        return token, f"推荐走法 {token}（两步搜索评估值 {score}）"
