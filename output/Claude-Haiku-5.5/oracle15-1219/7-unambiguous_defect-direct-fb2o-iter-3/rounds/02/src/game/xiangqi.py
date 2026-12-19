"""Chinese Chess (Xiangqi) battle module."""
import re

from game.base import BaseGame

ROWS = 10
COLS = 9
FILES = "abcdefghi"
MATE_SCORE = 100000
HINT_PIECE_LIMIT = 12
SOLDIER_CROSSED_BONUS = 10
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
POSITION_RE = re.compile(r"^([a-iA-I])([0-9])[\s\-]*([a-iA-I])([0-9])$")

# Row 0 is Black's back rank (lowercase), row 9 is Red's back rank (uppercase).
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


def _is_red(piece):
    return piece.isupper()


def _in_palace(row, col, red):
    rows = (7, 8, 9) if red else (0, 1, 2)
    return row in rows and 3 <= col <= 5


class XiangqiBoard:
    """10x9 board. grid[row][col] holds a piece code or None."""

    def __init__(self, initial=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if initial:
            self.setup_initial()

    def setup_initial(self):
        for r, line in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece if piece else None

    def get_piece(self, row, col):
        return self.grid[row][col]

    def find_king(self, red):
        target = "K" if red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return (r, c)
        return None

    def piece_count(self):
        return sum(1 for row in self.grid for piece in row if piece)


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    SUPPORTS_HINT = True
    MOVE_HELP = "a move as 'from to', e.g. b2 b4 (column a-i, row 0-9 as displayed)"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self._undo_stack = []  # (fr, fc, tr, tc, moved_piece, captured_piece)

    def side_name(self, index):
        return "Red" if index == 0 else "Black"

    def _red_to_move(self):
        return self.current_index == 0

    @staticmethod
    def _format_move(fr, fc, tr, tc):
        return f"{FILES[fc]}{fr}{FILES[tc]}{tr}"

    @staticmethod
    def _parse_move(text):
        """Parse 'b2 b4' / 'b2-b4' / 'b2b4' into ((fr, fc), (tr, tc)) or None."""
        if not isinstance(text, str):
            return None
        match = POSITION_RE.match(text.strip())
        if not match:
            return None
        fc = FILES.index(match.group(1).lower())
        fr = int(match.group(2))
        tc = FILES.index(match.group(3).lower())
        tr = int(match.group(4))
        return (fr, fc), (tr, tc)

    # ------------------------------------------------------------ geometry
    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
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

    def _geometry_ok(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        red = _is_red(piece)
        kind = piece.upper()
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        target = grid[tr][tc]

        if kind == "K":
            return _in_palace(tr, tc, red) and adr + adc == 1
        if kind == "A":
            return _in_palace(tr, tc, red) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if (red and tr < 5) or (not red and tr > 4):
                return False  # elephants may not cross the river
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
            if red:
                forward = dr == -1 and dc == 0
                sideways = dr == 0 and adc == 1 and fr <= 4
            else:
                forward = dr == 1 and dc == 0
                sideways = dr == 0 and adc == 1 and fr >= 5
            return forward or sideways
        return False

    def _pseudo_ok(self, fr, fc, tr, tc):
        """Movement rule check only (no check/king-facing legality)."""
        if not all(0 <= v < ROWS for v in (fr, tr)) or not all(0 <= v < COLS for v in (fc, tc)):
            return False
        if (fr, fc) == (tr, tc):
            return False
        piece = self.board.grid[fr][fc]
        if piece is None:
            return False
        target = self.board.grid[tr][tc]
        if target is not None and _is_red(target) == _is_red(piece):
            return False
        return self._geometry_ok(fr, fc, tr, tc)

    # ------------------------------------------------------------ legality
    def _kings_facing(self):
        red_king = self.board.find_king(True)
        black_king = self.board.find_king(False)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        col = red_king[1]
        lo, hi = sorted((red_king[0], black_king[0]))
        for r in range(lo + 1, hi):
            if self.board.grid[r][col] is not None:
                return False
        return True

    def _side_in_check(self, red):
        king = self.board.find_king(red)
        if king is None:
            return False
        kr, kc = king
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or _is_red(piece) == red:
                    continue
                if self._pseudo_ok(r, c, kr, kc):
                    return True
        return False

    def _is_legal_after(self, fr, fc, tr, tc, red):
        """Simulate the move and check that the mover's king is safe and kings do not face."""
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        try:
            return not self._side_in_check(red) and not self._kings_facing()
        finally:
            grid[fr][fc] = piece
            grid[tr][tc] = captured

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        if not self._pseudo_ok(from_row, from_col, to_row, to_col):
            return False
        red = _is_red(self.board.grid[from_row][from_col])
        if red != self._red_to_move():
            return False
        return self._is_legal_after(from_row, from_col, to_row, to_col, red)

    def pseudo_moves(self, red):
        moves = []
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or _is_red(piece) != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._pseudo_ok(fr, fc, tr, tc):
                            moves.append(((fr, fc), (tr, tc)))
        return moves

    def legal_moves(self, red):
        return [((fr, fc), (tr, tc)) for (fr, fc), (tr, tc) in self.pseudo_moves(red)
                if self._is_legal_after(fr, fc, tr, tc, red)]

    # ------------------------------------------------------------ search
    def _make(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        return piece, captured

    def _unmake(self, fr, fc, tr, tc, piece, captured):
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured

    def evaluate(self):
        """Static material evaluation from Red's point of view (positive = Red better)."""
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                value = PIECE_VALUES.get(kind, 0)
                red = _is_red(piece)
                if kind == "P" and ((red and r <= 4) or (not red and r >= 5)):
                    value += SOLDIER_CROSSED_BONUS
                score += value if red else -value
        return score

    def _minimax(self, depth, red_to_move):
        if self.board.find_king(True) is None:
            return -MATE_SCORE - depth
        if self.board.find_king(False) is None:
            return MATE_SCORE + depth
        if depth == 0:
            return self.evaluate()
        moves = self.pseudo_moves(red_to_move)
        if not moves:
            return -MATE_SCORE if red_to_move else MATE_SCORE
        best = None
        for (fr, fc), (tr, tc) in moves:
            undo = self._make(fr, fc, tr, tc)
            try:
                value = self._minimax(depth - 1, not red_to_move)
            finally:
                self._unmake(fr, fc, tr, tc, *undo)
            if best is None or (red_to_move and value > best) or \
                    (not red_to_move and value < best):
                best = value
        return best

    def best_move(self, depth=2):
        """Minimax search over legal moves for the side to move."""
        red = self._red_to_move()
        chosen = None
        best_value = None
        for (fr, fc), (tr, tc) in self.legal_moves(red):
            undo = self._make(fr, fc, tr, tc)
            try:
                value = self._minimax(depth - 1, not red)
            finally:
                self._unmake(fr, fc, tr, tc, *undo)
            if best_value is None or (red and value > best_value) or \
                    (not red and value < best_value):
                best_value = value
                chosen = ((fr, fc), (tr, tc))
        return chosen

    def hint(self):
        """Minimax tip. Only offered in the endgame (few pieces left)."""
        if self.finished:
            return "The battle is already over."
        if self.board.piece_count() > HINT_PIECE_LIMIT:
            return (f"Hints are only available in the endgame "
                    f"(no more than {HINT_PIECE_LIMIT} pieces on the board).")
        best = self.best_move(depth=2)
        if best is None:
            return "No legal move available."
        (fr, fc), (tr, tc) = best
        return f"Suggested move (minimax, depth 2): {self._format_move(fr, fc, tr, tc)}"

    # ------------------------------------------------------------ actions
    def _apply(self, fr, fc, tr, tc):
        piece, captured = self._make(fr, fc, tr, tc)
        self._undo_stack.append((fr, fc, tr, tc, piece, captured))
        return captured

    def process_move(self, text):
        if self.finished:
            return "The battle is already over."
        parsed = self._parse_move(text)
        if parsed is None:
            return "Invalid format. Use 'from to', e.g. b2 b4 (column a-i, row 0-9)."
        (fr, fc), (tr, tc) = parsed
        if not self._is_valid_move(fr, fc, tr, tc):
            return "Illegal move for this piece, or it would leave the king in check."
        token = self._format_move(fr, fc, tr, tc)
        captured = self._apply(fr, fc, tr, tc)
        self._commit_move(token)
        mover = self.current_player
        self._switch_turn()
        message = f"{mover.name} moved {token}."
        if captured is not None:
            message += f" Captured {captured}."
        next_red = self._red_to_move()
        if not self.legal_moves(next_red):
            # Checkmate or stalemate: the side that cannot move loses (Chinese rules).
            self._finish(mover, "opponent has no legal move (checkmate or stalemate)")
            return message + f" {mover.name} wins: opponent has no legal move."
        if self._side_in_check(next_red):
            message += " Check!"
        return message

    def _apply_token(self, token):
        parsed = self._parse_move(token)
        if parsed is None:
            return False
        (fr, fc), (tr, tc) = parsed
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        self._apply(fr, fc, tr, tc)
        return True

    def _revert_board(self):
        fr, fc, tr, tc, piece, captured = self._undo_stack.pop()
        self.board.grid[fr][fc] = piece
        self.board.grid[tr][tc] = captured

    def board_text(self):
        from ui.renderer import render_xiangqi
        return render_xiangqi(self.board.grid, self.board_style())
