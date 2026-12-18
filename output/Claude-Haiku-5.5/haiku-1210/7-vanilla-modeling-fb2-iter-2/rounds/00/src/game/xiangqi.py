"""Chinese Chess (Xiangqi): board, piece rules, legality, minimax tips and battle flow."""

import re

from game.base import BaseBattle

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COL_LETTERS = "abcdefghi"
PIECE_SYMBOLS = {
    "K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵",
    "k": "將", "a": "士", "e": "象", "h": "馬", "r": "車", "c": "砲", "p": "卒",
}
ORTHOGONAL = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIAGONAL = ((1, 1), (1, -1), (-1, 1), (-1, -1))
HORSE_JUMPS = ((2, 1), (2, -1), (-2, 1), (-2, -1), (1, 2), (1, -2), (-1, 2), (-1, -2))
ELEPHANT_JUMPS = ((2, 2), (2, -2), (-2, 2), (-2, -2))
PIECE_VALUES = {"K": 0, "A": 2, "E": 2, "H": 4, "R": 9, "C": 4.5, "P": 1}
TIP_PIECE_THRESHOLD = 16   # tips are offered only in the late (endgame) phase
TIP_DEPTH = 2
LOSS_SCORE = 10000.0
MOVE_PATTERN = re.compile(r"^\s*([a-iA-I])\s*(\d)\s*[-\s]*\s*([a-iA-I])\s*(\d)\s*$")


def piece_color(piece):
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, color):
    if not 3 <= col <= 5:
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def on_own_side(row, color):
    """True when the row lies on the color's own half (before the river)."""
    return row >= 5 if color == RED else row <= 4


def pseudo_targets(grid, row, col):
    """Movement-rule destinations for the piece at (row, col), ignoring king safety."""
    piece = grid[row][col]
    if piece is None:
        return []
    color = piece_color(piece)
    kind = piece.upper()
    targets = []
    if kind == "K":
        for dr, dc in ORTHOGONAL:
            nr, nc = row + dr, col + dc
            if in_bounds(nr, nc) and in_palace(nr, nc, color):
                targets.append((nr, nc))
    elif kind == "A":
        for dr, dc in DIAGONAL:
            nr, nc = row + dr, col + dc
            if in_bounds(nr, nc) and in_palace(nr, nc, color):
                targets.append((nr, nc))
    elif kind == "E":
        for dr, dc in ELEPHANT_JUMPS:
            nr, nc = row + dr, col + dc
            if not in_bounds(nr, nc) or not on_own_side(nr, color):
                continue
            if grid[row + dr // 2][col + dc // 2] is None:   # elephant's eye
                targets.append((nr, nc))
    elif kind == "H":
        for dr, dc in HORSE_JUMPS:
            nr, nc = row + dr, col + dc
            if not in_bounds(nr, nc):
                continue
            if abs(dr) == 2:
                leg = (row + dr // 2, col)
            else:
                leg = (row, col + dc // 2)
            if grid[leg[0]][leg[1]] is None:                # horse's leg
                targets.append((nr, nc))
    elif kind == "R":
        for dr, dc in ORTHOGONAL:
            nr, nc = row + dr, col + dc
            while in_bounds(nr, nc):
                targets.append((nr, nc))
                if grid[nr][nc] is not None:
                    break
                nr += dr
                nc += dc
    elif kind == "C":
        for dr, dc in ORTHOGONAL:
            nr, nc = row + dr, col + dc
            jumped = False
            while in_bounds(nr, nc):
                target = grid[nr][nc]
                if not jumped:
                    if target is None:
                        targets.append((nr, nc))
                    else:
                        jumped = True
                elif target is not None:
                    targets.append((nr, nc))
                    break
                nr += dr
                nc += dc
    elif kind == "P":
        forward = -1 if color == RED else 1
        if in_bounds(row + forward, col):
            targets.append((row + forward, col))
        if not on_own_side(row, color):                     # crossed the river
            for dc in (-1, 1):
                if in_bounds(row, col + dc):
                    targets.append((row, col + dc))
    return [
        (r, c) for r, c in targets
        if in_bounds(r, c) and (grid[r][c] is None or piece_color(grid[r][c]) != color)
    ]


def find_king(grid, color):
    code = "K" if color == RED else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == code:
                return (r, c)
    return None


def kings_face_each_other(grid):
    red = find_king(grid, RED)
    black = find_king(grid, BLACK)
    if red is None or black is None or red[1] != black[1]:
        return False
    lo, hi = sorted((red[0], black[0]))
    return all(grid[r][red[1]] is None for r in range(lo + 1, hi))


def is_in_check(grid, color):
    king = find_king(grid, color)
    if king is None:
        return True
    if kings_face_each_other(grid):
        return True
    enemy = opposite(color)
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece_color(piece) == enemy:
                if king in pseudo_targets(grid, r, c):
                    return True
    return False


def grid_after(grid, fr, fc, tr, tc):
    new = [row[:] for row in grid]
    new[tr][tc] = new[fr][fc]
    new[fr][fc] = None
    return new


def legal_moves(grid, color):
    moves = []
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or piece_color(piece) != color:
                continue
            for tr, tc in pseudo_targets(grid, r, c):
                if not is_in_check(grid_after(grid, r, c, tr, tc), color):
                    moves.append((r, c, tr, tc))
    return moves


def evaluate(grid, perspective):
    score = 0.0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            color = piece_color(piece)
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P" and not on_own_side(r, color):
                value += 1
            score += value if color == perspective else -value
    return score


def _search(grid, to_move, depth, perspective):
    """Minimax search. A side with no legal moves loses (checkmate or stalemate)."""
    if depth == 0:
        return evaluate(grid, perspective)
    moves = legal_moves(grid, to_move)
    if not moves:
        return -LOSS_SCORE if to_move == perspective else LOSS_SCORE
    scores = []
    for fr, fc, tr, tc in moves:
        child = grid_after(grid, fr, fc, tr, tc)
        scores.append(_search(child, opposite(to_move), depth - 1, perspective))
    return max(scores) if to_move == perspective else min(scores)


def best_move(grid, color, depth=TIP_DEPTH):
    best, best_score = None, None
    for fr, fc, tr, tc in legal_moves(grid, color):
        child = grid_after(grid, fr, fc, tr, tc)
        score = _search(child, opposite(color), depth - 1, color)
        if best_score is None or score > best_score:
            best, best_score = (fr, fc, tr, tc), score
    return best, best_score


class XiangqiBoard:
    """10 x 9 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank."""

    def __init__(self, setup=True):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial_position()

    def setup_initial_position(self):
        back = ["r", "h", "e", "a", "k", "a", "e", "h", "r"]
        for c, code in enumerate(back):
            self.grid[0][c] = code
            self.grid[9][c] = code.upper()
        for c in (1, 7):
            self.grid[2][c] = "c"
            self.grid[7][c] = "C"
        for c in (0, 2, 4, 6, 8):
            self.grid[3][c] = "p"
            self.grid[6][c] = "P"

    def in_bounds(self, row, col):
        return in_bounds(row, col)

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not in_bounds(row, col):
            raise ValueError("position out of bounds")
        if piece is not None and piece not in PIECE_SYMBOLS:
            raise ValueError(f"unknown piece: {piece!r}")
        self.grid[row][col] = piece

    def pieces(self, color):
        result = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is not None and piece_color(piece) == color:
                    result.append(((r, c), piece))
        return result

    def count_pieces(self):
        return sum(1 for r in self.grid for cell in r if cell is not None)


class XiangqiGame(BaseBattle):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    def _color_of(self, index):
        return RED if index == 0 else BLACK

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        if (to_row, to_col) not in pseudo_targets(grid, from_row, from_col):
            return False
        return not is_in_check(grid_after(grid, from_row, from_col, to_row, to_col),
                               piece_color(piece))

    # ----- BaseBattle hooks -------------------------------------------
    def parse_move(self, text):
        match = MOVE_PATTERN.match(text or "")
        if match is None:
            return None
        fc = COL_LETTERS.index(match.group(1).lower())
        fr = int(match.group(2))
        tc = COL_LETTERS.index(match.group(3).lower())
        tr = int(match.group(4))
        return (fr, fc, tr, tc)

    def parse_error_message(self):
        return "走法格式错误，请使用如 b2-e2 的格式（列 a-i，行 0-9）。"

    def is_valid_move(self, move, side):
        fr, fc, tr, tc = move
        piece = self.board.grid[fr][fc]
        if piece is None or piece_color(piece) != self._color_of(side):
            return False
        return self._is_valid_move(fr, fc, tr, tc)

    def apply_move(self, move, side):
        fr, fc, tr, tc = move
        captured = self.board.grid[tr][tc]
        self.board.place_piece(tr, tc, self.board.grid[fr][fc])
        self.board.place_piece(fr, fc, None)
        return captured

    def undo_move_on_board(self, move, side, token):
        fr, fc, tr, tc = move
        self.board.place_piece(fr, fc, self.board.grid[tr][tc])
        self.board.place_piece(tr, tc, token)

    def format_move(self, move):
        fr, fc, tr, tc = move
        return f"{COL_LETTERS[fc]}{fr}-{COL_LETTERS[tc]}{tr}"

    def check_warnings(self, move, side):
        if is_in_check(self.board.grid, opposite(self._color_of(side))):
            return ["【将军】"]
        return []

    def has_legal_move(self, side):
        return bool(legal_moves(self.board.grid, self._color_of(side)))

    def side_name(self, index):
        return "红方" if index == 0 else "黑方"

    def get_tip(self):
        count = self.board.count_pieces()
        if count > TIP_PIECE_THRESHOLD:
            return (f"提示仅在残局阶段开放（棋子数不超过 {TIP_PIECE_THRESHOLD}，"
                    f"当前 {count}）。")
        color = self._color_of(self.current_index)
        move, score = best_move(self.board.grid, color)
        if move is None:
            return "当前没有合法走法。"
        return (f"提示：建议走 {self.format_move(move)}"
                f"（评分 {score:+.1f}，{TIP_DEPTH} 层极小化极大搜索）")

    def render_board(self):
        style = self._display_style()
        gap = {"compact": " ", "standard": "  ", "expanded": "   "}.get(style, "  ")
        lines = ["    " + gap.join(COL_LETTERS)]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.board.grid[r][c]
                cells.append(PIECE_SYMBOLS[piece] if piece else "·")
            lines.append(f"{r:>2}  " + gap.join(cells))
            if r == 4:
                lines.append("    楚  河" + " " * 8 + "汉  界")
            if style == "expanded" and r < ROWS - 1:
                lines.append("")
        lines.append("（上方黑方，下方红方；行号 0-9，列 a-i）")
        return "\n".join(lines)
