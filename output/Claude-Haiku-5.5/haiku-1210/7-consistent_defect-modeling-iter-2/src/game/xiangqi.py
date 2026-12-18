"""Chinese Chess (Xiangqi) battle module on a 9x10 board."""
import re

from game.base import BattleBase
from game.evaluator import SituationEvaluator

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COLUMN_LABELS = "ABCDEFGHI"
BACK_RANK = "RHEAKAEHR"
POSITION_RE = re.compile(r"^\s*([A-Ia-i])\s*(\d)\s*$")
MOVE_RE = re.compile(r"^\s*([A-Ia-i]\d)\s*[-> ]?\s*([A-Ia-i]\d)\s*$")
PIECE_NAMES = {
    "K": ("帅", "将"), "A": ("仕", "士"), "E": ("相", "象"), "H": ("马", "马"),
    "R": ("车", "车"), "C": ("炮", "炮"), "P": ("兵", "卒"),
}
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}

XIANGQI_HELP = (
    "指令：走法格式如 B2 E2（起点 空格 终点；列 A-I，行 0-9，0 为黑方底线，9 为红方底线）\n"
    "      u=悔棋(仅上一步)  t=提示  f=认输  q=保存并返回  h=帮助"
)


def piece_side(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def piece_char(piece):
    names = PIECE_NAMES[piece.upper()]
    return names[0] if piece.isupper() else names[1]


class XiangqiBoard:
    """10x9 grid. grid[0] is Black's back rank, grid[9] is Red's back rank."""

    def __init__(self, setup=True):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        for col in range(COLS):
            self.grid[0][col] = BACK_RANK[col].lower()
            self.grid[9][col] = BACK_RANK[col]
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError("position out of board")
        self.grid[row][col] = piece

    def find_king(self, side):
        code = "K" if side == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == code:
                    return r, c
        return None

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        lines = ["    " + sep.join(COLUMN_LABELS)]
        for r in range(ROWS):
            if r == 5:
                lines.append("    ~~~~~ 楚 河      汉 界 ~~~~~")
            cells = sep.join(piece_char(p) if p else "+" for p in self.grid[r])
            lines.append(f"{r:>3} {cells}")
        return "\n".join(lines)


class XiangqiGame(BattleBase):
    GAME_TYPE = "xiangqi"
    FIRST_SIDE = RED
    SECOND_SIDE = BLACK
    HELP_TEXT = XIANGQI_HELP

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.evaluator = SituationEvaluator(search_depth=2, tip_window_moves=10)

    def side_name(self, side):
        return "红方" if side == RED else "黑方"

    def render_board(self, style="standard"):
        return self.board.render(style)

    # ----- coordinates ---------------------------------------------------
    def _parse_position(self, text):
        m = POSITION_RE.match(text or "")
        if not m:
            return None
        col = COLUMN_LABELS.index(m.group(1).upper())
        row = int(m.group(2))
        return row, col

    def _parse_move(self, text):
        m = MOVE_RE.match(text or "")
        if not m:
            return None
        start = self._parse_position(m.group(1))
        end = self._parse_position(m.group(2))
        if start is None or end is None:
            return None
        return start[0], start[1], end[0], end[1]

    @staticmethod
    def _token(fr, fc, tr, tc):
        return f"{COLUMN_LABELS[fc]}{fr}-{COLUMN_LABELS[tc]}{tr}"

    # ----- geometry helpers ---------------------------------------------
    @staticmethod
    def _in_palace(side, row, col):
        if col < 3 or col > 5:
            return False
        if side == RED:
            return 7 <= row <= 9
        return 0 <= row <= 2

    @staticmethod
    def _on_enemy_side(side, row):
        """True when row lies on the opponent's half of the board (across the river)."""
        if side == RED:
            return row <= 4
        return row >= 5

    def _count_between(self, fr, fc, tr, tc):
        sr = (tr > fr) - (tr < fr)
        sc = (tc > fc) - (tc < fc)
        r, c = fr + sr, fc + sc
        n = 0
        grid = self.board.grid
        while (r, c) != (tr, tc):
            if grid[r][c] is not None:
                n += 1
            r += sr
            c += sc
        return n

    # ----- movement rules ------------------------------------------------
    def _pattern_ok(self, fr, fc, tr, tc):
        """Geometric movement rule for the piece at (fr, fc); ignores self-check."""
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None or (fr, fc) == (tr, tc):
            return False
        side = piece_side(piece)
        kind = piece.upper()
        target = grid[tr][tc]
        if target is not None and piece_side(target) == side:
            return False
        dr = tr - fr
        dc = tc - fc
        adr, adc = abs(dr), abs(dc)

        if kind == "K":
            return self._in_palace(side, tr, tc) and adr + adc == 1
        if kind == "A":
            return self._in_palace(side, tr, tc) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if self._on_enemy_side(side, tr) is True or (
                (side == RED and tr < 5) or (side == BLACK and tr > 4)
            ):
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
            if fr != tr and fc != tc:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if fr != tr and fc != tc:
                return False
            n = self._count_between(fr, fc, tr, tc)
            return n == 0 if target is None else n == 1
        if kind == "P":
            forward = -1 if side == RED else 1
            if dr == forward and dc == 0:
                return True
            if dr == 0 and adc == 1 and self._on_enemy_side(side, fr):
                return True
            return False
        return False

    def kings_face(self):
        red = self.board.find_king(RED)
        black = self.board.find_king(BLACK)
        if red is None or black is None or red[1] != black[1]:
            return False
        return self._count_between(red[0], red[1], black[0], black[1]) == 0

    def is_in_check(self, side):
        king = self.board.find_king(side)
        if king is None:
            return True
        if self.kings_face():
            return True
        enemy = BLACK if side == RED else RED
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                p = grid[r][c]
                if p is not None and piece_side(p) == enemy:
                    if self._pattern_ok(r, c, king[0], king[1]):
                        return True
        return False

    def apply_raw(self, move):
        fr, fc, tr, tc = move
        grid = self.board.grid
        moved = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = moved
        grid[fr][fc] = None
        return moved, captured

    def undo_raw(self, move, moved, captured):
        fr, fc, tr, tc = move
        grid = self.board.grid
        grid[fr][fc] = moved
        grid[tr][tc] = captured

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        for r, c in ((from_row, from_col), (to_row, to_col)):
            if not self.board.in_bounds(r, c):
                return False
        piece = self.board.get_piece(from_row, from_col)
        if piece is None:
            return False
        if not self._pattern_ok(from_row, from_col, to_row, to_col):
            return False
        side = piece_side(piece)
        move = (from_row, from_col, to_row, to_col)
        moved, captured = self.apply_raw(move)
        legal = not self.is_in_check(side)
        self.undo_raw(move, moved, captured)
        return legal

    def legal_moves(self, side):
        moves = []
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                p = grid[fr][fc]
                if p is None or piece_side(p) != side:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def has_legal_move(self, side):
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                p = grid[fr][fc]
                if p is None or piece_side(p) != side:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            return True
        return False

    # ----- actions -------------------------------------------------------
    def make_move(self, text):
        if self.finished:
            return False, "对局已结束，无法继续走棋"
        parsed = self._parse_move(text)
        if parsed is None:
            return False, "走法格式错误！请输入如 B2 E2 的格式（起点 空格 终点）"
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            return False, "起点没有棋子"
        side = piece_side(piece)
        if side != self.current_side:
            return False, "这不是你的棋子"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "该走法不合规则（棋子走法受阻或会导致己方被将军）"
        move = (fr, fc, tr, tc)
        moved, captured = self.apply_raw(move)
        token = self._token(fr, fc, tr, tc)
        self.history.append({"token": token, "side": side, "from": (fr, fc),
                             "to": (tr, tc), "piece": moved, "captured": captured})
        self.current_side = self.opposite_side(side)
        self._after_move()
        msg = f"{self.side_name(side)} {piece_char(moved)} {token}"
        if not self.has_legal_move(self.current_side):
            self._finish(self.side_players[side])
            return True, msg + "，对方无子可动，获胜！"
        if self.is_in_check(self.current_side):
            msg += " 将军！"
        return True, msg

    def _revert(self, entry):
        fr, fc = entry["from"]
        tr, tc = entry["to"]
        self.undo_raw((fr, fc, tr, tc), entry["piece"], entry["captured"])

    def tip(self):
        if self.finished:
            return False, "对局已结束"
        move, score = self.evaluator.best_move(self, self.current_side)
        if move is None:
            return False, "当前无合法走法"
        fr, fc, tr, tc = move
        token = self._token(fr, fc, tr, tc)
        return True, (f"提示：建议走 {token}（深度 {self.evaluator.search_depth} 极小化极大搜索，"
                      f"局面评分 {score:+.1f}，红方视角）")
