"""Chinese chess (xiangqi) battle engine with rule checking and minimax tips."""

from game.base import BaseGame
from game.notation import XIANGQI_COLS, XIANGQI_ROWS, xiangqi_format_move, xiangqi_parse_move

RED = "red"
BLACK = "black"
PIECE_CHARS = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 400, "R": 900, "C": 450, "P": 100}
SPACING = {"compact": " ", "standard": "  ", "expanded": "   "}
MATE_SCORE = 1000000
ENDGAME_PIECE_LIMIT = 14
TIP_DEPTH = 2

INITIAL_BACK_RANK = "RHEAKAEHR"


def piece_color(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def _in_bounds(row, col):
    return 0 <= row < XIANGQI_ROWS and 0 <= col < XIANGQI_COLS


def in_palace(color, row, col):
    if col < 3 or col > 5:
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def _crossed_river(color, row):
    if color == RED:
        return row <= 4
    return row >= 5


def _pieces_between(grid, fr, fc, tr, tc):
    count = 0
    if fr == tr:
        for c in range(min(fc, tc) + 1, max(fc, tc)):
            if grid[fr][c] is not None:
                count += 1
    else:
        for r in range(min(fr, tr) + 1, max(fr, tr)):
            if grid[r][fc] is not None:
                count += 1
    return count


def geometry_ok(grid, fr, fc, tr, tc):
    """Movement and blocking rules for the piece at (fr, fc) reaching (tr, tc)."""
    if not (_in_bounds(fr, fc) and _in_bounds(tr, tc)):
        return False
    piece = grid[fr][fc]
    if piece is None or (fr, fc) == (tr, tc):
        return False
    color = piece_color(piece)
    kind = piece.upper()
    dr = tr - fr
    dc = tc - fc
    adr = abs(dr)
    adc = abs(dc)
    target = grid[tr][tc]

    if kind == "K":
        return in_palace(color, tr, tc) and adr + adc == 1
    if kind == "A":
        return in_palace(color, tr, tc) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if (color == RED and tr < 5) or (color == BLACK and tr > 4):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
            return False
        if adr == 2:
            leg_r, leg_c = fr + dr // 2, fc
        else:
            leg_r, leg_c = fr, fc + dc // 2
        return grid[leg_r][leg_c] is None
    if kind in ("R", "C"):
        if dr != 0 and dc != 0:
            return False
        screens = _pieces_between(grid, fr, fc, tr, tc)
        if kind == "R":
            return screens == 0
        if target is None:
            return screens == 0
        return screens == 1
    if kind == "P":
        forward = -1 if color == RED else 1
        if dr == forward and dc == 0:
            return True
        if dr == 0 and adc == 1 and _crossed_river(color, fr):
            return True
        return False
    return False


def find_king(grid, color):
    target = "K" if color == RED else "k"
    for r in range(XIANGQI_ROWS):
        for c in range(XIANGQI_COLS):
            if grid[r][c] == target:
                return r, c
    return None


def is_attacked(grid, row, col, by_color):
    for r in range(XIANGQI_ROWS):
        for c in range(XIANGQI_COLS):
            piece = grid[r][c]
            if piece is not None and piece_color(piece) == by_color:
                if geometry_ok(grid, r, c, row, col):
                    return True
    return False


def in_check(grid, color):
    king = find_king(grid, color)
    if king is None:
        return True
    return is_attacked(grid, king[0], king[1], opposite(color))


def kings_face(grid):
    red = find_king(grid, RED)
    black = find_king(grid, BLACK)
    if red is None or black is None or red[1] != black[1]:
        return False
    return _pieces_between(grid, red[0], red[1], black[0], black[1]) == 0


def is_legal_move(grid, fr, fc, tr, tc):
    """Full legality: geometry, no capturing own piece, own king safe, kings not facing."""
    if not (_in_bounds(fr, fc) and _in_bounds(tr, tc)):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    if target is not None and piece_color(target) == piece_color(piece):
        return False
    if not geometry_ok(grid, fr, fc, tr, tc):
        return False
    color = piece_color(piece)
    grid[tr][tc] = piece
    grid[fr][fc] = None
    try:
        return not (in_check(grid, color) or kings_face(grid))
    finally:
        grid[fr][fc] = piece
        grid[tr][tc] = target


def legal_moves(grid, color):
    moves = []
    for fr in range(XIANGQI_ROWS):
        for fc in range(XIANGQI_COLS):
            piece = grid[fr][fc]
            if piece is None or piece_color(piece) != color:
                continue
            for tr in range(XIANGQI_ROWS):
                for tc in range(XIANGQI_COLS):
                    if is_legal_move(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def evaluate(grid, perspective):
    red_king = find_king(grid, RED)
    black_king = find_king(grid, BLACK)
    if red_king is None:
        return -MATE_SCORE if perspective == RED else MATE_SCORE
    if black_king is None:
        return MATE_SCORE if perspective == RED else -MATE_SCORE
    score = 0
    for row in grid:
        for piece in row:
            if piece is None:
                continue
            value = PIECE_VALUES[piece.upper()]
            score += value if piece_color(piece) == RED else -value
    return score if perspective == RED else -score


def minimax(grid, depth, color, perspective):
    """Plain minimax over legal moves; leaf nodes use material evaluation."""
    if depth <= 0 or find_king(grid, RED) is None or find_king(grid, BLACK) is None:
        return evaluate(grid, perspective)
    moves = legal_moves(grid, color)
    if not moves:
        return -MATE_SCORE if color == perspective else MATE_SCORE
    maximizing = color == perspective
    best = None
    for fr, fc, tr, tc in moves:
        piece = grid[fr][fc]
        target = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        try:
            value = minimax(grid, depth - 1, opposite(color), perspective)
        finally:
            grid[fr][fc] = piece
            grid[tr][tc] = target
        if best is None or (maximizing and value > best) or (not maximizing and value < best):
            best = value
    return best


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 is Black's back rank, row 9 is Red's."""

    def __init__(self):
        self.rows = XIANGQI_ROWS
        self.columns = XIANGQI_COLS
        self.grid = [[None] * XIANGQI_COLS for _ in range(XIANGQI_ROWS)]
        self.setup_initial()

    def setup_initial(self):
        for col, code in enumerate(INITIAL_BACK_RANK):
            self.grid[0][col] = code.lower()
            self.grid[9][col] = code
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get(self, row, col):
        return self.grid[row][col]

    def piece_count(self):
        return sum(1 for row in self.grid for piece in row if piece is not None)

    def render(self, style="standard"):
        sep = SPACING.get(style, SPACING["standard"])
        lines = ["   " + sep.join(XIANGQI_COLS_LABELS)]
        for r in range(self.rows):
            cells = []
            for c in range(self.columns):
                piece = self.grid[r][c]
                cells.append(PIECE_CHARS[piece] if piece is not None else "+")
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("   " + "-" * 4 + " 楚 河 " + "    汉 界 " + "-" * 4)
        return "\n".join(lines)


XIANGQI_COLS_LABELS = "abcdefghi"


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    def current_color(self):
        return RED if len(self.moves) % 2 == 0 else BLACK

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    def make_move_from_text(self, text):
        if self.finished:
            return False, "对局已结束。"
        parsed = xiangqi_parse_move(text)
        if parsed is None:
            return False, "走法格式错误，请输入如 b2e2 或 b2-e2（列a-i，行0-9）。"
        fr, fc, tr, tc = parsed
        color = self.current_color()
        mover = self.current_player()
        piece = self.board.get(fr, fc)
        if piece is None:
            return False, "起点没有棋子。"
        if piece_color(piece) != color:
            return False, "这不是你的棋子。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "该走法不符合规则（或会导致己方将帅被攻击）。"
        target = self.board.get(tr, tc)
        grid = self.board.grid
        grid[tr][tc] = piece
        grid[fr][fc] = None
        token = xiangqi_format_move(fr, fc, tr, tc)
        self._commit_move(token, mover, (fr, fc, tr, tc, piece, target))
        message = f"{mover.name} 走 {token}"
        opponent = opposite(color)
        if find_king(grid, opponent) is None:
            self._finish(mover, "finished")
            return True, message + f"，吃掉对方将帅，{mover.name} 获胜！"
        if not any(True for _ in legal_moves_iter(grid, opponent)):
            self._finish(mover, "finished")
            return True, message + f"，对方无子可动（困毙），{mover.name} 获胜！"
        if in_check(grid, opponent):
            message += "，将军！"
        return True, message

    def _revert_move(self, info):
        fr, fc, tr, tc, piece, target = info
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = target

    def is_endgame(self):
        return self.board.piece_count() <= ENDGAME_PIECE_LIMIT

    def _search_after(self, move, color):
        fr, fc, tr, tc = move
        grid = self.board.grid
        piece = grid[fr][fc]
        target = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        try:
            return minimax(grid, TIP_DEPTH - 1, opposite(color), color)
        finally:
            grid[fr][fc] = piece
            grid[tr][tc] = target

    def get_tip(self):
        """Minimax tip, offered only in the endgame phase (few pieces left)."""
        if self.finished:
            return "对局已结束，无需提示。"
        if not self.is_endgame():
            return f"提示功能仅在残局阶段开放（棋子数不超过 {ENDGAME_PIECE_LIMIT}）。"
        color = self.current_color()
        best_move = None
        best_value = None
        for move in legal_moves(self.board.grid, color):
            value = self._search_after(move, color)
            if best_value is None or value > best_value:
                best_value = value
                best_move = move
        if best_move is None:
            return "当前无合法走法。"
        token = xiangqi_format_move(*best_move)
        return f"建议走法: {token}（评估分值 {best_value}）"

    def render(self):
        title = f"【中国象棋】 红方(帅): {self.player1.name}  vs  黑方(将): {self.player2.name}"
        return title + "\n" + self.board.render(self.display_style)


def legal_moves_iter(grid, color):
    """Generator form of legal_moves for short-circuit existence checks."""
    for fr in range(XIANGQI_ROWS):
        for fc in range(XIANGQI_COLS):
            piece = grid[fr][fc]
            if piece is None or piece_color(piece) != color:
                continue
            for tr in range(XIANGQI_ROWS):
                for tc in range(XIANGQI_COLS):
                    if is_legal_move(grid, fr, fc, tr, tc):
                        yield (fr, fc, tr, tc)
