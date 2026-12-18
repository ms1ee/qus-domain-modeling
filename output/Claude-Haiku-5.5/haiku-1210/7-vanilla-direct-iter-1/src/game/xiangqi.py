"""Chinese Chess (Xiangqi): 9x10 board, 16-piece rule engine, check/stalemate rules and minimax tips."""

import re

from game.base import BaseGame
from ui.display import render_board

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COL_LETTERS = "ABCDEFGHI"
PIECE_VALUES = {"K": 10000, "R": 900, "C": 450, "H": 400, "E": 200, "A": 200, "P": 100}
MATE_SCORE = 100000
DRAW_PLIES = 120

# Row 0 = Black's back rank, row 9 = Red's back rank. Uppercase = Red, lowercase = Black.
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

_COORD_RE = re.compile(r"^([A-Ia-i])([0-9])$")
_MOVE_RE = re.compile(r"^([A-Ia-i][0-9])[\s\-]*([A-Ia-i][0-9])$")


# ----------------------------------------------------------------------
# coordinate helpers
# ----------------------------------------------------------------------
def parse_xiangqi_position(text):
    """Parse e.g. 'B2' (column A-I, row 0-9) into (row, col), or None."""
    if not isinstance(text, str):
        return None
    match = _COORD_RE.match(text.strip())
    if not match:
        return None
    return int(match.group(2)), COL_LETTERS.index(match.group(1).upper())


def parse_xiangqi_move(text):
    """Parse 'B2 B4' or 'B2-B4' into (from_row, from_col, to_row, to_col), or None."""
    if not isinstance(text, str):
        return None
    match = _MOVE_RE.match(text.strip())
    if not match:
        return None
    fr, fc = parse_xiangqi_position(match.group(1))
    tr, tc = parse_xiangqi_position(match.group(2))
    return fr, fc, tr, tc


def format_xiangqi_position(row, col):
    return f"{COL_LETTERS[col]}{row}"


def format_xiangqi_move(fr, fc, tr, tc):
    return f"{format_xiangqi_position(fr, fc)}-{format_xiangqi_position(tr, tc)}"


# ----------------------------------------------------------------------
# rule engine (grid-level functions)
# ----------------------------------------------------------------------
def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def piece_color(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def in_palace(row, col, color):
    if not (3 <= col <= 5):
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def crossed_river(row, color):
    """True if a piece on this row has crossed the river for its colour."""
    if color == RED:
        return row <= 4
    return row >= 5


def count_between(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two squares on the same straight line."""
    count = 0
    if fr == tr:
        step = 1 if tc > fc else -1
        for col in range(fc + step, tc, step):
            if grid[fr][col] is not None:
                count += 1
    elif fc == tc:
        step = 1 if tr > fr else -1
        for row in range(fr + step, tr, step):
            if grid[row][fc] is not None:
                count += 1
    return count


def pseudo_legal(grid, fr, fc, tr, tc):
    """Movement rule check for one piece, ignoring whether the own king is left in check."""
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    if fr == tr and fc == tc:
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    color = piece_color(piece)
    if target is not None and piece_color(target) == color:
        return False

    dr = tr - fr
    dc = tc - fc
    adr = abs(dr)
    adc = abs(dc)
    kind = piece.upper()

    if kind == "K":
        return in_palace(tr, tc, color) and adr + adc == 1
    if kind == "A":
        return in_palace(tr, tc, color) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if crossed_river(tr, color):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None  # elephant's eye
    if kind == "H":
        if (adr, adc) not in ((2, 1), (1, 2)):
            return False
        if adr == 2:
            leg_row, leg_col = fr + dr // 2, fc  # horse's leg
        else:
            leg_row, leg_col = fr, fc + dc // 2
        return grid[leg_row][leg_col] is None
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
        return between == 1  # cannon captures by jumping over exactly one screen
    if kind == "P":
        forward = -1 if color == RED else 1
        if dc == 0 and dr == forward:
            return True
        if crossed_river(fr, color) and dr == 0 and adc == 1:
            return True
        return False
    return False


def copy_grid(grid):
    return [row[:] for row in grid]


def apply_move(grid, fr, fc, tr, tc):
    """Return a new grid with the move applied (input grid unchanged)."""
    new_grid = copy_grid(grid)
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def find_king(grid, color):
    target = "K" if color == RED else "k"
    for row in range(ROWS):
        for col in range(COLS):
            if grid[row][col] == target:
                return row, col
    return None


def kings_face(grid):
    """True if both generals stand on the same file with no piece between them."""
    red = find_king(grid, RED)
    black = find_king(grid, BLACK)
    if red is None or black is None or red[1] != black[1]:
        return False
    low, high = sorted((red[0], black[0]))
    for row in range(low + 1, high):
        if grid[row][red[1]] is not None:
            return False
    return True


def is_attacked(grid, row, col, by_color):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece_color(piece) == by_color:
                if pseudo_legal(grid, r, c, row, col):
                    return True
    return False


def in_check(grid, color):
    king = find_king(grid, color)
    if king is None:
        return True
    return is_attacked(grid, king[0], king[1], opposite(color))


def is_legal_move(grid, fr, fc, tr, tc):
    """Full legality: movement rules plus no self-check and no facing generals."""
    if not pseudo_legal(grid, fr, fc, tr, tc):
        return False
    color = piece_color(grid[fr][fc])
    new_grid = apply_move(grid, fr, fc, tr, tc)
    king = find_king(new_grid, color)
    if king is None:
        return False
    if kings_face(new_grid):
        return False
    return not is_attacked(new_grid, king[0], king[1], opposite(color))


def legal_moves(grid, color):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece_color(piece) != color:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_legal_move(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def evaluate(grid):
    """Material score from Red's perspective (positive favours Red)."""
    score = 0
    for row in grid:
        for piece in row:
            if piece is None:
                continue
            value = PIECE_VALUES[piece.upper()]
            score += value if piece.isupper() else -value
    return score


def minimax(grid, depth, color):
    """Minimax over legal moves; returns a score from Red's perspective."""
    if depth <= 0:
        return evaluate(grid)
    moves = legal_moves(grid, color)
    if not moves:
        # side to move has no legal move: it loses
        return -MATE_SCORE if color == RED else MATE_SCORE
    scores = [
        minimax(apply_move(grid, fr, fc, tr, tc), depth - 1, opposite(color))
        for fr, fc, tr, tc in moves
    ]
    return max(scores) if color == RED else min(scores)


def best_move(grid, color, depth=2):
    """Return ((fr, fc, tr, tc), score) for the best move, or None if no legal move."""
    moves = legal_moves(grid, color)
    if not moves:
        return None
    best = None
    for fr, fc, tr, tc in moves:
        score = minimax(apply_move(grid, fr, fc, tr, tc), depth - 1, opposite(color))
        if best is None:
            best = ((fr, fc, tr, tc), score)
        elif color == RED and score > best[1]:
            best = ((fr, fc, tr, tc), score)
        elif color == BLACK and score < best[1]:
            best = ((fr, fc, tr, tc), score)
    return best


class XiangqiBoard:
    """9x10 Xiangqi board. grid[row][col], None = empty."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.reset()

    def reset(self):
        for row, line in enumerate(INITIAL_LAYOUT):
            for col, ch in enumerate(line):
                self.grid[row][col] = None if ch == "." else ch

    def place_piece(self, row, col, piece):
        if not in_bounds(row, col):
            raise IndexError("position outside the board")
        self.grid[row][col] = piece if piece else None

    def get_piece(self, row, col):
        return self.grid[row][col]


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋 Xiangqi"
    DRAW_PLIES = DRAW_PLIES
    TIP_DEPTH = 2

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self._last_move = None  # (fr, fc, tr, tc, moved, captured, plies_before)
        self._plies_since_capture = 0

    # ------------------------------------------------------------------
    # rule helpers
    # ------------------------------------------------------------------
    def _side_color(self):
        return RED if self.current_side == 0 else BLACK

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    # ------------------------------------------------------------------
    # BaseGame hooks
    # ------------------------------------------------------------------
    def _execute_move(self, text):
        parsed = parse_xiangqi_move(text)
        if parsed is None:
            return "走法格式错误，请输入如 B2 B4 或 B2-B4 的形式（列 A-I，行 0-9）。"
        fr, fc, tr, tc = parsed
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return "起点没有棋子。"
        if piece_color(piece) != self._side_color():
            return "这不是你的棋子，当前轮到另一方走子。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return "该走法不符合规则，或会导致己方老将被将军/老将照面。"

        mover = self.current_player()
        captured = grid[tr][tc]
        token = format_xiangqi_move(fr, fc, tr, tc)
        self._last_move = (fr, fc, tr, tc, piece, captured, self._plies_since_capture)
        grid[tr][tc] = piece
        grid[fr][fc] = None
        self.moves.append(token)
        self._plies_since_capture = 0 if captured else self._plies_since_capture + 1
        capture_text = f"，吃掉 {captured}" if captured else ""
        self._log(f"{mover.name} 走子 {token}{capture_text}")

        self.current_side ^= 1
        if captured and captured.upper() == "K":
            self._finish(mover, "captured the general")
            return None
        next_color = self._side_color()
        if not legal_moves(grid, next_color):
            if in_check(grid, next_color):
                self._finish(mover, "checkmate")
            else:
                self._finish(mover, "stalemate: opponent has no legal move")
            return None
        if in_check(grid, next_color):
            print("将军！")
        if self._plies_since_capture >= self.DRAW_PLIES:
            self._finish(None, "draw: no captures for 120 plies")
        return None

    def _undo_last(self):
        if self._last_move is None:
            return "没有可以撤销的步骤（只能撤销上一步）。"
        fr, fc, tr, tc, moved, captured, plies = self._last_move
        grid = self.board.grid
        grid[fr][fc] = moved
        grid[tr][tc] = captured
        self.moves.pop()
        self._plies_since_capture = plies
        self._last_move = None
        self.current_side ^= 1
        self._log("撤销上一步")
        return None

    def _show_tip(self):
        result = best_move(self.board.grid, self._side_color(), self.TIP_DEPTH)
        if result is None:
            print("当前没有可行走法。")
            return
        (fr, fc, tr, tc), score = result
        print(
            f"提示: 建议走 {format_xiangqi_move(fr, fc, tr, tc)}"
            f"（局面评估 {score:+d}，正值有利于红方）"
        )

    def _render_board(self):
        cells = [[ch if ch is not None else "+" for ch in row] for row in self.board.grid]
        row_labels = [str(i) for i in range(ROWS)]
        col_labels = list(COL_LETTERS)
        middle = {4: "~~~~~~ 楚 河 ~~~~~~ 漢 界 ~~~~~~"}
        return render_board(cells, row_labels, col_labels, self._style(), middle)
