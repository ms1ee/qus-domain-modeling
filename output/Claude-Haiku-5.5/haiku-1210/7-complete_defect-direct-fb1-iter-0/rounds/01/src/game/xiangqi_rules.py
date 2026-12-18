"""Chinese chess rule engine: piece movement, check detection, legal moves and minimax evaluation.

Board: 10 rows x 9 columns, grid[row][col]. Row 0 is Black's back rank, row 9 is Red's.
Red pieces are uppercase, Black pieces lowercase. Kinds: K A E H R C P.
"""

ROWS = 10
COLS = 9
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
PIECE_KINDS = frozenset(PIECE_VALUES)
WIN_SCORE = 1_000_000
INF = 10 ** 9


def in_board(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, red):
    if not (3 <= col <= 5):
        return False
    return 7 <= row <= 9 if red else 0 <= row <= 2


def on_own_side(row, red):
    """Whether a row lies on the side of the river belonging to the given colour."""
    return row >= 5 if red else row <= 4


def _count_between(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two squares on the same row or column."""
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


def can_move_piece(grid, fr, fc, tr, tc):
    """Pseudo-legal movement check (piece rules only, no self-check test)."""
    if not (in_board(fr, fc) and in_board(tr, tc)):
        return False
    if fr == tr and fc == tc:
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    red = piece.isupper()
    kind = piece.upper()
    if target is not None and target.isupper() == red:
        return False

    dr = tr - fr
    dc = tc - fc
    adr = abs(dr)
    adc = abs(dc)

    if kind == "K":
        # Flying general: kings facing each other along an open file.
        if target is not None and target.upper() == "K" and dc == 0:
            return _count_between(grid, fr, fc, tr, tc) == 0
        return in_palace(tr, tc, red) and adr + adc == 1

    if kind == "A":
        return in_palace(tr, tc, red) and adr == 1 and adc == 1

    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if not on_own_side(tr, red):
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

    if kind == "R":
        if dr != 0 and dc != 0:
            return False
        return _count_between(grid, fr, fc, tr, tc) == 0

    if kind == "C":
        if dr != 0 and dc != 0:
            return False
        between = _count_between(grid, fr, fc, tr, tc)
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


def find_king(grid, red):
    target = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def apply_move(grid, fr, fc, tr, tc):
    """Return a new grid with the move applied (the original grid is untouched)."""
    new_grid = [list(row) for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def is_in_check(grid, red):
    """Whether the king of the given colour is attacked (missing king counts as lost)."""
    king = find_king(grid, red)
    if king is None:
        return True
    kr, kc = king
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece.isupper() != red:
                if can_move_piece(grid, r, c, kr, kc):
                    return True
    return False


def is_legal_move(grid, fr, fc, tr, tc, red_to_move):
    piece = grid[fr][fc] if in_board(fr, fc) else None
    if piece is None or piece.isupper() != red_to_move:
        return False
    if not can_move_piece(grid, fr, fc, tr, tc):
        return False
    return not is_in_check(apply_move(grid, fr, fc, tr, tc), red_to_move)


def legal_moves(grid, red):
    """All legal moves (fr, fc, tr, tc) for the side of the given colour."""
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece.isupper() != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if can_move_piece(grid, fr, fc, tr, tc) and \
                            not is_in_check(apply_move(grid, fr, fc, tr, tc), red):
                        moves.append((fr, fc, tr, tc))
    return moves


def evaluate(grid):
    """Material evaluation from Red's perspective (positive favours Red)."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            red = piece.isupper()
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P" and ((red and r <= 4) or (not red and r >= 5)):
                value += 10
            score += value if red else -value
    return score


def minimax(grid, depth, red_to_move):
    """Depth-limited minimax used only to produce hints. Returns (score, best move or None)."""
    if depth <= 0:
        return evaluate(grid), None
    moves = legal_moves(grid, red_to_move)
    if not moves:
        return (-WIN_SCORE if red_to_move else WIN_SCORE), None
    best_move = None
    if red_to_move:
        best = -INF
        for move in moves:
            score, _ = minimax(apply_move(grid, *move), depth - 1, False)
            if score > best:
                best, best_move = score, move
    else:
        best = INF
        for move in moves:
            score, _ = minimax(apply_move(grid, *move), depth - 1, True)
            if score < best:
                best, best_move = score, move
    return best, best_move
