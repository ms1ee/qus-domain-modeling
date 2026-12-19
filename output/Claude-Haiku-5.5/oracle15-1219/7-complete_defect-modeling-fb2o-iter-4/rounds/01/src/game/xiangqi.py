"""Chinese Chess (xiangqi) battle module: rule engine and minimax tip evaluation."""
import re
from dataclasses import dataclass

from game.base import BaseGame

ROWS = 10
COLS = 9
MATE_SCORE = 100000
TIP_MIN_MOVES = 10
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
BACK_RANK = "RHEAKAEHR"
_MOVE_RE = re.compile(r"^\s*([A-Ia-i])\s*(\d)\s*[-\s]?\s*([A-Ia-i])\s*(\d)\s*$")


@dataclass
class SituationEvaluation:
    score: float
    tip_text: str
    move_no: int


def _coord(row, col):
    return f"{chr(ord('A') + col)}{row}"


def _in_palace(row, col, red):
    if not (3 <= col <= 5):
        return False
    return (7 <= row <= 9) if red else (0 <= row <= 2)


def _between(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two squares on a straight line (-1 if not straight)."""
    if fr == tr:
        lo, hi = sorted((fc, tc))
        return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
    if fc == tc:
        lo, hi = sorted((fr, tr))
        return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)
    return -1


def _pseudo_legal(grid, fr, fc, tr, tc):
    """Movement rule check for one piece, ignoring whether its own king is left in check."""
    piece = grid[fr][fc]
    if piece is None or not (0 <= tr < ROWS and 0 <= tc < COLS):
        return False
    if (fr, fc) == (tr, tc):
        return False
    target = grid[tr][tc]
    red = piece.isupper()
    if target is not None and target.isupper() == red:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()
    if kind == "R":
        return (dr == 0 or dc == 0) and _between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if dr != 0 and dc != 0:
            return False
        blockers = _between(grid, fr, fc, tr, tc)
        return blockers == 0 if target is None else blockers == 1
    if kind == "H":
        if adr == 2 and adc == 1:
            leg = (fr + dr // 2, fc)
        elif adr == 1 and adc == 2:
            leg = (fr, fc + dc // 2)
        else:
            return False
        return grid[leg[0]][leg[1]] is None
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if (red and tr < 5) or ((not red) and tr > 4):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "A":
        return adr == 1 and adc == 1 and _in_palace(tr, tc, red)
    if kind == "K":
        return adr + adc == 1 and _in_palace(tr, tc, red)
    if kind == "P":
        if adr + adc != 1:
            return False
        if red:
            if dr == 1:
                return False
            return dc == 0 or fr <= 4
        if dr == -1:
            return False
        return dc == 0 or fr >= 5
    return False


def _find_king(grid, red):
    target = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def _kings_facing(grid):
    red_king = _find_king(grid, True)
    black_king = _find_king(grid, False)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    return _between(grid, red_king[0], red_king[1], black_king[0], black_king[1]) == 0


def _is_in_check(grid, red):
    king = _find_king(grid, red)
    if king is None:
        return True
    if _kings_facing(grid):
        return True
    kr, kc = king
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece.isupper() != red and _pseudo_legal(grid, r, c, kr, kc):
                return True
    return False


def _is_legal(grid, fr, fc, tr, tc):
    if not _pseudo_legal(grid, fr, fc, tr, tc):
        return False
    piece = grid[fr][fc]
    captured = grid[tr][tc]
    red = piece.isupper()
    grid[tr][tc] = piece
    grid[fr][fc] = None
    try:
        return not _is_in_check(grid, red)
    finally:
        grid[fr][fc] = piece
        grid[tr][tc] = captured


def _legal_moves(grid, red):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece.isupper() != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if _is_legal(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def _evaluate(grid, root_red):
    """Material plus river-crossing bonus, from the perspective of root_red."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P":
                if (piece.isupper() and r <= 4) or ((not piece.isupper()) and r >= 5):
                    value += 10
            score += value if piece.isupper() else -value
    return score if root_red else -score


def _minimax(grid, red_to_move, depth, root_red):
    """Minimax search. Maximises for root_red's side and minimises for the other."""
    if depth == 0:
        return _evaluate(grid, root_red)
    moves = _legal_moves(grid, red_to_move)
    if not moves:
        return -MATE_SCORE if red_to_move == root_red else MATE_SCORE
    maximize = red_to_move == root_red
    best = None
    for fr, fc, tr, tc in moves:
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        score = _minimax(grid, not red_to_move, depth - 1, root_red)
        grid[fr][fc] = piece
        grid[tr][tc] = captured
        if best is None or (score > best if maximize else score < best):
            best = score
    return best


class XiangqiBoard:
    ROWS = ROWS
    COLUMNS = COLS

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.reset()

    def reset(self):
        """Standard initial layout. Row 0 = Black back rank, row 9 = Red back rank."""
        self.grid = [[None] * COLS for _ in range(ROWS)]
        for col, kind in enumerate(BACK_RANK):
            self.grid[0][col] = kind.lower()
            self.grid[9][col] = kind
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    TURN_LABEL = "走法(如 B2-B4)"
    SUPPORTS_TIP = True

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = _MOVE_RE.match(text)
        if not match:
            return None
        fc = ord(match.group(1).upper()) - ord("A")
        fr = int(match.group(2))
        tc = ord(match.group(3).upper()) - ord("A")
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return False
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        if piece.isupper() != (self.current == 1):
            return False
        return _is_legal(grid, from_row, from_col, to_row, to_col)

    def _try_move(self, text, index):
        parsed = self._parse_move(text)
        if parsed is None:
            return False, "走法格式错误，请输入如 B2-B4 的格式（列A-I，行0-9）", None
        fr, fc, tr, tc = parsed
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "不合法的走法（棋子不存在、颜色不符、违反走法规则或使己方被将军）", None
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        red_mover = piece.isupper()
        coord = f"{_coord(fr, fc)}-{_coord(tr, tc)}"
        notation = f"{PIECE_NAMES[piece]}{coord}"
        if captured is not None:
            notation += f"(吃{PIECE_NAMES[captured]})"
        entry = {
            "coordinate": coord,
            "notation": notation,
            "from": (fr, fc),
            "to": (tr, tc),
            "piece": piece,
            "captured": captured,
            "win": False,
            "draw": False,
            "warning": "",
        }
        if not _legal_moves(grid, not red_mover):
            entry["win"] = True
        elif _is_in_check(grid, not red_mover):
            entry["warning"] = "将军！"
        return True, "", entry

    def _revert(self, entry):
        grid = self.board.grid
        fr, fc = entry["from"]
        tr, tc = entry["to"]
        grid[fr][fc] = entry["piece"]
        grid[tr][tc] = entry["captured"]

    def evaluate_position(self):
        """Minimax (depth 2: own move + opponent reply) evaluation of the best move for the side to move."""
        grid = self.board.grid
        red = self.current == 1
        best_score = None
        best_move = None
        for fr, fc, tr, tc in _legal_moves(grid, red):
            piece = grid[fr][fc]
            captured = grid[tr][tc]
            grid[tr][tc] = piece
            grid[fr][fc] = None
            score = _minimax(grid, not red, 1, red)
            grid[fr][fc] = piece
            grid[tr][tc] = captured
            if best_score is None or score > best_score:
                best_score = score
                best_move = (fr, fc, tr, tc)
        if best_move is None:
            return SituationEvaluation(0.0, "无合法走法", self.move_count)
        fr, fc, tr, tc = best_move
        piece = grid[fr][fc]
        score = best_score / 100.0
        tip = (f"提示: 建议 {PIECE_NAMES[piece]} {_coord(fr, fc)}-{_coord(tr, tc)}，"
               f"局面评分 {score:+.2f}（2步极小极大搜索）")
        return SituationEvaluation(score, tip, self.move_count)

    def _show_tip(self):
        if self.move_count < TIP_MIN_MOVES:
            print(f"提示功能仅在对局进入第{TIP_MIN_MOVES}步之后（最后阶段）开放，当前第{self.move_count}步")
            return
        print(self.evaluate_position().tip_text)

    def render(self):
        sep = self._separator()
        grid = self.board.grid
        print()
        print("    " + sep.join("ABCDEFGHI"))
        for r in range(ROWS):
            cells = [PIECE_NAMES[p] if p else "+" for p in grid[r]]
            print(f"{r:>3} " + sep.join(cells))
            if r == 4:
                print("    ~~~~~~~~~~ 楚 河 ~~~~ 汉 界 ~~~~~~~~~~")
        side = "红方" if self.current == 1 else "黑方"
        print(f"当前回合: {self.current_player.name} ({side})")
