"""Chinese Chess (Xiangqi) battle module: board, 16-piece move rules, special rules and minimax tips."""

import re

from game.base_game import BaseGame, MoveError

ROWS = 10
COLS = 9
RED = "R"
BLACK = "B"
PIECE_KINDS = "KAEHRCP"
INF = 10 ** 9
MATE_SCORE = 100000
TIP_DEPTH = 2
PIECE_VALUES = {"K": 1000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
SOLDIER_CROSS_BONUS = 15
_CN_RED = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
_CN_BLACK = {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "砲", "P": "卒"}
_MOVE_RE = re.compile(r"^([a-i])(\d)-?([a-i])(\d)$")


# ----- pure rule helpers (operate on a grid) ---------------------------
def _in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def _side_of(piece):
    return RED if piece.isupper() else BLACK


def _code_of(side):
    return RED if side == 1 else BLACK


def _opposite(code):
    return BLACK if code == RED else RED


def _in_palace(row, col, side):
    if not (3 <= col <= 5):
        return False
    if side == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def _own_half(row, side):
    return row >= 5 if side == RED else row <= 4


def _crossed_river(row, side):
    return row <= 4 if side == RED else row >= 5


def _count_between(grid, fr, fc, tr, tc):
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


def _can_move(grid, fr, fc, tr, tc):
    """Movement rule check for one piece (no king-safety check)."""
    if not (_in_bounds(fr, fc) and _in_bounds(tr, tc)):
        return False
    if fr == tr and fc == tc:
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    side = _side_of(piece)
    if target is not None and _side_of(target) == side:
        return False
    dr = tr - fr
    dc = tc - fc
    adr = abs(dr)
    adc = abs(dc)
    kind = piece.upper()
    if kind == "K":
        return _in_palace(tr, tc, side) and adr + adc == 1
    if kind == "A":
        return _in_palace(tr, tc, side) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2 or not _own_half(tr, side):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if adr == 2 and adc == 1:
            leg_row, leg_col = fr + dr // 2, fc
        elif adr == 1 and adc == 2:
            leg_row, leg_col = fr, fc + dc // 2
        else:
            return False
        return grid[leg_row][leg_col] is None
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
        forward = -1 if side == RED else 1
        if dr == forward and dc == 0:
            return True
        if dr == 0 and adc == 1:
            return _crossed_river(fr, side)
        return False
    return False


def _find(grid, symbol):
    for row in range(ROWS):
        for col in range(COLS):
            if grid[row][col] == symbol:
                return row, col
    return None


def _kings_face(grid):
    red_king = _find(grid, "K")
    black_king = _find(grid, "k")
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    low, high = sorted((red_king[0], black_king[0]))
    return all(grid[r][col] is None for r in range(low + 1, high))


def _in_check(grid, side):
    king_symbol = "K" if side == RED else "k"
    king = _find(grid, king_symbol)
    if king is None:
        return True
    if _kings_face(grid):
        return True
    enemy = _opposite(side)
    kr, kc = king
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and _side_of(piece) == enemy and _can_move(grid, r, c, kr, kc):
                return True
    return False


def _legal_move(grid, fr, fc, tr, tc):
    if not _can_move(grid, fr, fc, tr, tc):
        return False
    piece = grid[fr][fc]
    trial = [row[:] for row in grid]
    trial[tr][tc] = piece
    trial[fr][fc] = None
    return not _in_check(trial, _side_of(piece))


def _pseudo_moves(grid, side_code):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or _side_of(piece) != side_code:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if _can_move(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def _legal_moves(grid, side_code):
    return [move for move in _pseudo_moves(grid, side_code) if _legal_move(grid, *move)]


def _apply_raw(grid, fr, fc, tr, tc):
    captured = grid[tr][tc]
    piece = grid[fr][fc]
    grid[tr][tc] = piece
    grid[fr][fc] = None
    return fr, fc, tr, tc, captured, piece


def _undo_raw(grid, undo):
    fr, fc, tr, tc, captured, piece = undo
    grid[fr][fc] = piece
    grid[tr][tc] = captured


def _evaluate(grid, side_code):
    """Material and soldier-advancement score from the perspective of side_code."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P" and _crossed_river(r, _side_of(piece)):
                value += SOLDIER_CROSS_BONUS
            score += value if _side_of(piece) == RED else -value
    return score if side_code == RED else -score


def _negamax(grid, depth, side_code, alpha, beta):
    if depth == 0:
        return _evaluate(grid, side_code)
    moves = _pseudo_moves(grid, side_code)
    if not moves:
        return -MATE_SCORE
    best = -INF
    for fr, fc, tr, tc in moves:
        captured = grid[tr][tc]
        if captured is not None and captured.upper() == "K":
            return MATE_SCORE
        undo = _apply_raw(grid, fr, fc, tr, tc)
        score = -_negamax(grid, depth - 1, _opposite(side_code), -beta, -alpha)
        _undo_raw(grid, undo)
        if score > best:
            best = score
        if best > alpha:
            alpha = best
        if alpha >= beta:
            break
    return best


def _notation(fr, fc, tr, tc):
    return "%s%d%s%d" % (chr(ord("a") + fc), fr, chr(ord("a") + tc), tr)


class XiangqiBoard:
    """9x10 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]

    @staticmethod
    def in_bounds(row, col):
        return _in_bounds(row, col)

    def get_piece(self, row, col):
        if not _in_bounds(row, col):
            return None
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not _in_bounds(row, col):
            raise ValueError("position out of range")
        if piece is None:
            self.grid[row][col] = None
            return
        if not isinstance(piece, str) or len(piece) != 1 or piece.upper() not in PIECE_KINDS:
            raise ValueError("unknown piece: %r" % (piece,))
        self.grid[row][col] = piece

    def setup_initial(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        back_rank = "RHEAKAEHR"
        for col, kind in enumerate(back_rank):
            self.grid[9][col] = kind
            self.grid[0][col] = kind.lower()
        for col in (1, 7):
            self.grid[7][col] = "C"
            self.grid[2][col] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    def render(self, style="standard"):
        if style == "expanded":
            width = 3

            def symbol(piece):
                if piece is None:
                    return "+"
                names = _CN_RED if piece.isupper() else _CN_BLACK
                return names[piece.upper()]
        elif style == "compact":
            width = 2

            def symbol(piece):
                return "+" if piece is None else piece
        else:
            width = 3

            def symbol(piece):
                return "+" if piece is None else piece

        lines = ["   " + "".join(chr(ord("a") + c).ljust(width) for c in range(COLS)).rstrip()]
        for row in range(ROWS):
            if row == 5:
                lines.append("   ~~~~~~ 楚河 ~~~~~~ 汉界 ~~~~~~")
            cells = "".join(symbol(self.grid[row][c]).ljust(width) for c in range(COLS))
            lines.append("%2d " % row + cells.rstrip())
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    SIDE_LABELS = {1: "红方", 2: "黑方"}

    def __init__(self, player1, player2, db_manager, config_manager=None,
                 input_func=None, output_func=None):
        super().__init__(player1, player2, db_manager, config_manager, input_func, output_func)
        self.board = XiangqiBoard()
        self.board.setup_initial()

    # ----- rules -------------------------------------------------------
    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality: movement rules, own-piece capture rule and king safety (incl. flying general)."""
        if self.finished:
            return False
        if not (_in_bounds(from_row, from_col) and _in_bounds(to_row, to_col)):
            return False
        return _legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    def _execute(self, fr, fc, tr, tc):
        return _apply_raw(self.board.grid, fr, fc, tr, tc)

    def _parse_squares(self, text):
        cleaned = str(text).strip().lower().replace(" ", "")
        match = _MOVE_RE.match(cleaned)
        if not match:
            return None
        fc = ord(match.group(1)) - ord("a")
        fr = int(match.group(2))
        tc = ord(match.group(3)) - ord("a")
        tr = int(match.group(4))
        return fr, fc, tr, tc

    # ----- BaseGame hooks ----------------------------------------------
    def _try_move(self, text):
        squares = self._parse_squares(text)
        if squares is None:
            raise MoveError("走法格式错误, 请输入如 b2e2 或 b2-e2 (列 a-i, 行 0-9)。")
        fr, fc, tr, tc = squares
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            raise MoveError("起点没有棋子。")
        if _side_of(piece) != _code_of(self.current_side):
            raise MoveError("该棋子不属于当前走棋方。")
        if not self._is_valid_move(fr, fc, tr, tc):
            raise MoveError("该走法不符合规则, 或会导致己方将帅被攻击。")
        undo = self._execute(fr, fc, tr, tc)
        return _notation(fr, fc, tr, tc), undo

    def _replay_move(self, notation):
        squares = self._parse_squares(notation)
        if squares is None:
            raise MoveError("对局记录损坏: %s" % notation)
        fr, fc, tr, tc = squares
        piece = self.board.get_piece(fr, fc)
        if piece is None or _side_of(piece) != _code_of(self.current_side):
            raise MoveError("对局记录与棋盘不一致: %s" % notation)
        if not self._is_valid_move(fr, fc, tr, tc):
            raise MoveError("对局记录中存在非法走法: %s" % notation)
        return self._execute(fr, fc, tr, tc)

    def _undo_board(self, undo_data):
        fr, fc, tr, tc, captured, piece = undo_data
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured

    def _check_end(self, side, undo_data):
        grid = self.board.grid
        opponent_code = _code_of(self._other(side))
        if _legal_moves(grid, opponent_code):
            if _in_check(grid, opponent_code):
                self._say("将军！")
            return None
        if _in_check(grid, opponent_code):
            return side, "checkmate"
        return side, "stalemate"

    def _tip_text(self):
        side_code = _code_of(self.current_side)
        grid = self.board.grid
        moves = _legal_moves(grid, side_code)
        if not moves:
            return "当前没有合法走法。"
        best_move = None
        best_score = None
        for move in moves:
            undo = _apply_raw(grid, *move)
            score = -_negamax(grid, TIP_DEPTH - 1, _opposite(side_code), -INF, INF)
            _undo_raw(grid, undo)
            if best_score is None or score > best_score:
                best_score = score
                best_move = move
        return "提示: 建议走 %s (极小化极大搜索深度 %d, 评估分 %d)" % (
            _notation(*best_move), TIP_DEPTH, best_score
        )
