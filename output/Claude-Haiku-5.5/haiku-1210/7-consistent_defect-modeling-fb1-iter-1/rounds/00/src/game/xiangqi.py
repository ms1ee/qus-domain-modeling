"""Chinese chess (xiangqi) battle module: 9x10 board, rule engine and minimax tips."""
import re

from game.base import BaseGame

ROWS = 10
COLS = 9
COLUMN_LETTERS = "abcdefghi"
MATE_SCORE = 100000
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
SPACING = {"compact": " ", "standard": " ", "expanded": "  "}
INITIAL_LAYOUT = [
    "rheakaehr",   # row 0: Black back rank
    ".........",
    ".c.....c.",
    "p.p.p.p.p",
    ".........",   # river: Chu River / Han border between rows 4 and 5
    ".........",
    "P.P.P.P.P",
    ".C.....C.",
    ".........",
    "RHEAKAEHR",   # row 9: Red back rank
]
_MOVE_RE = re.compile(r"([a-i])(\d)([a-i])(\d)")


def initial_grid():
    return [[None if ch == "." else ch for ch in line] for line in INITIAL_LAYOUT]


class XiangqiBoard:
    """10x9 grid. grid[row][col] holds a piece code or None. Uppercase = Red, lowercase = Black."""

    def __init__(self, grid=None):
        self.rows = ROWS
        self.columns = COLS
        self.grid = grid if grid is not None else initial_grid()

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece


# ------------------------------------------------------------- rule engine
def in_board(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, red):
    if not (3 <= col <= 5):
        return False
    return 7 <= row <= 9 if red else 0 <= row <= 2


def _count_between(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two aligned points; -1 if not on one line."""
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
    else:
        return -1
    return count


def _pattern_allows(grid, fr, fc, tr, tc, piece):
    """Check the movement pattern of the given piece (without self-facing kings)."""
    dr = tr - fr
    dc = tc - fc
    adr = abs(dr)
    adc = abs(dc)
    red = piece.isupper()
    kind = piece.upper()
    if kind == "K":
        return adr + adc == 1 and in_palace(tr, tc, red)
    if kind == "A":
        return adr == 1 and adc == 1 and in_palace(tr, tc, red)
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if (red and tr < 5) or ((not red) and tr > 4):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
            return False
        leg = (fr + dr // 2, fc) if adr == 2 else (fr, fc + dc // 2)
        return grid[leg[0]][leg[1]] is None
    if kind == "R":
        if dr != 0 and dc != 0:
            return False
        return _count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if dr != 0 and dc != 0:
            return False
        between = _count_between(grid, fr, fc, tr, tc)
        if grid[tr][tc] is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if red else 1
        if dr == forward and dc == 0:
            return True
        crossed = fr <= 4 if red else fr >= 5
        return crossed and dr == 0 and adc == 1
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
    red_pos = find_king(grid, True)
    black_pos = find_king(grid, False)
    if red_pos is None or black_pos is None:
        return False
    if red_pos[1] != black_pos[1]:
        return False
    return _count_between(grid, red_pos[0], red_pos[1], black_pos[0], black_pos[1]) == 0


def is_valid_move(grid, fr, fc, tr, tc):
    """Full move validity: piece pattern, own-piece capture rule and the flying-general rule."""
    if not (in_board(fr, fc) and in_board(tr, tc)):
        return False
    if fr == tr and fc == tc:
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    if target is not None and target.isupper() == piece.isupper():
        return False
    if not _pattern_allows(grid, fr, fc, tr, tc, piece):
        return False
    grid[tr][tc] = piece
    grid[fr][fc] = None
    try:
        facing = kings_face(grid)
    finally:
        grid[fr][fc] = piece
        grid[tr][tc] = target
    return not facing


def generate_moves(grid, red):
    """All valid moves (fr, fc, tr, tc) for one side."""
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece.isupper() != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_valid_move(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


# ------------------------------------------------------------ evaluation
def evaluate_grid(grid):
    """Material plus soldier river-crossing bonus, from Red's point of view."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            value = PIECE_VALUES[piece.upper()]
            if piece == "P" and r <= 4:
                value += 60
            elif piece == "p" and r >= 5:
                value += 60
            score += value if piece.isupper() else -value
    return score


def _make_move(grid, move):
    fr, fc, tr, tc = move
    captured = grid[tr][tc]
    grid[tr][tc] = grid[fr][fc]
    grid[fr][fc] = None
    return captured


def _undo_move(grid, move, captured):
    fr, fc, tr, tc = move
    grid[fr][fc] = grid[tr][tc]
    grid[tr][tc] = captured


def _search(grid, depth, alpha, beta, red_to_move):
    """Minimax with alpha-beta pruning."""
    if depth == 0:
        return evaluate_grid(grid)
    moves = generate_moves(grid, red_to_move)
    if not moves:
        # Stalemate (no legal move) means the side to move loses.
        return -MATE_SCORE if red_to_move else MATE_SCORE
    if red_to_move:
        best = -MATE_SCORE * 2
        for move in moves:
            captured = _make_move(grid, move)
            if captured == "k":
                value = MATE_SCORE
            else:
                value = _search(grid, depth - 1, alpha, beta, False)
            _undo_move(grid, move, captured)
            if value > best:
                best = value
            alpha = max(alpha, best)
            if alpha >= beta:
                break
        return best
    best = MATE_SCORE * 2
    for move in moves:
        captured = _make_move(grid, move)
        if captured == "K":
            value = -MATE_SCORE
        else:
            value = _search(grid, depth - 1, alpha, beta, True)
        _undo_move(grid, move, captured)
        if value < best:
            best = value
        beta = min(beta, best)
        if alpha >= beta:
            break
    return best


def move_to_text(move):
    fr, fc, tr, tc = move
    return "%s%d%s%d" % (COLUMN_LETTERS[fc], fr, COLUMN_LETTERS[tc], tr)


def evaluate_position(grid, red_to_move, depth=2):
    """Minimax situation evaluation used only for tips. Returns a MinimaxEvaluation-like dict."""
    moves = generate_moves(grid, red_to_move)
    if not moves:
        score = -MATE_SCORE if red_to_move else MATE_SCORE
        return {"score": round(score / 100.0, 2), "depth": depth, "suggestion": "无可行走法"}
    best = -MATE_SCORE * 2 if red_to_move else MATE_SCORE * 2
    best_move = None
    alpha, beta = -MATE_SCORE * 2, MATE_SCORE * 2
    for move in moves:
        captured = _make_move(grid, move)
        if captured == "k":
            value = MATE_SCORE
        elif captured == "K":
            value = -MATE_SCORE
        else:
            value = _search(grid, depth - 1, alpha, beta, not red_to_move)
        _undo_move(grid, move, captured)
        if red_to_move:
            if value > best:
                best, best_move = value, move
            alpha = max(alpha, best)
        else:
            if value < best:
                best, best_move = value, move
            beta = min(beta, best)
    return {
        "score": round(best / 100.0, 2),
        "depth": depth,
        "suggestion": move_to_text(best_move) if best_move else "-",
    }


# ------------------------------------------------------------------ game
class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.last_move = None

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return is_valid_move(self.board.grid, from_row, from_col, to_row, to_col)

    @staticmethod
    def _coords(token):
        return (int(token[1]), COLUMN_LETTERS.index(token[0]),
                int(token[3]), COLUMN_LETTERS.index(token[2]))

    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        compact = re.sub(r"\s+", "", text).lower()
        if not _MOVE_RE.fullmatch(compact):
            return None
        return compact

    def _apply_token(self, token):
        fr, fc, tr, tc = self._coords(token)
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return "起点没有棋子。"
        side = self.current_side
        if piece.isupper() != (side == 0):
            return "这不是你的棋子。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return "走法不符合该棋子的走法规则（或导致双方将帅照面）。"
        captured = grid[tr][tc]
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        self.last_move = {"from": (fr, fc), "to": (tr, tc), "token": token,
                          "captured": captured, "side": side}
        return None

    def _after_move(self, token):
        move = self.last_move
        captured = move["captured"]
        mover = move["side"]
        if captured is not None and captured.upper() == "K":
            self._finish(mover, "将帅被吃")
            return
        next_red = self.current_side == 0
        if not generate_moves(self.board.grid, next_red):
            self._finish(mover, "对方困毙，无棋可走")

    def show_tip(self):
        if self.finished:
            return
        evaluation = evaluate_position(self.board.grid, self.current_side == 0, depth=2)
        self.output_func("[提示] 局面评估(红方视角): %+.2f  建议走法: %s"
                         % (evaluation["score"], evaluation["suggestion"]))

    def render(self):
        out = self.output_func
        spacing = SPACING[self.display_style]
        out("")
        out("=== 中国象棋 第 %d 手 ===  先手(红): %s  后手(黑): %s"
            % (self.move_count, self.player1.name, self.player2.name))
        out("   " + spacing.join(COLUMN_LETTERS))
        for row in range(ROWS):
            cells = spacing.join(
                PIECE_NAMES.get(cell, "+") if cell else "+" for cell in self.board.grid[row]
            )
            out("%d  %s" % (row, cells))
            if row == 4:
                out("      楚 河  ～～～～  汉 界")
        if not self.finished:
            side_text = "红方" if self.current_side == 0 else "黑方"
            out("当前回合: %s (%s)" % (self.current_player.name, side_text))
        if self.last_move:
            out("上一步: %s" % self.last_move["token"])

    def prompt_text(self):
        return "请输入走法(如 b2e2)，或输入 提示/tip、认输/forfeit、退出/exit、帮助/help: "

    def help_text(self):
        return ("走法格式: 起点列字母a-i + 行号0-9 + 终点列字母 + 终点行号，例如 b2e2。\n"
                "行号 0 为黑方底线，9 为红方底线；红方先行。\n"
                "命令: 提示/tip 给出minimax建议；认输/forfeit 投降；退出/exit 保存并返回。")
