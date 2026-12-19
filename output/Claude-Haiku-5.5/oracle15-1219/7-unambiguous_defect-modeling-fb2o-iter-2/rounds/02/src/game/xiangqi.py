"""Chinese Chess (Xiangqi) battle module with full move rules and minimax tips."""

import re

from game.base import BaseBattle

ROWS = 10
COLUMNS = 9
RED = "red"
BLACK = "black"
COLUMN_LETTERS = "ABCDEFGHI"
PIECE_VALUES = {"K": 10000, "R": 900, "C": 450, "H": 400, "A": 200, "E": 200, "P": 100}
MATE_SCORE = 100000
RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"}
EMPTY_SYMBOL = "＋"


# ----- pure rule helpers (operate on grids) -----

def piece_side(piece):
    return RED if piece.isupper() else BLACK


def other_side(side):
    return BLACK if side == RED else RED


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLUMNS


def in_palace(side, row, col):
    if not 3 <= col <= 5:
        return False
    if side == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def on_own_side(side, row):
    """True when row is on the side's own half of the board (elephant limit)."""
    if side == RED:
        return row >= 5
    return row <= 4


def crossed_river(side, row):
    """True when a soldier of the given side has crossed the river."""
    if side == RED:
        return row <= 4
    return row >= 5


def initial_grid():
    grid = [[None] * COLUMNS for _ in range(ROWS)]
    back_rank = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
    for col, code in enumerate(back_rank):
        grid[0][col] = code.lower()
        grid[9][col] = code
    grid[2][1] = grid[2][7] = "c"
    grid[7][1] = grid[7][7] = "C"
    for col in (0, 2, 4, 6, 8):
        grid[3][col] = "p"
        grid[6][col] = "P"
    return grid


def copy_grid(grid):
    return [row[:] for row in grid]


def apply_on_copy(grid, from_row, from_col, to_row, to_col):
    new_grid = copy_grid(grid)
    new_grid[to_row][to_col] = new_grid[from_row][from_col]
    new_grid[from_row][from_col] = None
    return new_grid


def count_between(grid, from_row, from_col, to_row, to_col):
    """Count pieces strictly between two squares on the same row or column."""
    if from_row == to_row:
        low, high = sorted((from_col, to_col))
        return sum(1 for col in range(low + 1, high) if grid[from_row][col] is not None)
    if from_col == to_col:
        low, high = sorted((from_row, to_row))
        return sum(1 for row in range(low + 1, high) if grid[row][from_col] is not None)
    return -1


def find_piece(grid, code):
    for row in range(ROWS):
        for col in range(COLUMNS):
            if grid[row][col] == code:
                return row, col
    return None


def pattern_ok(grid, from_row, from_col, to_row, to_col):
    """Movement rule check for one piece (ignores self-check and king facing)."""
    if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
        return False
    piece = grid[from_row][from_col]
    if piece is None or (from_row, from_col) == (to_row, to_col):
        return False
    target = grid[to_row][to_col]
    side = piece_side(piece)
    if target is not None and piece_side(target) == side:
        return False
    kind = piece.upper()
    d_row = to_row - from_row
    d_col = to_col - from_col
    abs_row = abs(d_row)
    abs_col = abs(d_col)

    if kind == "R":
        if d_row and d_col:
            return False
        return count_between(grid, from_row, from_col, to_row, to_col) == 0
    if kind == "C":
        if d_row and d_col:
            return False
        between = count_between(grid, from_row, from_col, to_row, to_col)
        if target is None:
            return between == 0
        return between == 1
    if kind == "K":
        return abs_row + abs_col == 1 and in_palace(side, to_row, to_col)
    if kind == "A":
        return abs_row == 1 and abs_col == 1 and in_palace(side, to_row, to_col)
    if kind == "E":
        if abs_row != 2 or abs_col != 2:
            return False
        if not on_own_side(side, to_row):
            return False
        eye = grid[from_row + d_row // 2][from_col + d_col // 2]
        return eye is None
    if kind == "H":
        if (abs_row, abs_col) not in ((2, 1), (1, 2)):
            return False
        if abs_row == 2:
            leg = grid[from_row + d_row // 2][from_col]
        else:
            leg = grid[from_row][from_col + d_col // 2]
        return leg is None
    if kind == "P":
        forward = -1 if side == RED else 1
        if d_row == forward and d_col == 0:
            return True
        if d_row == 0 and abs_col == 1 and crossed_river(side, from_row):
            return True
        return False
    return False


def kings_face(grid):
    red_king = find_piece(grid, "K")
    black_king = find_piece(grid, "k")
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    return count_between(grid, red_king[0], red_king[1], black_king[0], black_king[1]) == 0


def in_check(grid, side):
    code = "K" if side == RED else "k"
    king = find_piece(grid, code)
    if king is None:
        return False
    if kings_face(grid):
        return True
    for row in range(ROWS):
        for col in range(COLUMNS):
            piece = grid[row][col]
            if piece is not None and piece_side(piece) == other_side(side):
                if pattern_ok(grid, row, col, king[0], king[1]):
                    return True
    return False


def move_is_legal(grid, from_row, from_col, to_row, to_col):
    if not pattern_ok(grid, from_row, from_col, to_row, to_col):
        return False
    side = piece_side(grid[from_row][from_col])
    new_grid = apply_on_copy(grid, from_row, from_col, to_row, to_col)
    if kings_face(new_grid):
        return False
    return not in_check(new_grid, side)


def generate_legal_moves(grid, side):
    moves = []
    for from_row in range(ROWS):
        for from_col in range(COLUMNS):
            piece = grid[from_row][from_col]
            if piece is None or piece_side(piece) != side:
                continue
            for to_row in range(ROWS):
                for to_col in range(COLUMNS):
                    if move_is_legal(grid, from_row, from_col, to_row, to_col):
                        moves.append((from_row, from_col, to_row, to_col))
    return moves


def evaluate(grid):
    """Material evaluation from Red's perspective."""
    score = 0
    for row in grid:
        for piece in row:
            if piece is None:
                continue
            value = PIECE_VALUES[piece.upper()]
            score += value if piece.isupper() else -value
    return score


def parse_xiangqi_notation(text):
    """Parse notation such as 'A9A8' into (from_row, from_col, to_row, to_col)."""
    if not isinstance(text, str):
        return None
    cleaned = re.sub(r"[\s\-]", "", text).upper()
    match = re.fullmatch(r"([A-I])([0-9])([A-I])([0-9])", cleaned)
    if not match:
        return None
    from_col = COLUMN_LETTERS.index(match.group(1))
    from_row = int(match.group(2))
    to_col = COLUMN_LETTERS.index(match.group(3))
    to_row = int(match.group(4))
    return from_row, from_col, to_row, to_col


def format_xiangqi_notation(from_row, from_col, to_row, to_col):
    return "%s%d%s%d" % (COLUMN_LETTERS[from_col], from_row, COLUMN_LETTERS[to_col], to_row)


class XiangqiBoard:
    """9x10 Xiangqi board. grid[row][col]; row 0 = Black back rank, row 9 = Red back rank."""

    def __init__(self, initial=True):
        self.rows = ROWS
        self.columns = COLUMNS
        if initial:
            self.grid = initial_grid()
        else:
            self.grid = [[None] * COLUMNS for _ in range(ROWS)]

    def place_piece(self, row, col, piece):
        """Place a piece code on a square; None clears the square."""
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        if not in_bounds(row, col):
            return None
        return self.grid[row][col]

    def render(self, style="standard"):
        slot = {"compact": 2, "standard": 3, "expanded": 4}.get(style, 3)
        lines = ["   " + "".join(letter + " " * (slot - 1) for letter in COLUMN_LETTERS)]
        for row in range(ROWS):
            cells = []
            for col in range(COLUMNS):
                piece = self.grid[row][col]
                if piece is None:
                    text = EMPTY_SYMBOL
                else:
                    text = (RED_NAMES if piece.isupper() else BLACK_NAMES)[piece.upper()]
                cells.append(text + " " * (slot - 2))
            lines.append("%2d " % row + "".join(cells).rstrip())
            if row == 4:
                lines.append("   " + "~" * 8 + "  楚 河      汉 界  " + "~" * 8)
        return "\n".join(lines)


class XiangqiGame(BaseBattle):
    """Chinese Chess battle. Constructing the game neither starts it nor reads input."""

    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    SIDES = (RED, BLACK)
    SIDE_NAMES = {RED: "红方(帅)", BLACK: "黑方(将)"}

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)

    def _create_board(self):
        return XiangqiBoard()

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        for value in (from_row, from_col, to_row, to_col):
            if not isinstance(value, int):
                return False
        if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
            return False
        return move_is_legal(self.board.grid, from_row, from_col, to_row, to_col)

    def legal_moves(self, side=None):
        return generate_legal_moves(self.board.grid, side or self.current_side)

    def _parse_move(self, text):
        return parse_xiangqi_notation(text)

    def _check_move(self, payload, side):
        from_row, from_col, to_row, to_col = payload
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return "起点没有棋子"
        if piece_side(piece) != side:
            return "这不是你的棋子"
        target = grid[to_row][to_col]
        if target is not None and piece_side(target) == side:
            return "不能吃掉自己的棋子"
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return "该走法不符合象棋规则（可能导致己方被将军或王帅照面）"
        return None

    def _payload_to_notation(self, payload):
        return format_xiangqi_notation(*payload)

    def _apply_notation(self, notation, side):
        parsed = parse_xiangqi_notation(notation)
        if parsed is None:
            return
        from_row, from_col, to_row, to_col = parsed
        piece = self.board.get_piece(from_row, from_col)
        self.board.place_piece(to_row, to_col, piece)
        self.board.place_piece(from_row, from_col, None)

    def _after_move(self, payload, side):
        opponent = other_side(side)
        grid = self.board.grid
        if in_check(grid, opponent):
            print("将军!")
        if not generate_legal_moves(grid, opponent):
            if in_check(grid, opponent):
                return side, "checkmate"
            return side, "stalemate"
        return None

    # ----- minimax tip (advisory only, never used for AI play) -----

    def _search(self, grid, side, plies):
        if plies == 0:
            return evaluate(grid)
        moves = generate_legal_moves(grid, side)
        if not moves:
            return -MATE_SCORE if side == RED else MATE_SCORE
        best = None
        for from_row, from_col, to_row, to_col in moves:
            child = apply_on_copy(grid, from_row, from_col, to_row, to_col)
            score = self._search(child, other_side(side), plies - 1)
            if best is None:
                best = score
            elif side == RED and score > best:
                best = score
            elif side == BLACK and score < best:
                best = score
        return best

    def _tip_text(self):
        side = self.current_side
        grid = self.board.grid
        moves = generate_legal_moves(grid, side)
        if not moves:
            return "当前方没有合法走法"
        best_move = None
        best_score = None
        for from_row, from_col, to_row, to_col in moves:
            child = apply_on_copy(grid, from_row, from_col, to_row, to_col)
            score = self._search(child, other_side(side), 1)
            if best_score is None:
                best_move, best_score = (from_row, from_col, to_row, to_col), score
            elif side == RED and score > best_score:
                best_move, best_score = (from_row, from_col, to_row, to_col), score
            elif side == BLACK and score < best_score:
                best_move, best_score = (from_row, from_col, to_row, to_col), score
        return "提示(极小极大搜索, 2层, 近期局面分析): 建议走 %s, 评分 %d (红方视角)" % (
            format_xiangqi_notation(*best_move), best_score)
