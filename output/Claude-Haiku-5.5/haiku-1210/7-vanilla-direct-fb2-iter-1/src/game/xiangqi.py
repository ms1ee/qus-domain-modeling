"""Chinese chess (xiangqi) battle module with rule engine and minimax tips."""
import re

from game.base import BaseBattle

ROWS = 10
COLS = 9
COL_LETTERS = "abcdefghi"
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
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
PIECE_VALUES = {"K": 0.0, "A": 2.0, "E": 2.0, "H": 4.0, "R": 9.0, "C": 4.5, "P": 1.0}
MATE_SCORE = 10000.0
TIP_DEPTH = 2
MOVE_PATTERN = re.compile(r"([a-i])([0-9])([a-i])([0-9])")
SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}


# ----- pure rule functions (operate on a 10x9 grid) -----------------------
def _in_palace(row, col, red):
    if red:
        return 7 <= row <= 9 and 3 <= col <= 5
    return 0 <= row <= 2 and 3 <= col <= 5


def _on_own_side(row, red):
    return row >= 5 if red else row <= 4


def _pieces_between(grid, fr, fc, tr, tc):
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


def _raw_move_ok(grid, fr, fc, tr, tc):
    """Movement rule of the piece at (fr, fc), ignoring check legality."""
    if not (0 <= fr < ROWS and 0 <= fc < COLS and 0 <= tr < ROWS and 0 <= tc < COLS):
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
    d_row, d_col = tr - fr, tc - fc
    a_row, a_col = abs(d_row), abs(d_col)
    kind = piece.upper()

    if kind == "K":
        return _in_palace(tr, tc, red) and a_row + a_col == 1
    if kind == "A":
        return _in_palace(tr, tc, red) and a_row == 1 and a_col == 1
    if kind == "E":
        if a_row != 2 or a_col != 2:
            return False
        if not _on_own_side(tr, red):
            return False
        return grid[fr + d_row // 2][fc + d_col // 2] is None
    if kind == "H":
        if (a_row, a_col) not in ((2, 1), (1, 2)):
            return False
        if a_row == 2:
            leg_r, leg_c = fr + d_row // 2, fc
        else:
            leg_r, leg_c = fr, fc + d_col // 2
        return grid[leg_r][leg_c] is None
    if kind in ("R", "C"):
        if d_row != 0 and d_col != 0:
            return False
        between = _pieces_between(grid, fr, fc, tr, tc)
        if kind == "R":
            return between == 0
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        crossed = fr <= 4 if red else fr >= 5
        forward = -1 if red else 1
        if d_row == forward and d_col == 0:
            return True
        if d_row == 0 and a_col == 1:
            return crossed
        return False
    return False


def _find_king(grid, red):
    symbol = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == symbol:
                return r, c
    return None


def _kings_face(grid):
    red_king = _find_king(grid, True)
    black_king = _find_king(grid, False)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    low, high = sorted((red_king[0], black_king[0]))
    return all(grid[r][col] is None for r in range(low + 1, high))


def _is_attacked(grid, row, col, by_red):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece.isupper() == by_red:
                if _raw_move_ok(grid, r, c, row, col):
                    return True
    return False


def _in_check(grid, red):
    king = _find_king(grid, red)
    if king is None:
        return True
    return _is_attacked(grid, king[0], king[1], not red)


def _apply_copy(grid, fr, fc, tr, tc):
    new = [line[:] for line in grid]
    new[tr][tc] = new[fr][fc]
    new[fr][fc] = None
    return new


def _legal_after(grid, fr, fc, tr, tc, red):
    new = _apply_copy(grid, fr, fc, tr, tc)
    return not _kings_face(new) and not _in_check(new, red)


def legal_moves(grid, red):
    """All fully legal moves (from_row, from_col, to_row, to_col) for one side."""
    moves = []
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or piece.isupper() != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if _raw_move_ok(grid, r, c, tr, tc) and _legal_after(grid, r, c, tr, tc, red):
                        moves.append((r, c, tr, tc))
    return moves


def evaluate(grid):
    """Material evaluation from red's point of view (positive favours red)."""
    score = 0.0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            kind = piece.upper()
            value = PIECE_VALUES.get(kind, 0.0)
            if kind == "P":
                if piece.isupper() and r <= 4:
                    value += 1.0
                if not piece.isupper() and r >= 5:
                    value += 1.0
            score += value if piece.isupper() else -value
    return score


def _minimax(grid, red_to_move, depth):
    if depth == 0:
        return evaluate(grid)
    moves = legal_moves(grid, red_to_move)
    if not moves:
        return -MATE_SCORE if red_to_move else MATE_SCORE
    best = None
    for fr, fc, tr, tc in moves:
        score = _minimax(_apply_copy(grid, fr, fc, tr, tc), not red_to_move, depth - 1)
        if best is None or (red_to_move and score > best) or (not red_to_move and score < best):
            best = score
    return best


class XiangqiBoard:
    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        for r, line in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def place_piece(self, row, col, piece):
        """Place a piece code (uppercase red, lowercase black). None clears the cell."""
        self.grid[row][col] = piece


class XiangqiGame(BaseBattle):
    GAME_TYPE = "xiangqi"
    GAME_LABEL = "中国象棋"
    SIDE_LABELS = {1: "红方", 2: "黑方"}
    PARSE_ERROR = "走法格式错误，请输入如 b2 b4（列 a-i，行 0-9，0为黑方底线）"
    HELP_TEXT = (
        "命令说明:\n"
        "  b2 b4     走子（起点 列行 空格 终点 列行）\n"
        "  undo      悔棋（仅可悔最后一步，一次）\n"
        "  forfeit   认输\n"
        "  tip       局势提示（minimax 评估，仅供参考）\n"
        "  log       查看操作日志\n"
        "  exit      保存并返回主菜单\n"
        "规则: 将帅不得照面；无子可走（含困毙）的一方判负。"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ----- coordinates ---------------------------------------------------
    def parse_move(self, text):
        if not isinstance(text, str):
            return None
        compact = text.strip().lower().replace(" ", "")
        match = MOVE_PATTERN.fullmatch(compact)
        if match is None:
            return None
        fc = COL_LETTERS.index(match.group(1))
        fr = int(match.group(2))
        tc = COL_LETTERS.index(match.group(3))
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def format_move(self, params):
        fr, fc, tr, tc = params
        return f"{COL_LETTERS[fc]}{fr}{COL_LETTERS[tc]}{tr}"

    def _fmt_readable(self, params):
        fr, fc, tr, tc = params
        return f"{COL_LETTERS[fc]}{fr} {COL_LETTERS[tc]}{tr}"

    # ----- validity ------------------------------------------------------
    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Rule legality for the piece at the start square (no turn check)."""
        grid = self.board.grid
        if not _raw_move_ok(grid, from_row, from_col, to_row, to_col):
            return False
        red = grid[from_row][from_col].isupper()
        return _legal_after(grid, from_row, from_col, to_row, to_col, red)

    def validate_move(self, params):
        fr, fc, tr, tc = params
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return "起点没有棋子"
        red_mover = self.current == 1
        if piece.isupper() != red_mover:
            return "这不是你的棋子"
        if not _raw_move_ok(grid, fr, fc, tr, tc):
            return "该棋子不能这样走"
        if not _legal_after(grid, fr, fc, tr, tc, red_mover):
            return "此走法会导致己方将帅被将军或双将照面"
        return None

    # ----- rules hooks ---------------------------------------------------
    def apply_move(self, params):
        fr, fc, tr, tc = params
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return (fr, fc, tr, tc, captured)

    def revert_move(self, info):
        fr, fc, tr, tc, captured = info
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured

    def check_result(self, params, mover):
        opponent_red = mover == 2
        if not legal_moves(self.board.grid, opponent_red):
            return mover
        return None

    def after_move_message(self, params, mover):
        opponent_red = mover == 2
        if _in_check(self.board.grid, opponent_red):
            return "将军！"
        return ""

    def show_tip(self):
        grid = self.board.grid
        red = self.current == 1
        moves = legal_moves(grid, red)
        if not moves:
            print("当前无可行走法")
            return
        best_move, best_score = None, None
        for move in moves:
            child = _apply_copy(grid, *move)
            score = _minimax(child, not red, TIP_DEPTH - 1)
            if best_score is None or (red and score > best_score) or (not red and score < best_score):
                best_move, best_score = move, score
        print(f"[提示·仅供参考] 建议走法: {self._fmt_readable(best_move)}  "
              f"局势评估(红方视角): {best_score:+.1f}")

    # ----- display -------------------------------------------------------
    def render(self):
        style = self.config.get_board_style()
        sep = SEPARATORS.get(style, " ")
        grid = self.board.grid
        lines = [f"中国象棋 (风格: {style})  红方(帅): {self.player1.name}  "
                 f"黑方(将): {self.player2.name}"]
        lines.append("  " + sep.join(COL_LETTERS))
        for r in range(ROWS):
            cells = [PIECE_NAMES[grid[r][c]] if grid[r][c] else "·" for c in range(COLS)]
            lines.append(f"{r} " + sep.join(cells))
            if r == 4:
                lines.append("  ~~~~~  楚 河      汉 界  ~~~~~")
        print("\n".join(lines))
