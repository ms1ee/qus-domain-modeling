"""Chinese Chess (Xiangqi) battle module: board, move rule engine and minimax tips."""
import re

from game.base import BaseBattle

ROWS = 10
COLS = 9
RED_SIDE = "red"
BLACK_SIDE = "black"
COL_LETTERS = "abcdefghi"
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
PIECE_NAMES = {
    "K": ("帅", "将"), "A": ("仕", "士"), "E": ("相", "象"), "H": ("马", "马"),
    "R": ("车", "车"), "C": ("炮", "炮"), "P": ("兵", "卒"),
}
# Uppercase = Red, lowercase = Black. Row 0 is Black's back rank, row 9 is Red's back rank.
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
PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
SOLDIER_RIVER_BONUS = 10
MATE_SCORE = 100000
HINT_MIN_MOVES = 10   # hints (minimax tips) are only offered in the late phase of a game
_MOVE_RE = re.compile(r"^([a-iA-I])(\d)\s*-?\s*([a-iA-I])(\d)$")


def side_of(piece):
    return RED_SIDE if piece.isupper() else BLACK_SIDE


def other_side(side):
    return BLACK_SIDE if side == RED_SIDE else RED_SIDE


def _in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(side, row, col):
    if not (3 <= col <= 5):
        return False
    return (7 <= row <= 9) if side == RED_SIDE else (0 <= row <= 2)


def own_half(side, row):
    return row >= 5 if side == RED_SIDE else row <= 4


def crossed_river(side, row):
    return row <= 4 if side == RED_SIDE else row >= 5


def parse_move(text):
    """Parse 'b2e2' (from column+row, to column+row) into (fr, fc, tr, tc)."""
    if not isinstance(text, str):
        return None
    match = _MOVE_RE.match(text.strip())
    if not match:
        return None
    fc = COL_LETTERS.index(match.group(1).lower())
    fr = int(match.group(2))
    tc = COL_LETTERS.index(match.group(3).lower())
    tr = int(match.group(4))
    if fr >= ROWS or tr >= ROWS:
        return None
    return fr, fc, tr, tc


def format_move(fr, fc, tr, tc):
    return f"{COL_LETTERS[fc]}{fr}{COL_LETTERS[tc]}{tr}"


class XiangqiBoard:
    def __init__(self):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        for r, line in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COL_LETTERS)]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None:
                    cells.append("+")
                else:
                    names = PIECE_NAMES[piece.upper()]
                    cells.append(names[0] if piece.isupper() else names[1])
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("   ~~~~~~~ 楚 河 ~~~~~ 汉 界 ~~~~~~~")
            elif style == "expanded" and r < ROWS - 1:
                lines.append("")
        return "\n".join(lines)


class MinimaxEvaluator:
    """Minimax with material evaluation; used only for tips, never for AI play."""

    def __init__(self, search_depth=2):
        self.search_depth = search_depth
        self.evaluation_score = 0.0
        self.suggested_move = None

    def evaluate_position(self, game, root):
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = game.board.grid[r][c]
                if piece is None:
                    continue
                side = side_of(piece)
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P" and crossed_river(side, r):
                    value += SOLDIER_RIVER_BONUS
                score += value if side == root else -value
        return score

    def _minimax(self, game, depth, root, to_move):
        moves = game.legal_moves(to_move)
        if not moves:
            # no legal move means the side to move loses (checkmate or stalemate)
            return -MATE_SCORE if to_move == root else MATE_SCORE
        if depth <= 0:
            return self.evaluate_position(game, root)
        maximizing = to_move == root
        best = float("-inf") if maximizing else float("inf")
        for mv in moves:
            captured = game.apply_raw(*mv)
            try:
                score = self._minimax(game, depth - 1, root, other_side(to_move))
            finally:
                game.revert_raw(*mv, captured)
            best = max(best, score) if maximizing else min(best, score)
        return best

    def suggest_move(self, game, side=None):
        side = side or game.turn
        best_move = None
        best_score = float("-inf")
        for mv in game.legal_moves(side):
            captured = game.apply_raw(*mv)
            try:
                score = self._minimax(game, self.search_depth - 1, side, other_side(side))
            finally:
                game.revert_raw(*mv, captured)
            if score > best_score:
                best_score = score
                best_move = mv
        self.suggested_move = best_move
        self.evaluation_score = best_score if best_move is not None else 0.0
        return best_move


class XiangqiGame(BaseBattle):
    GAME_TYPE = "xiangqi"
    PROMPT = "请输入走法(如 b2e2)、hint(提示)或指令: "

    def __init__(self, player1, player2, db_manager, config_manager=None, output=print):
        super().__init__(player1, player2, db_manager, config_manager, output)
        self.board = XiangqiBoard()
        self.turn = RED_SIDE
        self.in_check = False
        self.last_move = None          # (fr, fc, tr, tc, captured, side)
        self.evaluator = MinimaxEvaluator(search_depth=2)

    # ----- rule engine -----
    def player_for_side(self, side):
        return self.player1 if side == RED_SIDE else self.player2

    def _find_king(self, side):
        target = "K" if side == RED_SIDE else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.board.grid[r][c] == target:
                    return r, c
        return None

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        if fr == tr:
            lo, hi = sorted((fc, tc))
            return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
        if fc == tc:
            lo, hi = sorted((fr, tr))
            return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)
        return -1

    def _kings_face(self):
        red = self._find_king(RED_SIDE)
        black = self._find_king(BLACK_SIDE)
        if red is None or black is None or red[1] != black[1]:
            return False
        return self._count_between(red[0], red[1], black[0], black[1]) == 0

    def _geometry_ok(self, fr, fc, tr, tc):
        """Movement rule for one piece, ignoring whose turn it is and self-check."""
        if not (_in_bounds(fr, fc) and _in_bounds(tr, tc)) or (fr, fc) == (tr, tc):
            return False
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        target = grid[tr][tc]
        side = side_of(piece)
        if target is not None and side_of(target) == side:
            return False
        dr, dc = tr - fr, tc - fc
        kind = piece.upper()
        if kind == "K":
            return in_palace(side, tr, tc) and abs(dr) + abs(dc) == 1
        if kind == "A":
            return in_palace(side, tr, tc) and abs(dr) == 1 and abs(dc) == 1
        if kind == "E":
            if abs(dr) != 2 or abs(dc) != 2 or not own_half(side, tr):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if sorted((abs(dr), abs(dc))) != [1, 2]:
                return False
            if abs(dr) == 2:
                leg_r, leg_c = fr + dr // 2, fc
            else:
                leg_r, leg_c = fr, fc + dc // 2
            return grid[leg_r][leg_c] is None
        if kind == "R":
            if dr != 0 and dc != 0:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(fr, fc, tr, tc)
            return between == 0 if target is None else between == 1
        if kind == "P":
            forward = -1 if side == RED_SIDE else 1
            if dr == forward and dc == 0:
                return True
            if dr == 0 and abs(dc) == 1:
                return crossed_river(side, fr)
            return False
        return False

    def _is_square_attacked(self, row, col, by_side):
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and side_of(piece) == by_side \
                        and self._geometry_ok(r, c, row, col):
                    return True
        return False

    def _in_check(self, side):
        king = self._find_king(side)
        if king is None:
            return True
        if self._is_square_attacked(king[0], king[1], other_side(side)):
            return True
        return self._kings_face()

    def apply_raw(self, fr, fc, tr, tc):
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def revert_raw(self, fr, fc, tr, tc, captured):
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured

    def _is_legal_for(self, fr, fc, tr, tc, side):
        captured = self.apply_raw(fr, fc, tr, tc)
        try:
            safe = not self._in_check(side)
        finally:
            self.revert_raw(fr, fc, tr, tc, captured)
        return safe

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (_in_bounds(from_row, from_col) and _in_bounds(to_row, to_col)):
            return False
        piece = self.board.grid[from_row][from_col]
        if piece is None or side_of(piece) != self.turn:
            return False
        if not self._geometry_ok(from_row, from_col, to_row, to_col):
            return False
        return self._is_legal_for(from_row, from_col, to_row, to_col, self.turn)

    def _iter_legal_moves(self, side):
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or side_of(piece) != side:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._geometry_ok(fr, fc, tr, tc) \
                                and self._is_legal_for(fr, fc, tr, tc, side):
                            yield (fr, fc, tr, tc)

    def legal_moves(self, side=None):
        return list(self._iter_legal_moves(side or self.turn))

    def has_legal_move(self, side):
        return next(self._iter_legal_moves(side), None) is not None

    def make_move(self, fr, fc, tr, tc):
        """Returns 'ok', 'check', 'win', 'invalid' or 'over'."""
        if self.status != "in_progress":
            return "over"
        if not self._is_valid_move(fr, fc, tr, tc):
            return "invalid"
        mover = self.turn
        captured = self.apply_raw(fr, fc, tr, tc)
        notation = format_move(fr, fc, tr, tc)
        self.last_move = (fr, fc, tr, tc, captured, mover)
        self.turn = other_side(mover)
        self._record_move(notation)
        self.log_operation("move", f"{mover}:{notation}")
        self.in_check = self._in_check(self.turn)
        if captured is not None and captured.upper() == "K":
            self.end_reason = "吃将"
            self.finish_game(self.player_for_side(mover))
            return "win"
        if not self.has_legal_move(self.turn):
            self.end_reason = "将死" if self.in_check else "困毙（无子可动）"
            self.finish_game(self.player_for_side(mover))
            return "win"
        return "check" if self.in_check else "ok"

    def forfeit(self):
        if self.status != "in_progress":
            return False
        loser = self.turn
        self.log_operation("forfeit", loser)
        self.end_reason = "认输"
        self.finish_game(self.player_for_side(other_side(loser)), forfeited=True)
        return True

    def _apply_notation(self, notation):
        move = parse_move(notation)
        if move is None or not self._is_valid_move(*move):
            return False
        mover = self.turn
        captured = self.apply_raw(*move)
        self.last_move = (*move, captured, mover)
        self.turn = other_side(mover)
        self.in_check = self._in_check(self.turn)
        return True

    def show_hint(self):
        if len(self.moves) < HINT_MIN_MOVES:
            self.output(f"提示功能在对局后期（至少{HINT_MIN_MOVES}手后）开放。")
            return None
        move = self.evaluator.suggest_move(self, self.turn)
        if move is None:
            self.output("当前无可用走法。")
        else:
            self.output(f"提示走法: {format_move(*move)} (评估分 {self.evaluator.evaluation_score:+.0f})")
        return move

    # ----- interaction -----
    def render_board(self):
        return self.board.render(self.display_style)

    def status_line(self):
        side_name = "红方" if self.turn == RED_SIDE else "黑方"
        player = self.player_for_side(self.turn)
        text = f"第{len(self.moves) + 1}手 | 当前行棋: {player.name} ({side_name})"
        if self.in_check:
            text += " 【将军】"
        return text

    def help_text(self):
        return ("指令: 走法(如 b2e2 表示 b2->e2) | hint/提示 获取提示(后期) | "
                "forfeit/认输 | exit/退出 保存并返回大厅 | help/帮助")

    def handle_command(self, lower, raw):
        if lower in ("forfeit", "认输"):
            if self.forfeit():
                self.output("已认输。")
            return "continue"
        if lower in ("hint", "提示"):
            self.show_hint()
            return "continue"
        if lower in ("undo", "悔棋"):
            self.output("象棋暂不支持悔棋。")
            return "continue"
        move = parse_move(raw)
        if move is None:
            self.output("走法格式错误，请输入如 b2e2（起点列行 + 终点列行）。")
            return "continue"
        result = self.make_move(*move)
        if result == "invalid":
            self.output("非法走法：请检查棋子归属、走子规则，或是否使己方被将军/王帅照面。")
        elif result == "check":
            self.output("将军！")
        return "continue"
