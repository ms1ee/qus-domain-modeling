"""Chinese chess (xiangqi) game logic."""

import re

from game.base import BaseGame

ROWS = 10
COLS = 9
COL_LETTERS = "abcdefghi"
RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"}
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
ORTHOGONAL = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIAGONAL = ((1, 1), (1, -1), (-1, 1), (-1, -1))
KNIGHT_MOVES = ((-2, -1), (-2, 1), (2, -1), (2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2))
ELEPHANT_MOVES = ((-2, -2), (-2, 2), (2, -2), (2, 2))
SPACING = {"compact": 1, "standard": 2, "expanded": 3}
MATE_SCORE = 100000
INF = float("inf")

# Row 0 = Black's back rank, row 9 = Red's back rank. Uppercase = Red, lowercase = Black.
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


def is_red(piece):
    return piece.isupper()


def inside(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, red):
    if not (3 <= col <= 5):
        return False
    if red:
        return 7 <= row <= 9
    return 0 <= row <= 2


def on_own_half(row, red):
    """Elephants may not cross the river."""
    return row >= 5 if red else row <= 4


class XiangqiBoard:
    """10x9 board. grid[row][col] is a piece code or None."""

    ROWS = ROWS
    COLS = COLS

    def __init__(self, empty=False):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if not empty:
            self.setup_initial()

    def setup_initial(self):
        for r, line in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def in_bounds(self, row, col):
        return inside(row, col)

    def render(self, style="standard"):
        gap = " " * SPACING.get(style, 2)
        width = COLS + (COLS - 1) * len(gap)
        lines = ["   " + gap.join(COL_LETTERS)]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None:
                    cells.append("·")
                elif is_red(piece):
                    cells.append(RED_NAMES[piece])
                else:
                    cells.append(BLACK_NAMES[piece.upper()])
            lines.append(f"{r:>2} " + gap.join(cells))
            if r == 4:
                lines.append("   " + "楚 河".center(width // 2) + "汉 界".center(width - width // 2))
        return "\n".join(lines)


# ----- pure rule functions operating on a grid -----
def pseudo_moves(grid, row, col):
    """Moves allowed by the piece's movement rules, ignoring check."""
    piece = grid[row][col]
    if piece is None:
        return []
    red = is_red(piece)
    kind = piece.upper()
    moves = []

    def can_land(r, c):
        if not inside(r, c):
            return False
        target = grid[r][c]
        return target is None or is_red(target) != red

    if kind == "K":
        for dr, dc in ORTHOGONAL:
            r, c = row + dr, col + dc
            if in_palace(r, c, red) and can_land(r, c):
                moves.append((r, c))
    elif kind == "A":
        for dr, dc in DIAGONAL:
            r, c = row + dr, col + dc
            if in_palace(r, c, red) and can_land(r, c):
                moves.append((r, c))
    elif kind == "E":
        for dr, dc in ELEPHANT_MOVES:
            r, c = row + dr, col + dc
            if not inside(r, c) or not on_own_half(r, red):
                continue
            eye_r, eye_c = row + dr // 2, col + dc // 2
            if grid[eye_r][eye_c] is not None:
                continue
            if can_land(r, c):
                moves.append((r, c))
    elif kind == "H":
        for dr, dc in KNIGHT_MOVES:
            r, c = row + dr, col + dc
            if not inside(r, c):
                continue
            if abs(dr) == 2:
                leg_r, leg_c = row + dr // 2, col
            else:
                leg_r, leg_c = row, col + dc // 2
            if grid[leg_r][leg_c] is not None:
                continue
            if can_land(r, c):
                moves.append((r, c))
    elif kind == "R":
        for dr, dc in ORTHOGONAL:
            r, c = row + dr, col + dc
            while inside(r, c):
                target = grid[r][c]
                if target is None:
                    moves.append((r, c))
                else:
                    if is_red(target) != red:
                        moves.append((r, c))
                    break
                r += dr
                c += dc
    elif kind == "C":
        for dr, dc in ORTHOGONAL:
            r, c = row + dr, col + dc
            while inside(r, c) and grid[r][c] is None:
                moves.append((r, c))
                r += dr
                c += dc
            if not inside(r, c):
                continue
            r += dr
            c += dc
            while inside(r, c) and grid[r][c] is None:
                r += dr
                c += dc
            if inside(r, c) and is_red(grid[r][c]) != red:
                moves.append((r, c))
    elif kind == "P":
        forward = -1 if red else 1
        r, c = row + forward, col
        if can_land(r, c):
            moves.append((r, c))
        crossed = row <= 4 if red else row >= 5
        if crossed:
            for dc in (-1, 1):
                r, c = row, col + dc
                if can_land(r, c):
                    moves.append((r, c))
    return moves


def find_king(grid, red):
    target = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return (r, c)
    return None


def generals_facing(grid):
    red_king = find_king(grid, True)
    black_king = find_king(grid, False)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    low, high = sorted((red_king[0], black_king[0]))
    for r in range(low + 1, high):
        if grid[r][col] is not None:
            return False
    return True


def is_in_check(grid, red):
    king = find_king(grid, red)
    if king is None:
        return False
    if generals_facing(grid):
        return True
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or is_red(piece) == red:
                continue
            if king in pseudo_moves(grid, r, c):
                return True
    return False


def apply_raw(grid, fr, fc, tr, tc):
    piece = grid[fr][fc]
    captured = grid[tr][tc]
    grid[tr][tc] = piece
    grid[fr][fc] = None
    return captured


def undo_raw(grid, fr, fc, tr, tc, captured):
    grid[fr][fc] = grid[tr][tc]
    grid[tr][tc] = captured


def is_legal_move(grid, fr, fc, tr, tc):
    red = is_red(grid[fr][fc])
    captured = apply_raw(grid, fr, fc, tr, tc)
    try:
        return not is_in_check(grid, red)
    finally:
        undo_raw(grid, fr, fc, tr, tc, captured)


def legal_moves(grid, red):
    result = []
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or is_red(piece) != red:
                continue
            for tr, tc in pseudo_moves(grid, r, c):
                if is_legal_move(grid, r, c, tr, tc):
                    result.append((r, c, tr, tc))
    return result


def evaluate(grid):
    """Material evaluation from Red's perspective."""
    score = 0
    for line in grid:
        for piece in line:
            if piece is None:
                continue
            value = PIECE_VALUES[piece.upper()]
            score += value if is_red(piece) else -value
    return score


def search(grid, depth, red, alpha, beta):
    """Minimax with alpha-beta pruning, used only for position tips."""
    if depth == 0:
        return evaluate(grid)
    moves = legal_moves(grid, red)
    if not moves:
        return -MATE_SCORE if red else MATE_SCORE
    if red:
        best = -INF
        for fr, fc, tr, tc in moves:
            captured = apply_raw(grid, fr, fc, tr, tc)
            score = search(grid, depth - 1, False, alpha, beta)
            undo_raw(grid, fr, fc, tr, tc, captured)
            best = max(best, score)
            alpha = max(alpha, best)
            if alpha >= beta:
                break
        return best
    best = INF
    for fr, fc, tr, tc in moves:
        captured = apply_raw(grid, fr, fc, tr, tc)
        score = search(grid, depth - 1, True, alpha, beta)
        undo_raw(grid, fr, fc, tr, tc, captured)
        best = min(best, score)
        beta = min(beta, best)
        if alpha >= beta:
            break
    return best


def suggest_move(grid, red, depth=2):
    """Best move for `red` by minimax search, or None if no legal move."""
    moves = legal_moves(grid, red)
    if not moves:
        return None
    best_move = None
    best_score = -INF if red else INF
    for fr, fc, tr, tc in moves:
        captured = apply_raw(grid, fr, fc, tr, tc)
        score = search(grid, depth - 1, not red, -INF, INF)
        undo_raw(grid, fr, fc, tr, tc, captured)
        if (red and score > best_score) or (not red and score < best_score):
            best_score = score
            best_move = (fr, fc, tr, tc)
    return best_move


def coord_text(row, col):
    return f"{COL_LETTERS[col]}{row}"


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    SIDE_NAMES = {1: "红方", 2: "黑方"}

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.last_move = None

    def _move_error(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        if self.finished:
            return "对局已经结束。"
        if not (inside(from_row, from_col) and inside(to_row, to_col)):
            return "坐标超出棋盘范围。"
        piece = grid[from_row][from_col]
        if piece is None:
            return "起点没有棋子。"
        if is_red(piece) != (self.side_to_move == 1):
            return "这不是你的棋子，请选择当前行棋方的棋子。"
        target = grid[to_row][to_col]
        if target is not None and is_red(target) == is_red(piece):
            return "不能吃掉己方棋子。"
        if (to_row, to_col) not in pseudo_moves(grid, from_row, from_col):
            return "该棋子不能按此方式移动。"
        if not is_legal_move(grid, from_row, from_col, to_row, to_col):
            return "此走法会使己方将帅被攻击，不合法。"
        return None

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return self._move_error(from_row, from_col, to_row, to_col) is None

    # ----- BaseGame hooks -----
    def _text_to_token(self, text):
        normalized = re.sub(r"[\s\-→>]", "", (text or "").lower())
        match = re.fullmatch(r"([a-i])(\d)([a-i])(\d)", normalized)
        if not match:
            raise ValueError("走法格式错误，请输入如 b2e2 的起点与终点（列a-i，行0-9）。")
        fc = COL_LETTERS.index(match.group(1))
        fr = int(match.group(2))
        tc = COL_LETTERS.index(match.group(3))
        tr = int(match.group(4))
        return f"{fr},{fc},{tr},{tc}"

    def _apply_token(self, token):
        try:
            fr, fc, tr, tc = (int(part) for part in token.split(","))
        except ValueError:
            raise ValueError("无效的走子记录。")
        error = self._move_error(fr, fc, tr, tc)
        if error:
            raise ValueError(error)
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = apply_raw(grid, fr, fc, tr, tc)
        previous_last = self.last_move
        self.last_move = (fr, fc, tr, tc)
        return {
            "from": (fr, fc),
            "to": (tr, tc),
            "piece": piece,
            "captured": captured,
            "prev_last": previous_last,
            "king_captured": captured is not None and captured.upper() == "K",
        }

    def _revert(self, info):
        grid = self.board.grid
        fr, fc = info["from"]
        tr, tc = info["to"]
        grid[fr][fc] = info["piece"]
        grid[tr][tc] = info["captured"]
        self.last_move = info["prev_last"]

    def _check_outcome(self, info, mover):
        if info["king_captured"]:
            return mover
        opponent_red = (3 - mover) == 1
        if not legal_moves(self.board.grid, opponent_red):
            return mover
        return None

    def render(self, output_func=print):
        output_func(self.board.render(self.board_style))
        output_func(f"已走 {len(self.move_tokens)} 步 | 轮到: {self.side_name(self.side_to_move)}")
        if self.last_move is not None:
            fr, fc, tr, tc = self.last_move
            output_func(f"上一步: {coord_text(fr, fc)} -> {coord_text(tr, tc)}")
        if is_in_check(self.board.grid, self.side_to_move == 1):
            output_func("⚠ 当前方被将军！")

    def hint_message(self):
        move = suggest_move(self.board.grid, self.side_to_move == 1)
        if move is None:
            return True, "暂无可用提示。"
        fr, fc, tr, tc = move
        return True, f"提示：建议走 {coord_text(fr, fc)} -> {coord_text(tr, tc)}"
