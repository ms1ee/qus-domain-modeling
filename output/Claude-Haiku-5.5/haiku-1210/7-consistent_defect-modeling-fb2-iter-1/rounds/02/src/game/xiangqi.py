"""Chinese Chess (Xiangqi) battle module with rule engine and minimax tips."""
import re

from data.recorder import BattleRecorder
from utils.display import cell_separator

XIANGQI_ROWS = 10
XIANGQI_COLS = 9
XIANGQI_COLUMN_LABELS = "ABCDEFGHI"
RED = "red"
BLACK = "black"
INFINITY = 10 ** 9
PIECE_VALUES = {"K": 10000, "R": 900, "C": 450, "H": 400, "A": 200, "E": 200, "P": 100}
PAWN_RIVER_BONUS = 100
COLOR_NAMES = {RED: "红方", BLACK: "黑方"}
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
# row 0 = Black's back rank (top), row 9 = Red's back rank (bottom)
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
_MOVE_RE = re.compile(r"([A-Ia-i])\s*(\d)\s*([A-Ia-i])\s*(\d)")


def parse_xiangqi_move(text):
    """Parse e.g. 'B2E2' (from column/row, to column/row) into (fr, fc, tr, tc)."""
    if not isinstance(text, str):
        return None
    match = _MOVE_RE.fullmatch(text.strip())
    if not match:
        return None
    fc = XIANGQI_COLUMN_LABELS.index(match.group(1).upper())
    fr = int(match.group(2))
    tc = XIANGQI_COLUMN_LABELS.index(match.group(3).upper())
    tr = int(match.group(4))
    if fr >= XIANGQI_ROWS or tr >= XIANGQI_ROWS:
        return None
    return fr, fc, tr, tc


def format_xiangqi_move(fr, fc, tr, tc):
    return f"{XIANGQI_COLUMN_LABELS[fc]}{fr}{XIANGQI_COLUMN_LABELS[tc]}{tr}"


# ----- rule helpers -----
def piece_color(piece):
    return RED if piece.isupper() else BLACK


def in_board(row, col):
    return 0 <= row < XIANGQI_ROWS and 0 <= col < XIANGQI_COLS


def in_palace(row, col, color):
    if not 3 <= col <= 5:
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def own_side(row, color):
    return row >= 5 if color == RED else row <= 4


def crossed_river(row, color):
    return row <= 4 if color == RED else row >= 5


def count_between(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two squares on the same row or column."""
    if fr == tr:
        lo, hi = sorted((fc, tc))
        return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
    lo, hi = sorted((fr, tr))
    return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)


def pseudo_legal(grid, fr, fc, tr, tc):
    """Movement-pattern check for the piece at (fr, fc), ignoring check status."""
    if not (in_board(fr, fc) and in_board(tr, tc)):
        return False
    if fr == tr and fc == tc:
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    color = piece_color(piece)
    target = grid[tr][tc]
    if target is not None and piece_color(target) == color:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()

    if kind == "K":
        return in_palace(tr, tc, color) and adr + adc == 1
    if kind == "A":
        return in_palace(tr, tc, color) and adr == 1 and adc == 1
    if kind == "E":  # elephant flies two diagonal steps, blocked at the eye, cannot cross river
        if adr != 2 or adc != 2 or not own_side(tr, color):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":  # horse moves in L-shape, blocked by the leg
        if adr == 2 and adc == 1:
            leg = (fr + dr // 2, fc)
        elif adr == 1 and adc == 2:
            leg = (fr, fc + dc // 2)
        else:
            return False
        return grid[leg[0]][leg[1]] is None
    if kind == "R":
        if dr != 0 and dc != 0:
            return False
        return count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":  # cannon moves like chariot, captures by jumping exactly one screen
        if dr != 0 and dc != 0:
            return False
        between = count_between(grid, fr, fc, tr, tc)
        return between == 0 if target is None else between == 1
    if kind == "P":  # soldier: forward always, sideways after crossing the river
        forward = -1 if color == RED else 1
        if dr == forward and dc == 0:
            return True
        return dr == 0 and adc == 1 and crossed_river(fr, color)
    return False


def find_king(grid, color):
    target = "K" if color == RED else "k"
    for r in range(XIANGQI_ROWS):
        for c in range(XIANGQI_COLS):
            if grid[r][c] == target:
                return r, c
    return None


def kings_face(grid):
    red_king = find_king(grid, RED)
    black_king = find_king(grid, BLACK)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    return count_between(grid, red_king[0], red_king[1], black_king[0], black_king[1]) == 0


def is_attacked(grid, row, col, by_color):
    for r in range(XIANGQI_ROWS):
        for c in range(XIANGQI_COLS):
            piece = grid[r][c]
            if piece and piece_color(piece) == by_color and pseudo_legal(grid, r, c, row, col):
                return True
    return False


def in_check(grid, color):
    king = find_king(grid, color)
    if king is None:
        return False
    attacker = BLACK if color == RED else RED
    return is_attacked(grid, king[0], king[1], attacker)


def is_legal_move(grid, fr, fc, tr, tc):
    if not pseudo_legal(grid, fr, fc, tr, tc):
        return False
    color = piece_color(grid[fr][fc])
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    if kings_face(new_grid):
        return False
    return not in_check(new_grid, color)


def apply_move(grid, fr, fc, tr, tc):
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def generate_legal_moves(grid, color):
    moves = []
    for fr in range(XIANGQI_ROWS):
        for fc in range(XIANGQI_COLS):
            piece = grid[fr][fc]
            if piece is None or piece_color(piece) != color:
                continue
            for tr in range(XIANGQI_ROWS):
                for tc in range(XIANGQI_COLS):
                    if is_legal_move(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def evaluate(grid):
    """Material + river bonus evaluation from Red's point of view."""
    score = 0
    for r in range(XIANGQI_ROWS):
        for c in range(XIANGQI_COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            color = piece_color(piece)
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P" and crossed_river(r, color):
                value += PAWN_RIVER_BONUS
            score += value if color == RED else -value
    return score


def minimax(grid, depth, color, alpha=-INFINITY, beta=INFINITY):
    """Alpha-beta minimax. Returns (score, best_move). A side without legal moves loses."""
    if depth == 0:
        return evaluate(grid), None
    moves = generate_legal_moves(grid, color)
    if not moves:
        return (-INFINITY if color == RED else INFINITY), None
    best_move = None
    if color == RED:
        best = -INFINITY
        for move in moves:
            value, _ = minimax(apply_move(grid, *move), depth - 1, BLACK, alpha, beta)
            if value > best:
                best, best_move = value, move
            alpha = max(alpha, best)
            if alpha >= beta:
                break
    else:
        best = INFINITY
        for move in moves:
            value, _ = minimax(apply_move(grid, *move), depth - 1, RED, alpha, beta)
            if value < best:
                best, best_move = value, move
            beta = min(beta, best)
            if beta <= alpha:
                break
    return best, best_move


def suggest_move(grid, color, depth=2):
    """Used only for tips; not for AI play."""
    _, move = minimax(grid, depth, color)
    return move


class XiangqiBoard:
    def __init__(self, layout=INITIAL_LAYOUT):
        self.grid = [[None] * XIANGQI_COLS for _ in range(XIANGQI_ROWS)]
        for r, row_text in enumerate(layout):
            for c, ch in enumerate(row_text):
                if ch != ".":
                    self.grid[r][c] = ch

    def place_piece(self, row, col, piece):
        """piece None clears the cell. Uppercase = Red, lowercase = Black."""
        self.grid[row][col] = piece

    def get(self, row, col):
        return self.grid[row][col]

    def render(self, style):
        sep = cell_separator(style)
        lines = ["   " + sep.join(XIANGQI_COLUMN_LABELS)]
        for r in range(XIANGQI_ROWS):
            cells = [self.grid[r][c] or "+" for c in range(XIANGQI_COLS)]
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("   " + "  楚  河" + "        漢  界")
        return "\n".join(lines)


class XiangqiGame:
    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.players = {RED: player1, BLACK: player2}
        self.current_color = RED
        self.recorder = BattleRecorder(db_manager, batch_size=config_manager.get_batch_size())
        self.finished = False
        self.winner_color = None

    def start(self, game_id=None):
        if game_id is None:
            self.recorder.start("xiangqi", self.player1.player_id, self.player2.player_id)
            return
        for text in self.recorder.resume(game_id):
            move = parse_xiangqi_move(text)
            if move is None:
                raise ValueError(f"corrupt move record: {text}")
            self._apply(*move)

    def _apply(self, fr, fc, tr, tc):
        grid = self.board.grid
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        self.current_color = BLACK if self.current_color == RED else RED

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (in_board(from_row, from_col) and in_board(to_row, to_col)):
            return False
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    def _finish(self, winner_color):
        self.finished = True
        self.winner_color = winner_color
        winner_id = self.players[winner_color].player_id if winner_color else None
        self.recorder.finish(winner_id)
        return winner_id

    def _render(self):
        style = self.config_manager.get_board_style()
        print(self.board.render(style))
        print(f"红方(大写): {self.player1.name}    黑方(小写): {self.player2.name}")
        print(f"当前回合: {COLOR_NAMES[self.current_color]}    已走 {self.recorder.total_moves()} 步")

    def play(self):
        if self.recorder.game_id is None:
            raise RuntimeError("请先调用 start() 再开始对局")
        print("\n中国象棋对局开始！走法格式如 B2E2（起点列行 + 终点列行，列 A-I，行 0-9）")
        print("命令: resign(认输) / tip(提示) / save(保存退出)")
        while not self.finished:
            self._render()
            mover = self.current_color
            name = self.players[mover].name
            command = input(f"[{name}] 请输入走法: ").strip()
            lowered = command.lower()

            if lowered in ("save", "quit", "q", "保存", "退出"):
                self.recorder.suspend()
                print("对局已保存，可在 '继续对局' 中恢复。")
                return "suspended"

            if lowered in ("resign", "forfeit", "f", "认输"):
                self.recorder.log("forfeit", f"{COLOR_NAMES[mover]} 认输")
                winner = BLACK if mover == RED else RED
                self._finish(winner)
                print(f"{name} 认输，{self.players[winner].name} 获胜！")
                return "finished"

            if lowered in ("tip", "t", "提示"):
                move = suggest_move(self.board.grid, mover, depth=2)
                if move is None:
                    print("当前没有可用走法。")
                else:
                    print(f"提示走法（极小化极大搜索）: {format_xiangqi_move(*move)}")
                continue

            parsed = parse_xiangqi_move(command)
            if parsed is None:
                print("坐标格式错误，请输入如 B2E2 的走法（列 A-I，行 0-9）。")
                continue
            fr, fc, tr, tc = parsed
            piece = self.board.get(fr, fc)
            if piece is None or piece_color(piece) != mover:
                print("起点没有你的棋子。")
                continue
            if not self._is_valid_move(fr, fc, tr, tc):
                print("非法走法：不符合该棋子走法，或会导致己方将帅被攻击/将帅照面。")
                continue

            self._apply(fr, fc, tr, tc)
            self.recorder.append(format_xiangqi_move(fr, fc, tr, tc))

            opponent = self.current_color
            grid = self.board.grid
            if not generate_legal_moves(grid, opponent):
                self._render()
                if in_check(grid, opponent):
                    print(f"将死！{name} 获胜。")
                else:
                    print(f"{COLOR_NAMES[opponent]} 无棋可走（困毙），判负。{name} 获胜。")
                self._finish(mover)
                return "finished"
            if in_check(grid, opponent):
                print(f"将军！{self.players[opponent].name} 被将军。")
        return "finished"
