"""Chinese Chess (Xiangqi) on a 9x10 board: rule engine, flow control and minimax tips."""
import re

from game.base import BaseGame

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
MATE_SCORE = 100000
INF = float("inf")
TIP_MIN_MOVES = 10
TIP_SEARCH_DEPTH = 2
STYLE_GAPS = {"compact": " ", "standard": "  ", "expanded": "   "}
MOVE_PATTERN = re.compile(r"^([a-i])([0-9])([a-i])([0-9])$")
PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}

# Row 0 is Black's back rank, row 9 is Red's back rank. Uppercase = Red, lowercase = Black.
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


# ---------- rule helpers operating on a grid (list of lists) ----------
def piece_side(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opponent(side):
    return BLACK if side == RED else RED


def inside(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(side, row, col):
    top, bottom = (7, 9) if side == RED else (0, 2)
    return top <= row <= bottom and 3 <= col <= 5


def on_own_side(side, row):
    return row >= 5 if side == RED else row <= 4


def crossed_river(side, row):
    return row <= 4 if side == RED else row >= 5


def _pieces_between(grid, fr, fc, tr, tc):
    count = 0
    if fr == tr:
        step = 1 if tc > fc else -1
        for col in range(fc + step, tc, step):
            if grid[fr][col] is not None:
                count += 1
    else:
        step = 1 if tr > fr else -1
        for row in range(fr + step, tr, step):
            if grid[row][fc] is not None:
                count += 1
    return count


def pseudo_legal(grid, fr, fc, tr, tc):
    """Movement rules for each piece type, without checking whether the king is left in check."""
    if not (inside(fr, fc) and inside(tr, tc)) or (fr, fc) == (tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    side = piece_side(piece)
    target = grid[tr][tc]
    if target is not None and piece_side(target) == side:
        return False
    dr = tr - fr
    dc = tc - fc
    adr = abs(dr)
    adc = abs(dc)
    kind = piece.upper()
    if kind == "K":
        return in_palace(side, tr, tc) and adr + adc == 1
    if kind == "A":
        return in_palace(side, tr, tc) and adr == 1 and adc == 1
    if kind == "E":
        if not on_own_side(side, tr) or adr != 2 or adc != 2:
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if adr == 2 and adc == 1:
            leg = (fr + dr // 2, fc)
        elif adr == 1 and adc == 2:
            leg = (fr, fc + dc // 2)
        else:
            return False
        return grid[leg[0]][leg[1]] is None
    if kind in ("R", "C"):
        if dr != 0 and dc != 0:
            return False
        between = _pieces_between(grid, fr, fc, tr, tc)
        if kind == "R":
            return between == 0
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if side == RED else 1
        if dr == forward and dc == 0:
            return True
        return dr == 0 and adc == 1 and crossed_river(side, fr)
    return False


def find_king(grid, side):
    target = "K" if side == RED else "k"
    for row in range(ROWS):
        for col in range(COLS):
            if grid[row][col] == target:
                return (row, col)
    return None


def kings_face(grid):
    """Flying general rule: the two kings may not face each other on an open file."""
    red = find_king(grid, RED)
    black = find_king(grid, BLACK)
    if red is None or black is None or red[1] != black[1]:
        return False
    col = red[1]
    low, high = sorted((red[0], black[0]))
    return all(grid[row][col] is None for row in range(low + 1, high))


def is_attacked(grid, row, col, by_side):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece_side(piece) == by_side and pseudo_legal(grid, r, c, row, col):
                return True
    return False


def in_check(grid, side):
    king = find_king(grid, side)
    if king is None:
        return False
    return is_attacked(grid, king[0], king[1], opponent(side))


def is_legal_move(grid, side, fr, fc, tr, tc):
    if not (inside(fr, fc) and inside(tr, tc)):
        return False
    piece = grid[fr][fc]
    if piece is None or piece_side(piece) != side:
        return False
    if not pseudo_legal(grid, fr, fc, tr, tc):
        return False
    trial = [list(line) for line in grid]
    trial[tr][tc] = piece
    trial[fr][fc] = None
    if kings_face(trial):
        return False
    return not in_check(trial, side)


def pseudo_moves(grid, side):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece_side(piece) != side:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if pseudo_legal(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def legal_moves(grid, side):
    return [m for m in pseudo_moves(grid, side) if is_legal_move(grid, side, *m)]


def evaluate(grid):
    """Material evaluation from Red's perspective (positive favours Red)."""
    score = 0
    for line in grid:
        for piece in line:
            if piece is None:
                continue
            value = PIECE_VALUES[piece.upper()]
            score += value if piece.isupper() else -value
    return score


def _negamax(grid, side, depth, alpha, beta):
    """Minimax in negamax form with alpha-beta pruning. Scores are from `side`'s perspective."""
    if find_king(grid, side) is None:
        return -MATE_SCORE
    if find_king(grid, opponent(side)) is None:
        return MATE_SCORE
    if depth == 0:
        value = evaluate(grid)
        return value if side == RED else -value
    best = -MATE_SCORE
    for fr, fc, tr, tc in pseudo_moves(grid, side):
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        score = -_negamax(grid, opponent(side), depth - 1, -beta, -alpha)
        grid[fr][fc] = piece
        grid[tr][tc] = captured
        if score > best:
            best = score
        if best > alpha:
            alpha = best
        if alpha >= beta:
            break
    return best


# ---------- board and game ----------
class XiangqiBoard:
    def __init__(self):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def setup_initial(self):
        for row, line in enumerate(INITIAL_LAYOUT):
            for col, char in enumerate(line):
                self.grid[row][col] = None if char == "." else char

    def place_piece(self, row, col, piece):
        """Place a piece code, or clear the cell when piece is None."""
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render(self, style="standard"):
        gap = STYLE_GAPS.get(style, STYLE_GAPS["standard"])
        header = "   " + gap.join(chr(ord("a") + c) for c in range(COLS))
        lines = [header]
        for row in range(ROWS):
            cells = gap.join("+" if piece is None else piece for piece in self.grid[row])
            lines.append(f"{row:>2} {cells}")
            if row == 4:
                lines.append("   ~~~~~~~~~~ 楚 河 ~~~~~~~~~~   ~~~~~~~~~~ 汉 界 ~~~~~~~~~~")
            elif style == "expanded" and row < ROWS - 1:
                lines.append("")
        lines.append(header)
        lines.append("红方(大写): K帅 A仕 E相 H马 R车 C炮 P兵   黑方(小写): k将 a士 e象 h马 r车 c炮 p卒")
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.board.setup_initial()

    def side_color(self):
        return RED if self.current_side == 1 else BLACK

    def side_description(self, side):
        return "红方" if side == 1 else "黑方"

    @staticmethod
    def _parse_move(text):
        """Parse 'b2e2' into (from_row, from_col, to_row, to_col). Returns None when invalid."""
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.match(text.replace(" ", "").lower())
        if not match:
            return None
        from_col = ord(match.group(1)) - ord("a")
        from_row = int(match.group(2))
        to_col = ord(match.group(3)) - ord("a")
        to_row = int(match.group(4))
        return from_row, from_col, to_row, to_col

    @staticmethod
    def _to_token(from_row, from_col, to_row, to_col):
        return f"{chr(ord('a') + from_col)}{from_row}{chr(ord('a') + to_col)}{to_row}"

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return is_legal_move(self.board.grid, self.side_color(), from_row, from_col, to_row, to_col)

    def _apply_move(self, fr, fc, tr, tc):
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def play(self, text):
        if self.finished:
            return False, "对局已结束。"
        move = self._parse_move(text)
        if move is None:
            return False, "走法格式错误，请使用「起点+终点」，如 b2e2（列 a-i，行 0-9）。"
        fr, fc, tr, tc = move
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "走法不合法，请检查棋子走法、阻挡、九宫限制及王不见王等规则。"
        side = self.current_side
        self._apply_move(fr, fc, tr, tc)
        token = self._to_token(fr, fc, tr, tc)
        self._record_move(token)
        self._switch_side()
        grid = self.board.grid
        next_color = self.side_color()
        if find_king(grid, next_color) is None:
            reason = "吃掉对方将帅"
        elif not legal_moves(grid, next_color):
            reason = "将死对方" if in_check(grid, next_color) else "对方无子可动（困毙）"
        else:
            reason = None
        if reason is not None:
            name = self.get_player(side).name
            self._finish(side, reason)
            return True, f"走法 {token}，{name} 获胜：{reason}"
        message = f"走法 {token} 已执行。"
        if in_check(grid, next_color):
            message += " 将军！"
        return True, message

    def replay_token(self, token):
        move = self._parse_move(token)
        if move is None:
            return False
        fr, fc, tr, tc = move
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        self._apply_move(fr, fc, tr, tc)
        self.moves.append(self._to_token(fr, fc, tr, tc))
        self._switch_side()
        return True

    def suggest_move(self, depth=TIP_SEARCH_DEPTH):
        """Minimax search over legal moves. Returns (token, score) or (None, None)."""
        side = self.side_color()
        grid = [list(line) for line in self.board.grid]
        best_token = None
        best_score = -INF
        for fr, fc, tr, tc in legal_moves(grid, side):
            piece = grid[fr][fc]
            captured = grid[tr][tc]
            grid[tr][tc] = piece
            grid[fr][fc] = None
            score = -_negamax(grid, opponent(side), depth - 1, -INF, INF)
            grid[fr][fc] = piece
            grid[tr][tc] = captured
            if score > best_score:
                best_score = score
                best_token = self._to_token(fr, fc, tr, tc)
        if best_token is None:
            return None, None
        return best_token, best_score

    def get_tip(self):
        """Minimax-based hint. Used only as a tip; hints are offered from move 10 onward
        (the recent-moves window of the battle), never for automatic play."""
        if self.finished:
            return "对局已结束，无需提示。"
        if len(self.moves) < TIP_MIN_MOVES:
            return f"提示功能在第 {TIP_MIN_MOVES} 手之后开放。"
        token, score = self.suggest_move()
        if token is None:
            return "当前无可用走法。"
        return f"建议走法：{token}（局面评估 {score}，正数表示当前行棋方占优）"

    def render(self):
        return self.board.render(self.display_style())
