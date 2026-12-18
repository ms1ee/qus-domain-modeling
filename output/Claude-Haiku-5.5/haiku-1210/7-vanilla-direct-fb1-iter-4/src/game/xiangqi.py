"""Chinese chess (xiangqi) battle module on a 9x10 board.

Grid convention: grid[row][col], row 0 = Black's back rank (top),
row 9 = Red's back rank (bottom). Uppercase = Red, lowercase = Black.
Move input uses files a-i (columns) and row numbers 0-9, e.g. "b7e7".
"""
import re

from game.base import BaseBattle
from utils.display import render_board

ROWS = 10
COLS = 9
FILES = "abcdefghi"
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MATE_SCORE = 100000
SEARCH_PLIES = 2
ENDGAME_PIECE_LIMIT = 10
MOVE_PATTERN = re.compile(r"\s*([a-iA-I])\s*(\d)\s*([a-iA-I])\s*(\d)\s*")


# ---------- pure rule helpers operating on a grid ----------
def _in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def _is_red(piece):
    return piece.isupper()


def _in_palace(row, col, red):
    if not (3 <= col <= 5):
        return False
    return 7 <= row <= 9 if red else 0 <= row <= 2


def _count_between(grid, fr, fc, tr, tc):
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


def _rule_ok(grid, fr, fc, tr, tc):
    """Movement rule of the piece at (fr, fc) to (tr, tc), ignoring self-check."""
    if not (_in_bounds(fr, fc) and _in_bounds(tr, tc)):
        return False
    if fr == tr and fc == tc:
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    if target is not None and _is_red(target) == _is_red(piece):
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    red = _is_red(piece)
    kind = piece.upper()
    if kind == "K":
        return _in_palace(tr, tc, red) and adr + adc == 1
    if kind == "A":
        return _in_palace(tr, tc, red) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if red and tr < 5:
            return False
        if not red and tr > 4:
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
            return False
        if adr == 2:
            leg = (fr + dr // 2, fc)
        else:
            leg = (fr, fc + dc // 2)
        return grid[leg[0]][leg[1]] is None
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
        crossed = fr <= 4 if red else fr >= 5
        if dr == forward and dc == 0:
            return True
        if dr == 0 and adc == 1 and crossed:
            return True
        return False
    return False


def _find_king(grid, red):
    target = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return (r, c)
    return None


def _kings_facing(grid):
    red_king = _find_king(grid, True)
    black_king = _find_king(grid, False)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    return _count_between(grid, red_king[0], red_king[1],
                          black_king[0], black_king[1]) == 0


def _is_attacked(grid, row, col, by_red):
    for sr in range(ROWS):
        for sc in range(COLS):
            piece = grid[sr][sc]
            if piece is not None and _is_red(piece) == by_red \
                    and _rule_ok(grid, sr, sc, row, col):
                return True
    return False


def _in_check(grid, red):
    king = _find_king(grid, red)
    if king is None:
        return True
    if _kings_facing(grid):
        return True
    return _is_attacked(grid, king[0], king[1], not red)


def _apply(grid, move):
    fr, fc, tr, tc = move
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def _legal_moves(grid, red):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or _is_red(piece) != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if _rule_ok(grid, fr, fc, tr, tc):
                        move = (fr, fc, tr, tc)
                        if not _in_check(_apply(grid, move), red):
                            moves.append(move)
    return moves


def _evaluate(grid):
    """Material evaluation from Red's perspective."""
    score = 0
    for row in grid:
        for piece in row:
            if piece is not None:
                value = PIECE_VALUES[piece.upper()]
                score += value if _is_red(piece) else -value
    return score


def _minimax(grid, red, plies):
    moves = _legal_moves(grid, red)
    if not moves:
        return -MATE_SCORE if red else MATE_SCORE
    if plies == 0:
        return _evaluate(grid)
    if red:
        return max(_minimax(_apply(grid, m), False, plies - 1) for m in moves)
    return min(_minimax(_apply(grid, m), True, plies - 1) for m in moves)


class XiangqiBoard:
    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        back_rank = "RHEAKAEHR"
        for col, piece in enumerate(back_rank):
            self.grid[0][col] = piece.lower()
            self.grid[9][col] = piece
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def piece_count(self):
        return sum(1 for row in self.grid for piece in row if piece is not None)

    def render(self, style):
        cells = [["·" if piece is None else PIECE_NAMES[piece] for piece in row]
                 for row in self.grid]
        return render_board(cells, [str(r) for r in range(ROWS)], list(FILES),
                            style=style, cell_width=2, river=True)


class XiangqiGame(BaseBattle):
    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.red_to_move = True
        self._captured = []

    # ----- validation -----
    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        if not (_in_bounds(from_row, from_col) and _in_bounds(to_row, to_col)):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None or _is_red(piece) != self.red_to_move:
            return False
        if not _rule_ok(grid, from_row, from_col, to_row, to_col):
            return False
        move = (from_row, from_col, to_row, to_col)
        return not _in_check(_apply(grid, move), self.red_to_move)

    # ----- BaseBattle hooks -----
    def current_player(self):
        return self.player1 if self.red_to_move else self.player2

    def side_label(self, player):
        return "红方" if player is self.player1 else "黑方"

    def board_text(self, style):
        return self.board.render(style)

    def parse_move(self, text):
        match = MOVE_PATTERN.fullmatch(text)
        if not match:
            return None
        from_col = FILES.index(match.group(1).lower())
        from_row = int(match.group(2))
        to_col = FILES.index(match.group(3).lower())
        to_row = int(match.group(4))
        return (from_row, from_col, to_row, to_col)

    def validate_move(self, move):
        return self._is_valid_move(*move)

    def execute_move(self, move):
        fr, fc, tr, tc = move
        grid = self.board.grid
        self._captured.append(grid[tr][tc])
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        self.red_to_move = not self.red_to_move

    def revert_move(self, move):
        fr, fc, tr, tc = move
        grid = self.board.grid
        mover = grid[tr][tc]
        grid[fr][fc] = mover
        grid[tr][tc] = self._captured.pop()
        self.red_to_move = _is_red(mover)

    def move_token(self, move):
        fr, fc, tr, tc = move
        return "%s%d%s%d" % (FILES[fc], fr, FILES[tc], tr)

    def token_to_move(self, token):
        return self.parse_move(token)

    def check_outcome(self):
        """The side to move loses when it has no legal move (checkmate or stalemate)."""
        grid = self.board.grid
        mover_is_red = not self.red_to_move
        if not _legal_moves(grid, self.red_to_move):
            print("%s无子可动（被将死或困毙），对方获胜。" %
                  ("红方" if self.red_to_move else "黑方"))
            return self.player1 if mover_is_red else self.player2
        return None

    def after_move_hint(self):
        if _in_check(self.board.grid, self.red_to_move):
            return ["提示: 将军！"]
        return []

    def extra_help(self):
        return " | t 残局提示(仅残局阶段可用)"

    def extra_command(self, text):
        if text == "t":
            self.show_tip()
            return True
        return False

    # ----- tips -----
    def is_endgame(self):
        return self.board.piece_count() <= ENDGAME_PIECE_LIMIT

    def get_tip(self):
        """Best move for the side to move found by a depth-2 minimax search."""
        grid = self.board.grid
        red = self.red_to_move
        moves = _legal_moves(grid, red)
        if not moves:
            return None
        best_move = None
        best_score = None
        for move in moves:
            score = _minimax(_apply(grid, move), not red, SEARCH_PLIES - 1)
            if best_move is None or (score > best_score if red else score < best_score):
                best_move, best_score = move, score
        return best_move

    def show_tip(self):
        if not self.is_endgame():
            print("提示功能仅在残局阶段（棋子不超过%d枚）开放。" % ENDGAME_PIECE_LIMIT)
            return
        move = self.get_tip()
        if move is None:
            print("当前没有可行走法。")
        else:
            print("建议走法: %s" % self.move_token(move))
