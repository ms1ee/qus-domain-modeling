"""Chinese Chess (Xiangqi) battle module: rule engine, minimax tips and game flow."""

from game.base import BaseGame

ROWS = 10
COLS = 9
COL_LETTERS = "abcdefghi"
RED = "red"
BLACK = "black"
RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"}
MATERIAL = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
SOLDIER_RIVER_BONUS = 20
MATE_SCORE = 100000
INF = float("inf")
CELL_WIDTH = {"compact": 2, "standard": 4, "expanded": 5}


# ----- coordinate helpers -----
def parse_move_token(token):
    """Parse a move such as 'h2e2' (from column h row 2 to column e row 2).
    Returns (from_row, from_col, to_row, to_col) or None."""
    if not isinstance(token, str):
        return None
    text = token.strip().lower().replace("-", "").replace(" ", "")
    if len(text) != 4:
        return None
    from_col = COL_LETTERS.find(text[0])
    to_col = COL_LETTERS.find(text[2])
    if from_col < 0 or to_col < 0:
        return None
    if not (text[1].isdigit() and text[3].isdigit()):
        return None
    from_row = int(text[1])
    to_row = int(text[3])
    if not (0 <= from_row < ROWS and 0 <= to_row < ROWS):
        return None
    return from_row, from_col, to_row, to_col


def format_move_token(from_row, from_col, to_row, to_col):
    return f"{COL_LETTERS[from_col]}{from_row}{COL_LETTERS[to_col]}{to_row}"


# ----- piece rules (operate on a 10x9 grid) -----
def piece_color(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def in_palace(row, col, color):
    if not 3 <= col <= 5:
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def on_own_side(row, color):
    if color == RED:
        return row >= 5
    return row <= 4


def crossed_river(row, color):
    if color == RED:
        return row <= 4
    return row >= 5


def _sign(value):
    return (value > 0) - (value < 0)


def _pieces_between(grid, from_row, from_col, to_row, to_col):
    step_row = _sign(to_row - from_row)
    step_col = _sign(to_col - from_col)
    count = 0
    row = from_row + step_row
    col = from_col + step_col
    while (row, col) != (to_row, to_col):
        if grid[row][col] is not None:
            count += 1
        row += step_row
        col += step_col
    return count


def pattern_allows(grid, from_row, from_col, to_row, to_col):
    """Movement pattern check only (no check-safety test)."""
    piece = grid[from_row][from_col]
    if piece is None:
        return False
    if not (0 <= to_row < ROWS and 0 <= to_col < COLS):
        return False
    if (from_row, from_col) == (to_row, to_col):
        return False
    color = piece_color(piece)
    target = grid[to_row][to_col]
    if target is not None and piece_color(target) == color:
        return False

    d_row = to_row - from_row
    d_col = to_col - from_col
    abs_row = abs(d_row)
    abs_col = abs(d_col)
    kind = piece.upper()

    if kind == "K":
        return in_palace(to_row, to_col, color) and abs_row + abs_col == 1
    if kind == "A":
        return in_palace(to_row, to_col, color) and abs_row == 1 and abs_col == 1
    if kind == "E":
        if abs_row != 2 or abs_col != 2:
            return False
        if not on_own_side(to_row, color):
            return False
        return grid[from_row + _sign(d_row)][from_col + _sign(d_col)] is None
    if kind == "H":
        if not ((abs_row == 2 and abs_col == 1) or (abs_row == 1 and abs_col == 2)):
            return False
        if abs_row == 2:
            leg = (from_row + _sign(d_row), from_col)
        else:
            leg = (from_row, from_col + _sign(d_col))
        return grid[leg[0]][leg[1]] is None
    if kind in ("R", "C"):
        if d_row != 0 and d_col != 0:
            return False
        between = _pieces_between(grid, from_row, from_col, to_row, to_col)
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


def find_king(grid, color):
    target = "K" if color == RED else "k"
    for row in range(ROWS):
        for col in range(COLS):
            if grid[row][col] == target:
                return row, col
    return None


def kings_facing(grid):
    red_king = find_king(grid, RED)
    black_king = find_king(grid, BLACK)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    low, high = sorted((red_king[0], black_king[0]))
    for row in range(low + 1, high):
        if grid[row][col] is not None:
            return False
    return True


def is_in_check(grid, color):
    king = find_king(grid, color)
    if king is None:
        return False
    if kings_facing(grid):
        return True
    king_row, king_col = king
    for row in range(ROWS):
        for col in range(COLS):
            piece = grid[row][col]
            if piece is not None and piece_color(piece) != color:
                if pattern_allows(grid, row, col, king_row, king_col):
                    return True
    return False


def is_legal_move(grid, from_row, from_col, to_row, to_col):
    """Pattern check plus the rule that one's own general must not be left in check."""
    if not pattern_allows(grid, from_row, from_col, to_row, to_col):
        return False
    piece = grid[from_row][from_col]
    color = piece_color(piece)
    captured = grid[to_row][to_col]
    grid[to_row][to_col] = piece
    grid[from_row][from_col] = None
    try:
        illegal = is_in_check(grid, color)
    finally:
        grid[from_row][from_col] = piece
        grid[to_row][to_col] = captured
    return not illegal


def generate_legal_moves(grid, color):
    moves = []
    for from_row in range(ROWS):
        for from_col in range(COLS):
            piece = grid[from_row][from_col]
            if piece is None or piece_color(piece) != color:
                continue
            for to_row in range(ROWS):
                for to_col in range(COLS):
                    if is_legal_move(grid, from_row, from_col, to_row, to_col):
                        moves.append((from_row, from_col, to_row, to_col))
    return moves


def opposite(color):
    return BLACK if color == RED else RED


# ----- evaluation and minimax (used only for tips) -----
def evaluate(grid, root_color):
    score = 0
    for row in range(ROWS):
        for col in range(COLS):
            piece = grid[row][col]
            if piece is None:
                continue
            color = piece_color(piece)
            value = MATERIAL[piece.upper()]
            if piece.upper() == "P" and crossed_river(row, color):
                value += SOLDIER_RIVER_BONUS
            score += value if color == root_color else -value
    return score


def _apply(grid, move):
    from_row, from_col, to_row, to_col = move
    captured = grid[to_row][to_col]
    grid[to_row][to_col] = grid[from_row][from_col]
    grid[from_row][from_col] = None
    return captured


def _undo(grid, move, captured):
    from_row, from_col, to_row, to_col = move
    grid[from_row][from_col] = grid[to_row][to_col]
    grid[to_row][to_col] = captured


def _minimax(grid, to_move, root_color, depth, alpha, beta):
    moves = generate_legal_moves(grid, to_move)
    if not moves:
        return -MATE_SCORE if to_move == root_color else MATE_SCORE
    if depth <= 0:
        return evaluate(grid, root_color)
    maximizing = to_move == root_color
    best = -INF if maximizing else INF
    for move in moves:
        captured = _apply(grid, move)
        value = _minimax(grid, opposite(to_move), root_color, depth - 1, alpha, beta)
        _undo(grid, move, captured)
        if maximizing:
            best = max(best, value)
            alpha = max(alpha, best)
        else:
            best = min(best, value)
            beta = min(beta, best)
        if beta <= alpha:
            break
    return best


def suggest_best_move(grid, color, depth=2):
    """Minimax search for a hint. Returns ((from_row, from_col, to_row, to_col), score) or None."""
    moves = generate_legal_moves(grid, color)
    if not moves:
        return None
    best_move = None
    best_score = -INF
    for move in moves:
        captured = _apply(grid, move)
        score = _minimax(grid, opposite(color), color, depth - 1, -INF, INF)
        _undo(grid, move, captured)
        if score > best_score:
            best_score = score
            best_move = move
    return best_move, best_score


# ----- board -----
class XiangqiBoard:
    """10x9 board. grid[row][col]: uppercase = Red, lowercase = Black, None = empty.
    Row 0 is Black's back rank, row 9 is Red's back rank."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        back_rank = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for col, piece in enumerate(back_rank):
            self.grid[9][col] = piece
            self.grid[0][col] = piece.lower()
        self.grid[7][1] = self.grid[7][7] = "C"
        self.grid[2][1] = self.grid[2][7] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    def place_piece(self, row, col, piece):
        """piece None clears the cell."""
        self.grid[row][col] = piece

    def _cell_text(self, piece, style):
        if piece is None:
            return "+"
        if style == "compact":
            return piece
        if piece.isupper():
            return RED_NAMES[piece]
        return BLACK_NAMES[piece.upper()]

    def render(self, style="standard"):
        width = CELL_WIDTH.get(style, CELL_WIDTH["standard"])
        lines = ["    " + "".join(letter.center(width) for letter in COL_LETTERS)]
        half = COLS * width // 2
        for row in range(ROWS):
            if row == 5:
                lines.append("    " + "楚 河".center(half) + "汉 界".center(half))
            cells = "".join(
                self._cell_text(self.grid[row][col], style).center(width) for col in range(COLS)
            )
            lines.append(f"{row:>3} {cells}".rstrip())
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    PROMPT = "走子(如 h2e2 表示起点h2终点e2) / forfeit认输 / tip提示 / quit暂存退出 / help: "

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    def _current_color(self):
        return RED if len(self.tokens) % 2 == 0 else BLACK

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        if not all(0 <= v < ROWS for v in (from_row, to_row)):
            return False
        if not all(0 <= v < COLS for v in (from_col, to_col)):
            return False
        if grid[from_row][from_col] is None:
            return False
        return is_legal_move(grid, from_row, from_col, to_row, to_col)

    def _move_on_board(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        captured = grid[to_row][to_col]
        grid[to_row][to_col] = grid[from_row][from_col]
        grid[from_row][from_col] = None
        return captured

    def apply_token(self, token):
        parsed = parse_move_token(token)
        if parsed is None:
            return False
        from_row, from_col, to_row, to_col = parsed
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        if piece_color(self.board.grid[from_row][from_col]) != self._current_color():
            return False
        self._move_on_board(from_row, from_col, to_row, to_col)
        self.tokens.append(format_move_token(from_row, from_col, to_row, to_col))
        return True

    def _commit_move(self, from_row, from_col, to_row, to_col):
        mover = self.current_player()
        captured = self._move_on_board(from_row, from_col, to_row, to_col)
        token = format_move_token(from_row, from_col, to_row, to_col)
        self.tokens.append(token)
        self.recorder.record(token)
        print(f"{mover.name} 走子: {token}")
        if captured is not None and captured.upper() == "K":
            self.finish(mover, f"{mover.name} 吃掉老将获胜")
            return
        self._check_status(mover)

    def _check_status(self, mover):
        grid = self.board.grid
        next_color = self._current_color()
        if not generate_legal_moves(grid, next_color):
            if is_in_check(grid, next_color):
                self.finish(mover, f"{mover.name} 将死对方获胜")
            else:
                self.finish(mover, f"对方困毙（无合法走法），{mover.name} 获胜")
            return
        if is_in_check(grid, next_color):
            print("将军！")

    def _show_tip(self):
        recent = self.tokens[-10:]
        if recent:
            print("最近走法: " + " ".join(recent))
        else:
            print("尚无走法记录。")
        best = suggest_best_move(self.board.grid, self._current_color(), depth=2)
        if best is None:
            print("当前无合法走法。")
            return
        (from_row, from_col, to_row, to_col), score = best
        print(f"提示(minimax): 建议走 {format_move_token(from_row, from_col, to_row, to_col)}，"
              f"局面评估 {score}")

    def _print_help(self):
        print("走子格式: 起点列行+终点列行，例如 h2e2（列 a-i，行 0-9，0 为黑方底线，9 为红方底线）。")
        print("命令: forfeit 认输 | tip 提示 | quit 暂存并返回 | help 帮助")

    def render_board(self):
        return self.board.render(self._style())

    def turn_description(self):
        side = "红方(大写)" if self._current_color() == RED else "黑方(小写)"
        return f"当前回合: {self.current_player().name} 执 {side}"

    def handle_input(self, text):
        command = text.strip().lower()
        if command in ("quit", "exit", "save", "退出"):
            self.suspend()
            return
        if command in ("help", "?", "帮助"):
            self._print_help()
            return
        if command in ("forfeit", "resign", "认输"):
            loser = self.current_player()
            self.finish(self.opponent_of(loser), f"{loser.name} 认输")
            return
        if command in ("tip", "提示"):
            self._show_tip()
            return
        parsed = parse_move_token(text)
        if parsed is None:
            print("坐标格式错误，请输入起点与终点，例如 h2e2（列 a-i，行 0-9）。")
            return
        from_row, from_col, to_row, to_col = parsed
        piece = self.board.grid[from_row][from_col]
        if piece is None:
            print("起点没有棋子。")
            return
        if piece_color(piece) != self._current_color():
            print("这不是你的棋子，请重新输入。")
            return
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            print("该走法不符合棋子走法，或会使己方老将被将军。")
            return
        self._commit_move(from_row, from_col, to_row, to_col)
