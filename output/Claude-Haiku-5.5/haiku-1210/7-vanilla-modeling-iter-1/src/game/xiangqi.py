"""Chinese chess (xiangqi) battle on a 10x9 board with a minimax tip engine."""
from dataclasses import dataclass

from game.base import BaseBattle, DRAW
from utils.notation import XQ_COLS, XQ_FILES, XQ_ROWS, xiangqi_format, xiangqi_parse

RED = "red"
BLACK = "black"
ROWS = XQ_ROWS
COLS = XQ_COLS
INF = float("inf")


def piece_color(piece):
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def color_for_index(index):
    """Player index 0 (player1) plays Red and moves first."""
    return RED if index == 0 else BLACK


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(color, row, col):
    if not 3 <= col <= 5:
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def on_own_side(color, row):
    """True when the row lies on the color's own half of the board (not across the river)."""
    return row >= 5 if color == RED else row <= 4


def _pieces_between(grid, fr, fc, tr, tc):
    """Count pieces strictly between two squares on the same row or column."""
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


def _pattern_ok(grid, fr, fc, tr, tc):
    """Geometric movement rule of the piece at (fr, fc) toward (tr, tc), ignoring turn and self-check."""
    piece = grid[fr][fc]
    if piece is None or (fr, fc) == (tr, tc) or not in_bounds(tr, tc):
        return False
    color = piece_color(piece)
    kind = piece.upper()
    dr = tr - fr
    dc = tc - fc
    adr, adc = abs(dr), abs(dc)
    if kind == "K":
        return adr + adc == 1 and in_palace(color, tr, tc)
    if kind == "A":
        return adr == 1 and adc == 1 and in_palace(color, tr, tc)
    if kind == "E":
        if adr != 2 or adc != 2 or not on_own_side(color, tr):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if (adr, adc) == (2, 1):
            leg_row, leg_col = fr + dr // 2, fc
        elif (adr, adc) == (1, 2):
            leg_row, leg_col = fr, fc + dc // 2
        else:
            return False
        return grid[leg_row][leg_col] is None
    if kind == "R":
        if dr != 0 and dc != 0:
            return False
        return _pieces_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if dr != 0 and dc != 0:
            return False
        between = _pieces_between(grid, fr, fc, tr, tc)
        if grid[tr][tc] is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if color == RED else 1
        if dr == forward and dc == 0:
            return True
        crossed = not on_own_side(color, fr)
        return crossed and dr == 0 and adc == 1
    return False


def _find_king(grid, color):
    target = "K" if color == RED else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def _kings_face(grid):
    red = _find_king(grid, RED)
    black = _find_king(grid, BLACK)
    if red is None or black is None or red[1] != black[1]:
        return False
    return _pieces_between(grid, red[0], red[1], black[0], black[1]) == 0


def _in_check(grid, color):
    king = _find_king(grid, color)
    if king is None:
        return True
    kr, kc = king
    enemy = opposite(color)
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece_color(piece) == enemy and _pattern_ok(grid, r, c, kr, kc):
                return True
    return False


class XiangqiBoard:
    """10x9 board. grid[row][col]: uppercase = Red, lowercase = Black, None = empty.

    Row 0 is Black's back rank, row 9 is Red's back rank.
    Codes: K king, A advisor, E elephant, H horse, R chariot, C cannon, P soldier.
    """

    ROWS = ROWS
    COLS = COLS

    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        back = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for col, piece in enumerate(back):
            self.grid[9][col] = piece
            self.grid[0][col] = piece.lower()
        self.grid[7][1] = self.grid[7][7] = "C"
        self.grid[2][1] = self.grid[2][7] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    def in_bounds(self, row, col):
        return in_bounds(row, col)

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece; piece None clears the cell."""
        if not self.in_bounds(row, col):
            raise IndexError("坐标越界")
        self.grid[row][col] = piece

    def find_king(self, color):
        return _find_king(self.grid, color)

    def piece_count(self):
        return sum(1 for row in self.grid for cell in row if cell is not None)

    def render(self, style="standard"):
        spacer = " " * {"compact": 1, "standard": 2, "expanded": 3}.get(style, 2)
        width = COLS + (COLS - 1) * len(spacer)
        lines = ["   " + spacer.join(XQ_FILES[:COLS])]
        for r in range(ROWS):
            if r == 5:
                river = "楚 河"
                right = "汉 界"
                pad = max(width - len(river) - len(right) - 2, 2)
                lines.append("   " + river + " " * pad + right)
            cells = [self.grid[r][c] or "+" for c in range(COLS)]
            lines.append(f"{r:>2} " + spacer.join(cells))
        return "\n".join(lines)


@dataclass
class TipResult:
    move_number: int
    move: str
    score: float
    search_depth: int
    tip_text: str


class XiangqiGame(BaseBattle):
    GAME_TYPE = "xiangqi"
    PIECE_VALUES = {"K": 1000.0, "A": 2.0, "E": 2.0, "H": 4.0, "R": 9.0, "C": 4.5, "P": 1.0}
    RIVER_SOLDIER_VALUE = 2.0
    TIP_DEPTH = 2
    TIP_PIECE_LIMIT = 10

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self._undo_stack = []
        self.last_to = None

    @property
    def turn(self):
        return color_for_index(self.current_index)

    # ----- rules ---------------------------------------------------------
    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        piece = self.board.grid[from_row][from_col]
        if piece is None or piece_color(piece) != self.turn:
            return False
        return self._legal_for(self.turn, from_row, from_col, to_row, to_col)

    def _legal_for(self, color, fr, fc, tr, tc):
        """Full legality (movement rule plus no self-check and no facing kings) for color."""
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None or piece_color(piece) != color:
            return False
        target = grid[tr][tc]
        if target is not None and piece_color(target) == color:
            return False
        if not _pattern_ok(grid, fr, fc, tr, tc):
            return False
        grid[tr][tc] = piece
        grid[fr][fc] = None
        try:
            exposed = _kings_face(grid) or _in_check(grid, color)
        finally:
            grid[fr][fc] = piece
            grid[tr][tc] = target
        return not exposed

    def _generate_moves(self, color):
        moves = []
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or piece_color(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._legal_for(color, fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def _has_legal_moves(self, color):
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or piece_color(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._legal_for(color, fr, fc, tr, tc):
                            return True
        return False

    def _make_move(self, fr, fc, tr, tc):
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def _unmake_move(self, fr, fc, tr, tc, captured):
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured

    # ----- tips (minimax, endgame only) ----------------------------------
    def tip_available(self):
        """Tips are only offered in the endgame phase (at most TIP_PIECE_LIMIT pieces on board)."""
        return self.board.piece_count() <= self.TIP_PIECE_LIMIT

    def _evaluate(self, root):
        score = 0.0
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None:
                    continue
                color = piece_color(piece)
                kind = piece.upper()
                value = self.PIECE_VALUES[kind]
                if kind == "P" and not on_own_side(color, r):
                    value = self.RIVER_SOLDIER_VALUE
                score += value if color == root else -value
        return score

    def _minimax(self, color, depth, root, alpha, beta):
        if depth == 0:
            return self._evaluate(root)
        moves = self._generate_moves(color)
        if not moves:
            # No legal move (stalemate / checkmate) loses for the side to move.
            return -INF if color == root else INF
        if color == root:
            best = -INF
            for fr, fc, tr, tc in moves:
                captured = self._make_move(fr, fc, tr, tc)
                value = self._minimax(opposite(color), depth - 1, root, alpha, beta)
                self._unmake_move(fr, fc, tr, tc, captured)
                best = max(best, value)
                alpha = max(alpha, best)
                if alpha >= beta:
                    break
            return best
        best = INF
        for fr, fc, tr, tc in moves:
            captured = self._make_move(fr, fc, tr, tc)
            value = self._minimax(opposite(color), depth - 1, root, alpha, beta)
            self._unmake_move(fr, fc, tr, tc, captured)
            best = min(best, value)
            beta = min(beta, best)
            if alpha >= beta:
                break
        return best

    def get_tip(self):
        """Return a TipResult for the side to move, or None when unavailable."""
        if self.finished or not self.tip_available():
            return None
        color = self.turn
        moves = self._generate_moves(color)
        if not moves:
            return None
        best_move = None
        best_score = -INF
        for fr, fc, tr, tc in moves:
            captured = self._make_move(fr, fc, tr, tc)
            score = self._minimax(opposite(color), self.TIP_DEPTH - 1, color, -INF, INF)
            self._unmake_move(fr, fc, tr, tc, captured)
            if score > best_score:
                best_score = score
                best_move = (fr, fc, tr, tc)
        token = xiangqi_format(*best_move)
        text = f"建议走法 {token}（评估分 {best_score:+.1f}，搜索深度 {self.TIP_DEPTH}）"
        return TipResult(len(self.move_tokens) + 1, token, best_score, self.TIP_DEPTH, text)

    # ----- hooks ---------------------------------------------------------
    def normalize_move(self, text):
        if not isinstance(text, str):
            return None
        cleaned = text.strip().lower().replace(" ", "").replace("-", "")
        parsed = xiangqi_parse(cleaned)
        if parsed is None:
            return None
        return xiangqi_format(*parsed)

    def _apply_token(self, token):
        parsed = xiangqi_parse(token)
        if parsed is None:
            return False, "走法格式错误，请使用如 b9c7 的格式（列a-i，行0-9）。"
        if self.finished:
            return False, "对局已经结束。"
        fr, fc, tr, tc = parsed
        grid = self.board.grid
        if not self._is_valid_move(fr, fc, tr, tc):
            piece = grid[fr][fc] if in_bounds(fr, fc) else None
            if piece is None or piece_color(piece) != self.turn:
                return False, "起点没有属于你的棋子。"
            return False, "此走法不符合规则（或会导致己方被将军）。"
        piece = grid[fr][fc]
        captured = self._make_move(fr, fc, tr, tc)
        self._undo_stack.append((fr, fc, tr, tc, piece, captured))
        self.last_to = (tr, tc)
        message = f"走子 {token}"
        if captured is not None:
            message += "，吃子"
        if _in_check(grid, opposite(piece_color(piece))):
            message += "，将军！"
        return True, message

    def _revert_token(self, token):
        if not self._undo_stack:
            return
        fr, fc, tr, tc, piece, captured = self._undo_stack.pop()
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured
        self.last_to = None

    def _check_outcome(self, token):
        # The side to move has no legal move (checkmate or stalemate, which loses here),
        # or its king has been removed: the last mover wins.
        if _find_king(self.board.grid, self.turn) is None:
            return self.last_mover
        if not self._has_legal_moves(self.turn):
            return self.last_mover
        return None

    def render(self):
        style = self.board_style()
        header = (f"中国象棋 | 对局 #{self.game_id} | "
                  f"红方(大写): {self.player1.name}  黑方(小写): {self.player2.name}")
        side = "红方" if self.turn == RED else "黑方"
        status = f"轮到: {self.current_player().name}（{side}）  已走 {len(self.move_tokens)} 手"
        return f"{header}\n{self.board.render(style)}\n{status}"
