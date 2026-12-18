"""Chinese chess (xiangqi) rules, legality checks and minimax tips."""
import re

from .base import BaseGame

FILES = "abcdefghi"
ROWS = 10
COLS = 9
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
MATE_SCORE = 100000


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        back = ["r", "h", "e", "a", "k", "a", "e", "h", "r"]
        self.grid[0] = back[:]
        self.grid[2][1] = "c"
        self.grid[2][7] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"
        self.grid[7][1] = "C"
        self.grid[7][7] = "C"
        self.grid[9] = [p.upper() for p in back]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def render(self, style="standard"):
        if style == "compact":
            width = 1
            gap = " "
            cell_fn = lambda p: p if p else "+"  # noqa: E731
        else:
            width = 2
            gap = "" if style == "standard" else " "
            cell_fn = lambda p: PIECE_NAMES[p] if p else "＋"  # noqa: E731
        header_units = [ch + (" " if width == 2 else "") for ch in FILES]
        lines = ["   " + gap.join(header_units)]
        for r in range(ROWS):
            if r == 5:
                lines.append("   " + "~ 楚 河 ~" + "        " + "~ 汉 界 ~")
            cells = [cell_fn(self.grid[r][c]) for c in range(COLS)]
            lines.append(f"{r:>2} " + gap.join(cells))
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    SIDE_NAMES = ("红方(帅)", "黑方(将)")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self._last = None

    # ----- basic helpers -----
    def reset_board(self):
        self.board = XiangqiBoard()
        self._last = None

    @staticmethod
    def _in_board(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    @staticmethod
    def _in_palace(row, col, red):
        if not 3 <= col <= 5:
            return False
        return 7 <= row <= 9 if red else 0 <= row <= 2

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        if fr == tr:
            lo, hi = sorted((fc, tc))
            return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
        if fc == tc:
            lo, hi = sorted((fr, tr))
            return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)
        return 0

    def _pattern_ok(self, fr, fc, tr, tc):
        """Movement rule of the piece at (fr, fc), ignoring self-check."""
        grid = self.board.grid
        if not self._in_board(fr, fc) or not self._in_board(tr, tc):
            return False
        piece = grid[fr][fc]
        if piece is None or (fr, fc) == (tr, tc):
            return False
        red = piece.isupper()
        kind = piece.upper()
        target = grid[tr][tc]
        if target is not None and target.isupper() == red:
            return False
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        if kind == "K":
            return self._in_palace(tr, tc, red) and adr + adc == 1
        if kind == "A":
            return self._in_palace(tr, tc, red) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if (red and tr < 5) or (not red and tr > 4):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
                return False
            if adr == 2:
                leg = (fr + dr // 2, fc)
            else:
                leg = (fr, fc + dc // 2)
            return grid[leg[0]][leg[1]] is None
        if kind == "R":
            if dr != 0 and dc != 0:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(fr, fc, tr, tc)
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if red else 1
            if dr == forward and dc == 0:
                return True
            crossed = fr <= 4 if red else fr >= 5
            return crossed and dr == 0 and adc == 1
        return False

    def _in_check(self, red):
        grid = self.board.grid
        king = "K" if red else "k"
        enemy_king = "k" if red else "K"
        king_pos = None
        enemy_pos = None
        enemies = []
        for r in range(ROWS):
            for c in range(COLS):
                p = grid[r][c]
                if p is None:
                    continue
                if p == king:
                    king_pos = (r, c)
                elif p == enemy_king:
                    enemy_pos = (r, c)
                if p.isupper() != red:
                    enemies.append((r, c))
        if king_pos is None:
            return True
        kr, kc = king_pos
        # Flying general: kings facing each other on an open file
        if enemy_pos is not None and enemy_pos[1] == kc and \
                self._count_between(enemy_pos[0], enemy_pos[1], kr, kc) == 0:
            return True
        for r, c in enemies:
            if self._pattern_ok(r, c, kr, kc):
                return True
        return False

    def _make(self, move):
        fr, fc, tr, tc = move
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def _unmake(self, move, captured):
        fr, fc, tr, tc = move
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured

    def _is_legal_for(self, move, red):
        captured = self._make(move)
        try:
            return not self._in_check(red)
        finally:
            self._unmake(move, captured)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        red = self.current_index == 0
        if not self._in_board(from_row, from_col) or not self._in_board(to_row, to_col):
            return False
        piece = self.board.grid[from_row][from_col]
        if piece is None or piece.isupper() != red:
            return False
        if not self._pattern_ok(from_row, from_col, to_row, to_col):
            return False
        return self._is_legal_for((from_row, from_col, to_row, to_col), red)

    def _pseudo_moves(self, red):
        grid = self.board.grid
        moves = []
        for r in range(ROWS):
            for c in range(COLS):
                p = grid[r][c]
                if p is None or p.isupper() != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._pattern_ok(r, c, tr, tc):
                            moves.append((r, c, tr, tc))
        return moves

    def _legal_moves(self, red):
        return [m for m in self._pseudo_moves(red) if self._is_legal_for(m, red)]

    def _has_legal_moves(self, red):
        for move in self._pseudo_moves(red):
            if self._is_legal_for(move, red):
                return True
        return False

    # ----- BaseGame hooks -----
    @staticmethod
    def _parse_token(token):
        return FILES.index(token[0]), int(token[1]), FILES.index(token[2]), int(token[3])

    def validate_input(self, text):
        if not isinstance(text, str):
            return None, "输入无效"
        token = re.sub(r"\s+", "", text).lower()
        match = re.fullmatch(r"([a-i])([0-9])([a-i])([0-9])", token)
        if not match:
            return None, "坐标格式错误，请输入如 b2e2 的走法（列a-i，行0-9）"
        fc, fr, tc, tr = self._parse_token(token)
        if not self._is_valid_move(fr, fc, tr, tc):
            return None, "非法走法：不符合棋子走法或会导致己方被将军"
        return token, None

    def apply_token(self, token, mover_index):
        fc, fr, tc, tr = self._parse_token(token)
        grid = self.board.grid
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        self._last = (tr, tc)

    def render_board(self):
        return self.board.render(self._style())

    def is_win_after_move(self):
        mover_red = self.current_index == 0
        return not self._has_legal_moves(not mover_red)

    # ----- minimax evaluation (tips only) -----
    def _evaluate(self):
        score = 0
        for row in self.board.grid:
            for p in row:
                if p is None:
                    continue
                value = PIECE_VALUES[p.upper()]
                score += value if p.isupper() else -value
        return score

    def _minimax(self, depth, red_to_move):
        if depth == 0:
            return self._evaluate()
        moves = self._legal_moves(red_to_move)
        if not moves:
            return -MATE_SCORE if red_to_move else MATE_SCORE
        best = None
        for move in moves:
            captured = self._make(move)
            score = self._minimax(depth - 1, not red_to_move)
            self._unmake(move, captured)
            if best is None or (red_to_move and score > best) or (not red_to_move and score < best):
                best = score
        return best

    def get_tip(self, depth=2):
        """Minimax tip; only offered once at least 10 moves have been played."""
        if len(self.moves) < 10:
            return "提示功能仅在对局进入后期（至少10手）开放。"
        red = self.current_index == 0
        moves = self._legal_moves(red)
        if not moves:
            return "当前无合法走法。"
        best_move = None
        best_score = None
        for move in moves:
            captured = self._make(move)
            score = self._minimax(depth - 1, not red)
            self._unmake(move, captured)
            better = best_score is None or (red and score > best_score) or \
                (not red and score < best_score)
            if better:
                best_score, best_move = score, move
        fr, fc, tr, tc = best_move
        notation = f"{FILES[fc]}{fr}{FILES[tc]}{tr}"
        return f"建议走法: {notation} (局面评估, 红方视角: {best_score})"
