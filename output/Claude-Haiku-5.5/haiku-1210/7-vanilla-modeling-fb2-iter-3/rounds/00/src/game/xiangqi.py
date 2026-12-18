"""Chinese Chess (Xiangqi) battle module on a 9x10 board with a full movement rule engine."""

import re

from game.base import BaseBattle

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COLUMN_LETTERS = "abcdefghi"
MOVE_PATTERN = re.compile(r"^([a-i])(\d)([a-i])(\d)$")
PIECE_NAMES_RED = {"K": "帅", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵"}
PIECE_NAMES_BLACK = {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"}
PIECE_VALUES = {"K": 10000, "R": 900, "C": 450, "H": 400, "E": 200, "A": 200, "P": 100}
MATE_SCORE = 100000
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


# ----------------------------------------------------------------- rules
def side_of(piece):
    return RED if piece.isupper() else BLACK


def opposite(side):
    return BLACK if side == RED else RED


def in_palace(side, row, col):
    if not (3 <= col <= 5):
        return False
    if side == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def _count_between(grid, fr, fc, tr, tc):
    if fr == tr:
        lo, hi = sorted((fc, tc))
        return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
    lo, hi = sorted((fr, tr))
    return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)


def _find_king(grid, side):
    target = "K" if side == RED else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def kings_face(grid):
    """True when both generals are on the same file with no piece between them."""
    red_king = _find_king(grid, RED)
    black_king = _find_king(grid, BLACK)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    lo, hi = sorted((red_king[0], black_king[0]))
    return all(grid[r][col] is None for r in range(lo + 1, hi))


def geometry_ok(grid, fr, fc, tr, tc):
    """Movement rule of the piece at (fr, fc) to (tr, tc), ignoring self-check."""
    piece = grid[fr][fc]
    if piece is None:
        return False
    if not (0 <= tr < ROWS and 0 <= tc < COLS):
        return False
    if (fr, fc) == (tr, tc):
        return False
    side = side_of(piece)
    target = grid[tr][tc]
    if target is not None and side_of(target) == side:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()

    if kind == "K":
        return in_palace(side, tr, tc) and adr + adc == 1
    if kind == "A":
        return in_palace(side, tr, tc) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if side == RED and tr < 5:
            return False
        if side == BLACK and tr > 4:
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if (adr, adc) not in ((2, 1), (1, 2)):
            return False
        if adr == 2:
            leg = (fr + dr // 2, fc)
        else:
            leg = (fr, fc + dc // 2)
        return grid[leg[0]][leg[1]] is None
    if kind in ("R", "C"):
        if dr != 0 and dc != 0:
            return False
        between = _count_between(grid, fr, fc, tr, tc)
        if kind == "R":
            return between == 0
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if side == RED else 1
        if dr == forward and dc == 0:
            return True
        crossed = (side == RED and fr < 5) or (side == BLACK and fr > 4)
        return crossed and dr == 0 and adc == 1
    return False


def is_in_check(grid, side):
    """True when the general of `side` is attacked (or missing)."""
    king = _find_king(grid, side)
    if king is None:
        return True
    kr, kc = king
    for r in range(ROWS):
        for c in range(COLS):
            p = grid[r][c]
            if p is not None and side_of(p) != side and geometry_ok(grid, r, c, kr, kc):
                return True
    return False


def apply_on_copy(grid, fr, fc, tr, tc):
    new = [row[:] for row in grid]
    new[tr][tc] = new[fr][fc]
    new[fr][fc] = None
    return new


def is_legal_move(grid, fr, fc, tr, tc):
    """Full legality: geometry, no own general left in check, generals not facing."""
    if not all(0 <= v < n for v, n in ((fr, ROWS), (tr, ROWS), (fc, COLS), (tc, COLS))):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    if not geometry_ok(grid, fr, fc, tr, tc):
        return False
    new = apply_on_copy(grid, fr, fc, tr, tc)
    if kings_face(new):
        return False
    if is_in_check(new, side_of(piece)):
        return False
    return True


def pseudo_moves(grid, side):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or side_of(piece) != side:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if geometry_ok(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def legal_moves(grid, side):
    return [m for m in pseudo_moves(grid, side) if is_legal_move(grid, *m)]


def has_legal_move(grid, side):
    return any(is_legal_move(grid, *m) for m in pseudo_moves(grid, side))


# ------------------------------------------------------- evaluation / AI
def evaluate(grid, root_side):
    """Material plus small positional terms; positive means good for root_side."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            side = side_of(piece)
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P":
                crossed = (side == RED and r < 5) or (side == BLACK and r > 4)
                if crossed:
                    value += 30
            elif kind in ("H", "C"):
                value += 5 * (4 - abs(c - 4))
            score += value if side == RED else -value
    return score if root_side == RED else -score


def _apply_and_search(grid, fr, fc, tr, tc, depth, side, root_side):
    return _minimax(apply_on_copy(grid, fr, fc, tr, tc), depth - 1, opposite(side), root_side)


def _minimax(grid, depth, side, root_side):
    if depth == 0:
        return evaluate(grid, root_side)
    moves = pseudo_moves(grid, side)
    if not moves:
        return -MATE_SCORE if side == root_side else MATE_SCORE
    maximizing = side == root_side
    best = None
    for fr, fc, tr, tc in moves:
        value = _apply_and_search(grid, fr, fc, tr, tc, depth, side, root_side)
        if best is None or (maximizing and value > best) or (not maximizing and value < best):
            best = value
    return best


def suggest_move(grid, side, depth=2):
    """Minimax-based tip. Returns ((fr, fc, tr, tc), score) or None."""
    best_move = None
    best_score = None
    for fr, fc, tr, tc in legal_moves(grid, side):
        value = _apply_and_search(grid, fr, fc, tr, tc, depth, side, side)
        if best_score is None or value > best_score:
            best_move, best_score = (fr, fc, tr, tc), value
    if best_move is None:
        return None
    return best_move, best_score


# ----------------------------------------------------------------- board
def piece_symbol(piece, style):
    if piece is None:
        return "+" if style == "compact" else "·"
    if style == "compact":
        return piece
    kind = piece.upper()
    if piece.isupper():
        return PIECE_NAMES_RED[kind]
    return PIECE_NAMES_BLACK[kind]


class XiangqiBoard:
    """10 rows x 9 columns. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank."""

    def __init__(self, setup=True):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        for r, line in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece; piece None clears the cell."""
        self.grid[row][col] = piece

    def copy(self):
        board = XiangqiBoard(setup=False)
        board.grid = [row[:] for row in self.grid]
        return board

    def find_king(self, side):
        return _find_king(self.grid, side)

    def render(self, style="standard"):
        sep = "   " if style == "expanded" else " "
        lines = ["   " + sep.join(COLUMN_LETTERS)]
        for r in range(ROWS):
            symbols = [piece_symbol(self.grid[r][c], style) for c in range(COLS)]
            lines.append(f"{r:>2} " + sep.join(symbols))
            if r == 4:
                lines.append("      楚  河" + "          " + "汉  界")
            if style == "expanded":
                lines.append("")
        return "\n".join(lines)


# ----------------------------------------------------------------- game
class XiangqiGame(BaseBattle):
    """Xiangqi battle. Red (uppercase) is player1 and moves first; Black is player2."""

    GAME_TYPE = "xiangqi"
    TITLE = "中国象棋"
    TIP_MIN_MOVES = 10
    TIP_DEPTH = 2

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ----------------------------------------------------------- helpers
    def current_side(self):
        return RED if len(self.history) % 2 == 0 else BLACK

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    @staticmethod
    def _parse_move(text):
        cleaned = re.sub(r"[\s\-]", "", text or "").lower()
        match = MOVE_PATTERN.match(cleaned)
        if not match:
            return None
        fc = COLUMN_LETTERS.index(match.group(1))
        fr = int(match.group(2))
        tc = COLUMN_LETTERS.index(match.group(3))
        tr = int(match.group(4))
        return fr, fc, tr, tc

    @staticmethod
    def _token(fr, fc, tr, tc):
        return f"{COLUMN_LETTERS[fc]}{fr}{COLUMN_LETTERS[tc]}{tr}"

    def _place(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        self.history.append((fr, fc, tr, tc, piece, captured))

    def _revert(self, record):
        fr, fc, tr, tc, piece, captured = record
        self.board.grid[fr][fc] = piece
        self.board.grid[tr][tc] = captured

    def token_of(self, record):
        return self._token(record[0], record[1], record[2], record[3])

    def _replay_token(self, token):
        move = self._parse_move(token)
        if move is None or not self._is_valid_move(*move):
            raise ValueError(f"对局记录损坏，无法恢复走法: {token}")
        self._place(*move)

    # ----------------------------------------------------------- display
    def _show_status(self):
        print()
        print(self.board.render(self.display_style()))
        side = self.current_side()
        side_name = "红方" if side == RED else "黑方"
        last = "无" if not self.history else self.token_of(self.history[-1])
        check = " | 当前被将军" if is_in_check(self.board.grid, side) else ""
        print(
            f"第 {len(self.history) + 1} 手 | 轮到: {self.current_player().name} ({side_name})"
            f" | 上一手: {last}{check}"
        )

    def _print_help(self):
        print("输入走法：起点列字母+行号+终点列字母+行号，例如 b2b9（列 a-i，行 0-9，0 为黑方底线）。")
        print("命令: undo=悔棋(仅一步)  giveup=认输  tip=提示  save=暂存退出  help=帮助")

    def _show_tip(self):
        if len(self.history) < self.TIP_MIN_MOVES:
            print(f"对局步数不足 {self.TIP_MIN_MOVES} 步，暂不提供提示。")
            return
        result = suggest_move(self.board.grid, self.current_side(), self.TIP_DEPTH)
        if result is None:
            print("当前没有合法走法。")
            return
        (fr, fc, tr, tc), score = result
        print(
            f"提示（极小化极大搜索，深度 {self.TIP_DEPTH}）：建议走 "
            f"{self._token(fr, fc, tr, tc)}，局面评分 {score}"
        )

    def _prompt(self):
        return f"[{self.current_player().name}] 请输入走法 (如 b2b9) 或命令: "

    # -------------------------------------------------------------- loop
    def _play(self):
        while True:
            self._show_status()
            text = input(self._prompt()).strip()
            command = text.lower()
            if command in ("save", "quit", "暂存", "暂存退出"):
                return self._suspend()
            if command in ("undo", "悔棋"):
                self._undo()
                continue
            if command in ("giveup", "forfeit", "认输"):
                loser = self.current_player()
                self._log("FORFEIT", f"{loser.name} 认输")
                print(f"{loser.name} 认输，{self.opponent_of(loser).name} 获胜。")
                return self._finish(self.opponent_of(loser), "forfeit")
            if command in ("tip", "提示"):
                self._show_tip()
                continue
            if command in ("help", "帮助", "?"):
                self._print_help()
                continue
            move = self._parse_move(text)
            if move is None:
                print("走法格式错误，请输入如 b2b9 的格式（列 a-i，行 0-9）。")
                continue
            if not self._is_valid_move(*move):
                print("走法不合法：请检查棋子走法、是否被挡、是否使己方被将军或将帅照面。")
                continue
            mover = self.current_player()
            mover_side = self.current_side()
            self._place(*move)
            self._log("MOVE", f"{mover.name} 走 {self.token_of(self.history[-1])}")
            self._note_move()
            opponent_side = opposite(mover_side)
            if not has_legal_move(self.board.grid, opponent_side):
                if is_in_check(self.board.grid, opponent_side):
                    print(f"将死！{mover.name} 获胜！")
                else:
                    print(f"对方无子可动（困毙），{mover.name} 获胜！")
                return self._finish(mover, "win")
            if is_in_check(self.board.grid, opponent_side):
                print("将军！")
            self.undo_available = True
