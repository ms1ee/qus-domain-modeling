"""Pure Chinese Chess rule engine operating on a 10x9 grid.

grid[row][col]: row 0 is Black's back rank, row 9 is Red's back rank.
Piece codes: uppercase = Red, lowercase = Black.
K/k king, A advisor, E elephant, H horse, R chariot, C cannon, P soldier.
Square names: column letter a-i, row label 0-9 counted from Red's side
(label = 9 - grid row).
"""

RED = "red"
BLACK = "black"
ROWS = 10
COLS = 9


def color_of(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, color):
    if not (3 <= col <= 5):
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def has_crossed_river(row, color):
    if color == RED:
        return row <= 4
    return row >= 5


def square_name(row, col):
    return f"{chr(ord('a') + col)}{9 - row}"


def parse_square(name):
    """Parse e.g. 'b2' into (row, col). Returns None if invalid."""
    if not isinstance(name, str) or len(name) != 2:
        return None
    letter = name[0].lower()
    digit = name[1]
    if not ("a" <= letter <= "i") or not digit.isdigit():
        return None
    col = ord(letter) - ord("a")
    row = 9 - int(digit)
    if not in_bounds(row, col):
        return None
    return row, col


def initial_grid():
    grid = [[None] * COLS for _ in range(ROWS)]
    back = ["r", "h", "e", "a", "k", "a", "e", "h", "r"]
    grid[0] = list(back)
    grid[2][1] = "c"
    grid[2][7] = "c"
    for c in (0, 2, 4, 6, 8):
        grid[3][c] = "p"
    grid[9] = [p.upper() for p in back]
    grid[7][1] = "C"
    grid[7][7] = "C"
    for c in (0, 2, 4, 6, 8):
        grid[6][c] = "P"
    return grid


def copy_grid(grid):
    return [row[:] for row in grid]


def apply_move_on_grid(grid, fr, fc, tr, tc):
    """Move a piece in place. Returns the captured piece (or None)."""
    captured = grid[tr][tc]
    grid[tr][tc] = grid[fr][fc]
    grid[fr][fc] = None
    return captured


def count_between(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two squares on the same line."""
    if fr != tr and fc != tc:
        return -1
    dr = (tr > fr) - (tr < fr)
    dc = (tc > fc) - (tc < fc)
    r, c = fr + dr, fc + dc
    count = 0
    while (r, c) != (tr, tc):
        if grid[r][c] is not None:
            count += 1
        r += dr
        c += dc
    return count


def find_king(grid, color):
    target = "K" if color == RED else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def kings_face(grid):
    red_king = find_king(grid, RED)
    black_king = find_king(grid, BLACK)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    return count_between(grid, red_king[0], red_king[1], black_king[0], black_king[1]) == 0


def is_pattern_valid(grid, fr, fc, tr, tc):
    """Geometric movement rule of the piece at (fr, fc) toward (tr, tc).

    Does not check whose turn it is nor whether the own king is left in check.
    """
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    if (fr, fc) == (tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    color = color_of(piece)
    target = grid[tr][tc]
    if target is not None and color_of(target) == color:
        return False
    dr = tr - fr
    dc = tc - fc
    adr = abs(dr)
    adc = abs(dc)
    kind = piece.upper()

    if kind == "K":
        return adr + adc == 1 and in_palace(tr, tc, color)
    if kind == "A":
        return adr == 1 and adc == 1 and in_palace(tr, tc, color)
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if has_crossed_river(tr, color):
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
        if dr != 0 and dc != 0:
            return False
        return count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if dr != 0 and dc != 0:
            return False
        between = count_between(grid, fr, fc, tr, tc)
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if color == RED else 1
        if dr == forward and dc == 0:
            return True
        if dr == 0 and adc == 1 and has_crossed_river(fr, color):
            return True
        return False
    return False


def is_in_check(grid, color):
    """True if the king of `color` is attacked or the kings face each other."""
    king = find_king(grid, color)
    if king is None:
        return True
    if kings_face(grid):
        return True
    enemy = BLACK if color == RED else RED
    kr, kc = king
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and color_of(piece) == enemy:
                if is_pattern_valid(grid, r, c, kr, kc):
                    return True
    return False


def is_legal_move(grid, fr, fc, tr, tc):
    if not is_pattern_valid(grid, fr, fc, tr, tc):
        return False
    color = color_of(grid[fr][fc])
    child = copy_grid(grid)
    apply_move_on_grid(child, fr, fc, tr, tc)
    return not is_in_check(child, color)


def generate_pseudo_moves(grid, color):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or color_of(piece) != color:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_pattern_valid(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def generate_legal_moves(grid, color):
    return [
        move for move in generate_pseudo_moves(grid, color)
        if is_legal_move(grid, *move)
    ]
