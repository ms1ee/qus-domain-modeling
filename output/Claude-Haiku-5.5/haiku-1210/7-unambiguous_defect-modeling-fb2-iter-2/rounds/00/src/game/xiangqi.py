"""Chinese Chess (Xiangqi) battle module."""

import time

from game.notation import format_xiangqi_move, parse_xiangqi_move, XIANGQI_FILES

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
PERSIST_INTERVAL = 5
MATE_SCORE = 100000
INF = float("inf")
PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 50, "P": 10}
RED_NAMES = {"K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵"}
BLACK_NAMES = {"K": "將", "A": "士", "E": "象", "H": "馬", "R": "車", "C": "砲", "P": "卒"}
VALID_CODES = set("KAEHRCPkaehrcp")
COLOR_NAMES = {RED: "红方", BLACK: "黑方"}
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
ROOK_DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))
ADVISOR_OFFSETS = ((-1, -1), (-1, 1), (1, -1), (1, 1))
ELEPHANT_OFFSETS = ((-2, -2), (-2, 2), (2, -2), (2, 2))
KNIGHT_OFFSETS = ((-2, -1), (-2, 1), (2, -1), (2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2))
OFFSETS_BY_KIND = {
    "K": ROOK_DIRECTIONS,
    "A": ADVISOR_OFFSETS,
    "E": ELEPHANT_OFFSETS,
    "H": KNIGHT_OFFSETS,
    "P": ROOK_DIRECTIONS,
}
PAUSE_COMMANDS = ("save", "pause", "quit", "exit")
TIP_COMMANDS = ("tip", "hint")
FORFEIT_COMMANDS = ("forfeit", "resign", "giveup")
HELP_TEXT = (
    "走法格式: 起点列字母+起点行号+终点列字母+终点行号，例如 b7e7（列 a-i，行 0-9）；\n"
    "tip 获取 Minimax 走法建议；forfeit 认输；save 保存并暂停；help 显示帮助。"
)


def color_of(piece):
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def in_palace(row, col, color):
    if not 3 <= col <= 5:
        return False
    return 7 <= row <= 9 if color == RED else 0 <= row <= 2


def crossed_river(row, color):
    """True when `row` lies on the opponent's half of the board for `color`."""
    return row <= 4 if color == RED else row >= 5


class XiangqiBoard:
    """10x9 board. grid[row][col] holds a piece code or None.

    Row 0 is Black's back rank, row 9 is Red's back rank.
    Uppercase codes are Red, lowercase codes are Black.
    """

    ROWS = ROWS
    COLS = COLS

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def setup_initial(self):
        for row, line in enumerate(INITIAL_LAYOUT):
            for col, code in enumerate(line):
                self.grid[row][col] = None if code == "." else code

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError(f"position ({row}, {col}) is outside the board")
        if piece is None:
            self.grid[row][col] = None
            return
        if piece not in VALID_CODES:
            raise ValueError(f"unknown piece code: {piece!r}")
        self.grid[row][col] = piece

    def copy(self):
        clone = XiangqiBoard()
        clone.grid = [row[:] for row in self.grid]
        return clone

    def find_king(self, color):
        target = "K" if color == RED else "k"
        for row in range(ROWS):
            for col in range(COLS):
                if self.grid[row][col] == target:
                    return row, col
        return None

    def serialize(self):
        return "".join((cell or ".") for row in self.grid for cell in row)

    def render(self, style="standard"):
        separator = {"compact": "", "standard": " ", "expanded": "  "}.get(style, " ")
        header = "   " + separator.join(f"{name} " for name in XIANGQI_FILES)
        lines = [header.rstrip()]
        for row in range(ROWS):
            if row == 5:
                lines.append("   " + "-" * 8 + " 楚 河      汉 界 " + "-" * 8)
            cells = []
            for col in range(COLS):
                piece = self.grid[row][col]
                if piece is None:
                    cells.append("+ ")
                elif piece.isupper():
                    cells.append(RED_NAMES[piece])
                else:
                    cells.append(BLACK_NAMES[piece.upper()])
            lines.append(f"{row:>2} " + separator.join(cells))
            if style == "expanded" and row < ROWS - 1:
                lines.append("")
        return "\n".join(lines)


# ---------------------------------------------------------------------- rule engine
def _count_between(grid, from_row, from_col, to_row, to_col):
    count = 0
    if from_row == to_row:
        step = 1 if to_col > from_col else -1
        for col in range(from_col + step, to_col, step):
            if grid[from_row][col] is not None:
                count += 1
    elif from_col == to_col:
        step = 1 if to_row > from_row else -1
        for row in range(from_row + step, to_row, step):
            if grid[row][from_col] is not None:
                count += 1
    return count


def can_piece_move(board, from_row, from_col, to_row, to_col):
    """Movement pattern check for one piece (blocking, capturing, palace, river rules)."""
    if not (board.in_bounds(from_row, from_col) and board.in_bounds(to_row, to_col)):
        return False
    if (from_row, from_col) == (to_row, to_col):
        return False
    grid = board.grid
    piece = grid[from_row][from_col]
    if piece is None:
        return False
    color = color_of(piece)
    target = grid[to_row][to_col]
    if target is not None and color_of(target) == color:
        return False
    d_row = to_row - from_row
    d_col = to_col - from_col
    abs_row, abs_col = abs(d_row), abs(d_col)
    kind = piece.upper()

    if kind == "K":
        return in_palace(to_row, to_col, color) and abs_row + abs_col == 1
    if kind == "A":
        return in_palace(to_row, to_col, color) and abs_row == 1 and abs_col == 1
    if kind == "E":
        if abs_row != 2 or abs_col != 2:
            return False
        if crossed_river(to_row, color):
            return False
        return grid[from_row + d_row // 2][from_col + d_col // 2] is None
    if kind == "H":
        if abs_row == 2 and abs_col == 1:
            leg_row, leg_col = from_row + d_row // 2, from_col
        elif abs_row == 1 and abs_col == 2:
            leg_row, leg_col = from_row, from_col + d_col // 2
        else:
            return False
        return grid[leg_row][leg_col] is None
    if kind in ("R", "C"):
        if d_row != 0 and d_col != 0:
            return False
        between = _count_between(grid, from_row, from_col, to_row, to_col)
        if kind == "R":
            return between == 0
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if color == RED else 1
        if d_row == forward and d_col == 0:
            return True
        if d_row == 0 and abs_col == 1 and crossed_river(from_row, color):
            return True
        return False
    return False


def kings_facing(board):
    red_king = board.find_king(RED)
    black_king = board.find_king(BLACK)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    return _count_between(board.grid, red_king[0], red_king[1], black_king[0], black_king[1]) == 0


def is_square_attacked(board, row, col, by_color):
    for r in range(ROWS):
        for c in range(COLS):
            piece = board.grid[r][c]
            if piece is not None and color_of(piece) == by_color:
                if can_piece_move(board, r, c, row, col):
                    return True
    return False


def is_in_check(board, color):
    king = board.find_king(color)
    if king is None:
        return False
    return is_square_attacked(board, king[0], king[1], opposite(color))


def _apply_on_copy(board, from_row, from_col, to_row, to_col):
    child = board.copy()
    piece = child.grid[from_row][from_col]
    child.grid[to_row][to_col] = piece
    child.grid[from_row][from_col] = None
    return child


def is_move_legal(board, from_row, from_col, to_row, to_col):
    """Pattern check plus the rule that one's own general must not be left in check."""
    if not (board.in_bounds(from_row, from_col) and board.in_bounds(to_row, to_col)):
        return False
    piece = board.grid[from_row][from_col]
    if piece is None or not can_piece_move(board, from_row, from_col, to_row, to_col):
        return False
    child = _apply_on_copy(board, from_row, from_col, to_row, to_col)
    if kings_facing(child):
        return False
    return not is_in_check(child, color_of(piece))


def candidate_targets(board, row, col):
    """Squares a piece might reach (superset of legal targets, filtered later)."""
    piece = board.grid[row][col]
    kind = piece.upper()
    targets = []
    if kind in ("R", "C"):
        for d_row, d_col in ROOK_DIRECTIONS:
            r, c = row + d_row, col + d_col
            while board.in_bounds(r, c):
                targets.append((r, c))
                if board.grid[r][c] is not None:
                    break
                r += d_row
                c += d_col
        return targets
    for d_row, d_col in OFFSETS_BY_KIND[kind]:
        r, c = row + d_row, col + d_col
        if board.in_bounds(r, c):
            targets.append((r, c))
    return targets


def generate_legal_moves(board, color):
    moves = []
    for row in range(ROWS):
        for col in range(COLS):
            piece = board.grid[row][col]
            if piece is None or color_of(piece) != color:
                continue
            for to_row, to_col in candidate_targets(board, row, col):
                if is_move_legal(board, row, col, to_row, to_col):
                    moves.append((row, col, to_row, to_col))
    return moves


# ---------------------------------------------------------------------- evaluation (minimax)
def evaluate(board):
    """Material-plus-river evaluation from Red's perspective (positive favours Red)."""
    score = 0
    for row in range(ROWS):
        for col in range(COLS):
            piece = board.grid[row][col]
            if piece is None:
                continue
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P" and crossed_river(row, color_of(piece)):
                value += 10
            score += value if piece.isupper() else -value
    return score


def _minimax(board, color, depth, alpha, beta):
    moves = generate_legal_moves(board, color)
    if not moves:
        return -MATE_SCORE if color == RED else MATE_SCORE
    if depth <= 0:
        return evaluate(board)
    if color == RED:
        value = -INF
        for from_row, from_col, to_row, to_col in moves:
            child = _apply_on_copy(board, from_row, from_col, to_row, to_col)
            value = max(value, _minimax(child, BLACK, depth - 1, alpha, beta))
            alpha = max(alpha, value)
            if alpha >= beta:
                break
        return value
    value = INF
    for from_row, from_col, to_row, to_col in moves:
        child = _apply_on_copy(board, from_row, from_col, to_row, to_col)
        value = min(value, _minimax(child, RED, depth - 1, alpha, beta))
        beta = min(beta, value)
        if alpha >= beta:
            break
    return value


def best_move(board, color, depth=2):
    """Return ((from_row, from_col, to_row, to_col), score_for_red) or None if no legal move."""
    moves = generate_legal_moves(board, color)
    if not moves:
        return None
    best = None
    best_score = None
    for move in moves:
        child = _apply_on_copy(board, *move)
        score = _minimax(child, opposite(color), depth - 1, -INF, INF)
        if best_score is None or (color == RED and score > best_score) or (
            color == BLACK and score < best_score
        ):
            best, best_score = move, score
    return best, best_score


# ---------------------------------------------------------------------- game
class XiangqiGame:
    """A two-player Xiangqi match. player1 plays Red (first), player2 plays Black."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.board.setup_initial()
        self.current_color = RED
        self.history = []  # (from_row, from_col, to_row, to_col, captured)
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.result_reason = ""

    # ------------------------------------------------------------------ helpers
    def player_for_color(self, color):
        return self.player1 if color == RED else self.player2

    def _current_player(self):
        return self.player_for_color(self.current_color)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return is_move_legal(self.board, from_row, from_col, to_row, to_col)

    def move_sequence(self):
        return " ".join(format_xiangqi_move(*move[:4]) for move in self.history)

    def _log(self, operation_type, detail):
        if self.game_id is not None:
            self.db_manager.log_operation(self.game_id, operation_type, detail)

    def _apply_raw(self, from_row, from_col, to_row, to_col):
        piece = self.board.grid[from_row][from_col]
        captured = self.board.grid[to_row][to_col]
        self.board.grid[to_row][to_col] = piece
        self.board.grid[from_row][from_col] = None
        self.history.append((from_row, from_col, to_row, to_col, captured))
        self.current_color = opposite(color_of(piece))

    # ------------------------------------------------------------------ persistence
    def start_record(self):
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time
        )
        self._log("start", "对局开始")

    def load_from_record(self, game_id, move_notations):
        """Restore a battle by replaying its cached move list (data recovery)."""
        self.game_id = game_id
        self.board = XiangqiBoard()
        self.board.setup_initial()
        self.history = []
        self.current_color = RED
        self.finished = False
        self.winner = None
        for text in move_notations:
            parsed = parse_xiangqi_move(text)
            if parsed is None or not self._is_valid_move(*parsed):
                raise ValueError(f"invalid move in record: {text}")
            self._apply_raw(*parsed)
        self._log("recover", f"从缓存恢复，共 {len(self.history)} 步")
        return True

    def _persist(self, force=False):
        if self.game_id is None:
            return
        if force or len(self.history) % PERSIST_INTERVAL == 0:
            self.db_manager.cache_game_progress(
                self.game_id, self.move_sequence(), len(self.history), self.board.serialize()
            )

    def _finish(self, winner_color, reason):
        self.finished = True
        self.winner = self.player_for_color(winner_color)
        self.result_reason = reason
        if self.game_id is not None:
            self.db_manager.finish_game(
                self.game_id, self.winner.player_id, time.time(), len(self.history), self.move_sequence()
            )
            self._log("finish", f"胜者: {self.winner.name}; {reason}")

    # ------------------------------------------------------------------ actions
    def make_move(self, from_row, from_col, to_row, to_col):
        """Make a legal move for the side to move. Returns True if accepted."""
        if self.finished or not self.board.in_bounds(from_row, from_col):
            return False
        piece = self.board.grid[from_row][from_col]
        if piece is None or color_of(piece) != self.current_color:
            return False
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        mover = self.current_color
        self._apply_raw(from_row, from_col, to_row, to_col)
        if not generate_legal_moves(self.board, self.current_color):
            if is_in_check(self.board, self.current_color):
                reason = "将死 (checkmate)"
            else:
                reason = "困毙 (stalemate: 无合法着法的一方判负)"
            self._finish(mover, reason)
        self._persist()
        return True

    def forfeit(self, player):
        if self.finished:
            return False
        winner_color = BLACK if player.player_id == self.player1.player_id else RED
        self._finish(winner_color, f"{player.name} 认输")
        self._persist(force=True)
        return True

    def suggest_move(self, depth=2):
        """Minimax tip for the side to move: (move, advantage_for_side_to_move) or None."""
        result = best_move(self.board, self.current_color, depth)
        if result is None:
            return None
        move, score = result
        advantage = score if self.current_color == RED else -score
        return move, advantage

    # ------------------------------------------------------------------ interaction
    def _show_tip(self):
        suggestion = self.suggest_move(depth=2)
        if suggestion is None:
            print("当前没有合法着法。")
            return
        move, advantage = suggestion
        print(f"Minimax(深度2) 建议走法: {format_xiangqi_move(*move)}，局面评分约 {advantage:+d}")

    def run(self):
        """Interactive battle loop. Returns True when finished, False when paused."""
        if self.game_id is None:
            self.start_record()
        style = self.config_manager.get_display_style()
        print("中国象棋对局开始！输入 help 查看帮助。")
        while not self.finished:
            print(self.board.render(style))
            print(f"当前回合: {COLOR_NAMES[self.current_color]} - {self._current_player().name}")
            if is_in_check(self.board, self.current_color):
                print("提示：当前方被将军！")
            raw = input("请输入走法 / tip提示 / forfeit认输 / save暂停 / help帮助: ").strip()
            command = raw.lower()
            if not raw:
                print("输入不能为空，请重新输入。")
                continue
            if command in PAUSE_COMMANDS:
                self._persist(force=True)
                print("对局已保存，可通过【继续对局】恢复。")
                return False
            if command in ("help", "h", "?"):
                print(HELP_TEXT)
                continue
            if command in TIP_COMMANDS:
                self._show_tip()
                continue
            if command in FORFEIT_COMMANDS:
                answer = input("确认认输吗？(y/n): ").strip().lower()
                if answer == "y":
                    self.forfeit(self._current_player())
                continue
            parsed = parse_xiangqi_move(raw)
            if parsed is None:
                print("走法格式错误，请使用 起点列字母+行号+终点列字母+行号，例如 b7e7。")
                continue
            from_row, from_col, to_row, to_col = parsed
            piece = self.board.grid[from_row][from_col]
            if piece is None:
                print("起点没有棋子。")
                continue
            if color_of(piece) != self.current_color:
                print("这不是你的棋子。")
                continue
            if not self._is_valid_move(from_row, from_col, to_row, to_col):
                print("非法走法：请检查棋子走法、蹩马腿/塞象眼/炮架以及是否会导致己方被将军。")
                continue
            self.make_move(from_row, from_col, to_row, to_col)
        print(self.board.render(style))
        if self.winner is not None:
            print(f"对局结束！{self.winner.name} 获胜（{self.result_reason}）。")
        return True
