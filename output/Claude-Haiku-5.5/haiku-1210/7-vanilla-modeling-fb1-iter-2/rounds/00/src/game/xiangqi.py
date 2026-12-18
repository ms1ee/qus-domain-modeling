"""Chinese Chess (Xiangqi) battle module: rule engine, minimax tips and game flow."""
import re
from dataclasses import dataclass

from game.base import BaseBattle
from utils.display import render_board

ROWS = 10
COLUMNS = 9
MOVE_LIMIT = 120
TIP_WINDOW = 10
MATE_SCORE = 100000
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
PIECE_CODES = "KAEHRCP"
RIVER_MARKER = "楚河        漢界"
_MOVE_PATTERN = re.compile(r"([a-i])([0-9])\s*-?\s*([a-i])([0-9])")
_DIAGONALS = ((1, 1), (1, -1), (-1, 1), (-1, -1))
_ORTHOGONALS = ((1, 0), (-1, 0), (0, 1), (0, -1))
_HORSE_MOVES = ((2, 1), (2, -1), (-2, 1), (-2, -1), (1, 2), (1, -2), (-1, 2), (-1, -2))


@dataclass
class Evaluation:
    score: float
    suggested_move: str
    search_depth: int


def square_name(row, col):
    return f"{chr(ord('a') + col)}{row}"


def parse_move_text(text):
    """Parse 'b2e2', 'b2 e2' or 'b2-e2' into (from_row, from_col, to_row, to_col)."""
    if not isinstance(text, str):
        return None
    match = _MOVE_PATTERN.fullmatch(text.strip().lower())
    if match is None:
        return None
    from_col = ord(match.group(1)) - ord("a")
    from_row = int(match.group(2))
    to_col = ord(match.group(3)) - ord("a")
    to_row = int(match.group(4))
    return from_row, from_col, to_row, to_col


# ---------------------------------------------------------------- rule engine
def in_board(row, col):
    return 0 <= row < ROWS and 0 <= col < COLUMNS


def in_palace(row, col, red):
    rows = (7, 8, 9) if red else (0, 1, 2)
    return row in rows and 3 <= col <= 5


def _is_friend(piece, red):
    return piece is not None and piece.isupper() == red


def pseudo_targets(grid, row, col):
    """Squares a piece can reach by its movement rules, ignoring self-check."""
    piece = grid[row][col]
    if piece is None:
        return []
    red = piece.isupper()
    kind = piece.upper()
    targets = []

    def add(r, c):
        if in_board(r, c) and not _is_friend(grid[r][c], red):
            targets.append((r, c))

    if kind == "K":
        for d_row, d_col in _ORTHOGONALS:
            if in_palace(row + d_row, col + d_col, red):
                add(row + d_row, col + d_col)
    elif kind == "A":
        for d_row, d_col in _DIAGONALS:
            if in_palace(row + d_row, col + d_col, red):
                add(row + d_row, col + d_col)
    elif kind == "E":
        for d_row, d_col in _DIAGONALS:
            t_row, t_col = row + 2 * d_row, col + 2 * d_col
            if not in_board(t_row, t_col):
                continue
            if (red and t_row < 5) or (not red and t_row > 4):
                continue  # elephants may not cross the river
            if grid[row + d_row][col + d_col] is not None:
                continue  # blocked elephant eye
            add(t_row, t_col)
    elif kind == "H":
        for d_row, d_col in _HORSE_MOVES:
            t_row, t_col = row + d_row, col + d_col
            if not in_board(t_row, t_col):
                continue
            if abs(d_row) == 2:
                leg_row, leg_col = row + d_row // 2, col
            else:
                leg_row, leg_col = row, col + d_col // 2
            if grid[leg_row][leg_col] is not None:
                continue  # blocked horse leg
            add(t_row, t_col)
    elif kind in ("R", "C"):
        for d_row, d_col in _ORTHOGONALS:
            r, c = row + d_row, col + d_col
            screen = False
            while in_board(r, c):
                occupant = grid[r][c]
                if kind == "R":
                    add(r, c)
                    if occupant is not None:
                        break
                elif not screen:
                    if occupant is None:
                        add(r, c)
                    else:
                        screen = True
                elif occupant is not None:
                    add(r, c)
                    break
                r += d_row
                c += d_col
    elif kind == "P":
        forward = -1 if red else 1
        add(row + forward, col)
        crossed = row <= 4 if red else row >= 5
        if crossed:
            add(row, col - 1)
            add(row, col + 1)
    return targets


def find_king(grid, red):
    target = "K" if red else "k"
    for row in range(ROWS):
        for col in range(COLUMNS):
            if grid[row][col] == target:
                return row, col
    return None


def kings_face(grid):
    red_king = find_king(grid, True)
    black_king = find_king(grid, False)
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


def is_attacked(grid, row, col, by_red):
    for r in range(ROWS):
        for c in range(COLUMNS):
            piece = grid[r][c]
            if piece is not None and piece.isupper() == by_red:
                if (row, col) in pseudo_targets(grid, r, c):
                    return True
    return False


def in_check(grid, red):
    king = find_king(grid, red)
    if king is None:
        return False
    return is_attacked(grid, king[0], king[1], not red)


def _leaves_king_safe(grid, from_row, from_col, to_row, to_col):
    piece = grid[from_row][from_col]
    red = piece.isupper()
    captured = grid[to_row][to_col]
    grid[to_row][to_col] = piece
    grid[from_row][from_col] = None
    try:
        return not in_check(grid, red) and not kings_face(grid)
    finally:
        grid[from_row][from_col] = piece
        grid[to_row][to_col] = captured


def is_legal_move(grid, from_row, from_col, to_row, to_col):
    if not (in_board(from_row, from_col) and in_board(to_row, to_col)):
        return False
    piece = grid[from_row][from_col]
    if piece is None:
        return False
    if (to_row, to_col) not in pseudo_targets(grid, from_row, from_col):
        return False
    return _leaves_king_safe(grid, from_row, from_col, to_row, to_col)


def legal_moves(grid, red):
    moves = []
    for row in range(ROWS):
        for col in range(COLUMNS):
            piece = grid[row][col]
            if piece is None or piece.isupper() != red:
                continue
            for to_row, to_col in pseudo_targets(grid, row, col):
                if _leaves_king_safe(grid, row, col, to_row, to_col):
                    moves.append((row, col, to_row, to_col))
    return moves


def has_legal_moves(grid, red):
    return len(legal_moves(grid, red)) > 0


# ---------------------------------------------------------------- minimax
def evaluate_material(grid):
    """Material balance from Red's perspective."""
    score = 0
    for line in grid:
        for piece in line:
            if piece is None:
                continue
            value = PIECE_VALUES[piece.upper()]
            score += value if piece.isupper() else -value
    return score


def _apply(grid, from_row, from_col, to_row, to_col):
    captured = grid[to_row][to_col]
    grid[to_row][to_col] = grid[from_row][from_col]
    grid[from_row][from_col] = None
    return captured


def _undo(grid, from_row, from_col, to_row, to_col, captured):
    grid[from_row][from_col] = grid[to_row][to_col]
    grid[to_row][to_col] = captured


def minimax(grid, red_to_move, depth, alpha, beta):
    """Alpha-beta minimax; returns the score from Red's perspective."""
    if depth == 0:
        return evaluate_material(grid)
    moves = legal_moves(grid, red_to_move)
    if not moves:
        # side to move has no legal move: it loses (checkmate or stalemate)
        return -(MATE_SCORE + depth) if red_to_move else (MATE_SCORE + depth)
    if red_to_move:
        best = float("-inf")
        for move in moves:
            captured = _apply(grid, *move)
            try:
                score = minimax(grid, False, depth - 1, alpha, beta)
            finally:
                _undo(grid, *move, captured)
            best = max(best, score)
            alpha = max(alpha, best)
            if beta <= alpha:
                break
        return best
    best = float("inf")
    for move in moves:
        captured = _apply(grid, *move)
        try:
            score = minimax(grid, True, depth - 1, alpha, beta)
        finally:
            _undo(grid, *move, captured)
        best = min(best, score)
        beta = min(beta, best)
        if beta <= alpha:
            break
    return best


def best_move(grid, red_to_move, depth=2):
    """Search the current position and return the best Evaluation for the side to move."""
    moves = legal_moves(grid, red_to_move)
    if not moves:
        score = -MATE_SCORE if red_to_move else MATE_SCORE
        return Evaluation(float(score), "", depth)
    best_score = float("-inf") if red_to_move else float("inf")
    best = None
    alpha, beta = float("-inf"), float("inf")
    for move in moves:
        captured = _apply(grid, *move)
        try:
            score = minimax(grid, not red_to_move, depth - 1, alpha, beta)
        finally:
            _undo(grid, *move, captured)
        if red_to_move:
            if score > best_score:
                best_score, best = score, move
            alpha = max(alpha, score)
        else:
            if score < best_score:
                best_score, best = score, move
            beta = min(beta, score)
    from_row, from_col, to_row, to_col = best
    notation = square_name(from_row, from_col) + square_name(to_row, to_col)
    return Evaluation(float(best_score), notation, depth)


# ---------------------------------------------------------------- board
class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 is Black's back rank, row 9 is Red's."""

    def __init__(self):
        self.rows = ROWS
        self.columns = COLUMNS
        self.grid = [[None] * COLUMNS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        back = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for col, piece in enumerate(back):
            self.grid[9][col] = piece
            self.grid[0][col] = piece.lower()
        self.grid[7][1] = self.grid[7][7] = "C"
        self.grid[2][1] = self.grid[2][7] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    def place_piece(self, row, col, piece):
        if not in_board(row, col):
            raise ValueError("position out of range")
        if piece is None:
            self.grid[row][col] = None
            return
        if len(piece) != 1 or piece.upper() not in PIECE_CODES:
            raise ValueError(f"unknown xiangqi piece: {piece!r}")
        self.grid[row][col] = piece

    def move_piece(self, from_row, from_col, to_row, to_col):
        return _apply(self.grid, from_row, from_col, to_row, to_col)


class XiangqiGame(BaseBattle):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    def side_label(self, is_first):
        return "红方" if is_first else "黑方"

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    def _red_to_move(self):
        return len(self.history) % 2 == 0

    # ------------------------------------------------------------ moves
    def try_move(self, text):
        parsed = parse_move_text(text)
        if parsed is None:
            return False, "走法格式错误，请使用如 b2e2 或 b2 e2 的格式（列 a-i，行 0-9）。"
        from_row, from_col, to_row, to_col = parsed
        red_turn = self._red_to_move()
        piece = self.board.grid[from_row][from_col]
        if piece is None:
            return False, "起点没有棋子。"
        if piece.isupper() != red_turn:
            return False, "这不是你的棋子。"
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False, "走法不合法（不符合棋子走法规则，或会导致己方被将军/王对面）。"
        mover = self.current_player()
        notation = square_name(from_row, from_col) + square_name(to_row, to_col)
        captured = self.board.move_piece(from_row, from_col, to_row, to_col)
        self._commit(notation, (from_row, from_col, to_row, to_col, captured))

        grid = self.board.grid
        opponent_red = not red_turn
        messages = []
        if in_check(grid, opponent_red):
            messages.append("将军！")
        if not has_legal_moves(grid, opponent_red):
            if in_check(grid, opponent_red):
                self.finish(mover, "checkmate")
                return True, f"将死！{mover.name} 获胜。"
            self.finish(mover, "stalemate")
            return True, f"困毙（无棋可走）！{mover.name} 获胜。"
        if len(self.history) >= MOVE_LIMIT:
            self.finish(None, "draw_move_limit")
            return True, "达到最大步数，和棋。"
        return True, " ".join(messages) or f"{notation} 走子成功。"

    def _apply_notation(self, notation):
        parsed = parse_move_text(notation)
        if parsed is None:
            raise ValueError(f"invalid notation: {notation!r}")
        from_row, from_col, to_row, to_col = parsed
        piece = self.board.grid[from_row][from_col]
        if piece is None or piece.isupper() != self._red_to_move():
            raise ValueError(f"wrong piece for replayed move: {notation!r}")
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            raise ValueError(f"illegal replayed move: {notation!r}")
        captured = self.board.move_piece(from_row, from_col, to_row, to_col)
        return from_row, from_col, to_row, to_col, captured

    def _revert_move(self, info):
        from_row, from_col, to_row, to_col, captured = info
        piece = self.board.grid[to_row][to_col]
        self.board.grid[from_row][from_col] = piece
        self.board.grid[to_row][to_col] = captured

    # ------------------------------------------------------------ tips
    def tip_text(self):
        threshold = MOVE_LIMIT - TIP_WINDOW
        if len(self.history) < threshold:
            return f"提示仅在最后 {TIP_WINDOW} 步阶段提供（当前已下 {len(self.history)} 手）。"
        evaluation = best_move(self.board.grid, self._red_to_move(), depth=2)
        if not evaluation.suggested_move:
            return "当前无合法走法。"
        return (f"[提示] 建议走法 {evaluation.suggested_move}，评估分数 {evaluation.score:.0f}"
                f"（搜索深度 {evaluation.search_depth}）")

    def help_text(self):
        return ("走法示例: b2e2 或 b2 e2（列 a-i，行 0-9）| undo 撤销上一步 | resign 认输 | "
                "save 保存并返回 | tip 提示（最后10步） | help 帮助")

    # ------------------------------------------------------------ display
    def render(self):
        cells = [[piece if piece else "." for piece in line] for line in self.board.grid]
        row_labels = [str(index) for index in range(ROWS)]
        col_labels = [chr(ord("a") + index) for index in range(COLUMNS)]
        return render_board(row_labels, col_labels, cells, self._display_style(),
                            extra_lines={4: "   " + RIVER_MARKER})
