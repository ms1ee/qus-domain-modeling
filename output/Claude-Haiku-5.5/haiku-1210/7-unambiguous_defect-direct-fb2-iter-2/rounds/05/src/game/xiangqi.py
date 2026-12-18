"""Chinese Chess (Xiangqi) battle module: move rules, check rules and minimax tips."""
import re

from game.base import BaseGame

ROWS = 10
COLS = 9
PIECE_NAMES = {
    "K": ("帅", "将"),
    "A": ("仕", "士"),
    "E": ("相", "象"),
    "H": ("马", "马"),
    "R": ("车", "车"),
    "C": ("炮", "炮"),
    "P": ("兵", "卒"),
}
PIECE_VALUES = {"A": 2.0, "E": 2.0, "H": 4.0, "R": 9.0, "C": 4.5, "P": 1.0}
BACK_RANK = "RHEAKAEHR"


def _in_board(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def _in_palace(red, row, col):
    rows = (7, 8, 9) if red else (0, 1, 2)
    return row in rows and 3 <= col <= 5


def _count_between(grid, fr, fc, tr, tc):
    """Count pieces strictly between two squares on the same row or column."""
    count = 0
    if fr == tr:
        step = 1 if tc > fc else -1
        for c in range(fc + step, tc, step):
            if grid[fr][c] is not None:
                count += 1
    elif fc == tc:
        step = 1 if tr > fr else -1
        for r in range(fr + step, tr, step):
            if grid[r][fc] is not None:
                count += 1
    return count


def _pattern_ok(grid, fr, fc, tr, tc):
    """Movement rule of the piece on (fr, fc) toward (tr, tc), ignoring check rules."""
    if not (_in_board(fr, fc) and _in_board(tr, tc)):
        return False
    if (fr, fc) == (tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    red = piece.isupper()
    if target is not None and target.isupper() == red:
        return False
    dr = tr - fr
    dc = tc - fc
    adr = abs(dr)
    adc = abs(dc)
    kind = piece.upper()

    if kind == "K":
        return _in_palace(red, tr, tc) and adr + adc == 1
    if kind == "A":
        return _in_palace(red, tr, tc) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if red and tr < 5:
            return False
        if not red and tr > 4:
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if adr == 2 and adc == 1:
            leg_r, leg_c = fr + dr // 2, fc
        elif adr == 1 and adc == 2:
            leg_r, leg_c = fr, fc + dc // 2
        else:
            return False
        return grid[leg_r][leg_c] is None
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
        return between == 1
    if kind == "P":
        forward = -1 if red else 1
        crossed = fr <= 4 if red else fr >= 5
        if dr == forward and dc == 0:
            return True
        if crossed and dr == 0 and adc == 1:
            return True
        return False
    return False


def _find_king(grid, red):
    code = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == code:
                return (r, c)
    return None


def kings_facing(grid):
    """True when both generals face each other on an open file."""
    red_king = _find_king(grid, True)
    black_king = _find_king(grid, False)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    lo, hi = sorted((red_king[0], black_king[0]))
    for r in range(lo + 1, hi):
        if grid[r][col] is not None:
            return False
    return True


def in_check(grid, red):
    king = _find_king(grid, red)
    if king is None:
        return False
    kr, kc = king
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece.isupper() != red:
                if _pattern_ok(grid, r, c, kr, kc):
                    return True
    return False


def _apply_copy(grid, fr, fc, tr, tc):
    child = [row[:] for row in grid]
    child[tr][tc] = child[fr][fc]
    child[fr][fc] = None
    return child


def is_legal_move(grid, fr, fc, tr, tc):
    """Movement rule plus the rule that one's own general must not be left in check."""
    if not (_in_board(fr, fc) and _in_board(tr, tc)):
        return False
    if not _pattern_ok(grid, fr, fc, tr, tc):
        return False
    red = grid[fr][fc].isupper()
    child = _apply_copy(grid, fr, fc, tr, tc)
    return not in_check(child, red) and not kings_facing(child)


def legal_moves(grid, red):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece.isupper() != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_legal_move(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def has_legal_moves(grid, red):
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece.isupper() != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_legal_move(grid, fr, fc, tr, tc):
                        return True
    return False


def evaluate_position(grid):
    """Material-based evaluation from Red's point of view (positive favours Red)."""
    score = 0.0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            kind = piece.upper()
            value = PIECE_VALUES.get(kind, 0.0)
            if kind == "P":
                if piece.isupper() and r <= 4:
                    value += 0.5
                elif piece.islower() and r >= 5:
                    value += 0.5
            score += value if piece.isupper() else -value
    return score


def minimax(grid, red_to_move, depth):
    """Plain minimax over legal moves; leaves are scored with evaluate_position."""
    if depth == 0:
        return evaluate_position(grid)
    moves = legal_moves(grid, red_to_move)
    if not moves:
        return -1000.0 if red_to_move else 1000.0
    scores = []
    for fr, fc, tr, tc in moves:
        child = _apply_copy(grid, fr, fc, tr, tc)
        scores.append(minimax(child, not red_to_move, depth - 1))
    return max(scores) if red_to_move else min(scores)


class XiangqiBoard:
    """10x9 board. grid[row][col] holds a piece code or None.

    Row 0 is Black's back rank, row 9 is Red's back rank.
    Uppercase codes are Red, lowercase are Black: K/k, A/a, E/e, H/h, R/r, C/c, P/p.
    """

    ROWS = ROWS
    COLS = COLS

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def place_piece(self, row, col, piece):
        if not _in_board(row, col):
            return False
        self.grid[row][col] = piece
        return True

    def get_piece(self, row, col):
        if not _in_board(row, col):
            return None
        return self.grid[row][col]

    def setup_initial_position(self):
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


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    COLUMN_LETTERS = "abcdefghi"
    TIP_MIN_MOVES = 10
    MOVE_PATTERN = re.compile(r"([a-i])([0-9])([a-i])([0-9])")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.board.setup_initial_position()

    def side_name(self):
        return "红方" if self.turn == 0 else "黑方"

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    def _to_text(self, fr, fc, tr, tc):
        return f"{self.COLUMN_LETTERS[fc]}{fr}{self.COLUMN_LETTERS[tc]}{tr}"

    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        normalized = re.sub(r"[\s\-]", "", text).lower()
        match = self.MOVE_PATTERN.fullmatch(normalized)
        if match is None:
            return None
        fc = self.COLUMN_LETTERS.index(match.group(1))
        fr = int(match.group(2))
        tc = self.COLUMN_LETTERS.index(match.group(3))
        tr = int(match.group(4))
        return (fr, fc, tr, tc)

    def _apply_parsed(self, parsed):
        fr, fc, tr, tc = parsed
        grid = self.board.grid
        if not (_in_board(fr, fc) and _in_board(tr, tc)):
            return False, "坐标超出棋盘范围"
        piece = grid[fr][fc]
        if piece is None:
            return False, "起点没有棋子"
        if piece.isupper() != (self.turn == 0):
            return False, "这不是你的棋子"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "走法不合法（违反走子规则或会导致己方被将军）"
        mover = self.current_player
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        text = self._to_text(fr, fc, tr, tc)
        self._record_move(text, (fr, fc, tr, tc, piece, captured))
        message = f"{mover.name} 走子 {text}"
        if captured is not None and captured.upper() == "K":
            self.finish(mover, "吃掉将帅")
            return True, f"{message}，{mover.name} 获胜！"
        side_red = self.turn == 0
        if not has_legal_moves(grid, side_red):
            if in_check(grid, side_red):
                self.finish(mover, "将死")
                return True, f"{message}，将死对方，{mover.name} 获胜！"
            self.finish(mover, "困毙（无子可动）")
            return True, f"{message}，对方无子可动，{mover.name} 获胜！"
        if in_check(grid, side_red):
            message += "，将军！"
        return True, message

    def _revert_move(self, undo_info):
        fr, fc, tr, tc, piece, captured = undo_info
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured

    def get_tip(self):
        """Minimax (2 plies) suggestion. Only offered once the game has reached the tip phase.

        Returns (ok, message). The suggested move is included in the message.
        """
        if self.finished:
            return False, "对局已结束"
        if len(self.history) < self.TIP_MIN_MOVES:
            return False, f"提示功能在对局至少进行{self.TIP_MIN_MOVES}步后开放"
        red = self.turn == 0
        grid = self.board.grid
        best_move = None
        best_score = None
        for fr, fc, tr, tc in legal_moves(grid, red):
            child = _apply_copy(grid, fr, fc, tr, tc)
            score = minimax(child, not red, 1)
            if best_score is None or (red and score > best_score) or (not red and score < best_score):
                best_score = score
                best_move = (fr, fc, tr, tc)
        if best_move is None:
            return False, "当前没有合法走法"
        text = self._to_text(*best_move)
        return True, f"推荐走法 {text}（评估值 {best_score:+.1f}，正值有利于红方）"

    def render(self, style=None):
        style = style or self.config_manager.get_display_style()
        sep = {"compact": "", "standard": " ", "expanded": "  "}.get(style, " ")
        grid = self.board.grid
        lines = ["   " + sep.join(self.COLUMN_LETTERS)]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None:
                    cells.append("+")
                else:
                    names = PIECE_NAMES[piece.upper()]
                    cells.append(names[0] if piece.isupper() else names[1])
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("   ---- 楚河 ---------- 汉界 ----")
        return "\n".join(lines)
