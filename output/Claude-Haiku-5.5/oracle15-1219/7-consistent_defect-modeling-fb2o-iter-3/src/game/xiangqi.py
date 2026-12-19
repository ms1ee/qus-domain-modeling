"""Chinese Chess (Xiangqi) battle module: board, rule engine and minimax tips."""

import re

from game.base import BaseBattle

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
FILE_LETTERS = "abcdefghi"
PIECE_VALUES = {"K": 10000, "R": 900, "C": 450, "H": 400, "A": 200, "E": 200, "P": 100}
WIN_SCORE = 1000000
RED_CHARS = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_CHARS = {"k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒"}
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
_MOVE_PATTERN = re.compile(r"([a-i])([0-9])([a-i])([0-9])")


# ----- coordinate helpers ------------------------------------------------------------
def format_xiangqi_move(from_row, from_col, to_row, to_col):
    """Notation like 'b2e2': column letter a-i, rank 0-9 (rank 0 = Red back rank)."""
    return (f"{FILE_LETTERS[from_col]}{9 - from_row}"
            f"{FILE_LETTERS[to_col]}{9 - to_row}")


def parse_xiangqi_move(text):
    """Parse notation such as 'b2e2' into (from_row, from_col, to_row, to_col)."""
    if not isinstance(text, str):
        return None
    cleaned = text.strip().lower().replace("-", "").replace(" ", "")
    match = _MOVE_PATTERN.fullmatch(cleaned)
    if not match:
        return None
    fc = ord(match.group(1)) - ord("a")
    fr = 9 - int(match.group(2))
    tc = ord(match.group(3)) - ord("a")
    tr = 9 - int(match.group(4))
    return (fr, fc, tr, tc)


# ----- rule engine (operates on a 10x9 grid) ------------------------------------------
def piece_color(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(color, row, col):
    if not 3 <= col <= 5:
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def on_own_side(color, row):
    """True when the row lies on the given colour's half of the board (not across the river)."""
    if color == RED:
        return row >= 5
    return row <= 4


def _count_between(grid, fr, fc, tr, tc):
    """Count pieces strictly between two squares on the same row or column."""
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


def is_pattern_legal(grid, fr, fc, tr, tc):
    """Movement-pattern check only (no check/face-to-face test)."""
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    if fr == tr and fc == tc:
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    color = piece_color(piece)
    target = grid[tr][tc]
    if target is not None and piece_color(target) == color:
        return False
    dr = tr - fr
    dc = tc - fc
    adr = abs(dr)
    adc = abs(dc)
    kind = piece.upper()
    if kind == "K":
        return in_palace(color, tr, tc) and adr + adc == 1
    if kind == "A":
        return in_palace(color, tr, tc) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2 or not on_own_side(color, tr):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None  # elephant eye
    if kind == "H":
        if adr == 2 and adc == 1:
            leg = (fr + dr // 2, fc)
        elif adr == 1 and adc == 2:
            leg = (fr, fc + dc // 2)
        else:
            return False
        return grid[leg[0]][leg[1]] is None  # horse leg
    if kind == "R":
        if fr != tr and fc != tc:
            return False
        return _count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if fr != tr and fc != tc:
            return False
        between = _count_between(grid, fr, fc, tr, tc)
        if target is None:
            return between == 0
        return between == 1  # cannon captures by jumping exactly one piece
    if kind == "P":
        forward = -1 if color == RED else 1
        if dr == forward and dc == 0:
            return True
        if not on_own_side(color, fr) and dr == 0 and adc == 1:
            return True  # sideways move after crossing the river
        return False
    return False


def find_king(grid, color):
    target = "K" if color == RED else "k"
    for row in range(ROWS):
        for col in range(COLS):
            if grid[row][col] == target:
                return (row, col)
    return None


def kings_face_each_other(grid):
    red = find_king(grid, RED)
    black = find_king(grid, BLACK)
    if red is None or black is None or red[1] != black[1]:
        return False
    return _count_between(grid, black[0], black[1], red[0], red[1]) == 0


def in_check(grid, color):
    king = find_king(grid, color)
    if king is None:
        return False
    kr, kc = king
    enemy = opposite(color)
    for row in range(ROWS):
        for col in range(COLS):
            piece = grid[row][col]
            if piece is not None and piece_color(piece) == enemy:
                if is_pattern_legal(grid, row, col, kr, kc):
                    return True
    return False


def _apply_move(grid, fr, fc, tr, tc):
    captured = grid[tr][tc]
    grid[tr][tc] = grid[fr][fc]
    grid[fr][fc] = None
    return captured


def _revert_move(grid, fr, fc, tr, tc, captured):
    grid[fr][fc] = grid[tr][tc]
    grid[tr][tc] = captured


def is_legal_move(grid, fr, fc, tr, tc):
    """Pattern legal, and the mover's king is not left in check or facing the enemy king."""
    if not is_pattern_legal(grid, fr, fc, tr, tc):
        return False
    color = piece_color(grid[fr][fc])
    captured = _apply_move(grid, fr, fc, tr, tc)
    try:
        legal = not in_check(grid, color) and not kings_face_each_other(grid)
    finally:
        _revert_move(grid, fr, fc, tr, tc, captured)
    return legal


def generate_legal_moves(grid, color):
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece_color(piece) != color:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_legal_move(grid, fr, fc, tr, tc):
                        yield (fr, fc, tr, tc)


def has_legal_move(grid, color):
    return any(True for _ in generate_legal_moves(grid, color))


# ----- minimax (used only for tips) --------------------------------------------------------
def evaluate(grid, perspective):
    score = 0
    for line in grid:
        for piece in line:
            if piece is None:
                continue
            value = PIECE_VALUES[piece.upper()]
            score += value if piece_color(piece) == perspective else -value
    return score


def _minimax(grid, to_move, depth, perspective):
    moves = list(generate_legal_moves(grid, to_move))
    if not moves:
        return -WIN_SCORE if to_move == perspective else WIN_SCORE
    if depth == 0:
        return evaluate(grid, perspective)
    maximizing = to_move == perspective
    best = None
    for fr, fc, tr, tc in moves:
        captured = _apply_move(grid, fr, fc, tr, tc)
        score = _minimax(grid, opposite(to_move), depth - 1, perspective)
        _revert_move(grid, fr, fc, tr, tc, captured)
        if best is None or (maximizing and score > best) or (not maximizing and score < best):
            best = score
    return best


def best_move(grid, color, depth=2):
    """Return (fr, fc, tr, tc, score) for the best move found by minimax, or None."""
    best = None
    best_score = None
    for fr, fc, tr, tc in list(generate_legal_moves(grid, color)):
        captured = _apply_move(grid, fr, fc, tr, tc)
        score = _minimax(grid, opposite(color), depth - 1, color)
        _revert_move(grid, fr, fc, tr, tc, captured)
        if best_score is None or score > best_score:
            best_score = score
            best = (fr, fc, tr, tc, score)
    return best


# ----- board and game ------------------------------------------------------------------------
class XiangqiBoard:
    """9x10 board. grid[row][col]; row 0 = Black back rank, row 9 = Red back rank."""

    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        for row, line in enumerate(INITIAL_LAYOUT):
            for col, ch in enumerate(line):
                self.grid[row][col] = None if ch == "." else ch

    def place_piece(self, row, col, piece):
        if piece is not None and piece.upper() not in PIECE_VALUES:
            raise ValueError(f"unknown piece code: {piece!r}")
        self.grid[row][col] = piece

    def render(self, style="standard"):
        sep = {"compact": "", "standard": " ", "expanded": "  "}.get(style, " ")
        lines = ["   " + sep.join(FILE_LETTERS)]
        for row in range(ROWS):
            symbols = []
            for piece in self.grid[row]:
                if piece is None:
                    symbols.append("+")
                elif piece.isupper():
                    symbols.append(RED_CHARS[piece])
                else:
                    symbols.append(BLACK_CHARS[piece])
            lines.append(f"{9 - row:>2} " + sep.join(symbols))
            if row == 4:
                lines.append("   " + "-" * 8 + " 楚河    汉界 " + "-" * 8)
        return "\n".join(lines)


class XiangqiGame(BaseBattle):
    """Two-player Chinese Chess. Player 1 plays Red (moves first), player 2 plays Black."""

    GAME_TYPE = "xiangqi"
    TITLE = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    def _color_for(self, index):
        return RED if index == 1 else BLACK

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    def handle_input(self, text):
        move = parse_xiangqi_move(text)
        if move is None:
            print("走法格式错误，请使用“列+行”格式，例如 b2e2（列 a-i，行 0-9）。")
            return
        fr, fc, tr, tc = move
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            print("起点没有棋子。")
            return
        mover = self._color_for(self.current)
        if piece_color(piece) != mover:
            print("只能移动己方棋子。")
            return
        if not self._is_valid_move(fr, fc, tr, tc):
            print("该走法不符合规则（或会导致己方将帅被将军 / 王见面）。")
            return
        captured = grid[tr][tc]
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        notation = format_xiangqi_move(fr, fc, tr, tc)
        self.record_move(notation)
        if captured is not None and captured.upper() == "K":
            self.finish(self.current, "吃掉对方将帅")
            return
        self.current = 3 - self.current
        opponent = self._color_for(self.current)
        if not has_legal_move(grid, opponent):
            self.finish(3 - self.current, "对方无棋可走（困毙）")
            return
        if in_check(grid, opponent):
            print("将军！")

    def apply_notation(self, notation):
        move = parse_xiangqi_move(notation)
        if move is None:
            return False
        fr, fc, tr, tc = move
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        piece = self.board.grid[fr][fc]
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        self.moves.append(format_xiangqi_move(fr, fc, tr, tc))
        self.current = 3 - self.current
        return True

    def show_tip(self):
        """Minimax (depth 2) suggestion for the side to move. Tips only; never plays."""
        color = self._color_for(self.current)
        result = best_move(self.board.grid, color, depth=2)
        if result is None:
            print("当前没有合法走法。")
            return
        fr, fc, tr, tc, score = result
        print(f"提示：建议走法 {format_xiangqi_move(fr, fc, tr, tc)}（极小极大搜索，深度2，评分 {score}）")

    def prompt(self):
        side = "红" if self.current == 1 else "黑"
        return (f"[{self.current_player().name} 执{side}] 请输入走法(如 b2e2)，"
                f"或输入 tip提示 / forfeit认输 / quit保存退出: ")

    def render(self):
        style = self.config.get_board_style()
        header = (f"=== 中国象棋 对局ID {self.game_id or '-'} ===\n"
                  f"红方: {self.player1.name}   黑方: {self.player2.name}   "
                  f"已走步数: {len(self.moves)}")
        return header + "\n" + self.board.render(style)
