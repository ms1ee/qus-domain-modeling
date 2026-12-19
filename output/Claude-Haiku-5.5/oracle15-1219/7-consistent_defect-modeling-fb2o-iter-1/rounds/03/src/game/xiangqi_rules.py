"""Xiangqi movement rule engine operating on a 10x9 grid.

grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank.
Uppercase piece codes are Red, lowercase are Black.
"""

ROWS = 10
COLS = 9


def is_red(piece):
    return piece is not None and piece.isupper()


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, red):
    if not (3 <= col <= 5):
        return False
    if red:
        return 7 <= row <= 9
    return 0 <= row <= 2


def on_own_side(row, red):
    """True if the row lies on the side of the river belonging to `red`."""
    return row >= 5 if red else row <= 4


def pieces_between(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two aligned squares; -1 if not aligned."""
    if fr == tr:
        lo, hi = sorted((fc, tc))
        return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
    if fc == tc:
        lo, hi = sorted((fr, tr))
        return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)
    return -1


def pseudo_legal(grid, fr, fc, tr, tc):
    """Movement-pattern check only (no check/facing-kings test)."""
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    if (fr, fc) == (tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    red = is_red(piece)
    if target is not None and is_red(target) == red:
        return False
    kind = piece.upper()
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)

    if kind == "K":
        return adr + adc == 1 and in_palace(tr, tc, red)
    if kind == "A":
        return adr == 1 and adc == 1 and in_palace(tr, tc, red)
    if kind == "E":
        if adr != 2 or adc != 2 or not on_own_side(tr, red):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if (adr, adc) == (2, 1):
            leg_r, leg_c = fr + dr // 2, fc
        elif (adr, adc) == (1, 2):
            leg_r, leg_c = fr, fc + dc // 2
        else:
            return False
        return grid[leg_r][leg_c] is None
    if kind == "R":
        return pieces_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        between = pieces_between(grid, fr, fc, tr, tc)
        if between < 0:
            return False
        return between == 1 if target is not None else between == 0
    if kind == "P":
        forward = -1 if red else 1
        if dr == forward and dc == 0:
            return True
        crossed = not on_own_side(fr, red)
        return crossed and dr == 0 and adc == 1
    return False


def find_king(grid, red):
    code = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == code:
                return r, c
    return None


def kings_facing(grid):
    red_king = find_king(grid, True)
    black_king = find_king(grid, False)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    return pieces_between(grid, red_king[0], red_king[1], black_king[0], black_king[1]) == 0


def is_attacked(grid, row, col, by_red):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and is_red(piece) == by_red:
                if pseudo_legal(grid, r, c, row, col):
                    return True
    return False


def in_check(grid, red):
    king = find_king(grid, red)
    if king is None:
        return False
    return is_attacked(grid, king[0], king[1], not red)


def apply_move(grid, fr, fc, tr, tc):
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def is_legal(grid, fr, fc, tr, tc):
    """Full legality: movement pattern, no self-check, kings may not face."""
    piece = grid[fr][fc] if in_bounds(fr, fc) else None
    if piece is None:
        return False
    if not pseudo_legal(grid, fr, fc, tr, tc):
        return False
    red = is_red(piece)
    new_grid = apply_move(grid, fr, fc, tr, tc)
    if kings_facing(new_grid):
        return False
    if in_check(new_grid, red):
        return False
    return True


def legal_moves(grid, red):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or is_red(piece) != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_legal(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def has_legal_move(grid, red):
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or is_red(piece) != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_legal(grid, fr, fc, tr, tc):
                        return True
    return False
