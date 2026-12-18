"""Chinese chess (Xiangqi) on a 9x10 board with full movement rules."""
from game.base import BattleGame

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COLUMN_LETTERS = "abcdefghi"
TIP_MIN_MOVES = 10
TIP_DEPTH = 2
INF = 10 ** 9
MATE_SCORE = 100000
KING_VALUE = 10000
PIECE_VALUES = {"K": KING_VALUE, "R": 900, "C": 450, "H": 400, "E": 200, "A": 200, "P": 100}
VALID_PIECES = set("KAEHRCP") | set("kaehrcp")

# Row 0 is Black's back rank, row 9 is Red's back rank. ' ' means empty.
INITIAL_ROWS = {
    0: "rheakaehr",
    2: " c     c ",
    3: "p p p p p",
    6: "P P P P P",
    7: " C     C ",
    9: "RHEAKAEHR",
}


def side_of(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opposite(side):
    return BLACK if side == RED else RED


def inside(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(side, row, col):
    if not 3 <= col <= 5:
        return False
    if side == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def crossed_river(side, row):
    if side == RED:
        return row <= 4
    return row >= 5


def parse_xiangqi_move(text):
    """Parse 'h2e2' (ICCS style) into (from_row, from_col, to_row, to_col). Returns None if invalid."""
    if not isinstance(text, str):
        return None
    cleaned = text.strip().lower().replace("-", "").replace(" ", "")
    if len(cleaned) != 4:
        return None
    fc_char, fr_char, tc_char, tr_char = cleaned[0], cleaned[1], cleaned[2], cleaned[3]
    if fc_char not in COLUMN_LETTERS or tc_char not in COLUMN_LETTERS:
        return None
    if not (fr_char.isdigit() and tr_char.isdigit()):
        return None
    fr, tr = int(fr_char), int(tr_char)
    if fr >= ROWS or tr >= ROWS:
        return None
    return (fr, COLUMN_LETTERS.index(fc_char), tr, COLUMN_LETTERS.index(tc_char))


def format_xiangqi_move(fr, fc, tr, tc):
    return f"{COLUMN_LETTERS[fc]}{fr}{COLUMN_LETTERS[tc]}{tr}"


def _count_between(grid, fr, fc, tr, tc):
    count = 0
    if fr == tr:
        for c in range(min(fc, tc) + 1, max(fc, tc)):
            if grid[fr][c] is not None:
                count += 1
    elif fc == tc:
        for r in range(min(fr, tr) + 1, max(fr, tr)):
            if grid[r][fc] is not None:
                count += 1
    return count


def is_pseudo_legal(grid, fr, fc, tr, tc):
    """Movement rule check ignoring whether one's own king is left in check."""
    if not (inside(fr, fc) and inside(tr, tc)) or (fr, fc) == (tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    side = side_of(piece)
    target = grid[tr][tc]
    if target is not None and side_of(target) == side:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()

    if kind == "K":
        # Flying general: kings may face each other along an open file.
        if target is not None and target.upper() == "K" and fc == tc:
            return _count_between(grid, fr, fc, tr, tc) == 0
        return adr + adc == 1 and in_palace(side, tr, tc)
    if kind == "A":
        return adr == 1 and adc == 1 and in_palace(side, tr, tc)
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if side == RED and tr < 5:
            return False
        if side == BLACK and tr > 4:
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if adr == 2 and adc == 1:
            leg_r, leg_c = fr + dr // 2, fc
        elif adr == 1 and adc == 2:
            leg_r, leg_c = fr, fc + dc // 2
        else:
            return False
        return grid[leg_r][leg_c] is None
    if kind in ("R", "C"):
        if fr != tr and fc != tc:
            return False
        between = _count_between(grid, fr, fc, tr, tc)
        if kind == "R":
            return between == 0
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        if adr + adc != 1:
            return False
        forward = -1 if side == RED else 1
        if dr == forward and dc == 0:
            return True
        if dr == 0 and crossed_river(side, fr):
            return True
        return False
    return False


def find_king(grid, side):
    symbol = "K" if side == RED else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == symbol:
                return (r, c)
    return None


def is_attacked(grid, row, col, by_side):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and side_of(piece) == by_side:
                if is_pseudo_legal(grid, r, c, row, col):
                    return True
    return False


def is_in_check(grid, side):
    king = find_king(grid, side)
    if king is None:
        return False
    return is_attacked(grid, king[0], king[1], opposite(side))


def apply_on_copy(grid, fr, fc, tr, tc):
    child = [list(row) for row in grid]
    child[tr][tc] = child[fr][fc]
    child[fr][fc] = None
    return child


def is_legal_move(grid, side, fr, fc, tr, tc):
    if not is_pseudo_legal(grid, fr, fc, tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None or side_of(piece) != side:
        return False
    child = apply_on_copy(grid, fr, fc, tr, tc)
    king = find_king(child, side)
    if king is None:
        return True
    return not is_attacked(child, king[0], king[1], opposite(side))


def generate_pseudo_moves(grid, side):
    moves = []
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or side_of(piece) != side:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_pseudo_legal(grid, r, c, tr, tc):
                        moves.append((r, c, tr, tc))
    return moves


def generate_legal_moves(grid, side):
    return [m for m in generate_pseudo_moves(grid, side) if is_legal_move(grid, side, *m)]


def evaluate(grid, perspective):
    """Static material and simple positional evaluation from perspective side."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            side = side_of(piece)
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P" and crossed_river(side, r):
                value += 40
            if kind in ("H", "C") and 2 <= c <= 6:
                value += 10
            score += value if side == perspective else -value
    return score


def minimax(grid, to_move, perspective, depth, alpha, beta):
    """Minimax with alpha-beta pruning over pseudo-legal moves."""
    if depth == 0:
        return evaluate(grid, perspective)
    moves = generate_pseudo_moves(grid, to_move)
    if not moves:
        return -MATE_SCORE if to_move == perspective else MATE_SCORE
    maximizing = to_move == perspective
    next_side = opposite(to_move)
    best = -INF if maximizing else INF
    for fr, fc, tr, tc in moves:
        child = apply_on_copy(grid, fr, fc, tr, tc)
        value = minimax(child, next_side, perspective, depth - 1, alpha, beta)
        if maximizing:
            if value > best:
                best = value
            if best > alpha:
                alpha = best
        else:
            if value < best:
                best = value
            if best < beta:
                beta = best
        if alpha >= beta:
            break
    return best


class XiangqiBoard:
    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial_position()

    def setup_initial_position(self):
        for row, layout in INITIAL_ROWS.items():
            for col, ch in enumerate(layout):
                self.grid[row][col] = None if ch == " " else ch

    def is_inside(self, row, col):
        return inside(row, col)

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece code at (row, col); piece None clears the cell."""
        if not self.is_inside(row, col):
            raise ValueError("坐标超出棋盘范围")
        if piece is not None and piece not in VALID_PIECES:
            raise ValueError("非法棋子代码")
        self.grid[row][col] = piece


class XiangqiGame(BattleGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    MOVE_HINT = "如 h2e2，列 a-i，行 0-9"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.current_side = RED
        self.history = []

    def _create_board(self):
        return XiangqiBoard()

    def _side_player(self, side):
        return self.player1 if side == RED else self.player2

    def current_player(self):
        return self._side_player(self.current_side)

    def _turn_text(self):
        side = "红方" if self.current_side == RED else "黑方"
        return f"当前轮到：{self.current_player().name}（{side}）"

    def _render_board(self):
        from utils.display import render_xiangqi_board
        return render_xiangqi_board(self.board.grid, self._display_style())

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Movement and self-check legality for the piece on the start square.

        Turn order is enforced by _try_move, not here.
        """
        if self.finished:
            return False
        piece = self.board.get_piece(from_row, from_col)
        if piece is None:
            return False
        return is_legal_move(self.board.grid, side_of(piece), from_row, from_col, to_row, to_col)

    def _try_move(self, text):
        parsed = parse_xiangqi_move(text)
        if parsed is None:
            return False, "走法格式错误，请输入类似 h2e2 的走法（列 a-i，行 0-9）。", None
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            return False, "起点没有棋子。", None
        if side_of(piece) != self.current_side:
            return False, "这不是你的棋子，当前轮到另一方走棋。", None
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "该走法不符合规则（或会导致己方被将军）。", None

        mover_side = self.current_side
        mover = self._side_player(mover_side)
        captured = self.board.get_piece(tr, tc)
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        self.history.append((fr, fc, tr, tc, piece, captured))
        notation = format_xiangqi_move(fr, fc, tr, tc)
        self.notations.append(notation)
        self.current_side = opposite(mover_side)

        message = f"{mover.name} 走 {notation}"
        if captured is not None:
            message += f"，吃掉 {captured}"
        grid = self.board.grid
        if not generate_legal_moves(grid, self.current_side):
            if is_in_check(grid, self.current_side):
                return True, message + "；将死！", mover
            return True, message + "；困毙（对方无子可动），判负。", mover
        if is_in_check(grid, self.current_side):
            message += "；将军！"
        return True, message, None

    def _revert_last(self):
        fr, fc, tr, tc, piece, captured = self.history.pop()
        self.board.place_piece(fr, fc, piece)
        self.board.place_piece(tr, tc, captured)
        self.current_side = side_of(piece)

    def get_tip(self):
        """Minimax-based suggestion for the side to move. Returns (notation, score) or None."""
        grid = self.board.grid
        side = self.current_side
        best_move = None
        best_score = -INF
        for fr, fc, tr, tc in generate_legal_moves(grid, side):
            child = apply_on_copy(grid, fr, fc, tr, tc)
            score = minimax(child, opposite(side), side, TIP_DEPTH - 1, -INF, INF)
            if best_move is None or score > best_score:
                best_move = (fr, fc, tr, tc)
                best_score = score
        if best_move is None:
            return None
        return format_xiangqi_move(*best_move), best_score

    def _extra_command(self, command):
        if command in ("tip", "提示"):
            if len(self.history) < TIP_MIN_MOVES:
                return f"提示功能仅在对局进行到至少 {TIP_MIN_MOVES} 步之后提供。"
            result = self.get_tip()
            if result is None:
                return "当前没有可用走法。"
            notation, score = result
            return f"建议走法：{notation}（局面评估 {score:+d}）"
        return None

    def _help_text(self):
        return super()._help_text() + "；提示/tip：获取走法建议（至少 10 步之后可用）。"
