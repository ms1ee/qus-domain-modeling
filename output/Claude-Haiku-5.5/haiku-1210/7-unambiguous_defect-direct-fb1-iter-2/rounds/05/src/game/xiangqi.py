"""Chinese chess (xiangqi) battle module: rule engine, special rules and minimax tips."""
import re
import time

from utils.console import prompt_text

RED, BLACK = "red", "black"
ROWS, COLS = 10, 9
COL_LETTERS = "ABCDEFGHI"
COLOR_NAMES = {RED: "红方", BLACK: "黑方"}
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
SOLDIER_RIVER_BONUS = 15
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
ORTHOGONAL = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIAGONAL = ((1, 1), (1, -1), (-1, 1), (-1, -1))
HORSE_JUMPS = ((-2, -1), (-2, 1), (2, -1), (2, 1), (-1, -2), (1, -2), (-1, 2), (1, 2))
ELEPHANT_JUMPS = ((-2, -2), (-2, 2), (2, -2), (2, 2))
WIN_SCORE = 100000
FLUSH_INTERVAL = 5
TIP_MIN_MOVES = 10
TOKEN_PATTERN = re.compile(r"^([A-I])(\d)>([A-I])(\d)$")
MOVE_INPUT_PATTERN = re.compile(r"([A-Ia-i])\s*(\d)")
HELP_TEXT = (
    "命令: 走法(如 B2 B4 表示起点到终点) | tip/提示 (第10手后可用) | "
    "resign/认输 | save/暂存退出 | help/帮助"
)
WIDTH_BY_STYLE = {"compact": 2, "standard": 3, "expanded": 4}


# ----- geometry and notation helpers ---------------------------------------
def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def color_of(piece):
    if not piece:
        return None
    return RED if piece.isupper() else BLACK


def opposite_color(color):
    return BLACK if color == RED else RED


def in_palace(color, row, col):
    rows = range(7, 10) if color == RED else range(0, 3)
    return row in rows and 3 <= col <= 5


def on_own_side(color, row):
    """True if the position is on the side of the river belonging to color."""
    return row >= 5 if color == RED else row <= 4


def format_move(fr, fc, tr, tc):
    return f"{COL_LETTERS[fc]}{fr}>{COL_LETTERS[tc]}{tr}"


def parse_token(token):
    match = TOKEN_PATTERN.match(token)
    if not match:
        return None
    return (int(match.group(2)), COL_LETTERS.index(match.group(1)),
            int(match.group(4)), COL_LETTERS.index(match.group(3)))


def parse_move_text(text):
    """Parse 'B2 B4' (from square, to square) into (fr, fc, tr, tc) or None."""
    pairs = MOVE_INPUT_PATTERN.findall(text)
    if len(pairs) != 2:
        return None
    (fl, fd), (tl, td) = pairs
    return (int(fd), COL_LETTERS.index(fl.upper()),
            int(td), COL_LETTERS.index(tl.upper()))


def _visual_width(text):
    return sum(2 if ord(ch) > 0x2E7F else 1 for ch in text)


def _pad(text, width):
    return text + " " * max(0, width - _visual_width(text))


# ----- board ---------------------------------------------------------------
class XiangqiBoard:
    """10 x 9 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def setup_initial(self):
        for r, row in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(row):
                self.grid[r][c] = None if ch == "." else ch

    def get(self, row, col):
        return self.grid[row][col] if in_bounds(row, col) else None

    def place_piece(self, row, col, piece):
        """Place a piece code (uppercase Red, lowercase Black). None clears the cell."""
        if piece is not None and piece != "" and piece not in PIECE_NAMES:
            raise ValueError(f"Unknown xiangqi piece code: {piece!r}")
        self.grid[row][col] = piece if piece else None

    def move_piece(self, fr, fc, tr, tc):
        piece = self.grid[fr][fc]
        self.grid[tr][tc] = piece
        self.grid[fr][fc] = None
        return piece

    def copy(self):
        board = XiangqiBoard()
        board.grid = [row[:] for row in self.grid]
        return board

    def find_king(self, color):
        target = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return r, c
        return None

    def kings_face_each_other(self):
        red_king = self.find_king(RED)
        black_king = self.find_king(BLACK)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        col = red_king[1]
        low, high = sorted((red_king[0], black_king[0]))
        return all(self.grid[r][col] is None for r in range(low + 1, high))

    def is_attacked(self, row, col, by_color):
        for r in range(ROWS):
            for c in range(COLS):
                if color_of(self.grid[r][c]) == by_color and (row, col) in self.pseudo_targets(r, c):
                    return True
        return False

    def is_in_check(self, color):
        """True if color's king is attacked or the kings face each other.

        A side without a king on the board cannot be in check.
        """
        king = self.find_king(color)
        if king is None:
            return self.kings_face_each_other()
        return self.is_attacked(king[0], king[1], opposite_color(color)) or self.kings_face_each_other()

    def pseudo_targets(self, row, col):
        """Target squares for the piece at (row, col), ignoring self-check."""
        piece = self.grid[row][col]
        if piece is None:
            return []
        color = color_of(piece)
        kind = piece.upper()
        targets = []

        def can_land(r, c):
            return in_bounds(r, c) and color_of(self.grid[r][c]) != color

        if kind in ("K", "A"):
            steps = ORTHOGONAL if kind == "K" else DIAGONAL
            for dr, dc in steps:
                r, c = row + dr, col + dc
                if in_palace(color, r, c) and can_land(r, c):
                    targets.append((r, c))
        elif kind == "E":
            for dr, dc in ELEPHANT_JUMPS:
                r, c = row + dr, col + dc
                if not can_land(r, c) or not on_own_side(color, r):
                    continue
                if self.grid[row + dr // 2][col + dc // 2] is None:
                    targets.append((r, c))
        elif kind == "H":
            for dr, dc in HORSE_JUMPS:
                r, c = row + dr, col + dc
                if not can_land(r, c):
                    continue
                leg = (row + dr // 2, col) if abs(dr) == 2 else (row, col + dc // 2)
                if self.grid[leg[0]][leg[1]] is None:
                    targets.append((r, c))
        elif kind == "R":
            for dr, dc in ORTHOGONAL:
                r, c = row + dr, col + dc
                while in_bounds(r, c):
                    occupant = self.grid[r][c]
                    if occupant is None:
                        targets.append((r, c))
                    else:
                        if color_of(occupant) != color:
                            targets.append((r, c))
                        break
                    r += dr
                    c += dc
        elif kind == "C":
            for dr, dc in ORTHOGONAL:
                r, c = row + dr, col + dc
                while in_bounds(r, c) and self.grid[r][c] is None:
                    targets.append((r, c))
                    r += dr
                    c += dc
                r += dr
                c += dc
                while in_bounds(r, c) and self.grid[r][c] is None:
                    r += dr
                    c += dc
                if in_bounds(r, c) and color_of(self.grid[r][c]) != color:
                    targets.append((r, c))
        elif kind == "P":
            forward = -1 if color == RED else 1
            r, c = row + forward, col
            if can_land(r, c):
                targets.append((r, c))
            if not on_own_side(color, row):
                for dc in (-1, 1):
                    r, c = row, col + dc
                    if can_land(r, c):
                        targets.append((r, c))
        return targets

    def evaluate(self):
        """Material score from Red's perspective (positive favours Red)."""
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                color = color_of(piece)
                value = PIECE_VALUES[kind]
                if kind == "P" and not on_own_side(color, r):
                    value += SOLDIER_RIVER_BONUS
                score += value if color == RED else -value
        return score

    def render(self, style="standard"):
        width = WIDTH_BY_STYLE.get(style, WIDTH_BY_STYLE["standard"])
        lines = ["    " + "".join(_pad(letter, width) for letter in COL_LETTERS)]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                symbol = PIECE_NAMES[piece] if piece else "·"
                cells.append(_pad(symbol, width))
            lines.append(f"{r:>2}  " + "".join(cells))
            if r == 4:
                lines.append("    ~~~~~~~~ 楚 河 ~~~~~~~ 汉 界 ~~~~~~~~")
        return "\n".join(lines)


# ----- move generation helpers ---------------------------------------------
def is_legal_move(board, fr, fc, tr, tc):
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    piece = board.grid[fr][fc]
    if piece is None:
        return False
    if (tr, tc) not in board.pseudo_targets(fr, fc):
        return False
    sim = board.copy()
    sim.move_piece(fr, fc, tr, tc)
    return not sim.is_in_check(color_of(piece))


def legal_moves(board, color):
    moves = []
    for r in range(ROWS):
        for c in range(COLS):
            piece = board.grid[r][c]
            if piece is None or color_of(piece) != color:
                continue
            for tr, tc in board.pseudo_targets(r, c):
                sim = board.copy()
                sim.move_piece(r, c, tr, tc)
                if not sim.is_in_check(color):
                    moves.append((r, c, tr, tc))
    return moves


def _minimax(board, depth, color, root):
    """Minimax search. Scores are from the root side's perspective."""
    if depth == 0:
        score = board.evaluate()
        return score if root == RED else -score
    moves = legal_moves(board, color)
    if not moves:
        # No legal move means the side to move loses (checkmate or stalemate).
        return -WIN_SCORE if color == root else WIN_SCORE
    maximizing = color == root
    best = None
    for fr, fc, tr, tc in moves:
        sim = board.copy()
        sim.move_piece(fr, fc, tr, tc)
        score = _minimax(sim, depth - 1, opposite_color(color), root)
        if best is None or (maximizing and score > best) or (not maximizing and score < best):
            best = score
    return best


# ----- game ----------------------------------------------------------------
class XiangqiGame:
    """A two-player xiangqi match. Player1 plays Red (moves first), player2 plays Black."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.players = {RED: player1, BLACK: player2}
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.board.setup_initial()
        self.turn = RED
        self.tokens = []
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.result_reason = ""
        self.last_move = None
        self._flushed_count = 0

    def _style(self):
        return self.config.get_board_style() if self.config else "standard"

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """A move is valid if the piece belongs to the side to move and the move is legal."""
        piece = self.board.get(from_row, from_col)
        if piece is None or color_of(piece) != self.turn:
            return False
        return is_legal_move(self.board, from_row, from_col, to_row, to_col)

    # ----- lifecycle ---------------------------------------------------------
    def start(self):
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db.create_game_record(
                "xiangqi", self.players[RED].player_id, self.players[BLACK].player_id, self.start_time
            )
            self._log("start", f"{self.players[RED].name}(红) vs {self.players[BLACK].name}(黑)")
        return self.game_id

    def restore(self, game_id, tokens, start_time=None):
        """Rebuild an unfinished game from cached move tokens (data recovery)."""
        self.game_id = game_id
        self.start_time = start_time
        for token in tokens:
            parsed = parse_token(token)
            if parsed is None or not is_legal_move(self.board, *parsed):
                raise ValueError(f"无法恢复的走法记录: {token}")
            self.board.move_piece(*parsed)
            self.tokens.append(token)
            self.last_move = parsed
            self.turn = opposite_color(self.turn)
        self._flushed_count = len(self.tokens)

    def _log(self, operation, detail=""):
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, operation, detail)

    def _flush_pending(self):
        if self.game_id is None or self._flushed_count >= len(self.tokens):
            return
        self.db.save_move_tokens(self.game_id, self._flushed_count, self.tokens[self._flushed_count:])
        self._flushed_count = len(self.tokens)

    def _finish(self, winner_color, reason):
        self.finished = True
        self.result_reason = reason
        self.winner = self.players[winner_color] if winner_color is not None else None
        if self.game_id is not None:
            self._flush_pending()
            winner_id = self.winner.player_id if self.winner else None
            self.db.finish_game(
                self.game_id, winner_id, int(time.time()), len(self.tokens),
                ";".join(self.tokens), reason,
            )
            self._log("finish", reason)

    # ----- actions -----------------------------------------------------------
    def make_move(self, fr, fc, tr, tc):
        if self.finished:
            return False, "对局已结束"
        piece = self.board.get(fr, fc)
        if piece is None:
            return False, "起点没有棋子"
        if color_of(piece) != self.turn:
            return False, "这不是你的棋子（当前轮到 " + COLOR_NAMES[self.turn] + "）"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "走法不合规（请检查棋子走法、阻挡、将帅照面或是否会被将军）"
        self.start()
        mover = self.turn
        self.board.move_piece(fr, fc, tr, tc)
        token = format_move(fr, fc, tr, tc)
        self.tokens.append(token)
        self.last_move = (fr, fc, tr, tc)
        self.turn = opposite_color(mover)
        self._log("move", token)
        if not legal_moves(self.board, self.turn):
            reason = "checkmate" if self.board.is_in_check(self.turn) else "stalemate"
            self._finish(mover, reason)
            return True, f"{COLOR_NAMES[mover]} 获胜（对方无子可动）"
        if len(self.tokens) - self._flushed_count >= FLUSH_INTERVAL:
            self._flush_pending()
        message = f"已走子 {token}"
        if self.board.is_in_check(self.turn):
            message += "（将军！）"
        return True, message

    def resign(self, color=None):
        if self.finished:
            return False, "对局已结束"
        loser = color if color is not None else self.turn
        self._finish(opposite_color(loser), "resign")
        return True, f"{COLOR_NAMES[loser]} 认输"

    def best_move(self, depth=2):
        """Minimax search for the side to move. Returns ((fr,fc,tr,tc), score) or (None, None)."""
        best, best_score = None, None
        for fr, fc, tr, tc in legal_moves(self.board, self.turn):
            sim = self.board.copy()
            sim.move_piece(fr, fc, tr, tc)
            score = _minimax(sim, depth - 1, opposite_color(self.turn), self.turn)
            if best_score is None or score > best_score:
                best, best_score = (fr, fc, tr, tc), score
        return best, best_score

    def tip_message(self):
        """Tips are only available in the late stage (from move TIP_MIN_MOVES on)."""
        if self.finished:
            return "对局已结束"
        if len(self.tokens) < TIP_MIN_MOVES:
            return f"提示功能将在第{TIP_MIN_MOVES}手之后开放（当前第{len(self.tokens)}手）"
        move, score = self.best_move(depth=2)
        if move is None:
            return "当前没有合法走法"
        return f"提示：推荐走法 {format_move(*move)}（局面评分约 {score:+d}，正值对当前方有利）"

    def handle_command(self, text):
        """Process one line of user input. Returns (status, message)."""
        cmd = text.strip().lower()
        if not cmd:
            return "error", "请输入走法（如 B2 B4）或命令，输入 help 查看帮助"
        if cmd in ("tip", "提示", "t"):
            return "ok", self.tip_message()
        if cmd in ("resign", "forfeit", "认输"):
            ok, msg = self.resign()
        elif cmd in ("save", "exit", "暂存", "退出"):
            self._flush_pending()
            return "suspend", "对局已暂存，可在主菜单选择“继续对局”恢复。"
        elif cmd in ("help", "帮助", "h", "?"):
            return "ok", HELP_TEXT
        else:
            move = parse_move_text(text)
            if move is None:
                return "error", "走法格式错误：请输入类似 B2 B4 的起点和终点（列A-I，行0-9）"
            ok, msg = self.make_move(*move)
        return ("ok" if ok else "error"), msg

    # ----- console loop ------------------------------------------------------
    def _print_status(self):
        if self.last_move is not None:
            print(f"上一步: {format_move(*self.last_move)} (第{len(self.tokens)}手)")
        if self.board.is_in_check(self.turn):
            print("!! 当前方被将军，请应对")

    def play(self):
        """Interactive console loop. Returns 'finished' or 'suspended'."""
        self.start()
        print(f"\n象棋对局开始：{self.players[RED].name}(红方, 先手) vs {self.players[BLACK].name}(黑方)")
        print(HELP_TEXT)
        try:
            while not self.finished:
                print(self.board.render(self._style()))
                self._print_status()
                player = self.players[self.turn]
                text = prompt_text(f"[{player.name}] {COLOR_NAMES[self.turn]} 走子> ")
                status, message = self.handle_command(text)
                print(message)
                if status == "suspend":
                    return "suspended"
        finally:
            self._flush_pending()
        print(self.board.render(self._style()))
        return "finished"
