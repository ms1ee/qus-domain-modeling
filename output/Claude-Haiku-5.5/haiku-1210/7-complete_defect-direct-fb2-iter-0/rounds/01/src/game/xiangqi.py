"""Chinese chess (xiangqi) battle module on a 9x10 board."""
import re

from game.base import BaseGame

ROWS = 10
COLS = 9
EMPTY_SYMBOL = "+"
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
PIECE_CODES = set("KAEHRCPkaehrcp")
MOVE_PATTERN = re.compile(r"^([a-i])(\d)\s*-?\s*([a-i])(\d)$")
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
SOLDIER_CROSSED_BONUS = 10
MATE_SCORE = 100000
DRAW_NO_CAPTURE_MOVES = 120

# row 0 = Black's back rank, row 9 = Red's back rank. Lowercase = Black, uppercase = Red.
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


class XiangqiBoard:
    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        for r, line in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError("position out of board")
        if piece is None:
            self.grid[row][col] = None
            return
        if not isinstance(piece, str) or piece not in PIECE_CODES:
            raise ValueError(f"Unknown xiangqi piece code: {piece!r}")
        self.grid[row][col] = piece

    def clear(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def render_lines(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        lines = ["   " + sep.join("abcdefghi")]
        for r in range(ROWS):
            cells = [self.grid[r][c] or EMPTY_SYMBOL for c in range(COLS)]
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("   ~~~~~~~  楚 河      汉 界  ~~~~~~~")
        return lines


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_TITLE = "Chinese Chess (Xiangqi)"
    SIDE_LABELS = ("Red (upper-case)", "Black (lower-case)")
    HELP_TEXT = (
        "Enter a move as from-to, e.g. h2e2 (columns a-i, rows 0-9; row 0 = Black's back rank).\n"
        "Uppercase = Red, lowercase = Black. K king, A advisor, E elephant, H horse,\n"
        "R chariot, C cannon, P soldier.\n"
        "Commands: undo (last move only) | tip | forfeit | log | help | quit (save & exit)"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ----- geometry helpers -----
    @staticmethod
    def _in_palace(is_red, row, col):
        rows = range(7, 10) if is_red else range(0, 3)
        return row in rows and 3 <= col <= 5

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        if fr == tr:
            lo, hi = sorted((fc, tc))
            return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
        if fc == tc:
            lo, hi = sorted((fr, tr))
            return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)
        return -1

    def _pseudo_move_ok(self, fr, fc, tr, tc):
        """Movement rule check for the piece at (fr, fc), ignoring self-check."""
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        is_red = piece.isupper()
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()

        if kind == "K":
            return adr + adc == 1 and self._in_palace(is_red, tr, tc)
        if kind == "A":
            return adr == 1 and adc == 1 and self._in_palace(is_red, tr, tc)
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if is_red and tr < 5:
                return False
            if not is_red and tr > 4:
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
            if dr != 0 and dc != 0:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(fr, fc, tr, tc)
            if grid[tr][tc] is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if is_red else 1
            crossed = fr <= 4 if is_red else fr >= 5
            if dc == 0 and dr == forward:
                return True
            if crossed and dr == 0 and adc == 1:
                return True
            return False
        return False

    def _find_king(self, is_red):
        target = "K" if is_red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.board.grid[r][c] == target:
                    return (r, c)
        return None

    def kings_face(self):
        """True if the two generals face each other on an open file."""
        red = self._find_king(True)
        black = self._find_king(False)
        if red is None or black is None or red[1] != black[1]:
            return False
        lo, hi = sorted((red[0], black[0]))
        return all(self.board.grid[r][red[1]] is None for r in range(lo + 1, hi))

    def is_in_check(self, is_red):
        king = self._find_king(is_red)
        if king is None:
            return False
        kr, kc = king
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and piece.isupper() != is_red:
                    if self._pseudo_move_ok(r, c, kr, kc):
                        return True
        return False

    def _leaves_king_in_danger(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        try:
            unsafe = self.is_in_check(piece.isupper()) or self.kings_face()
        finally:
            grid[fr][fc] = piece
            grid[tr][tc] = captured
        return unsafe

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        piece = self.board.grid[from_row][from_col]
        if piece is None:
            return False
        target = self.board.grid[to_row][to_col]
        if target is not None and target.isupper() == piece.isupper():
            return False
        if not self._pseudo_move_ok(from_row, from_col, to_row, to_col):
            return False
        return not self._leaves_king_in_danger(from_row, from_col, to_row, to_col)

    def legal_moves(self, is_red):
        moves = []
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or piece.isupper() != is_red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def has_legal_move(self, is_red):
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or piece.isupper() != is_red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            return True
        return False

    # ----- notation -----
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

    @staticmethod
    def _notation(fr, fc, tr, tc):
        return f"{chr(ord('a') + fc)}{fr}{chr(ord('a') + tc)}{tr}"

    # ----- BaseGame hooks -----
    def _apply_move(self, text):
        parsed = self._parse_move(text)
        if parsed is None:
            return False, "走法格式错误（示例：h2e2，列 a-i，行 0-9）。", None, None
        fr, fc, tr, tc = parsed
        piece = self.board.grid[fr][fc]
        if piece is None:
            return False, "起点没有棋子。", None, None
        if piece.isupper() != (self.side == 0):
            return False, "这不是你的棋子。", None, None
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "非法走法。", None, None
        captured = self.board.grid[tr][tc]
        self.board.grid[tr][tc] = piece
        self.board.grid[fr][fc] = None
        notation = self._notation(fr, fc, tr, tc)
        record = {"from": (fr, fc), "to": (tr, tc), "piece": piece,
                  "captured": captured, "side": self.side}
        message = f"{notation} moved."
        if captured is not None:
            message += f" Captured {captured}."
        return True, message, notation, record

    def _revert(self, record):
        fr, fc = record["from"]
        tr, tc = record["to"]
        self.board.grid[fr][fc] = record["piece"]
        self.board.grid[tr][tc] = record["captured"]

    def _winner_after_move(self, record):
        opponent_is_red = record["side"] == 1
        if self._find_king(opponent_is_red) is None:
            return record["side"]
        if not self.has_legal_move(opponent_is_red):
            return record["side"]
        return None

    def _is_draw(self):
        if len(self.record_history) < DRAW_NO_CAPTURE_MOVES:
            return False
        recent = self.record_history[-DRAW_NO_CAPTURE_MOVES:]
        return all(record["captured"] is None for record in recent)

    def render(self):
        for line in self.board.render_lines(self.display_style()):
            print(line)

    # ----- minimax tips (only used for hints, not for AI play) -----
    def evaluate(self):
        """Material evaluation from Red's perspective."""
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P":
                    if (piece.isupper() and r <= 4) or (piece.islower() and r >= 5):
                        value += SOLDIER_CROSSED_BONUS
                score += value if piece.isupper() else -value
        return score

    def _raw_move(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        return piece, captured

    def _raw_unmove(self, fr, fc, tr, tc, piece, captured):
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured

    def _minimax(self, depth, red_to_move):
        if depth == 0:
            return self.evaluate()
        moves = self.legal_moves(red_to_move)
        if not moves:
            return -MATE_SCORE if red_to_move else MATE_SCORE
        best = None
        for fr, fc, tr, tc in moves:
            piece, captured = self._raw_move(fr, fc, tr, tc)
            score = self._minimax(depth - 1, not red_to_move)
            self._raw_unmove(fr, fc, tr, tc, piece, captured)
            if best is None or (red_to_move and score > best) or (not red_to_move and score < best):
                best = score
        return best

    def get_tip(self, depth=2):
        """Return (notation, score) for the best move found by minimax, or None."""
        red_now = self.side == 0
        moves = self.legal_moves(red_now)
        if not moves:
            return None
        best_move = None
        best_score = None
        for fr, fc, tr, tc in moves:
            piece, captured = self._raw_move(fr, fc, tr, tc)
            score = self._minimax(depth - 1, not red_now)
            self._raw_unmove(fr, fc, tr, tc, piece, captured)
            better = (best_score is None or
                      (red_now and score > best_score) or
                      (not red_now and score < best_score))
            if better:
                best_score = score
                best_move = (fr, fc, tr, tc)
        if best_move is None:
            return None
        return self._notation(*best_move), best_score

    def handle_command(self, command):
        if command != "tip":
            return False
        if len(self.move_history) < 10:
            print("Tips are available once at least 10 moves have been played.")
            return True
        tip = self.get_tip()
        if tip is None:
            print("No legal moves available.")
        else:
            notation, score = tip
            print(f"Suggested move: {notation} (minimax evaluation {score:+d}, Red perspective)")
        return True
