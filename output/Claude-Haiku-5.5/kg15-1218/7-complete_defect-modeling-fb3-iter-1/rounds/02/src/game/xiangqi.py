"""Chinese chess (Xiangqi) rules engine, board and interaction.

Board: grid[row][col], 10 rows x 9 columns. Row 0 is Black's back rank,
row 9 is Red's back rank. Uppercase pieces are Red, lowercase are Black.
Piece codes: K king, A advisor, E elephant, H horse, R chariot, C cannon, P soldier.
"""
from game.base_game import BaseGame

ROWS = 10
COLS = 9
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
PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
PIECE_NAMES = {
    "K": ("帅", "将"), "A": ("仕", "士"), "E": ("相", "象"), "H": ("马", "马"),
    "R": ("车", "车"), "C": ("炮", "炮"), "P": ("兵", "卒"),
}
MATE_SCORE = 100000
TIP_DEPTH = 2
COLUMN_LETTERS = "abcdefghi"
_STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}


def is_red(piece):
    return piece.isupper()


def in_palace(row, col, red):
    if not (3 <= col <= 5):
        return False
    if red:
        return 7 <= row <= 9
    return 0 <= row <= 2


def _count_between(grid, fr, fc, tr, tc):
    """Count pieces strictly between two squares on a straight line (-1 if not straight)."""
    if fr == tr:
        step = 1 if tc > fc else -1
        return sum(1 for c in range(fc + step, tc, step) if grid[fr][c] is not None)
    if fc == tc:
        step = 1 if tr > fr else -1
        return sum(1 for r in range(fr + step, tr, step) if grid[r][fc] is not None)
    return -1


def pseudo_move_ok(grid, fr, fc, tr, tc):
    """Movement-rule check only (does not test whether own king is left in check)."""
    if not (0 <= fr < ROWS and 0 <= fc < COLS and 0 <= tr < ROWS and 0 <= tc < COLS):
        return False
    piece = grid[fr][fc]
    if piece is None or (fr == tr and fc == tc):
        return False
    target = grid[tr][tc]
    red = is_red(piece)
    if target is not None and is_red(target) == red:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()

    if kind == "K":
        if target is not None and target.upper() == "K" and fc == tc:
            # flying general: kings facing each other on an open file
            return _count_between(grid, fr, fc, tr, tc) == 0
        return in_palace(tr, tc, red) and adr + adc == 1
    if kind == "A":
        return in_palace(tr, tc, red) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if red and tr < 5:
            return False
        if not red and tr > 4:
            return False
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
        return (dr == 0 or dc == 0) and _count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if dr != 0 and dc != 0:
            return False
        between = _count_between(grid, fr, fc, tr, tc)
        return between == 0 if target is None else between == 1
    if kind == "P":
        forward = -1 if red else 1
        crossed = fr <= 4 if red else fr >= 5
        if dr == forward and dc == 0:
            return True
        return crossed and dr == 0 and adc == 1
    return False


def find_king(grid, red):
    target = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def is_square_attacked(grid, row, col, by_red):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and is_red(piece) == by_red and \
                    pseudo_move_ok(grid, r, c, row, col):
                return True
    return False


def in_check(grid, red):
    king = find_king(grid, red)
    if king is None:
        return False
    return is_square_attacked(grid, king[0], king[1], not red)


def is_legal_move(grid, fr, fc, tr, tc):
    """Movement rules plus the requirement that the mover's own king is not left in check."""
    if not pseudo_move_ok(grid, fr, fc, tr, tc):
        return False
    piece = grid[fr][fc]
    red = is_red(piece)
    captured = grid[tr][tc]
    grid[tr][tc] = piece
    grid[fr][fc] = None
    try:
        return not in_check(grid, red)
    finally:
        grid[fr][fc] = piece
        grid[tr][tc] = captured


def legal_moves(grid, red):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or is_red(piece) != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_legal_move(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def apply_move_copy(grid, move):
    fr, fc, tr, tc = move
    new_grid = [line[:] for line in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def evaluate(grid, root_red):
    """Material evaluation from the perspective of root_red, with a river-crossing soldier bonus."""
    score = 0
    for r, line in enumerate(grid):
        for piece in line:
            if piece is None:
                continue
            red = is_red(piece)
            kind = piece.upper()
            value = PIECE_VALUES.get(kind, 0)
            if kind == "P":
                if (red and r <= 4) or (not red and r >= 5):
                    value += 5
            score += value if red == root_red else -value
    return score


def minimax(grid, depth, red_to_move, root_red):
    """Plain minimax used only for tips and review (never for computer moves)."""
    if depth == 0:
        return evaluate(grid, root_red)
    moves = legal_moves(grid, red_to_move)
    if not moves:
        if in_check(grid, red_to_move):
            return -MATE_SCORE if red_to_move == root_red else MATE_SCORE
        return 0
    maximizing = red_to_move == root_red
    best = None
    for move in moves:
        value = minimax(apply_move_copy(grid, move), depth - 1, not red_to_move, root_red)
        if best is None or (maximizing and value > best) or (not maximizing and value < best):
            best = value
    return best


def best_move(grid, red, depth=TIP_DEPTH):
    """Return (best move tuple, score) for the side to move, or (None, None)."""
    best = None
    best_score = None
    for move in legal_moves(grid, red):
        value = minimax(apply_move_copy(grid, move), depth - 1, not red, red)
        if best_score is None or value > best_score:
            best, best_score = move, value
    return best, best_score


class XiangqiBoard:
    """10x9 board with grid[row][col]; None means empty."""

    rows = ROWS
    columns = COLS

    def __init__(self, setup_initial=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup_initial:
            self.setup_initial()

    def setup_initial(self):
        for r, line in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            return False
        self.grid[row][col] = piece
        return True

    def snapshot(self):
        return [line[:] for line in self.grid]

    def restore(self, state):
        self.grid = [line[:] for line in state]

    def render(self, style="standard"):
        sep = _STYLE_SEPARATORS.get(style, " ")
        use_names = style != "compact"
        lines = ["   " + sep.join(COLUMN_LETTERS)]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None:
                    cells.append("+")
                elif use_names:
                    names = PIECE_NAMES.get(piece.upper(), ("?", "?"))
                    cells.append(names[0] if is_red(piece) else names[1])
                else:
                    cells.append(piece)
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("    楚  河        汉  界")
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    """Two-player Chinese chess. player1 plays Red (first), player2 plays Black."""

    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    RIVER_POSITION = "楚河汉界（第4行与第5行之间）"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.position_history = []     # list of (grid before move, mover turn)
        self.is_king_in_check = False

    def side_label(self, turn):
        return "红方" if turn == 0 else "黑方"

    @property
    def current_side(self):
        return "red" if self.current_turn == 0 else "black"

    @staticmethod
    def to_notation(fr, fc, tr, tc):
        return f"{COLUMN_LETTERS[fc]}{fr}{COLUMN_LETTERS[tc]}{tr}"

    @staticmethod
    def parse_notation(text):
        """Parse 'b2e2' (also 'b2-e2' or 'b2 e2') into (fr, fc, tr, tc), or None."""
        if text is None:
            return None
        t = text.strip().lower().replace("-", "").replace(" ", "")
        if len(t) != 4:
            return None
        c1, r1, c2, r2 = t
        if c1 not in COLUMN_LETTERS or c2 not in COLUMN_LETTERS:
            return None
        if r1 not in "0123456789" or r2 not in "0123456789":
            return None
        return int(r1), COLUMN_LETTERS.index(c1), int(r2), COLUMN_LETTERS.index(c2)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return False
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    def apply_move(self, fr, fc, tr, tc):
        if self.finished:
            return False, "对局已结束"
        if not (self.board.in_bounds(fr, fc) and self.board.in_bounds(tr, tc)):
            return False, "坐标超出棋盘范围"
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False, "起点没有棋子"
        red = is_red(piece)
        if red != (self.current_turn == 0):
            return False, f"现在轮到{self.side_label(self.current_turn)}走棋"
        if not self._is_valid_move(fr, fc, tr, tc):
            if not pseudo_move_ok(grid, fr, fc, tr, tc):
                return False, "该走法不符合此棋子的走法规则"
            return False, "该走法会使己方将帅陷入被将军状态"

        mover_turn = self.current_turn
        self._take_snapshot()
        self.position_history.append(([line[:] for line in grid], mover_turn))
        notation = self.to_notation(fr, fc, tr, tc)
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        self._record_move(notation)
        self.current_turn = 1 - mover_turn

        next_red = not red
        self.is_king_in_check = in_check(grid, next_red)
        if not legal_moves(grid, next_red):
            result = "checkmate" if self.is_king_in_check else "stalemate"
            self._finish(mover_turn, result)
            return True, (f"{notation}：{'将死' if result == 'checkmate' else '困毙（象棋中困毙判负）'}，"
                          f"{self._pname(self.player_for_turn(mover_turn))} 获胜")
        message = f"走子 {notation}"
        if self.is_king_in_check:
            message += "，将军！"
        return True, message

    def apply_input(self, text):
        parsed = self.parse_notation(text)
        if parsed is None:
            return False, "走法格式错误，请输入如 b2e2 的走法（列 a-i，行 0-9，0 为黑方底线）"
        return self.apply_move(*parsed)

    def undo(self):
        ok, msg = super().undo()
        if ok:
            if self.position_history:
                self.position_history.pop()
            self.is_king_in_check = in_check(self.board.grid, self.current_turn == 0)
        return ok, msg

    def show_tip(self):
        if self.finished:
            return "对局已结束"
        move, score = best_move(self.board.grid, self.current_turn == 0)
        if move is None:
            return "当前无合法走法"
        return f"提示：推荐走法 {self.to_notation(*move)}（minimax 评估分 {score}）"

    def review_last_moves(self, count=10):
        """Use minimax to grade the most recent moves (up to `count`)."""
        start = max(0, len(self.position_history) - count)
        lines = []
        for index in range(start, len(self.position_history)):
            grid_before, mover_turn = self.position_history[index]
            mover_red = mover_turn == 0
            notation = self.moves[index]
            move = self.parse_notation(notation)
            if move is None:
                continue
            _, best_score = best_move(grid_before, mover_red)
            played_score = minimax(apply_move_copy(grid_before, move), TIP_DEPTH - 1,
                                   not mover_red, mover_red)
            loss = 0 if best_score is None else best_score - played_score
            verdict = "最佳走法" if loss <= 0 else f"较最佳走法少 {loss} 分"
            lines.append(f"第 {index + 1} 步 {notation}：{verdict}")
        return lines

    def help_text(self):
        return ("中国象棋：输入走法（如 b2e2，列 a-i，行 0-9，0 为黑方底线）；"
                "tip/提示 获取 minimax 提示；undo/悔棋 撤销上一步；forfeit/认输；"
                "quit/暂停 保存退出。")
