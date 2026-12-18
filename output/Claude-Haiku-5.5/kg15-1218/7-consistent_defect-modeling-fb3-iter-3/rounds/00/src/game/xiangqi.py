"""Chinese chess (xiangqi) battle module: board, move rules, special rules and minimax tips."""
import re

from game.base import BaseGame
from utils.config import DISPLAY_SEPARATORS

ROWS = 10
COLS = 9
RED = "R"
BLACK = "B"
RIVER_AFTER_ROW = 4          # rows 0-4 belong to Black's half, rows 5-9 to Red's half
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
MATE_SCORE = 100000
INF = float("inf")
VALID_PIECES = frozenset("KAEHRCPkaehrcp")
_MOVE_RE = re.compile(r"^([a-iA-I])(\d)\s*-?\s*([a-iA-I])(\d)$")

# Row 0 = Black's back rank, row 9 = Red's back rank. Uppercase = Red, lowercase = Black.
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

HELP_TEXT = (
    "走法格式：起点列字母a-i + 行号0-9 - 终点列字母 + 行号，例如 e3-e4。\n"
    "大写字母为红方，小写字母为黑方。K帅/将 A仕/士 E相/象 H马 R车 C炮 P兵/卒\n"
    "命令：t=提示(仅残局阶段)  f=认输  s=保存并退出  h=帮助"
)


# ---------------- board ----------------
class XiangqiBoard:
    def __init__(self, layout=INITIAL_LAYOUT):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if layout:
            for r, line in enumerate(layout):
                for c, ch in enumerate(line):
                    if ch != ".":
                        self.grid[r][c] = ch

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece code; None clears the cell."""
        if piece is not None and piece not in VALID_PIECES:
            raise ValueError(f"unknown xiangqi piece: {piece!r}")
        self.grid[row][col] = piece

    def render(self, style="standard"):
        separator = DISPLAY_SEPARATORS.get(style, " ")
        letters = separator.join(chr(97 + c) for c in range(COLS))
        lines = ["   " + letters]
        for r in range(ROWS):
            cells = separator.join(self.grid[r][c] or "+" for c in range(COLS))
            lines.append(f"{r:>2} " + cells)
            if r == RIVER_AFTER_ROW:
                lines.append("   ~~~~~~~ 楚河    汉界 ~~~~~~~")
        return "\n".join(lines)


# ---------------- rule engine (grid level) ----------------
def is_red(piece):
    return piece.isupper()


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, red):
    if not 3 <= col <= 5:
        return False
    return 7 <= row <= 9 if red else 0 <= row <= 2


def pieces_between(grid, fr, fc, tr, tc):
    """Count pieces strictly between two squares on the same rank or file."""
    count = 0
    if fr == tr:
        lo, hi = sorted((fc, tc))
        for c in range(lo + 1, hi):
            if grid[fr][c] is not None:
                count += 1
    elif fc == tc:
        lo, hi = sorted((fr, tr))
        for r in range(lo + 1, hi):
            if grid[r][fc] is not None:
                count += 1
    return count


def pattern_ok(grid, fr, fc, tr, tc):
    """Check the piece movement pattern only (no check/king-facing test)."""
    piece = grid[fr][fc]
    if piece is None or not in_bounds(tr, tc) or (fr, fc) == (tr, tc):
        return False
    target = grid[tr][tc]
    red = is_red(piece)
    if target is not None and is_red(target) == red:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()

    if kind == "K":                       # general: one step inside the palace
        return in_palace(tr, tc, red) and adr + adc == 1
    if kind == "A":                       # advisor: one diagonal step inside the palace
        return in_palace(tr, tc, red) and adr == 1 and adc == 1
    if kind == "E":                       # elephant: two diagonal steps, eye not blocked
        if adr != 2 or adc != 2:
            return False
        if (red and tr < RIVER_AFTER_ROW + 1) or (not red and tr > RIVER_AFTER_ROW):
            return False                  # may not cross the river
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":                       # horse: L-shape, leg not blocked
        if adr == 2 and adc == 1:
            leg = (fr + dr // 2, fc)
        elif adr == 1 and adc == 2:
            leg = (fr, fc + dc // 2)
        else:
            return False
        return grid[leg[0]][leg[1]] is None
    if kind == "R":                       # chariot: straight line, no pieces between
        if dr and dc:
            return False
        return pieces_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":                       # cannon: moves like chariot, captures over one screen
        if dr and dc:
            return False
        between = pieces_between(grid, fr, fc, tr, tc)
        return between == 0 if target is None else between == 1
    if kind == "P":                       # soldier: forward; sideways after crossing river
        if adr + adc != 1:
            return False
        forward = -1 if red else 1
        crossed = fr <= RIVER_AFTER_ROW if red else fr > RIVER_AFTER_ROW
        if dr == forward and dc == 0:
            return True
        return dr == 0 and crossed
    return False


def find_king(grid, red):
    target = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def kings_face(grid):
    """True when the two generals face each other on an open file."""
    red_king = find_king(grid, True)
    black_king = find_king(grid, False)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    lo, hi = sorted((red_king[0], black_king[0]))
    return all(grid[r][col] is None for r in range(lo + 1, hi))


def is_attacked(grid, row, col, by_red):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and is_red(piece) == by_red and pattern_ok(grid, r, c, row, col):
                return True
    return False


def in_check(grid, red):
    king = find_king(grid, red)
    if king is None:
        return True
    return is_attacked(grid, king[0], king[1], not red)


def apply_move(grid, fr, fc, tr, tc):
    captured = grid[tr][tc]
    grid[tr][tc] = grid[fr][fc]
    grid[fr][fc] = None
    return captured


def undo_move(grid, fr, fc, tr, tc, captured):
    grid[fr][fc] = grid[tr][tc]
    grid[tr][tc] = captured


def is_legal_move(grid, fr, fc, tr, tc, red):
    """Full legality: pattern, own piece, no self-check, no flying generals."""
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    piece = grid[fr][fc]
    if piece is None or is_red(piece) != red:
        return False
    if not pattern_ok(grid, fr, fc, tr, tc):
        return False
    captured = apply_move(grid, fr, fc, tr, tc)
    legal = not kings_face(grid) and not in_check(grid, red)
    undo_move(grid, fr, fc, tr, tc, captured)
    return legal


def legal_moves(grid, red):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or is_red(piece) != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_legal_move(grid, fr, fc, tr, tc, red):
                        moves.append((fr, fc, tr, tc))
    return moves


# ---------------- evaluation and minimax ----------------
def evaluate(grid, root_red):
    """Material evaluation from the root side's perspective."""
    score = 0
    for row in grid:
        for piece in row:
            if piece is not None:
                value = PIECE_VALUES[piece.upper()]
                score += value if is_red(piece) else -value
    return score if root_red else -score


def minimax(grid, depth, red_turn, root_red, alpha=-INF, beta=INF):
    """Minimax with alpha-beta pruning. A side with no legal moves is checkmated/stalemated."""
    moves = legal_moves(grid, red_turn)
    if not moves:
        return -MATE_SCORE if red_turn == root_red else MATE_SCORE
    if depth <= 0:
        return evaluate(grid, root_red)
    maximizing = red_turn == root_red
    best = -INF if maximizing else INF
    for fr, fc, tr, tc in moves:
        captured = apply_move(grid, fr, fc, tr, tc)
        score = minimax(grid, depth - 1, not red_turn, root_red, alpha, beta)
        undo_move(grid, fr, fc, tr, tc, captured)
        if maximizing:
            best = max(best, score)
            alpha = max(alpha, best)
        else:
            best = min(best, score)
            beta = min(beta, best)
        if beta <= alpha:
            break
    return best


# ---------------- battle module ----------------
class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    TIP_PIECE_LIMIT = 10      # tips (minimax) are only offered in the endgame phase
    TIP_SEARCH_DEPTH = 2      # plies searched for a tip (own move + opponent reply)

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard(INITIAL_LAYOUT)
        self.moves = []

    # ---------------- turn helpers ----------------
    def move_count(self):
        return len(self.moves)

    def current_color(self):
        return RED if len(self.moves) % 2 == 0 else BLACK

    def current_player(self):
        return self.player1 if self.current_color() == RED else self.player2

    # ---------------- validity and moves ----------------
    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col,
                             self.current_color() == RED)

    def _parse_move(self, text):
        match = _MOVE_RE.match(text.strip())
        if not match:
            return None
        fc = ord(match.group(1).lower()) - 97
        fr = int(match.group(2))
        tc = ord(match.group(3).lower()) - 97
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def make_move(self, from_row, from_col, to_row, to_col):
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        piece = self.board.get_piece(from_row, from_col)
        captured = apply_move(self.board.grid, from_row, from_col, to_row, to_col)
        self.moves.append({"from": (from_row, from_col), "to": (to_row, to_col),
                           "piece": piece, "captured": captured})
        return True

    def _after_move(self, mover):
        """If the side now to move has no legal moves, the mover wins."""
        next_red = self.current_color() == RED
        if not legal_moves(self.board.grid, next_red):
            self.finish(mover)
            return True
        return False

    def _piece_count(self):
        return sum(1 for row in self.board.grid for cell in row if cell is not None)

    def is_tip_phase(self):
        return self._piece_count() <= self.TIP_PIECE_LIMIT

    def get_tip(self):
        """Minimax suggestion for the side to move. Returns ((fr, fc, tr, tc), score) or None."""
        if not self.is_tip_phase():
            return None
        grid = self.board.grid
        red = self.current_color() == RED
        best = None
        best_score = -INF
        for fr, fc, tr, tc in legal_moves(grid, red):
            captured = apply_move(grid, fr, fc, tr, tc)
            score = minimax(grid, self.TIP_SEARCH_DEPTH - 1, not red, red)
            undo_move(grid, fr, fc, tr, tc, captured)
            if score > best_score:
                best_score = score
                best = (fr, fc, tr, tc)
        if best is None:
            return None
        return best, best_score

    @staticmethod
    def _token(fr, fc, tr, tc):
        return f"{chr(97 + fc)}{fr}-{chr(97 + tc)}{tr}"

    # ---------------- persistence hooks ----------------
    def move_tokens(self):
        return [self._token(*m["from"], *m["to"]) for m in self.moves]

    def _serialize_moves(self):
        return [[m["from"][0], m["from"][1], m["to"][0], m["to"][1]] for m in self.moves]

    def _restore_state(self, state):
        self.board = XiangqiBoard(INITIAL_LAYOUT)
        self.moves = []
        for fr, fc, tr, tc in state.get("moves", []):
            piece = self.board.get_piece(fr, fc)
            captured = apply_move(self.board.grid, fr, fc, tr, tc)
            self.moves.append({"from": (fr, fc), "to": (tr, tc),
                               "piece": piece, "captured": captured})

    def render_board(self, style):
        return self.board.render(style)

    # ---------------- interactive loop ----------------
    def _show_tip(self):
        if not self.is_tip_phase():
            print(f"提示仅在残局阶段开放（场上棋子不超过 {self.TIP_PIECE_LIMIT} 枚）。")
            return
        result = self.get_tip()
        if result is None:
            print("暂无可用提示。")
            return
        (fr, fc, tr, tc), score = result
        print(f"提示走法: {self._token(fr, fc, tr, tc)}（评估分数 {score:+.0f}）")

    def play(self):
        if self.game_id is None:
            self.start()
        if self.finished:
            return "finished"
        print(HELP_TEXT)
        while True:
            self.show_board()
            mover = self.current_player()
            side = "红方" if self.current_color() == RED else "黑方"
            raw = input(f"[{mover.name}] {side}走棋: ").strip()
            if not raw:
                continue
            command = raw.lower()
            if command == "h":
                print(HELP_TEXT)
                continue
            if command == "s":
                self.suspend()
                print("对局已保存，可通过『继续对局』恢复。")
                return "suspended"
            if command == "f":
                self.forfeit()
                print(f"{mover.name} 认输。")
                return "finished"
            if command == "t":
                self._show_tip()
                continue
            parsed = self._parse_move(raw)
            if parsed is None:
                print("走法格式错误，请使用如 e3-e4 的格式（列 a-i，行 0-9）。")
                continue
            fr, fc, tr, tc = parsed
            if not self._is_valid_move(fr, fc, tr, tc):
                print("走法不合法：请检查棋子走法、路径阻挡，或是否送将、王面对面。")
                continue
            self.make_move(fr, fc, tr, tc)
            self.log_operation("MOVE", f"{mover.name} 走 {self._token(fr, fc, tr, tc)}")
            if self._after_move(mover):
                self.show_board()
                print(f"{mover.name} 获胜！（对方无合法走法）")
                return "finished"
            if in_check(self.board.grid, self.current_color() == RED):
                print("将军！")
            self._cache_if_needed()
