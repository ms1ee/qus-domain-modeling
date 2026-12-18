"""Chinese Chess (Xiangqi) battle module on a 10x9 board with full movement rules."""
import re

from game.base import BaseGame, DRAW, render_board_text

ROWS = 10
COLS = 9
MOVE_PATTERN = re.compile(r"^([a-i])([0-9])\s*-?\s*([a-i])([0-9])$")
INITIAL_ROWS = {
    0: "rheakaehr",
    2: ".c.....c.",
    3: "p.p.p.p.p",
    6: "P.P.P.P.P",
    7: ".C.....C.",
    9: "RHEAKAEHR",
}
PIECE_VALUES = {"K": 0, "A": 2, "E": 2, "H": 4, "R": 9, "C": 4.5, "P": 1}
PIECE_NAMES = {
    "K": "King/将帅", "A": "Advisor/士", "E": "Elephant/相象", "H": "Horse/马",
    "R": "Chariot/车", "C": "Cannon/炮", "P": "Soldier/兵卒",
}
MINIMAX_DEPTH = 2
MATE_SCORE = 10000
TIP_WINDOW = 10


def is_red(piece):
    return piece.isupper()


class XiangqiBoard:
    """grid[row][col]; row 0 = Black back rank, row 9 = Red back rank.
    Uppercase = Red, lowercase = Black, None = empty."""

    ROWS = ROWS
    COLS = COLS

    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        for row, text in INITIAL_ROWS.items():
            for col, ch in enumerate(text):
                self.grid[row][col] = None if ch == "." else ch

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_inside(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def find_king(self, red):
        target = "K" if red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return r, c
        return None

    def apply_move(self, fr, fc, tr, tc):
        captured = self.grid[tr][tc]
        self.grid[tr][tc] = self.grid[fr][fc]
        self.grid[fr][fc] = None
        return captured

    def undo_move(self, fr, fc, tr, tc, piece, captured):
        self.grid[fr][fc] = piece
        self.grid[tr][tc] = captured

    def render(self, style="standard"):
        cell_rows = [["+" if p is None else p for p in row] for row in self.grid]
        labels = list(range(ROWS))
        cols = [chr(ord("a") + c) for c in range(COLS)]
        return render_board_text(cell_rows, labels, cols, style, river_after=4,
                                 river_text="楚 河          汉 界")


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    SIDE_LABELS = ("Red 红方", "Black 黑方")
    MOVE_HINT = ("enter a move as from-square + to-square, e.g. b9c7 "
                 "(columns a-i, rows 0-9; row 0 = Black back rank)")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ------------------------------------------------------------ geometry
    @staticmethod
    def _in_palace(row, col, red):
        if not 3 <= col <= 5:
            return False
        return 7 <= row <= 9 if red else 0 <= row <= 2

    @staticmethod
    def _past_river(row, red):
        return row <= 4 if red else row >= 5

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        if fr == tr:
            lo, hi = sorted((fc, tc))
            return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
        lo, hi = sorted((fr, tr))
        return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)

    # ------------------------------------------------------------ rules
    def _pattern_ok(self, fr, fc, tr, tc):
        """Movement-pattern check for the piece at (fr, fc) (ignores check safety)."""
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None or not self.board.is_inside(tr, tc):
            return False
        dr, dc = tr - fr, tc - fc
        if dr == 0 and dc == 0:
            return False
        target = grid[tr][tc]
        red = is_red(piece)
        if target is not None and is_red(target) == red:
            return False
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()
        if kind == "K":
            return adr + adc == 1 and self._in_palace(tr, tc, red)
        if kind == "A":
            return adr == 1 and adc == 1 and self._in_palace(tr, tc, red)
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
            if dr == 0 and adc == 1 and self._past_river(fr, red):
                return True
            return False
        return False

    def _kings_face(self):
        red_king = self.board.find_king(True)
        black_king = self.board.find_king(False)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self._count_between(red_king[0], red_king[1], black_king[0], black_king[1]) == 0

    def _is_in_check(self, red):
        king = self.board.find_king(red)
        if king is None:
            return True
        if self._kings_face():
            return True
        grid = self.board.grid
        kr, kc = king
        for r in range(ROWS):
            for c in range(COLS):
                p = grid[r][c]
                if p is not None and is_red(p) != red and self._pattern_ok(r, c, kr, kc):
                    return True
        return False

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (self.board.is_inside(from_row, from_col) and self.board.is_inside(to_row, to_col)):
            return False
        piece = self.board.get_piece(from_row, from_col)
        if piece is None:
            return False
        if not self._pattern_ok(from_row, from_col, to_row, to_col):
            return False
        red = is_red(piece)
        captured = self.board.apply_move(from_row, from_col, to_row, to_col)
        try:
            legal = not self._is_in_check(red)
        finally:
            self.board.undo_move(from_row, from_col, to_row, to_col, piece, captured)
        return legal

    def legal_moves(self, red):
        moves = []
        for r in range(ROWS):
            for c in range(COLS):
                p = self.board.get_piece(r, c)
                if p is None or is_red(p) != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(r, c, tr, tc):
                            moves.append((r, c, tr, tc))
        return moves

    # ------------------------------------------------------------ hooks
    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.match(text.strip().lower())
        if not match:
            return None
        fc = ord(match.group(1)) - ord("a")
        fr = int(match.group(2))
        tc = ord(match.group(3)) - ord("a")
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def _apply_coordinate(self, text):
        parsed = self._parse_move(text)
        if parsed is None:
            raise ValueError("无效走法格式，请使用类似 b9c7 的格式（列 a-i，行 0-9）。")
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            raise ValueError("起点没有棋子。")
        if is_red(piece) != (self.current_index == 0):
            raise ValueError("这不是你的棋子。")
        if not self._is_valid_move(fr, fc, tr, tc):
            raise ValueError("该走法不符合规则，或会导致己方被将军。")
        captured = self.board.apply_move(fr, fc, tr, tc)
        canonical = f"{chr(ord('a') + fc)}{fr}{chr(ord('a') + tc)}{tr}"
        return canonical, (fr, fc, tr, tc, piece, captured)

    def _revert(self, undo_data):
        fr, fc, tr, tc, piece, captured = undo_data
        self.board.undo_move(fr, fc, tr, tc, piece, captured)

    def _check_outcome(self, rec):
        opponent_red = rec.side_index == 1
        if not self.legal_moves(opponent_red):
            return rec.side_index
        return None

    def _post_move_messages(self, rec):
        opponent_red = rec.side_index == 1
        if self._is_in_check(opponent_red):
            return ["将军！"]
        return []

    # ------------------------------------------------------------ minimax tips
    def _evaluate(self):
        score = 0.0
        for row in self.board.grid:
            for p in row:
                if p is not None:
                    value = PIECE_VALUES.get(p.upper(), 0)
                    score += value if is_red(p) else -value
        return score

    def _minimax(self, depth, red_to_move, alpha, beta):
        if depth == 0:
            return self._evaluate()
        moves = self.legal_moves(red_to_move)
        if not moves:
            return -MATE_SCORE if red_to_move else MATE_SCORE
        if red_to_move:
            best = float("-inf")
            for fr, fc, tr, tc in moves:
                piece = self.board.get_piece(fr, fc)
                captured = self.board.apply_move(fr, fc, tr, tc)
                try:
                    score = self._minimax(depth - 1, False, alpha, beta)
                finally:
                    self.board.undo_move(fr, fc, tr, tc, piece, captured)
                if score > best:
                    best = score
                if best > alpha:
                    alpha = best
                if alpha >= beta:
                    break
            return best
        best = float("inf")
        for fr, fc, tr, tc in moves:
            piece = self.board.get_piece(fr, fc)
            captured = self.board.apply_move(fr, fc, tr, tc)
            try:
                score = self._minimax(depth - 1, True, alpha, beta)
            finally:
                self.board.undo_move(fr, fc, tr, tc, piece, captured)
            if score < best:
                best = score
            if best < beta:
                beta = best
            if alpha >= beta:
                break
        return best

    def suggest_move(self):
        """Minimax (depth 2) suggestion for the side to move. Used only for tips."""
        red = self.current_index == 0
        best_move = None
        best_score = None
        for fr, fc, tr, tc in self.legal_moves(red):
            piece = self.board.get_piece(fr, fc)
            captured = self.board.apply_move(fr, fc, tr, tc)
            try:
                score = self._minimax(MINIMAX_DEPTH - 1, not red, float("-inf"), float("inf"))
            finally:
                self.board.undo_move(fr, fc, tr, tc, piece, captured)
            if best_score is None or (red and score > best_score) or (not red and score < best_score):
                best_move, best_score = (fr, fc, tr, tc), score
        return best_move, best_score

    def show_tip(self):
        if len(self.history) < TIP_WINDOW:
            print(f"提示功能在对局进行到第 {TIP_WINDOW} 步及以后开放。")
            return
        move, score = self.suggest_move()
        if move is None:
            print("当前没有可行走法。")
            return
        fr, fc, tr, tc = move
        coord = f"{chr(ord('a') + fc)}{fr}{chr(ord('a') + tc)}{tr}"
        print(f"提示（极小化极大搜索，深度 {MINIMAX_DEPTH}）：建议走法 {coord}，评估分 {score:+.1f}")
