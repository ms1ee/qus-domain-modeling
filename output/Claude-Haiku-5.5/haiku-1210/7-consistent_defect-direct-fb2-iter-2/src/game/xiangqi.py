"""Chinese Chess (Xiangqi) battle module with rule engine and minimax tips."""

import re

from game.base import BaseBattle

ROWS = 10
COLS = 9
INF = float("inf")
MATE_SCORE = 100000
PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "   "}
MOVE_PATTERN = re.compile(r"^([a-i])(\d)([a-i])(\d)$")
COL_LETTERS = "abcdefghi"
ORTHOGONAL = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIAGONAL = ((1, 1), (1, -1), (-1, 1), (-1, -1))
# Horse: ((row offset, col offset), (leg offset))
HORSE_JUMPS = (
    ((-2, -1), (-1, 0)), ((-2, 1), (-1, 0)),
    ((2, -1), (1, 0)), ((2, 1), (1, 0)),
    ((-1, -2), (0, -1)), ((-1, 2), (0, 1)),
    ((1, -2), (0, -1)), ((1, 2), (0, 1)),
)
# Elephant: ((row offset, col offset), (eye offset))
ELEPHANT_STEPS = (
    ((-2, -2), (-1, -1)), ((-2, 2), (-1, 1)),
    ((2, -2), (1, -1)), ((2, 2), (1, 1)),
)
HELP_TEXT = (
    "命令: 走法如 b9c7 (起点列行+终点列行，列a-i，行0-9) | tip 提示 | forfeit 认输 | "
    "save 保存退出 | help 帮助\n"
    "棋子代码: 大写=红方 小写=黑方  K将帅 A士 E象 H马 R车 C炮 P兵"
)


def is_red(piece):
    return piece.isupper()


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(red, row, col):
    rows = range(7, 10) if red else range(0, 3)
    return row in rows and 3 <= col <= 5


def crossed_river(red, row):
    return row <= 4 if red else row >= 5


class XiangqiBoard:
    """10 rows x 9 columns; grid[row][col], None = empty. Row 0 = Black's back rank."""

    def __init__(self, empty=False):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if not empty:
            self.setup_initial()

    def setup_initial(self):
        back_rank = "RHEAKAEHR"
        for col, piece in enumerate(back_rank):
            self.grid[0][col] = piece.lower()
            self.grid[9][col] = piece
        for col in (1, 7):
            self.grid[2][col] = "c"
            self.grid[7][col] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def piece_at(self, row, col):
        if not in_bounds(row, col):
            return None
        return self.grid[row][col]

    def find_king(self, red):
        target = "K" if red else "k"
        for row in range(ROWS):
            for col in range(COLS):
                if self.grid[row][col] == target:
                    return row, col
        return None

    def copy(self):
        board = XiangqiBoard(empty=True)
        board.grid = [line[:] for line in self.grid]
        return board


def pseudo_moves(board, row, col):
    """Moves that follow the piece's movement pattern (ignoring check)."""
    piece = board.grid[row][col]
    if piece is None:
        return []
    red = is_red(piece)
    kind = piece.upper()
    moves = []

    def add(r, c):
        if in_bounds(r, c):
            target = board.grid[r][c]
            if target is None or is_red(target) != red:
                moves.append((r, c))

    if kind == "K":
        for dr, dc in ORTHOGONAL:
            if in_palace(red, row + dr, col + dc):
                add(row + dr, col + dc)
    elif kind == "A":
        for dr, dc in DIAGONAL:
            if in_palace(red, row + dr, col + dc):
                add(row + dr, col + dc)
    elif kind == "E":
        for (dr, dc), (er, ec) in ELEPHANT_STEPS:
            tr, tc = row + dr, col + dc
            if not in_bounds(tr, tc):
                continue
            if (tr < 5) if red else (tr > 4):
                continue  # elephants may not cross the river
            if board.grid[row + er][col + ec] is None:  # eye must be free
                add(tr, tc)
    elif kind == "H":
        for (dr, dc), (lr, lc) in HORSE_JUMPS:
            leg_r, leg_c = row + lr, col + lc
            if in_bounds(leg_r, leg_c) and board.grid[leg_r][leg_c] is None:
                add(row + dr, col + dc)
    elif kind in ("R", "C"):
        for dr, dc in ORTHOGONAL:
            nr, nc = row + dr, col + dc
            screened = False
            while in_bounds(nr, nc):
                target = board.grid[nr][nc]
                if kind == "R":
                    if target is None:
                        moves.append((nr, nc))
                    else:
                        if is_red(target) != red:
                            moves.append((nr, nc))
                        break
                else:
                    if not screened:
                        if target is None:
                            moves.append((nr, nc))
                        else:
                            screened = True
                    elif target is not None:
                        if is_red(target) != red:
                            moves.append((nr, nc))
                        break
                nr += dr
                nc += dc
    elif kind == "P":
        forward = -1 if red else 1
        add(row + forward, col)
        if crossed_river(red, row):
            add(row, col - 1)
            add(row, col + 1)
    return moves


def kings_face(board):
    red_king = board.find_king(True)
    black_king = board.find_king(False)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    low, high = sorted((red_king[0], black_king[0]))
    for r in range(low + 1, high):
        if board.grid[r][col] is not None:
            return False
    return True


def is_in_check(board, red):
    king = board.find_king(red)
    if king is None:
        return True
    if kings_face(board):
        return True
    for r in range(ROWS):
        for c in range(COLS):
            piece = board.grid[r][c]
            if piece is not None and is_red(piece) != red:
                if king in pseudo_moves(board, r, c):
                    return True
    return False


def _leaves_king_safe(board, fr, fc, tr, tc):
    piece = board.grid[fr][fc]
    sim = board.copy()
    sim.place_piece(tr, tc, piece)
    sim.place_piece(fr, fc, None)
    return not is_in_check(sim, is_red(piece))


def is_legal_move(board, fr, fc, tr, tc):
    if not in_bounds(fr, fc) or not in_bounds(tr, tc):
        return False
    if board.grid[fr][fc] is None:
        return False
    if (tr, tc) not in pseudo_moves(board, fr, fc):
        return False
    return _leaves_king_safe(board, fr, fc, tr, tc)


def legal_moves_for(board, red):
    result = []
    for r in range(ROWS):
        for c in range(COLS):
            piece = board.grid[r][c]
            if piece is None or is_red(piece) != red:
                continue
            for tr, tc in pseudo_moves(board, r, c):
                if _leaves_king_safe(board, r, c, tr, tc):
                    result.append((r, c, tr, tc))
    return result


def evaluate(board, root_red):
    """Material evaluation from the perspective of root_red (positive = favourable)."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = board.grid[r][c]
            if piece is None:
                continue
            red = is_red(piece)
            value = PIECE_VALUES[piece.upper()]
            if piece.upper() == "P" and crossed_river(red, r):
                value += 10
            score += value if red == root_red else -value
    return score


def _after_move(board, fr, fc, tr, tc):
    child = board.copy()
    piece = child.grid[fr][fc]
    child.place_piece(tr, tc, piece)
    child.place_piece(fr, fc, None)
    return child


def _alphabeta(board, depth, red_to_move, root_red, alpha, beta):
    if board.find_king(root_red) is None:
        return -MATE_SCORE
    if board.find_king(not root_red) is None:
        return MATE_SCORE
    if depth == 0:
        return evaluate(board, root_red)
    moves = legal_moves_for(board, red_to_move)
    if not moves:
        return -MATE_SCORE if red_to_move == root_red else MATE_SCORE
    if red_to_move == root_red:
        best = -INF
        for fr, fc, tr, tc in moves:
            score = _alphabeta(_after_move(board, fr, fc, tr, tc), depth - 1,
                               not red_to_move, root_red, alpha, beta)
            best = max(best, score)
            alpha = max(alpha, best)
            if alpha >= beta:
                break
        return best
    best = INF
    for fr, fc, tr, tc in moves:
        score = _alphabeta(_after_move(board, fr, fc, tr, tc), depth - 1,
                           not red_to_move, root_red, alpha, beta)
        best = min(best, score)
        beta = min(beta, best)
        if alpha >= beta:
            break
    return best


def best_move(board, red, depth=2):
    """Minimax (alpha-beta) search for tips. Returns ((fr, fc, tr, tc), score) or (None, 0)."""
    best = None
    best_score = -INF
    for move in legal_moves_for(board, red):
        child = _after_move(board, *move)
        score = _alphabeta(child, depth - 1, not red, red, -INF, INF)
        if score > best_score:
            best_score = score
            best = move
    if best is None:
        return None, 0
    return best, int(best_score)


class XiangqiGame(BaseBattle):
    GAME_TYPE = "xiangqi"
    SIDE_NAMES = ("红方", "黑方")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _red_to_move(self):
        return self.side_to_move() == 0

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return is_legal_move(self.board, from_row, from_col, to_row, to_col)

    @staticmethod
    def _coords(match):
        from_col = ord(match.group(1)) - ord("a")
        from_row = int(match.group(2))
        to_col = ord(match.group(3)) - ord("a")
        to_row = int(match.group(4))
        return from_row, from_col, to_row, to_col

    @staticmethod
    def _format_token(fr, fc, tr, tc):
        return f"{COL_LETTERS[fc]}{fr}{COL_LETTERS[tc]}{tr}"

    def _apply_token(self, token):
        match = MOVE_PATTERN.match(token.strip().lower())
        if not match:
            return False
        fr, fc, tr, tc = self._coords(match)
        piece = self.board.piece_at(fr, fc)
        if piece is None or is_red(piece) != self._red_to_move():
            return False
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        return True

    def _show_tip(self):
        red = self._red_to_move()
        move, score = best_move(self.board, red, depth=2)
        if move is None:
            self.message = "当前无合法走法。"
            return
        token = self._format_token(*move)
        self.message = (f"【提示】极小极大搜索(深度2)推荐走法: {token}，"
                        f"局面评估 {score:+d}（正值对当前方有利）。")

    # ------------------------------------------------------------------
    # Display
    # ------------------------------------------------------------------
    def render(self):
        style = self.config.get_board_style()
        sep = SEPARATORS.get(style, SEPARATORS["standard"])
        lines = ["   " + sep.join(COL_LETTERS)]
        for r in range(ROWS):
            cells = sep.join(piece if piece else "." for piece in self.board.grid[r])
            lines.append(f"{r:>2} {cells}")
            if r == 4:
                lines.append("   ~~~~~~ 楚 河 ~~~~~~      ~~~~~~ 汉 界 ~~~~~~")
            elif style == "expanded" and r < ROWS - 1:
                lines.append("")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Input handling
    # ------------------------------------------------------------------
    def handle_input(self, text):
        if self.finished:
            return
        command = text.strip().lower().replace(" ", "")
        if command in ("forfeit", "resign"):
            self.message = "已认输。"
            self._finish(1 - self.side_to_move(), "认输")
            return
        if command in ("save", "exit"):
            self.exit_requested = True
            return
        if command in ("help", "?"):
            self.message = HELP_TEXT
            return
        if command == "tip":
            self._show_tip()
            return

        match = MOVE_PATTERN.match(command)
        if not match:
            self.message = "格式错误！请输入如 b9c7 的走法（列a-i，行0-9）。"
            return
        fr, fc, tr, tc = self._coords(match)
        piece = self.board.piece_at(fr, fc)
        if piece is None:
            self.message = "起点没有棋子。"
            return
        if is_red(piece) != self._red_to_move():
            self.message = "该棋子不属于当前走棋方。"
            return
        if not self._is_valid_move(fr, fc, tr, tc):
            self.message = "非法走法：该棋子不能这样走，或走后己方将帅会被照面/被将军。"
            return

        side = self.side_to_move()
        captured = self.board.piece_at(tr, tc)
        token = self._format_token(fr, fc, tr, tc)
        self._apply_token(token)
        self._commit_token(token)

        if captured is not None and captured.upper() == "K":
            self._finish(side, "吃掉对方将帅")
            return

        next_red = self._red_to_move()
        if is_in_check(self.board, next_red):
            self.message = "将军！"
        if not legal_moves_for(self.board, next_red):
            self._finish(side, "对方无合法走法（将死或困毙），判负")
