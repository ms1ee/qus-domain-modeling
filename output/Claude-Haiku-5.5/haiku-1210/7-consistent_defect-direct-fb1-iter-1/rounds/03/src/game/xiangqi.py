"""Chinese Chess (Xiangqi) battle module on a 9x10 board."""

import re

from game.session import GameSession

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
FILE_LETTERS = "abcdefghi"
PIECE_KINDS = "KAEHRCP"
PIECE_VALUES = {"K": 0, "A": 200, "E": 200, "H": 420, "R": 900, "C": 460, "P": 100}
MATE_SCORE = 1000000
ALL_SQUARES = tuple((r, c) for r in range(ROWS) for c in range(COLS))
CHINESE_NAMES = {
    "K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵",
    "k": "將", "a": "士", "e": "象", "h": "馬", "r": "車", "c": "砲", "p": "卒",
}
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
_MOVE_RE = re.compile(r"([a-i])(\d)([a-i])(\d)")


# ----- rule helpers (operate on a 10x9 grid) -----

def color_of(piece):
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(color, row, col):
    if not (3 <= col <= 5):
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def count_between(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two squares on the same row or column."""
    if fr == tr:
        lo, hi = sorted((fc, tc))
        return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
    if fc == tc:
        lo, hi = sorted((fr, tr))
        return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)
    return -1


def piece_pattern(grid, fr, fc, tr, tc):
    """Movement-pattern check for the piece at (fr, fc) moving to (tr, tc) (no check safety test)."""
    piece = grid[fr][fc]
    if piece is None or not in_bounds(tr, tc) or (fr, fc) == (tr, tc):
        return False
    target = grid[tr][tc]
    color = color_of(piece)
    if target is not None and color_of(target) == color:
        return False
    kind = piece.upper()
    dr = tr - fr
    dc = tc - fc
    adr, adc = abs(dr), abs(dc)

    if kind == "K":
        return adr + adc == 1 and in_palace(color, tr, tc)
    if kind == "A":
        return adr == 1 and adc == 1 and in_palace(color, tr, tc)
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if (color == RED and tr < 5) or (color == BLACK and tr > 4):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if (adr, adc) not in ((2, 1), (1, 2)):
            return False
        if adr == 2:
            leg = (fr + dr // 2, fc)
        else:
            leg = (fr, fc + dc // 2)
        return grid[leg[0]][leg[1]] is None
    if kind in ("R", "C"):
        if dr != 0 and dc != 0:
            return False
        between = count_between(grid, fr, fc, tr, tc)
        if kind == "R":
            return between == 0
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        if color == RED:
            if dr == -1 and dc == 0:
                return True
            return fr <= 4 and dr == 0 and adc == 1
        if dr == 1 and dc == 0:
            return True
        return fr >= 5 and dr == 0 and adc == 1
    return False


def find_king(grid, color):
    target = "K" if color == RED else "k"
    for r, c in ALL_SQUARES:
        if grid[r][c] == target:
            return (r, c)
    return None


def kings_face(grid):
    red_king = find_king(grid, RED)
    black_king = find_king(grid, BLACK)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    return count_between(grid, red_king[0], red_king[1], black_king[0], black_king[1]) == 0


def is_attacked(grid, color, row, col):
    for r, c in ALL_SQUARES:
        piece = grid[r][c]
        if piece is not None and color_of(piece) != color and piece_pattern(grid, r, c, row, col):
            return True
    return False


def in_check(grid, color):
    king = find_king(grid, color)
    if king is None:
        return False
    return is_attacked(grid, color, king[0], king[1])


def is_legal_move(grid, fr, fc, tr, tc):
    """Pattern-valid and does not leave the mover's general in check or facing the other general."""
    if not piece_pattern(grid, fr, fc, tr, tc):
        return False
    piece = grid[fr][fc]
    captured = grid[tr][tc]
    color = color_of(piece)
    grid[tr][tc] = piece
    grid[fr][fc] = None
    try:
        return not in_check(grid, color) and not kings_face(grid)
    finally:
        grid[fr][fc] = piece
        grid[tr][tc] = captured


def pseudo_moves(grid, color):
    moves = []
    for fr, fc in ALL_SQUARES:
        piece = grid[fr][fc]
        if piece is None or color_of(piece) != color:
            continue
        for tr, tc in ALL_SQUARES:
            if piece_pattern(grid, fr, fc, tr, tc):
                moves.append((fr, fc, tr, tc))
    return moves


def legal_moves(grid, color):
    return [m for m in pseudo_moves(grid, color) if is_legal_move(grid, *m)]


def has_legal_move(grid, color):
    for move in pseudo_moves(grid, color):
        if is_legal_move(grid, *move):
            return True
    return False


def evaluate(grid, root):
    """Material plus soldier river-crossing bonus, from the root colour's perspective."""
    score = 0
    for r, c in ALL_SQUARES:
        piece = grid[r][c]
        if piece is None:
            continue
        kind = piece.upper()
        color = color_of(piece)
        value = PIECE_VALUES[kind]
        if kind == "P" and ((color == RED and r <= 4) or (color == BLACK and r >= 5)):
            value += 60
        score += value if color == root else -value
    return score


def minimax(grid, depth, to_move, root):
    """Minimax over pseudo-legal moves; used only for tips."""
    root_king = find_king(grid, root)
    other_king = find_king(grid, opposite(root))
    if root_king is None:
        return -MATE_SCORE
    if other_king is None:
        return MATE_SCORE
    if depth == 0:
        return evaluate(grid, root)
    moves = pseudo_moves(grid, to_move)
    if not moves:
        return -MATE_SCORE if to_move == root else MATE_SCORE
    maximizing = to_move == root
    best = None
    for fr, fc, tr, tc in moves:
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        try:
            score = minimax(grid, depth - 1, opposite(to_move), root)
        finally:
            grid[fr][fc] = piece
            grid[tr][tc] = captured
        if best is None or (maximizing and score > best) or (not maximizing and score < best):
            best = score
    return best


def coord_text(row, col):
    return f"{FILE_LETTERS[col]}{row}"


def parse_move_text(text):
    """Parse 'b3b4' (optionally with spaces) into (fr, fc, tr, tc); None if malformed."""
    compact = re.sub(r"\s+", "", str(text)).lower()
    match = _MOVE_RE.fullmatch(compact)
    if not match:
        return None
    fc = FILE_LETTERS.index(match.group(1))
    fr = int(match.group(2))
    tc = FILE_LETTERS.index(match.group(3))
    tr = int(match.group(4))
    return fr, fc, tr, tc


# ----- board -----

class XiangqiBoard:
    ROWS = ROWS
    COLS = COLS

    def __init__(self, empty=False):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if not empty:
            self.setup_initial()

    def setup_initial(self):
        for r, line in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def clear(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def in_bounds(self, row, col):
        return in_bounds(row, col)

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece code (uppercase Red, lowercase Black); None clears the cell."""
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of board: {row}, {col}")
        if piece is not None:
            if not isinstance(piece, str) or len(piece) != 1 or piece.upper() not in PIECE_KINDS:
                raise ValueError(f"invalid xiangqi piece: {piece!r}")
        self.grid[row][col] = piece

    def render(self, style="standard"):
        if style == "compact":
            sep = ""
        elif style == "expanded":
            sep = "  "
        else:
            sep = " "

        def symbol(piece):
            if piece is None:
                return "·" if style == "expanded" else "."
            if style == "expanded":
                return CHINESE_NAMES[piece]
            return piece

        lines = ["   " + sep.join(FILE_LETTERS)]
        for r in range(ROWS):
            cells = sep.join(symbol(self.grid[r][c]) for c in range(COLS))
            lines.append(f"{r:>2} {cells}")
            if r == 4:
                lines.append("        楚 河          漢 界")
        return "\n".join(lines)


# ----- game -----

class XiangqiGame(GameSession):
    GAME_TYPE = "xiangqi"
    TIP_MIN_MOVES = 10
    TIP_DEPTH = 2

    def __init__(self, player1, player2, db_manager, config_manager,
                 input_func=None, output_func=None):
        super().__init__(player1, player2, db_manager, config_manager, input_func, output_func)
        self.board = XiangqiBoard()
        self.turn = RED
        self._last_move = None

    @property
    def grid(self):
        return self.board.grid

    def current_player(self):
        return self.player1 if self.turn == RED else self.player2

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        if not all(in_bounds(r, c) for r, c in ((from_row, from_col), (to_row, to_col))):
            return False
        return bool(is_legal_move(self.board.grid, from_row, from_col, to_row, to_col))

    def _apply_move(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        color = self.turn
        grid[tr][tc] = piece
        grid[fr][fc] = None
        self._last_move = (fr, fc, tr, tc, piece, captured, color)
        self.turn = opposite(color)

    def make_move(self, from_row, from_col, to_row, to_col):
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        mover = self.current_player()
        token = coord_text(from_row, from_col) + coord_text(to_row, to_col)
        self._apply_move(from_row, from_col, to_row, to_col)
        self._record_move(token)
        self._log(f"{mover.name} 走子 {token}")

        grid = self.board.grid
        opp = self.turn
        if find_king(grid, opp) is None:
            self._finish(mover)
            return True
        if not has_legal_move(grid, opp):
            self._say("对方无子可动（困毙），判定己方获胜。")
            self._finish(mover)
            return True
        if in_check(grid, opp):
            self._say("将军！")
        return True

    def undo(self):
        if self.finished or self._last_move is None or not self.move_tokens:
            self._say("没有可以悔的棋（仅可撤销最后一步）。")
            return False
        fr, fc, tr, tc, piece, captured, color = self._last_move
        self.board.place_piece(fr, fc, piece)
        self.board.place_piece(tr, tc, captured)
        self.turn = color
        self.move_tokens.pop()
        self._last_move = None
        self._log("悔棋")
        self.flush()
        return True

    def forfeit(self):
        if self.finished:
            return False
        loser = self.current_player()
        winner = self.opponent_of(loser)
        self._log(f"{loser.name} 认输")
        self._finish(winner)
        return True

    def tip(self):
        """Minimax suggestion, available once at least TIP_MIN_MOVES moves have been played."""
        if len(self.move_tokens) < self.TIP_MIN_MOVES:
            self._say(f"提示功能将在对局进行至 {self.TIP_MIN_MOVES} 步后开放。")
            return None
        grid = self.board.grid
        color = self.turn
        best_move = None
        best_score = None
        for fr, fc, tr, tc in legal_moves(grid, color):
            piece = grid[fr][fc]
            captured = grid[tr][tc]
            grid[tr][tc] = piece
            grid[fr][fc] = None
            try:
                score = minimax(grid, self.TIP_DEPTH - 1, opposite(color), color)
            finally:
                grid[fr][fc] = piece
                grid[tr][tc] = captured
            if best_score is None or score > best_score:
                best_score = score
                best_move = (fr, fc, tr, tc)
        if best_move is None:
            self._say("当前没有可用的提示走法。")
            return None
        token = coord_text(best_move[0], best_move[1]) + coord_text(best_move[2], best_move[3])
        self._say(f"AI 提示：建议走 {token}（评估分 {best_score}）")
        return token

    def load_moves(self, tokens):
        for token in tokens:
            move = parse_move_text(token)
            if move is None:
                raise ValueError(f"invalid move token: {token}")
            if not self._is_valid_move(*move):
                raise ValueError(f"illegal move in record: {token}")
            self._apply_move(*move)
            self.move_tokens.append(token.strip().lower())
        self._last_move = None

    def _help(self):
        return (
            "命令说明:\n"
            "  走子   : 起点列行+终点列行，如 b3b4（列 a-i，行 0-9，0 为黑方底线，9 为红方底线）\n"
            "  undo   : 悔棋（仅可撤销最后一步）\n"
            "  forfeit: 认输\n"
            "  tip    : AI 提示（对局至少 10 步后可用，基于极小化极大搜索）\n"
            "  exit   : 保存并返回大厅\n"
            "  help   : 显示帮助"
        )

    def run(self):
        self.start_record()
        self._say("中国象棋对局开始！红方先行。输入如 b3b4 的走法，输入 help 查看命令。")
        while not self.finished:
            self._say(self.board.render(self._style()))
            side = "红方" if self.turn == RED else "黑方"
            status = f"当前回合: {self.current_player().name} ({side})  已走 {len(self.move_tokens)} 步"
            if in_check(self.board.grid, self.turn):
                status += "  【被将军】"
            self._say(status)
            try:
                text = self._ask("> ")
            except (EOFError, KeyboardInterrupt):
                self.suspend()
                return "suspended"
            command = text.strip().lower()
            if command == "":
                continue
            if command in ("undo", "悔棋"):
                self.undo()
                continue
            if command in ("forfeit", "认输"):
                self.forfeit()
                continue
            if command in ("tip", "提示"):
                self.tip()
                continue
            if command in ("help", "帮助", "h", "?"):
                self._say(self._help())
                continue
            if command in ("exit", "quit", "退出"):
                self.suspend()
                return "suspended"
            move = parse_move_text(text)
            if move is None:
                self._say("走法格式错误，请输入如 b3b4 的走法。")
                continue
            fr, fc, tr, tc = move
            if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
                self._say("坐标超出棋盘范围。")
                continue
            piece = self.board.get_piece(fr, fc)
            if piece is None:
                self._say("起点没有棋子。")
                continue
            if color_of(piece) != self.turn:
                self._say("该棋子不属于当前行棋方。")
                continue
            if not self.make_move(fr, fc, tr, tc):
                self._say("非法走法：不符合该棋子的走法，或会导致己方老将被将军 / 老将照面。")
                continue

        self._say(self.board.render(self._style()))
        if self.winner is not None:
            self._say(f"对局结束：{self.winner.name} 获胜！")
        return "finished"
