"""Chinese chess (xiangqi) battle module on a 9x10 board.

Coordinates: columns a-i (left to right), rows 0-9 (row 0 is Black's back rank,
row 9 is Red's back rank). A move is written as 'b9-c7' (or 'b9c7').
Stalemate (no legal move available) counts as a loss for the side to move.
"""

import re

from game.base import BaseGame, get_board_style, cell_separator

ROWS, COLS = 10, 9
PIECE_NAMES = {
    "K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵",
    "k": "將", "a": "士", "e": "象", "h": "馬", "r": "車", "c": "砲", "p": "卒",
}
PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
EMPTY_CELL = "＋"
INF = 10 ** 6
_MOVE_RE = re.compile(r"\s*([a-iA-I])\s*([0-9])\s*-?\s*([a-iA-I])\s*([0-9])\s*")


# ----------------------------------------------------------------- geometry
def _in_board(r, c):
    return 0 <= r < ROWS and 0 <= c < COLS


def _in_palace(r, c, red):
    if not (3 <= c <= 5):
        return False
    return 7 <= r <= 9 if red else 0 <= r <= 2


def _crossed_river(r, red):
    return r <= 4 if red else r >= 5


def _count_between(grid, fr, fc, tr, tc):
    if fr == tr:
        lo, hi = sorted((fc, tc))
        return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
    lo, hi = sorted((fr, tr))
    return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)


def piece_move_ok(grid, fr, fc, tr, tc):
    """Movement rule of a single piece (blocking and capture rules, no check test)."""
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
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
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
        if dr == forward and dc == 0:
            return True
        if dr == 0 and adc == 1:
            return _crossed_river(fr, red)
        return False
    return False


def apply_move_copy(grid, fr, fc, tr, tc):
    new = [row[:] for row in grid]
    new[tr][tc] = new[fr][fc]
    new[fr][fc] = None
    return new


def find_king(grid, red):
    symbol = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == symbol:
                return r, c
    return None


def kings_face(grid):
    rk = find_king(grid, True)
    bk = find_king(grid, False)
    if rk is None or bk is None or rk[1] != bk[1]:
        return False
    col = rk[1]
    lo, hi = sorted((rk[0], bk[0]))
    return all(grid[r][col] is None for r in range(lo + 1, hi))


def is_in_check(grid, red):
    king = find_king(grid, red)
    if king is None:
        return False
    kr, kc = king
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or piece.isupper() == red:
                continue
            if piece_move_ok(grid, r, c, kr, kc):
                return True
    return kings_face(grid)


def legal_moves(grid, red):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece.isupper() != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if piece_move_ok(grid, fr, fc, tr, tc):
                        new = apply_move_copy(grid, fr, fc, tr, tc)
                        if not is_in_check(new, red):
                            moves.append((fr, fc, tr, tc))
    return moves


def evaluate(grid):
    """Material evaluation from Red's perspective (positive favours Red)."""
    score = 0
    red_king = black_king = False
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            red = piece.isupper()
            kind = piece.upper()
            if kind == "K":
                if red:
                    red_king = True
                else:
                    black_king = True
                continue
            value = PIECE_VALUES[kind]
            if kind == "P" and _crossed_river(r, red):
                value += 10
            score += value if red else -value
    if not red_king:
        return -INF
    if not black_king:
        return INF
    return score


def _minimax(grid, red_turn, depth):
    """Minimax search; Red maximises, Black minimises."""
    if depth == 0:
        return evaluate(grid)
    moves = legal_moves(grid, red_turn)
    if not moves:
        return -INF if red_turn else INF
    if red_turn:
        best = -INF
        for fr, fc, tr, tc in moves:
            best = max(best, _minimax(apply_move_copy(grid, fr, fc, tr, tc), False, depth - 1))
    else:
        best = INF
        for fr, fc, tr, tc in moves:
            best = min(best, _minimax(apply_move_copy(grid, fr, fc, tr, tc), True, depth - 1))
    return best


# -------------------------------------------------------------------- board
class XiangqiBoard:
    def __init__(self, layout=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if layout:
            self.setup_initial()

    def setup_initial(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        back = "RHEAKAEHR"
        for c, p in enumerate(back):
            self.grid[0][c] = p.lower()
            self.grid[9][c] = p
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for c in (0, 2, 4, 6, 8):
            self.grid[3][c] = "p"
            self.grid[6][c] = "P"

    def place_piece(self, row, col, piece):
        if not _in_board(row, col):
            raise ValueError("position out of range")
        if piece is not None and piece not in PIECE_NAMES:
            raise ValueError(f"unknown piece code: {piece!r}")
        self.grid[row][col] = piece

    def get(self, row, col):
        return self.grid[row][col]


# -------------------------------------------------------------------- game
class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.red_to_move = True              # player1 plays Red and moves first
        self._undo_stack = []

    # ----------------------------------------------------- notation
    @staticmethod
    def _notation(fr, fc, tr, tc):
        return f"{chr(97 + fc)}{fr}-{chr(97 + tc)}{tr}"

    @staticmethod
    def _parse_move(text):
        if not isinstance(text, str):
            return None
        match = _MOVE_RE.fullmatch(text)
        if not match:
            return None
        fc = ord(match.group(1).lower()) - 97
        fr = int(match.group(2))
        tc = ord(match.group(3).lower()) - 97
        tr = int(match.group(4))
        return fr, fc, tr, tc

    # ----------------------------------------------------------- rules
    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        grid = self.board.grid
        if not piece_move_ok(grid, from_row, from_col, to_row, to_col):
            return False
        piece = grid[from_row][from_col]
        new = apply_move_copy(grid, from_row, from_col, to_row, to_col)
        return not is_in_check(new, piece.isupper())

    def _side_to_move_index(self):
        return 0 if self.red_to_move else 1

    def is_in_check(self):
        return is_in_check(self.board.grid, self.red_to_move)

    # ----------------------------------------------------------- moves
    def _try_move(self, text):
        if self.finished:
            return None, "对局已结束。"
        parsed = self._parse_move(text)
        if parsed is None:
            return None, "走法格式错误，请输入如 b9-c7 或 b9c7（列a-i，行0-9）。"
        fr, fc, tr, tc = parsed
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return None, "起点没有棋子。"
        mover_red = piece.isupper()
        if mover_red != self.red_to_move:
            return None, f"现在轮到{'红方' if self.red_to_move else '黑方'}走棋。"
        if not piece_move_ok(grid, fr, fc, tr, tc):
            return None, "该棋子不能这样移动。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return None, "此走法会使己方将帅陷入被将军状态，不合法。"

        captured = grid[tr][tc]
        score_before = evaluate(grid)
        grid[tr][tc] = piece
        grid[fr][fc] = None
        score_after = evaluate(grid)
        notation = self._notation(fr, fc, tr, tc)
        self._undo_stack.append({
            "from": (fr, fc), "to": (tr, tc), "moved": piece, "captured": captured,
            "score_before": score_before, "score_after": score_after,
            "notation": notation,
        })
        self.red_to_move = not self.red_to_move
        winner = 0 if mover_red else 1
        side = "红方" if mover_red else "黑方"
        message = f"{side} {PIECE_NAMES[piece]} {notation}"
        if captured:
            message += f"，吃掉{PIECE_NAMES[captured]}"

        if captured and captured.upper() == "K":
            self.finished = True
            self.winner_index = winner
            self.result = "king_captured"
            message += "，擒获对方将帅，获胜！"
        elif not legal_moves(grid, self.red_to_move):
            checked = is_in_check(grid, self.red_to_move)
            self.finished = True
            self.winner_index = winner
            if checked:
                self.result = "checkmate"
                message += "，将死对方，获胜！"
            else:
                self.result = "stalemate"
                message += "，对方无子可动（困毙），获胜！"
        elif is_in_check(grid, self.red_to_move):
            message += "，将军！"
        return notation, message

    def _undo_internal(self):
        entry = self._undo_stack.pop()
        fr, fc = entry["from"]
        tr, tc = entry["to"]
        grid = self.board.grid
        grid[fr][fc] = entry["moved"]
        grid[tr][tc] = entry["captured"]
        self.red_to_move = entry["moved"].isupper()

    # -------------------------------------------------------- rendering
    def _render(self):
        style = get_board_style(self.config)
        sep = cell_separator(style)
        lines = [f"红方(大写): {self.player1.name}    黑方(小写): {self.player2.name}"]
        lines.append("  " + sep.join(f"{chr(97 + c)} " for c in range(COLS)))
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.board.grid[r][c]
                cells.append(PIECE_NAMES[piece] if piece else EMPTY_CELL)
            lines.append(f"{r} " + sep.join(cells))
            if r == 4:
                width = COLS * 2 + (COLS - 1) * len(sep)
                lines.append("  " + "楚河" + " " * max(width - 8, 0) + "漢界")
        return "\n".join(lines)

    def _status_line(self):
        side = "红方" if self.red_to_move else "黑方"
        name = self.players[self._side_to_move_index()].name
        text = f"当前回合：{side}（{name}）"
        if self.is_in_check():
            text += "  【被将军】"
        return text

    # ------------------------------------------------------------- tips
    def _best_move(self):
        grid = self.board.grid
        red = self.red_to_move
        moves = legal_moves(grid, red)
        best = None
        best_score = None
        for mv in moves:
            score = _minimax(apply_move_copy(grid, *mv), not red, 1)
            if best_score is None or (red and score > best_score) or (not red and score < best_score):
                best, best_score = mv, score
        return best

    def get_tip(self):
        if self.finished:
            return "对局已结束。"
        lines = []
        recent = self._undo_stack[-10:]
        if recent:
            lines.append("最近走法点评（最多10步）：")
            start = len(self._undo_stack) - len(recent)
            for offset, entry in enumerate(recent, start=1):
                step_no = start + offset
                moved_red = entry["moved"].isupper()
                sign = 1 if moved_red else -1
                delta = (entry["score_after"] - entry["score_before"]) * sign
                if delta >= 20:
                    comment = "走法有利"
                elif delta <= -20:
                    comment = "走法不利"
                else:
                    comment = "走法平稳"
                side = "红方" if moved_red else "黑方"
                lines.append(f"  第{step_no}步 {side} {entry['notation']}: {comment}（评分变化 {delta:+d}）")
        best = self._best_move()
        if best is None:
            lines.append("当前没有合法走法。")
        else:
            side = "红方" if self.red_to_move else "黑方"
            lines.append(f"建议走法（{side}）：{self._notation(*best)}")
        return "\n".join(lines)
