"""Xiangqi board state and piece movement rule engine (16 pieces, 7 kinds per side)."""

ROWS = 10
COLS = 9
RED = "R"
BLACK = "B"
PIECE_CODES = "KAEHRCP"
PIECE_NAMES = {
    RED: {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"},
    BLACK: {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"},
}


def opposite(color):
    return BLACK if color == RED else RED


class XiangqiBoard:
    """grid[row][col]; row 0 is Black's back rank, row 9 is Red's back rank.
    Uppercase codes are Red pieces, lowercase codes are Black pieces."""

    ROWS = ROWS
    COLS = COLS

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial_position()

    def setup_initial_position(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        back_rank = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for col, code in enumerate(back_rank):
            self.grid[9][col] = code
            self.grid[0][col] = code.lower()
        for col in (1, 7):
            self.grid[7][col] = "C"
            self.grid[2][col] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    @staticmethod
    def is_inside(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    @staticmethod
    def color_of(piece):
        if piece is None:
            return None
        return RED if piece.isupper() else BLACK

    def place_piece(self, row, col, piece):
        if piece is None:
            self.grid[row][col] = None
            return
        if len(piece) != 1 or piece.upper() not in PIECE_CODES:
            raise ValueError(f"unknown xiangqi piece code: {piece!r}")
        self.grid[row][col] = piece

    def piece_at(self, row, col):
        if not self.is_inside(row, col):
            return None
        return self.grid[row][col]

    def find_king(self, color):
        code = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == code:
                    return r, c
        return None

    @staticmethod
    def in_palace(row, col, color):
        if not 3 <= col <= 5:
            return False
        return 7 <= row <= 9 if color == RED else 0 <= row <= 2

    @staticmethod
    def on_own_side(row, color):
        return row >= 5 if color == RED else row <= 4

    @staticmethod
    def crossed_river(row, color):
        return row <= 4 if color == RED else row >= 5

    def count_between(self, fr, fc, tr, tc):
        if fr == tr:
            lo, hi = sorted((fc, tc))
            return sum(1 for c in range(lo + 1, hi) if self.grid[fr][c] is not None)
        lo, hi = sorted((fr, tr))
        return sum(1 for r in range(lo + 1, hi) if self.grid[r][fc] is not None)

    def pattern_valid(self, fr, fc, tr, tc):
        """Movement rule for the piece at (fr, fc), ignoring self-check."""
        piece = self.piece_at(fr, fc)
        if piece is None or not self.is_inside(tr, tc):
            return False
        color = self.color_of(piece)
        kind = piece.upper()
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        if dr == 0 and dc == 0:
            return False
        target = self.grid[tr][tc]
        if target is not None and self.color_of(target) == color:
            return False

        if kind == "K":
            return adr + adc == 1 and self.in_palace(tr, tc, color)
        if kind == "A":
            return adr == 1 and adc == 1 and self.in_palace(tr, tc, color)
        if kind == "E":
            if adr != 2 or adc != 2 or not self.on_own_side(tr, color):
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
            return self.count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self.count_between(fr, fc, tr, tc)
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if color == RED else 1
            if dr == forward and dc == 0:
                return True
            return self.crossed_river(fr, color) and dr == 0 and adc == 1
        return False

    def attacked_by(self, row, col, by_color):
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is not None and self.color_of(piece) == by_color:
                    if self.pattern_valid(r, c, row, col):
                        return True
        return False

    def kings_face(self):
        red_king = self.find_king(RED)
        black_king = self.find_king(BLACK)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        return self.count_between(red_king[0], red_king[1], black_king[0], black_king[1]) == 0

    def in_check(self, color):
        king = self.find_king(color)
        if king is None:
            return True
        if self.attacked_by(king[0], king[1], opposite(color)):
            return True
        return self.kings_face()

    def is_legal_move(self, fr, fc, tr, tc, color=None):
        if not (self.is_inside(fr, fc) and self.is_inside(tr, tc)):
            return False
        piece = self.grid[fr][fc]
        if piece is None:
            return False
        mover = self.color_of(piece)
        if color is not None and mover != color:
            return False
        if not self.pattern_valid(fr, fc, tr, tc):
            return False
        captured = self.apply_move(fr, fc, tr, tc)
        legal = not self.in_check(mover)
        self.undo_move(fr, fc, tr, tc, captured)
        return legal

    def apply_move(self, fr, fc, tr, tc):
        """Move a piece without validation. Returns the captured piece code or None."""
        captured = self.grid[tr][tc]
        self.grid[tr][tc] = self.grid[fr][fc]
        self.grid[fr][fc] = None
        return captured

    def undo_move(self, fr, fc, tr, tc, captured):
        self.grid[fr][fc] = self.grid[tr][tc]
        self.grid[tr][tc] = captured

    def legal_moves(self, color):
        moves = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None or self.color_of(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self.is_legal_move(r, c, tr, tc, color):
                            moves.append((r, c, tr, tc))
        return moves
