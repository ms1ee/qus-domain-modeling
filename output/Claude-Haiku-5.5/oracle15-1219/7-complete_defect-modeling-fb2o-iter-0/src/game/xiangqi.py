"""Chinese chess (xiangqi) battle module on a 9x10 board.

Row 0 is Black's back rank and row 9 is Red's back rank.
Uppercase piece codes are Red, lowercase codes are Black.
The minimax search below is used only to produce tips, never to play an AI side.
"""

import re

from game.base import BaseGame

ROWS = 10
COLS = 9
RED = "R"
BLACK = "B"
INF = 10 ** 9
WIN_SCORE = 10 ** 6
TIP_DEPTH = 2
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
PIECE_GLYPHS = {
    "K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵",
    "k": "將", "a": "士", "e": "象", "h": "馬", "r": "車", "c": "砲", "p": "卒",
}
BACK_RANK = "RHEAKAEHR"
GAP_WIDTH = {"COMPACT": 0, "STANDARD": 1, "EXPANDED": 2}
MOVE_PATTERN = re.compile(r"\s*([a-iA-I])\s*(\d)\s*-?\s*([a-iA-I])\s*(\d)\s*")


# ----- module-level rule helpers operating on raw grids -----

def piece_color(code):
    return RED if code.isupper() else BLACK


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, color):
    if not (3 <= col <= 5):
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def crossed_river(row, color):
    if color == RED:
        return row <= 4
    return row >= 5


def count_between(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two squares on a straight line; -1 if not straight."""
    if fr == tr:
        low, high = sorted((fc, tc))
        return sum(1 for c in range(low + 1, high) if grid[fr][c] is not None)
    if fc == tc:
        low, high = sorted((fr, tr))
        return sum(1 for r in range(low + 1, high) if grid[r][fc] is not None)
    return -1


def pseudo_legal(grid, fr, fc, tr, tc):
    """Movement rule of the piece at (fr, fc) to (tr, tc), ignoring self-check."""
    piece = grid[fr][fc]
    if piece is None or not in_bounds(tr, tc):
        return False
    color = piece_color(piece)
    kind = piece.upper()
    d_row = tr - fr
    d_col = tc - fc
    abs_row = abs(d_row)
    abs_col = abs(d_col)
    target = grid[tr][tc]

    if kind == "K":
        return in_palace(tr, tc, color) and abs_row + abs_col == 1
    if kind == "A":
        return in_palace(tr, tc, color) and abs_row == 1 and abs_col == 1
    if kind == "E":
        if color == RED and tr < 5:
            return False
        if color == BLACK and tr > 4:
            return False
        if abs_row != 2 or abs_col != 2:
            return False
        return grid[fr + d_row // 2][fc + d_col // 2] is None
    if kind == "H":
        if not ((abs_row == 2 and abs_col == 1) or (abs_row == 1 and abs_col == 2)):
            return False
        if abs_row == 2:
            leg = (fr + d_row // 2, fc)
        else:
            leg = (fr, fc + d_col // 2)
        return grid[leg[0]][leg[1]] is None
    if kind == "R":
        return count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        between = count_between(grid, fr, fc, tr, tc)
        if between < 0:
            return False
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if color == RED else 1
        if d_row == forward and d_col == 0:
            return True
        if crossed_river(fr, color) and d_row == 0 and abs_col == 1:
            return True
        return False
    return False


def find_king(grid, color):
    target = "K" if color == RED else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return (r, c)
    return None


def kings_facing(grid):
    red = find_king(grid, RED)
    black = find_king(grid, BLACK)
    if red is None or black is None or red[1] != black[1]:
        return False
    return count_between(grid, red[0], red[1], black[0], black[1]) == 0


def in_check(grid, color):
    king = find_king(grid, color)
    if king is None:
        return False
    attacker = BLACK if color == RED else RED
    king_row, king_col = king
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece_color(piece) == attacker:
                if pseudo_legal(grid, r, c, king_row, king_col):
                    return True
    return False


def copy_grid(grid):
    return [row[:] for row in grid]


def apply_on_grid(grid, move):
    fr, fc, tr, tc = move
    grid[tr][tc] = grid[fr][fc]
    grid[fr][fc] = None


def pseudo_moves(grid, color):
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece_color(piece) != color:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    target = grid[tr][tc]
                    if target is not None and piece_color(target) == color:
                        continue
                    if pseudo_legal(grid, fr, fc, tr, tc):
                        yield (fr, fc, tr, tc)


def evaluate(grid, perspective):
    """Material plus a small bonus for crossed soldiers, from perspective's point of view."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            color = piece_color(piece)
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P" and crossed_river(r, color):
                value += 10
            score += value if color == perspective else -value
    return score


def minimax(grid, depth, to_move, perspective, alpha, beta):
    """Alpha-beta minimax over pseudo-legal moves, scored from perspective's side."""
    if find_king(grid, perspective) is None:
        return -WIN_SCORE
    opponent = BLACK if perspective == RED else RED
    if find_king(grid, opponent) is None:
        return WIN_SCORE
    if depth == 0:
        return evaluate(grid, perspective)
    maximizing = to_move == perspective
    moves = list(pseudo_moves(grid, to_move))
    if not moves:
        return -WIN_SCORE if maximizing else WIN_SCORE
    next_side = opponent if to_move == perspective else perspective
    best = -INF if maximizing else INF
    for move in moves:
        child = copy_grid(grid)
        apply_on_grid(child, move)
        value = minimax(child, depth - 1, next_side, perspective, alpha, beta)
        if maximizing:
            best = max(best, value)
            alpha = max(alpha, best)
        else:
            best = min(best, value)
            beta = min(beta, best)
        if beta <= alpha:
            break
    return best


# ----- board -----

class XiangqiBoard:
    """9x10 board. grid[row][col] holds a piece code or None."""

    ROWS = ROWS
    COLUMNS = COLS

    def __init__(self, setup=True):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        for col, code in enumerate(BACK_RANK):
            self.grid[0][col] = code.lower()
            self.grid[9][col] = code
        for col in (1, 7):
            self.grid[2][col] = "c"
            self.grid[7][col] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def place_piece(self, row, col, piece):
        if not in_bounds(row, col):
            raise IndexError("坐标越界: (%d, %d)" % (row, col))
        if piece is not None and piece not in PIECE_GLYPHS:
            raise ValueError("未知棋子代码: %s" % piece)
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def find_king(self, color):
        return find_king(self.grid, color)

    def render(self, style="STANDARD"):
        style = (style or "STANDARD").upper()
        gap = " " * GAP_WIDTH.get(style, 1)
        lines = ["   " + gap.join("%s " % chr(ord("a") + c) for c in range(COLS))]
        for row in range(ROWS):
            cells = []
            for col in range(COLS):
                code = self.grid[row][col]
                cells.append(PIECE_GLYPHS[code] if code else "+ ")
            lines.append("%2d " % row + gap.join(cells))
            if row == 4:
                lines.append("   ~~~~~~~ 楚 河   漢 界 ~~~~~~~")
        return "\n".join(lines)


# ----- battle -----

class XiangqiGame(BaseGame):
    """Chinese chess battle. Player 1 plays Red (first), player 2 plays Black."""

    GAME_TYPE = "xiangqi"
    SIDE_LABELS = ("红方(先手)", "黑方")
    SIDE_COLORS = (RED, BLACK)
    SUPPORTS_HINT = True

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)

    def _create_board(self):
        return XiangqiBoard(setup=True)

    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.fullmatch(text)
        if not match:
            return None
        from_col = ord(match.group(1).lower()) - ord("a")
        from_row = int(match.group(2))
        to_col = ord(match.group(3).lower()) - ord("a")
        to_row = int(match.group(4))
        return (from_row, from_col, to_row, to_col)

    def _format_move(self, move):
        fr, fc, tr, tc = move
        return "%s%d%s%d" % (chr(ord("a") + fc), fr, chr(ord("a") + tc), tr)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full rule check for a move of the piece on (from_row, from_col), including
        the rule that the mover's own king may not be left in check or facing the enemy king."""
        values = (from_row, from_col, to_row, to_col)
        if not all(isinstance(v, int) for v in values):
            return False
        if not in_bounds(from_row, from_col) or not in_bounds(to_row, to_col):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        target = grid[to_row][to_col]
        if target is not None and piece_color(target) == piece_color(piece):
            return False
        if not pseudo_legal(grid, from_row, from_col, to_row, to_col):
            return False
        new_grid = copy_grid(grid)
        apply_on_grid(new_grid, values)
        color = piece_color(piece)
        if in_check(new_grid, color) or kings_facing(new_grid):
            return False
        return True

    def _legal_moves(self, color):
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = self.board.grid[fr][fc]
                if piece is None or piece_color(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            yield (fr, fc, tr, tc)

    # ----- BaseGame hooks -----

    def _is_legal(self, move):
        fr, fc, tr, tc = move
        piece = self.board.grid[fr][fc]
        if piece is None or piece_color(piece) != self.SIDE_COLORS[self.current_side]:
            return False
        return self._is_valid_move(fr, fc, tr, tc)

    def _apply(self, move):
        fr, fc, tr, tc = move
        piece = self.board.grid[fr][fc]
        captured = self.board.grid[tr][tc]
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        return captured

    def _revert(self, move, captured):
        fr, fc, tr, tc = move
        piece = self.board.grid[tr][tc]
        self.board.place_piece(fr, fc, piece)
        self.board.place_piece(tr, tc, captured)

    def _check_end(self, move, mover):
        opponent = 1 - mover
        opponent_color = self.SIDE_COLORS[opponent]
        if self.board.find_king(opponent_color) is None:
            return True, mover
        if next(self._legal_moves(opponent_color), None) is None:
            return True, mover
        return False, None

    def _hint(self):
        color = self.SIDE_COLORS[self.current_side]
        opponent = BLACK if color == RED else RED
        best_move = None
        best_score = -INF
        for move in self._legal_moves(color):
            child = copy_grid(self.board.grid)
            apply_on_grid(child, move)
            score = minimax(child, TIP_DEPTH - 1, opponent, color, -INF, INF)
            if score > best_score:
                best_score = score
                best_move = move
        if best_move is None:
            return "当前没有可行走法。"
        return "提示：建议走 %s（评估分 %+d）" % (self._format_move(best_move), best_score)
