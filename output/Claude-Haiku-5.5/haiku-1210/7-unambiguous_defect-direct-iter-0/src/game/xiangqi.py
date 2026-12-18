"""Chinese Chess (Xiangqi) battle module."""
import re

from game.base import BaseGame

RED = "red"
BLACK = "black"
XQ_ROWS = 10
XQ_COLS = 9
FILES = "abcdefghi"
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
WIN_SCORE = 100000
INF = float("inf")
_MOVE_RE = re.compile(r"^([a-i])(\d)[\s\-,>]*([a-i])(\d)$")
_SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}


# ----- rule helpers operating on a grid (list of lists) -----
def color_of(piece):
    return RED if piece.isupper() else BLACK


def other_color(color):
    return BLACK if color == RED else RED


def in_bounds(row, col):
    return 0 <= row < XQ_ROWS and 0 <= col < XQ_COLS


def in_palace(color, row, col):
    if not (3 <= col <= 5):
        return False
    return (7 <= row <= 9) if color == RED else (0 <= row <= 2)


def own_side(color, row):
    """True if row lies on the side of the river belonging to `color`."""
    return row >= 5 if color == RED else row <= 4


def _count_between(grid, fr, fc, tr, tc):
    if fr == tr:
        lo, hi = sorted((fc, tc))
        return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
    if fc == tc:
        lo, hi = sorted((fr, tr))
        return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)
    return -1


def find_king(grid, color):
    target = "K" if color == RED else "k"
    for r in range(XQ_ROWS):
        for c in range(XQ_COLS):
            if grid[r][c] == target:
                return (r, c)
    return None


def piece_can_move(grid, fr, fc, tr, tc):
    """Raw movement rule for the piece at (fr, fc) (no self-check validation)."""
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    color = color_of(piece)
    kind = piece.upper()
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    if dr == 0 and dc == 0:
        return False
    if kind == "K":
        return in_palace(color, tr, tc) and adr + adc == 1
    if kind == "A":
        return in_palace(color, tr, tc) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2 or not own_side(color, tr):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if adr == 2 and adc == 1:
            leg = (fr + dr // 2, fc)
        elif adr == 1 and adc == 2:
            leg = (fr, fc + dc // 2)
        else:
            return False
        return grid[leg[0]][leg[1]] is None
    if kind == "R":
        if fr != tr and fc != tc:
            return False
        return _count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if fr != tr and fc != tc:
            return False
        target = grid[tr][tc]
        need = 0 if target is None else 1
        return _count_between(grid, fr, fc, tr, tc) == need
    if kind == "P":
        forward = -1 if color == RED else 1
        if dr == forward and dc == 0:
            return True
        if not own_side(color, fr) and dr == 0 and adc == 1:
            return True
        return False
    return False


def kings_face(grid):
    rk = find_king(grid, RED)
    bk = find_king(grid, BLACK)
    if rk is None or bk is None or rk[1] != bk[1]:
        return False
    return _count_between(grid, rk[0], rk[1], bk[0], bk[1]) == 0


def is_attacked(grid, row, col, by_color):
    for r in range(XQ_ROWS):
        for c in range(XQ_COLS):
            p = grid[r][c]
            if p is not None and color_of(p) == by_color and piece_can_move(grid, r, c, row, col):
                return True
    return False


def in_check(grid, color):
    king = find_king(grid, color)
    if king is None:
        return True
    return is_attacked(grid, king[0], king[1], other_color(color))


def apply_move(grid, fr, fc, tr, tc):
    new = [row[:] for row in grid]
    new[tr][tc] = new[fr][fc]
    new[fr][fc] = None
    return new


def is_valid_on(grid, fr, fc, tr, tc):
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    if fr == tr and fc == tc:
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    color = color_of(piece)
    target = grid[tr][tc]
    if target is not None and color_of(target) == color:
        return False
    if not piece_can_move(grid, fr, fc, tr, tc):
        return False
    new = apply_move(grid, fr, fc, tr, tc)
    if kings_face(new):
        return False
    if in_check(new, color):
        return False
    return True


def legal_moves(grid, color):
    moves = []
    for fr in range(XQ_ROWS):
        for fc in range(XQ_COLS):
            p = grid[fr][fc]
            if p is None or color_of(p) != color:
                continue
            for tr in range(XQ_ROWS):
                for tc in range(XQ_COLS):
                    if is_valid_on(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def evaluate(grid):
    """Static evaluation from Red's perspective (positive = Red advantage)."""
    if find_king(grid, RED) is None:
        return -WIN_SCORE
    if find_king(grid, BLACK) is None:
        return WIN_SCORE
    score = 0
    for r in range(XQ_ROWS):
        for c in range(XQ_COLS):
            p = grid[r][c]
            if p is None:
                continue
            color = color_of(p)
            value = PIECE_VALUES[p.upper()]
            if p.upper() == "P" and not own_side(color, r):
                value += 50
            score += value if color == RED else -value
    return score


def minimax(grid, color, depth, alpha=-INF, beta=INF):
    """Minimax with alpha-beta pruning. Returns score from Red's perspective."""
    if find_king(grid, RED) is None or find_king(grid, BLACK) is None or depth == 0:
        return evaluate(grid)
    moves = legal_moves(grid, color)
    if not moves:
        # No legal move means the side to move is stalemated and loses.
        return -WIN_SCORE if color == RED else WIN_SCORE
    nxt = other_color(color)
    if color == RED:
        best = -INF
        for fr, fc, tr, tc in moves:
            value = minimax(apply_move(grid, fr, fc, tr, tc), nxt, depth - 1, alpha, beta)
            best = max(best, value)
            alpha = max(alpha, best)
            if alpha >= beta:
                break
        return best
    best = INF
    for fr, fc, tr, tc in moves:
        value = minimax(apply_move(grid, fr, fc, tr, tc), nxt, depth - 1, alpha, beta)
        best = min(best, value)
        beta = min(beta, best)
        if alpha >= beta:
            break
    return best


# ----- board -----
class XiangqiBoard:
    def __init__(self, setup=True):
        self.grid = [[None] * XQ_COLS for _ in range(XQ_ROWS)]
        if setup:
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
            raise ValueError("坐标越界")
        self.grid[row][col] = piece if piece else None

    def get_piece(self, row, col):
        return self.grid[row][col]

    def move(self, fr, fc, tr, tc):
        captured = self.grid[tr][tc]
        self.grid[tr][tc] = self.grid[fr][fc]
        self.grid[fr][fc] = None
        return captured

    def render(self, style="standard"):
        sep = _SEPARATORS.get(style, " ")
        lines = ["    " + sep.join(FILES)]
        for r in range(XQ_ROWS):
            cells = ["+" if p is None else PIECE_NAMES[p] for p in self.grid[r]]
            lines.append(f"{r:>2}  " + sep.join(cells))
            if r == 4:
                lines.append("    楚 河" + "      " + "汉 界")
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    HELP_TEXT = (
        "输入走法（起点列字母a-i+行号0-9 到 终点，如 b2 b4）；"
        "指令：悔棋/认输/提示/保存退出/帮助"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    def _side_name(self, turn):
        return "红方" if turn == 0 else "黑方"

    def _color_of_turn(self, turn):
        return RED if turn == 0 else BLACK

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return is_valid_on(self.board.grid, from_row, from_col, to_row, to_col)

    @staticmethod
    def _token(fr, fc, tr, tc):
        return f"{FILES[fc]}{fr}{FILES[tc]}{tr}"

    def _check_outcome(self, captured):
        """Return True if the game ends after the last move (king captured or stalemate)."""
        if captured is not None and captured.upper() == "K":
            return True
        next_color = self._color_of_turn(self.turn)
        return not legal_moves(self.board.grid, next_color)

    def _handle_move_input(self, text):
        m = _MOVE_RE.match(text.strip().lower())
        if not m:
            print("走法格式错误，请使用如 b2 b4 的格式（列 a-i，行 0-9）。")
            return
        fc, fr = FILES.index(m.group(1)), int(m.group(2))
        tc, tr = FILES.index(m.group(3)), int(m.group(4))
        grid = self.board.grid
        piece = grid[fr][fc]
        mover = self.turn
        mover_player = self.players[mover]
        if piece is None:
            print("起点没有棋子。")
            return
        if color_of(piece) != self._color_of_turn(mover):
            print("这不是你的棋子。")
            return
        if not self._is_valid_move(fr, fc, tr, tc):
            print("非法走法：不符合该棋子的走法规则，或会导致己方被将军。")
            return
        captured = self.board.move(fr, fc, tr, tc)
        self._record_move(
            self._token(fr, fc, tr, tc),
            {"from": (fr, fc), "to": (tr, tc), "piece": piece, "captured": captured},
            mover,
        )
        self._log(f"{mover_player.name} 走子 {self._token(fr, fc, tr, tc)}")
        if in_check(self.board.grid, self._color_of_turn(self.turn)):
            print("将军！")
        if self._check_outcome(captured):
            self._conclude(mover_player, f"{mover_player.name} 获胜！")

    def _apply_token(self, token):
        m = _MOVE_RE.match(token.strip().lower())
        if not m:
            return False
        fc, fr = FILES.index(m.group(1)), int(m.group(2))
        tc, tr = FILES.index(m.group(3)), int(m.group(4))
        piece = self.board.grid[fr][fc]
        mover = self.turn
        if piece is None or color_of(piece) != self._color_of_turn(mover):
            return False
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        captured = self.board.move(fr, fc, tr, tc)
        self._record_move(
            self._token(fr, fc, tr, tc),
            {"from": (fr, fc), "to": (tr, tc), "piece": piece, "captured": captured},
            mover,
        )
        if self._check_outcome(captured):
            self.finished = True
            self.winner = self.players[mover]
        return True

    def _revert_board(self, undo_data):
        fr, fc = undo_data["from"]
        tr, tc = undo_data["to"]
        self.board.grid[fr][fc] = undo_data["piece"]
        self.board.grid[tr][tc] = undo_data["captured"]

    def _show_tip(self):
        if self.finished:
            return
        color = self._color_of_turn(self.turn)
        moves = legal_moves(self.board.grid, color)
        if not moves:
            print("当前没有合法走法。")
            return
        opp = other_color(color)
        best, best_score = None, None
        for fr, fc, tr, tc in moves:
            child = apply_move(self.board.grid, fr, fc, tr, tc)
            score = minimax(child, opp, 1)
            if best_score is None or (color == RED and score > best_score) \
                    or (color == BLACK and score < best_score):
                best, best_score = (fr, fc, tr, tc), score
        fr, fc, tr, tc = best
        print(f"建议走法：{self._token(fr, fc, tr, tc)}（局势评分 {best_score}，正数表示红方优势）")
