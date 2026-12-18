"""Chinese Chess (Xiangqi) battle module on a 9x10 board with full move rules."""

import re
from dataclasses import dataclass

from game.session import BattleBase

ROWS = 10
COLS = 9
RED_SIDE = 0
BLACK_SIDE = 1
PIECE_TYPES = "KAEHRCP"
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
WIN_SCORE = 100000
INF = float("inf")
TIP_MIN_MOVES = 10
INITIAL_ROWS = [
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
_STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}


@dataclass
class EvaluationResult:
    score: float
    suggested_move: str
    search_depth: int


def side_of(piece):
    return RED_SIDE if piece.isupper() else BLACK_SIDE


class XiangqiBoard:
    """10 rows x 9 columns; grid[row][col]; row 0 is Black's back rank, row 9 is Red's."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        for r, line in enumerate(INITIAL_ROWS):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def place_piece(self, row, col, piece):
        if not (0 <= row < ROWS and 0 <= col < COLS):
            raise ValueError("坐标越界")
        if piece is None:
            self.grid[row][col] = None
            return
        if len(piece) != 1 or piece.upper() not in PIECE_TYPES:
            raise ValueError(f"未知棋子: {piece}")
        self.grid[row][col] = piece

    def get(self, row, col):
        return self.grid[row][col]

    def find_king(self, side):
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece and piece.upper() == "K" and side_of(piece) == side:
                    return (r, c)
        return None


class XiangqiGame(BattleBase):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    SIDE_LABELS = ("红方", "黑方")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ----- coordinates -----
    @staticmethod
    def _format_token(fr, fc, tr, tc):
        return f"{chr(97 + fc)}{fr}{chr(97 + tc)}{tr}"

    @staticmethod
    def _parse_token(token):
        m = re.fullmatch(r"([a-i])([0-9])([a-i])([0-9])", token)
        if not m:
            return None
        return (int(m.group(2)), ord(m.group(1)) - 97, int(m.group(4)), ord(m.group(3)) - 97)

    def parse_move(self, text):
        compact = re.sub(r"[\s\-]", "", (text or "").lower())
        if re.fullmatch(r"[a-i][0-9][a-i][0-9]", compact):
            return compact
        return None

    # ----- geometry helpers -----
    @staticmethod
    def _in_bounds(r, c):
        return 0 <= r < ROWS and 0 <= c < COLS

    @staticmethod
    def _in_palace(side, r, c):
        rows = range(7, 10) if side == RED_SIDE else range(0, 3)
        return r in rows and 3 <= c <= 5

    @staticmethod
    def _own_half(side, r):
        return r >= 5 if side == RED_SIDE else r <= 4

    @staticmethod
    def _crossed_river(side, r):
        return r <= 4 if side == RED_SIDE else r >= 5

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        if fr == tr:
            step = 1 if tc > fc else -1
            return sum(1 for c in range(fc + step, tc, step) if grid[fr][c] is not None)
        if fc == tc:
            step = 1 if tr > fr else -1
            return sum(1 for r in range(fr + step, tr, step) if grid[r][fc] is not None)
        return -1

    # ----- movement rules -----
    def _piece_can_move(self, fr, fc, tr, tc):
        """Movement rule of the piece at (fr, fc) ignoring check safety."""
        if not (self._in_bounds(fr, fc) and self._in_bounds(tr, tc)):
            return False
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        target = grid[tr][tc]
        side = side_of(piece)
        if target is not None and side_of(target) == side:
            return False
        dr = tr - fr
        dc = tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()
        if kind == "K":
            return self._in_palace(side, tr, tc) and adr + adc == 1
        if kind == "A":
            return self._in_palace(side, tr, tc) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2 or not self._own_half(side, tr):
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
        if kind in ("R", "C"):
            if (dr != 0 and dc != 0) or (dr == 0 and dc == 0):
                return False
            between = self._count_between(fr, fc, tr, tc)
            if kind == "R":
                return between == 0
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if side == RED_SIDE else 1
            if dr == forward and dc == 0:
                return True
            if dr == 0 and adc == 1 and self._crossed_river(side, fr):
                return True
            return False
        return False

    def _make(self, fr, fc, tr, tc):
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def _unmake(self, fr, fc, tr, tc, captured):
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured

    def _kings_face(self):
        red_king = self.board.find_king(RED_SIDE)
        black_king = self.board.find_king(BLACK_SIDE)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self._count_between(red_king[0], red_king[1], black_king[0], black_king[1]) == 0

    def _is_attacked(self, row, col, by_side):
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece and side_of(piece) == by_side and self._piece_can_move(r, c, row, col):
                    return True
        return False

    def in_check(self, side):
        king = self.board.find_king(side)
        if king is None:
            return False
        return self._is_attacked(king[0], king[1], 1 - side)

    def _leaves_king_safe(self, side):
        king = self.board.find_king(side)
        if king is None:
            return False
        if self._kings_face():
            return False
        return not self._is_attacked(king[0], king[1], 1 - side)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality of a move for the piece at the source square (turn is not checked here)."""
        if not (self._in_bounds(from_row, from_col) and self._in_bounds(to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        piece = self.board.grid[from_row][from_col]
        if piece is None:
            return False
        if not self._piece_can_move(from_row, from_col, to_row, to_col):
            return False
        side = side_of(piece)
        captured = self._make(from_row, from_col, to_row, to_col)
        try:
            safe = self._leaves_king_safe(side)
        finally:
            self._unmake(from_row, from_col, to_row, to_col, captured)
        return safe

    def legal_moves(self, side):
        moves = []
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or side_of(piece) != side:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._piece_can_move(fr, fc, tr, tc) and self._is_valid_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def has_legal_move(self, side):
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or side_of(piece) != side:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._piece_can_move(fr, fc, tr, tc) and self._is_valid_move(fr, fc, tr, tc):
                            return True
        return False

    # ----- hooks -----
    def _is_legal_token(self, token):
        coords = self._parse_token(token)
        if coords is None:
            return False
        fr, fc, tr, tc = coords
        piece = self.board.grid[fr][fc]
        if piece is None or side_of(piece) != self.current_side:
            return False
        return self._is_valid_move(fr, fc, tr, tc)

    def _apply_token(self, token):
        fr, fc, tr, tc = self._parse_token(token)
        captured = self._make(fr, fc, tr, tc)
        return (fr, fc, tr, tc, captured)

    def _revert_move(self, undo):
        fr, fc, tr, tc, captured = undo
        self._unmake(fr, fc, tr, tc, captured)

    def _evaluate_end(self, mover):
        opponent = 1 - mover
        if self.has_legal_move(opponent):
            return None
        if self.in_check(opponent):
            return (mover, "checkmate")
        return (mover, "stalemate")

    def warning_after_move(self, token):
        if self.in_check(self.current_side):
            return "将军！"
        return None

    # ----- evaluation (minimax, used only for tips) -----
    def _material_score(self, root_side):
        score = 0
        for row in self.board.grid:
            for piece in row:
                if piece is None:
                    continue
                value = PIECE_VALUES[piece.upper()]
                score += value if side_of(piece) == root_side else -value
        return score

    def _minimax(self, depth, side, root_side):
        if depth <= 0:
            return self._material_score(root_side)
        moves = self.legal_moves(side)
        if not moves:
            return -WIN_SCORE if side == root_side else WIN_SCORE
        maximizing = side == root_side
        best = -INF if maximizing else INF
        for fr, fc, tr, tc in moves:
            captured = self._make(fr, fc, tr, tc)
            try:
                value = self._minimax(depth - 1, 1 - side, root_side)
            finally:
                self._unmake(fr, fc, tr, tc, captured)
            best = max(best, value) if maximizing else min(best, value)
        return best

    def evaluate_position(self, depth=2):
        """Minimax search from the side to move; returns an EvaluationResult."""
        side = self.current_side
        best_score = -INF
        best_move = None
        for fr, fc, tr, tc in self.legal_moves(side):
            captured = self._make(fr, fc, tr, tc)
            try:
                score = self._minimax(depth - 1, 1 - side, side)
            finally:
                self._unmake(fr, fc, tr, tc, captured)
            if score > best_score:
                best_score = score
                best_move = (fr, fc, tr, tc)
        if best_move is None:
            return EvaluationResult(score=-WIN_SCORE, suggested_move="", search_depth=depth)
        return EvaluationResult(
            score=float(best_score),
            suggested_move=self._format_token(*best_move),
            search_depth=depth,
        )

    def tip_text(self):
        if len(self.moves) < TIP_MIN_MOVES:
            return f"提示功能仅在对局进行到第 {TIP_MIN_MOVES} 手及之后开放。"
        result = self.evaluate_position(depth=2)
        if not result.suggested_move:
            return "当前无可行走法。"
        return (f"提示：建议走法 {result.suggested_move}"
                f"（搜索深度 {result.search_depth}，评估分 {result.score:.0f}）")

    # ----- rendering -----
    def render(self):
        style = self.board_style()
        sep = _STYLE_SEPARATORS.get(style, " ")
        header = "   " + "".join(chr(97 + c) + sep for c in range(COLS)).rstrip()
        lines = [header]
        for r in range(ROWS):
            cells = "".join((self.board.grid[r][c] or "+") + sep for c in range(COLS)).rstrip()
            lines.append(f"{r:>2} {cells}")
            if r == 4:
                lines.append("   ~~~~~~~~~ 楚 河 ~~~~~~~~~      汉 界 ~~~~~~~~~")
        return "\n".join(lines)

    def help_text(self):
        return ("中国象棋：红方（大写字母）先手，黑方为小写字母。\n"
                "走法格式：起点列字母a-i + 行号0-9 + 终点列字母 + 行号，例如 b2e2。\n"
                "棋子：K帅/将 A士/仕 E相/象 H马 R车 C炮 P兵/卒。\n"
                "命令：undo 撤销上一手（仅一次）| forfeit 认输 | tip 提示 | save 保存退出 | help 帮助")
