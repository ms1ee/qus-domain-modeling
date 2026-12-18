"""Chinese chess (xiangqi): board, movement rule engine, minimax tips and game flow."""

import re
import time

ROWS = 10
COLS = 9
RED = "R"
BLACK = "B"
COL_LABELS = "abcdefghi"
PIECE_DISPLAY = {
    "K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵",
    "k": "將", "a": "士", "e": "象", "h": "馬", "r": "車", "c": "砲", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MATE_SCORE = 100000
ORTHOGONAL = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIAGONAL = ((1, 1), (1, -1), (-1, 1), (-1, -1))
HORSE_STEPS = (
    ((2, 1), (1, 0)), ((2, -1), (1, 0)), ((-2, 1), (-1, 0)), ((-2, -1), (-1, 0)),
    ((1, 2), (0, 1)), ((1, -2), (0, -1)), ((-1, 2), (0, 1)), ((-1, -2), (0, -1)),
)
MOVE_PATTERN = re.compile(r"([a-iA-I])(\d)\s*[-\s]?\s*([a-iA-I])(\d)")
TOKEN_PATTERN = re.compile(r"(\d+),(\d+)>(\d+),(\d+)")
RESULT_TEXT = {
    "checkmate": "将死",
    "stalemate": "困毙",
    "forfeit": "认输",
    "king_captured": "吃将",
}
HELP_TEXT = ("走法格式如 b2 b4（列 a-i，行 0-9，行0为黑方底线）；"
             "命令：提示/tip，认输/forfeit，退出/quit，帮助/help")


def side_of(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opponent(side):
    return BLACK if side == RED else RED


def in_palace(side, row, col):
    if not 3 <= col <= 5:
        return False
    if side == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def crossed_river(side, row):
    if side == RED:
        return row <= 4
    return row >= 5


class XiangqiBoard:
    """10x9 board. grid[row][col] holds a piece code or None.

    Uppercase = Red, lowercase = Black. K king, A advisor, E elephant,
    H horse, R chariot, C cannon, P soldier. Row 0 is Black's back rank.
    """

    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    @staticmethod
    def in_bounds(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError("position out of range")
        self.grid[row][col] = piece

    def setup_initial(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        for col, piece in enumerate("rheakaehr"):
            self.grid[0][col] = piece
            self.grid[9][col] = piece.upper()
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def pieces(self, side=None):
        for row in range(ROWS):
            for col in range(COLS):
                piece = self.grid[row][col]
                if piece is not None and (side is None or side_of(piece) == side):
                    yield row, col, piece

    def find_king(self, side):
        for row, col, piece in self.pieces(side):
            if piece.upper() == "K":
                return (row, col)
        return None

    def copy(self):
        board = XiangqiBoard(setup=False)
        board.grid = [list(row) for row in self.grid]
        return board

    def render(self, style="standard"):
        sep = {"compact": "", "standard": " ", "expanded": "   "}.get(style, " ")
        lines = ["    " + sep.join(COL_LABELS)]
        for row in range(ROWS):
            cells = []
            for col in range(COLS):
                piece = self.grid[row][col]
                cells.append(PIECE_DISPLAY[piece] if piece else "·")
            lines.append("%2d  " % row + sep.join(cells))
            if row == 4:
                lines.append("    楚  河" + " " * 13 + "汉  界")
        return "\n".join(lines)


# ----- movement rule engine ------------------------------------------------

def pseudo_moves(board, row, col):
    """Destinations allowed by the piece's movement pattern (ignores self-check)."""
    piece = board.get_piece(row, col)
    if piece is None:
        return []
    side = side_of(piece)
    kind = piece.upper()
    targets = []

    def consider(t_row, t_col):
        if not board.in_bounds(t_row, t_col):
            return
        target = board.get_piece(t_row, t_col)
        if target is None or side_of(target) != side:
            targets.append((t_row, t_col))

    if kind == "K":
        for d_row, d_col in ORTHOGONAL:
            if in_palace(side, row + d_row, col + d_col):
                consider(row + d_row, col + d_col)
    elif kind == "A":
        for d_row, d_col in DIAGONAL:
            if in_palace(side, row + d_row, col + d_col):
                consider(row + d_row, col + d_col)
    elif kind == "E":
        for d_row, d_col in DIAGONAL:
            t_row, t_col = row + 2 * d_row, col + 2 * d_col
            if (board.in_bounds(t_row, t_col)
                    and board.get_piece(row + d_row, col + d_col) is None
                    and not crossed_river(side, t_row)):
                consider(t_row, t_col)
    elif kind == "H":
        for (d_row, d_col), (leg_row, leg_col) in HORSE_STEPS:
            if board.get_piece(row + leg_row, col + leg_col) is None:
                consider(row + d_row, col + d_col)
    elif kind == "R":
        for d_row, d_col in ORTHOGONAL:
            t_row, t_col = row + d_row, col + d_col
            while board.in_bounds(t_row, t_col):
                target = board.get_piece(t_row, t_col)
                if target is None:
                    targets.append((t_row, t_col))
                else:
                    if side_of(target) != side:
                        targets.append((t_row, t_col))
                    break
                t_row += d_row
                t_col += d_col
    elif kind == "C":
        for d_row, d_col in ORTHOGONAL:
            t_row, t_col = row + d_row, col + d_col
            screened = False
            while board.in_bounds(t_row, t_col):
                target = board.get_piece(t_row, t_col)
                if not screened:
                    if target is None:
                        targets.append((t_row, t_col))
                    else:
                        screened = True
                elif target is not None:
                    if side_of(target) != side:
                        targets.append((t_row, t_col))
                    break
                t_row += d_row
                t_col += d_col
    elif kind == "P":
        forward = -1 if side == RED else 1
        consider(row + forward, col)
        if crossed_river(side, row):
            consider(row, col - 1)
            consider(row, col + 1)
    return targets


def is_attacked(board, row, col, by_side):
    for r_row, r_col, _ in list(board.pieces(by_side)):
        if (row, col) in pseudo_moves(board, r_row, r_col):
            return True
    return False


def kings_face(board):
    """True when the two generals stare at each other with no piece between."""
    red_king = board.find_king(RED)
    black_king = board.find_king(BLACK)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    low, high = sorted((red_king[0], black_king[0]))
    for row in range(low + 1, high):
        if board.get_piece(row, col) is not None:
            return False
    return True


def in_check(board, side):
    """True only when the side's king exists and is attacked.

    A side without a king (e.g. a partial test position) is not considered in check.
    """
    king = board.find_king(side)
    if king is None:
        return False
    return is_attacked(board, king[0], king[1], opponent(side))


def _simulate(board, from_row, from_col, to_row, to_col):
    piece = board.grid[from_row][from_col]
    captured = board.grid[to_row][to_col]
    board.grid[to_row][to_col] = piece
    board.grid[from_row][from_col] = None
    return piece, captured


def _restore(board, from_row, from_col, to_row, to_col, piece, captured):
    board.grid[from_row][from_col] = piece
    board.grid[to_row][to_col] = captured


def _kings_safe_after(board, from_row, from_col, to_row, to_col):
    """The generals must not face each other after the move."""
    piece, captured = _simulate(board, from_row, from_col, to_row, to_col)
    try:
        return not kings_face(board)
    finally:
        _restore(board, from_row, from_col, to_row, to_col, piece, captured)


def _leaves_king_safe(board, from_row, from_col, to_row, to_col, side):
    """The mover's own general must not be attacked after the move."""
    piece, captured = _simulate(board, from_row, from_col, to_row, to_col)
    try:
        safe = not in_check(board, side) and not kings_face(board)
    finally:
        _restore(board, from_row, from_col, to_row, to_col, piece, captured)
    return safe


def is_legal_move(board, from_row, from_col, to_row, to_col):
    """Movement-pattern legality: pattern, blocking, no own-piece capture,
    and the generals may not face each other after the move."""
    if not (board.in_bounds(from_row, from_col) and board.in_bounds(to_row, to_col)):
        return False
    piece = board.get_piece(from_row, from_col)
    if piece is None:
        return False
    side = side_of(piece)
    target = board.get_piece(to_row, to_col)
    if target is not None and side_of(target) == side:
        return False
    if (to_row, to_col) not in pseudo_moves(board, from_row, from_col):
        return False
    return _kings_safe_after(board, from_row, from_col, to_row, to_col)


def is_strictly_legal_move(board, from_row, from_col, to_row, to_col):
    """Pattern legality plus the rule that one's own general may not be left in check."""
    if not is_legal_move(board, from_row, from_col, to_row, to_col):
        return False
    side = side_of(board.get_piece(from_row, from_col))
    return _leaves_king_safe(board, from_row, from_col, to_row, to_col, side)


def all_legal_moves(board, side):
    moves = []
    for row, col, _ in list(board.pieces(side)):
        for t_row, t_col in pseudo_moves(board, row, col):
            if _leaves_king_safe(board, row, col, t_row, t_col, side):
                moves.append((row, col, t_row, t_col))
    return moves


# ----- evaluation and minimax (tips only) ---------------------------------

def evaluate(board):
    """Material evaluation from Red's perspective."""
    score = 0
    for row, col, piece in board.pieces():
        side = side_of(piece)
        value = PIECE_VALUES[piece.upper()]
        if piece.upper() == "P" and crossed_river(side, row):
            value += 10
        score += value if side == RED else -value
    return score


def _apply_move(board, from_row, from_col, to_row, to_col):
    piece = board.grid[from_row][from_col]
    captured = board.grid[to_row][to_col]
    board.grid[to_row][to_col] = piece
    board.grid[from_row][from_col] = None
    return captured


def _undo_move(board, from_row, from_col, to_row, to_col, captured):
    board.grid[from_row][from_col] = board.grid[to_row][to_col]
    board.grid[to_row][to_col] = captured


def minimax(board, depth, side):
    """Minimax value of the position with `side` to move, from Red's perspective."""
    if depth <= 0:
        return evaluate(board)
    moves = all_legal_moves(board, side)
    if not moves:
        return -MATE_SCORE if side == RED else MATE_SCORE
    next_side = opponent(side)
    if side == RED:
        best = float("-inf")
        for move in moves:
            captured = _apply_move(board, *move)
            best = max(best, minimax(board, depth - 1, next_side))
            _undo_move(board, *move, captured)
        return best
    best = float("inf")
    for move in moves:
        captured = _apply_move(board, *move)
        best = min(best, minimax(board, depth - 1, next_side))
        _undo_move(board, *move, captured)
    return best


def best_move(board, side, depth=2):
    """Best move for `side` by minimax search. Returns (move, score) or None."""
    moves = all_legal_moves(board, side)
    if not moves:
        return None
    next_side = opponent(side)
    best = None
    best_score = None
    for move in moves:
        captured = _apply_move(board, *move)
        score = minimax(board, depth - 1, next_side)
        _undo_move(board, *move, captured)
        if best is None or (side == RED and score > best_score) or (side == BLACK and score < best_score):
            best, best_score = move, score
    return best, best_score


def _label(row, col):
    return "%s%d" % (COL_LABELS[col], row)


class XiangqiGame:
    """A Xiangqi match. player1 plays Red and moves first; player2 plays Black."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.current_side = RED
        self.history = []  # entries: (from_row, from_col, to_row, to_col, captured)
        self.operation_log = []
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.result = ""
        self.last_tip = ""

    def player_of(self, side):
        return self.player1 if side == RED else self.player2

    def current_player(self):
        return self.player_of(self.current_side)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Movement-pattern legality (pattern, blocking, kings not facing)."""
        return is_legal_move(self.board, from_row, from_col, to_row, to_col)

    @staticmethod
    def parse_move(text):
        """Parse 'b2 b4', 'b2-b4' or 'b2b4' into (from_row, from_col, to_row, to_col)."""
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.fullmatch(text.strip())
        if match is None:
            return None
        from_col = COL_LABELS.index(match.group(1).lower())
        to_col = COL_LABELS.index(match.group(3).lower())
        return (int(match.group(2)), from_col, int(match.group(4)), to_col)

    def _apply(self, from_row, from_col, to_row, to_col):
        """Apply a move without validation. Returns (mover_side, captured piece)."""
        piece = self.board.get_piece(from_row, from_col)
        captured = self.board.get_piece(to_row, to_col)
        self.board.place_piece(to_row, to_col, piece)
        self.board.place_piece(from_row, from_col, None)
        self.history.append((from_row, from_col, to_row, to_col, captured))
        mover_side = side_of(piece)
        self.current_side = opponent(mover_side)
        return mover_side, captured

    def move_sequence_text(self):
        return ";".join("%d,%d>%d,%d" % (fr, fc, tr, tc) for fr, fc, tr, tc, _ in self.history)

    def _ensure_record(self):
        if self.game_id is None and self.db_manager is not None:
            self.start_time = time.time()
            self.game_id = self.db_manager.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time
            )

    def _maybe_cache(self, force=False):
        if self.game_id is None or self.db_manager is None or not self.history:
            return
        if force or len(self.history) % 5 == 0:
            self.db_manager.cache_moves(
                self.game_id, self.move_sequence_text(), len(self.history), time.time()
            )

    def save_progress(self):
        self._maybe_cache(force=True)

    def _finish(self, winner, result):
        self.finished = True
        self.winner = winner
        self.result = result
        if self.game_id is not None and self.db_manager is not None:
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                time.time(),
                len(self.history),
                self.move_sequence_text(),
                result=result,
            )

    def make_move(self, from_row, from_col, to_row, to_col):
        """Move a piece for the side to move. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束。"
        piece = self.board.get_piece(from_row, from_col)
        if piece is None:
            return False, "起点没有棋子。"
        if side_of(piece) != self.current_side:
            return False, "这不是你的棋子，请选择己方棋子。"
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False, "走法不合规。"
        if not is_strictly_legal_move(self.board, from_row, from_col, to_row, to_col):
            return False, "走法不合规：己方将帅会被将军。"
        self._ensure_record()
        mover_side, captured = self._apply(from_row, from_col, to_row, to_col)
        mover = self.player_of(mover_side)
        move_text = "%s -> %s" % (_label(from_row, from_col), _label(to_row, to_col))
        self.operation_log.append("%s: %s" % (mover.name, move_text))
        self._maybe_cache()

        if captured is not None and captured.upper() == "K":
            self._finish(mover, "king_captured")
            return True, "%s 吃将，获胜！" % mover.name

        next_side = self.current_side
        if not all_legal_moves(self.board, next_side):
            if in_check(self.board, next_side):
                self._finish(mover, "checkmate")
                return True, "%s 将死对方，获胜！" % mover.name
            self._finish(mover, "stalemate")
            return True, "对方无子可动（困毙），%s 获胜！" % mover.name

        message = "%s 走子 %s。" % (mover.name, move_text)
        if in_check(self.board, next_side):
            message += " 将军！"
        return True, message

    def forfeit(self, player=None):
        if self.finished:
            return False, "对局已结束。"
        loser = player or self.current_player()
        winner = self.player2 if loser is self.player1 else self.player1
        self.operation_log.append("%s 认输" % loser.name)
        self._finish(winner, "forfeit")
        return True, "%s 认输，%s 获胜。" % (loser.name, winner.name)

    def get_tip(self):
        """Suggest a move for the side to move using a depth-2 minimax search."""
        result = best_move(self.board, self.current_side, depth=2)
        if result is None:
            self.last_tip = "当前没有合法走法。"
            return self.last_tip
        (from_row, from_col, to_row, to_col), score = result
        self.last_tip = "建议走法: %s -> %s（评估 %+d）" % (
            _label(from_row, from_col), _label(to_row, to_col), score)
        return self.last_tip

    @classmethod
    def from_record(cls, record, player1, player2, db_manager, config_manager):
        """Rebuild an unfinished game from a database record by replaying its moves."""
        game = cls(player1, player2, db_manager, config_manager)
        game.game_id = record["game_id"]
        game.start_time = record.get("start_time")
        for token in (record.get("move_sequence") or "").split(";"):
            match = TOKEN_PATTERN.fullmatch(token)
            if match is None:
                continue
            from_row, from_col, to_row, to_col = (int(value) for value in match.groups())
            piece = game.board.get_piece(from_row, from_col)
            if piece is None or side_of(piece) != game.current_side:
                continue
            if is_strictly_legal_move(game.board, from_row, from_col, to_row, to_col):
                game._apply(from_row, from_col, to_row, to_col)
        return game

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get("board_style", "standard")

    def summary(self):
        outcome = "胜者：%s" % self.winner.name if self.winner is not None else "结果：平局"
        return "对局结束（%s）。%s，共 %d 手。" % (
            RESULT_TEXT.get(self.result, self.result), outcome, len(self.history))

    def play(self, input_func=input, output_func=print):
        """Run the interactive loop. Returns True if finished, False if suspended."""
        style = self._style()
        output_func("中国象棋对局开始！红方先手，黑方后手。")
        output_func(HELP_TEXT)
        while not self.finished:
            output_func(self.board.render(style))
            side_name = "红方" if self.current_side == RED else "黑方"
            output_func("第 %d 手 | 轮到 %s（%s）" % (
                len(self.history) + 1, self.current_player().name, side_name))
            if in_check(self.board, self.current_side):
                output_func("当前方被将军！")
            try:
                raw = input_func("> ")
            except (EOFError, KeyboardInterrupt):
                raw = "quit"
            command = (raw or "").strip().lower()
            if command in ("quit", "退出", "exit"):
                self.save_progress()
                output_func("对局已暂停并保存，可在【继续对局】中恢复。")
                return False
            if command in ("forfeit", "认输"):
                output_func(self.forfeit()[1])
                continue
            if command in ("tip", "提示"):
                output_func(self.get_tip())
                continue
            if command in ("help", "帮助"):
                output_func(HELP_TEXT)
                continue
            move = self.parse_move(raw)
            if move is None:
                output_func("走法格式错误，请输入如 b2 b4 的走法。")
                continue
            ok, message = self.make_move(*move)
            output_func(message)
        output_func(self.board.render(style))
        output_func(self.summary())
        return True
