"""Chinese Chess (Xiangqi) on a 9x10 board with full movement rules and minimax tips."""

import re

from game.base import BaseBoardGame

ROWS = 10
COLS = 9
COLUMN_LETTERS = "abcdefghi"
MOVE_RE = re.compile(r"^\s*([a-iA-I])(\d)\s*[-\s]?\s*([a-iA-I])(\d)\s*$")
POSITION_RE = re.compile(r"^\s*([a-iA-I])(\d)\s*$")
PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MATE_SCORE = 100000
INF = float("inf")


def initial_grid():
    grid = [[None] * COLS for _ in range(ROWS)]
    grid[0] = list("rheakaehr")
    grid[2][1] = "c"
    grid[2][7] = "c"
    for col in (0, 2, 4, 6, 8):
        grid[3][col] = "p"
        grid[6][col] = "P"
    grid[7][1] = "C"
    grid[7][7] = "C"
    grid[9] = list("RHEAKAEHR")
    return grid


class XiangqiBoard:
    """Board state and rule engine. Uppercase = Red, lowercase = Black.

    Row 0 is Black's back rank, row 9 is Red's back rank.
    """

    def __init__(self):
        self.grid = initial_grid()

    # -------------------------------------------------------- basics
    @staticmethod
    def in_bounds(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece (None clears the cell). Returns the previous content."""
        previous = self.grid[row][col]
        self.grid[row][col] = piece
        return previous

    @staticmethod
    def _in_palace(row, col, is_red):
        if not (3 <= col <= 5):
            return False
        return 7 <= row <= 9 if is_red else 0 <= row <= 2

    def find_king(self, is_red):
        target = "K" if is_red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return r, c
        return None

    def _count_between(self, fr, fc, tr, tc):
        step_r = (tr > fr) - (tr < fr)
        step_c = (tc > fc) - (tc < fc)
        count = 0
        r, c = fr + step_r, fc + step_c
        while (r, c) != (tr, tc):
            if self.grid[r][c] is not None:
                count += 1
            r += step_r
            c += step_c
        return count

    # ------------------------------------------------------ movement rules
    def pseudo_legal(self, fr, fc, tr, tc):
        """Check whether the piece at (fr, fc) may move to (tr, tc) by its own pattern."""
        if not (self.in_bounds(fr, fc) and self.in_bounds(tr, tc)):
            return False
        if (fr, fc) == (tr, tc):
            return False
        piece = self.grid[fr][fc]
        if piece is None:
            return False
        target = self.grid[tr][tc]
        red = piece.isupper()
        if target is not None and target.isupper() == red:
            return False
        dr = tr - fr
        dc = tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()

        if kind == "K":
            return self._in_palace(tr, tc, red) and adr + adc == 1
        if kind == "A":
            return self._in_palace(tr, tc, red) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if (red and tr < 5) or (not red and tr > 4):
                return False
            return self.grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if (adr, adc) not in ((2, 1), (1, 2)):
                return False
            if adr == 2:
                leg_r, leg_c = fr + dr // 2, fc
            else:
                leg_r, leg_c = fr, fc + dc // 2
            return self.grid[leg_r][leg_c] is None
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

    def kings_face(self):
        red_king = self.find_king(True)
        black_king = self.find_king(False)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        col = red_king[1]
        lo, hi = sorted((red_king[0], black_king[0]))
        for r in range(lo + 1, hi):
            if self.grid[r][col] is not None:
                return False
        return True

    def is_in_check(self, is_red):
        king = self.find_king(is_red)
        if king is None:
            return False
        if self.kings_face():
            return True
        kr, kc = king
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is not None and piece.isupper() != is_red:
                    if self.pseudo_legal(r, c, kr, kc):
                        return True
        return False

    def is_legal_move(self, fr, fc, tr, tc):
        """Pattern-legal and does not leave the mover's own general in check."""
        if not self.pseudo_legal(fr, fc, tr, tc):
            return False
        piece = self.grid[fr][fc]
        is_red = piece.isupper()
        captured = self.apply_move(fr, fc, tr, tc)
        try:
            in_check = self.is_in_check(is_red)
        finally:
            self.revert_move(fr, fc, tr, tc, captured)
        return not in_check

    def apply_move(self, fr, fc, tr, tc):
        captured = self.grid[tr][tc]
        self.grid[tr][tc] = self.grid[fr][fc]
        self.grid[fr][fc] = None
        return captured

    def revert_move(self, fr, fc, tr, tc, captured):
        self.grid[fr][fc] = self.grid[tr][tc]
        self.grid[tr][tc] = captured

    def legal_moves(self, is_red):
        moves = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None or piece.isupper() != is_red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self.pseudo_legal(r, c, tr, tc) and self.is_legal_move(r, c, tr, tc):
                            moves.append((r, c, tr, tc))
        return moves

    def has_legal_move(self, is_red):
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None or piece.isupper() != is_red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self.pseudo_legal(r, c, tr, tc) and self.is_legal_move(r, c, tr, tc):
                            return True
        return False

    # ------------------------------------------------ evaluation and search
    def evaluate(self):
        """Material and advancement evaluation from Red's perspective."""
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None:
                    continue
                red = piece.isupper()
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P" and ((red and r <= 4) or (not red and r >= 5)):
                    value += 10
                score += value if red else -value
        return score

    def _search(self, depth, red_to_move, alpha, beta):
        moves = self.legal_moves(red_to_move)
        if not moves:
            return -MATE_SCORE if red_to_move else MATE_SCORE
        if depth == 0:
            return self.evaluate()
        if red_to_move:
            best = -INF
            for fr, fc, tr, tc in moves:
                captured = self.apply_move(fr, fc, tr, tc)
                score = self._search(depth - 1, False, alpha, beta)
                self.revert_move(fr, fc, tr, tc, captured)
                best = max(best, score)
                alpha = max(alpha, best)
                if alpha >= beta:
                    break
            return best
        best = INF
        for fr, fc, tr, tc in moves:
            captured = self.apply_move(fr, fc, tr, tc)
            score = self._search(depth - 1, True, alpha, beta)
            self.revert_move(fr, fc, tr, tc, captured)
            best = min(best, score)
            beta = min(beta, best)
            if alpha >= beta:
                break
        return best

    def best_move(self, is_red, depth=2):
        """Minimax with alpha-beta pruning. Used only for player tips, never for AI play."""
        moves = self.legal_moves(is_red)
        if not moves:
            return None, None
        best = None
        best_score = None
        for move in moves:
            captured = self.apply_move(*move)
            score = self._search(depth - 1, not is_red, -INF, INF)
            self.revert_move(*move, captured)
            if best_score is None or (is_red and score > best_score) or (not is_red and score < best_score):
                best, best_score = move, score
        return best, best_score

    # ------------------------------------------------------------ rendering
    def render(self, style="standard"):
        if style == "compact":
            return "\n".join("".join(cell or "." for cell in row) for row in self.grid)
        lines = []
        if style == "expanded":
            lines.append("     " + "".join(f"{ch:<4}" for ch in COLUMN_LETTERS).rstrip())
            for r, row in enumerate(self.grid):
                lines.append(f"{r:>3}  " + "   ".join(cell or "." for cell in row))
                if r == 4:
                    lines.append("      ~~~~~~~~~~~~ 楚河 ~~~~~~~~~~~~ 汉界 ~~~~~~~~~~~~")
            return "\n".join(lines)
        lines.append("   " + " ".join(COLUMN_LETTERS))
        for r, row in enumerate(self.grid):
            lines.append(f"{r:>2} " + " ".join(cell or "." for cell in row))
            if r == 4:
                lines.append("   ~~~~~ 楚河 ~~~~~ 汉界 ~~~~~")
        return "\n".join(lines)


class XiangqiGame(BaseBoardGame):
    GAME_TYPE = "xiangqi"
    SIDE_NAMES = ("红方", "黑方")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    def render(self):
        return self.board.render(self.config_manager.get_board_style())

    def _is_red_turn(self):
        return self.turn_index == 0

    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = MOVE_RE.match(text)
        if not match:
            return None
        fc = COLUMN_LETTERS.index(match.group(1).lower())
        fr = int(match.group(2))
        tc = COLUMN_LETTERS.index(match.group(3).lower())
        tr = int(match.group(4))
        if not (self.board.in_bounds(fr, fc) and self.board.in_bounds(tr, tc)):
            return None
        return fr, fc, tr, tc

    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        match = POSITION_RE.match(text)
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).lower())
        row = int(match.group(2))
        if not self.board.in_bounds(row, col):
            return None
        return row, col

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return self.board.is_legal_move(from_row, from_col, to_row, to_col)

    def _try_move(self, text):
        parsed = self._parse_move(text)
        if parsed is None:
            return False, "走法格式错误，请输入如 b2e2 或 b2 e2 的格式。", None
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            return False, "起点没有棋子。", None
        is_red_piece = piece.isupper()
        if is_red_piece != self._is_red_turn():
            return False, "这不是你的棋子。", None
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "走法不合规，或会导致己方将帅被将军。", None
        captured = self.board.apply_move(fr, fc, tr, tc)
        canonical = f"{COLUMN_LETTERS[fc]}{fr}{COLUMN_LETTERS[tc]}{tr}"
        undo = {
            "text": canonical,
            "fr": fr,
            "fc": fc,
            "tr": tr,
            "tc": tc,
            "piece": piece,
            "captured": captured,
            "is_red": is_red_piece,
        }
        message = f"{self.current_player.name} 走子 {canonical}"
        if captured is not None:
            message += f" 吃掉 {captured}"
        if self.board.is_in_check(not is_red_piece):
            message += "  将军!"
        return True, message, undo

    def _undo_move(self, undo):
        self.board.revert_move(undo["fr"], undo["fc"], undo["tr"], undo["tc"], undo["captured"])

    def _is_winning_state(self, undo):
        """The side that just moved wins when the opponent has no legal move (mate or stalemate)."""
        return not self.board.has_legal_move(not undo["is_red"])

    def get_tip(self):
        """Suggest a move for the side to move using minimax (depth 2)."""
        move, score = self.board.best_move(self._is_red_turn(), depth=2)
        if move is None:
            return "当前无合法走法。"
        fr, fc, tr, tc = move
        text = f"{COLUMN_LETTERS[fc]}{fr}{COLUMN_LETTERS[tc]}{tr}"
        return f"提示（极小化极大搜索，深度2）：推荐走法 {text}，局面评估 {score}（红方视角）"
