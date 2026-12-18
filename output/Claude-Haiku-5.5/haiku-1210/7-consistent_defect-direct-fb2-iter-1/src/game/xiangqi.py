"""Chinese chess (xiangqi) battle module."""

import re
import time

ROWS = 10
COLS = 9
RED = "R"
BLACK = "B"
MATE_SCORE = 10 ** 6
TIP_PIECE_LIMIT = 10
SAVE_INTERVAL = 5
ORTHOGONAL = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIAGONAL = ((1, 1), (1, -1), (-1, 1), (-1, -1))
MOVE_PATTERN = re.compile(r"^([a-iA-I])(\d)([a-iA-I])(\d)$")
COLUMN_LETTERS = "abcdefghi"

INITIAL_LAYOUT = [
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
]

RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"}
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": " "}


# ----------------------------------------------------------- rule helpers
def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(red, row, col):
    rows = range(7, 10) if red else range(0, 3)
    return row in rows and 3 <= col <= 5


def own_side(red, row):
    return row >= 5 if red else row <= 4


def crossed_river(red, row):
    return row <= 4 if red else row >= 5


def display_name(piece):
    names = RED_NAMES if piece.isupper() else BLACK_NAMES
    return names[piece.upper()]


def pseudo_targets(grid, r, c):
    """Destinations allowed by the piece's movement pattern (ignores self-check)."""
    piece = grid[r][c]
    red = piece.isupper()
    kind = piece.upper()
    targets = []

    def can_land(tr, tc):
        if not in_bounds(tr, tc):
            return False
        target = grid[tr][tc]
        return target is None or target.isupper() != red

    if kind == "K":
        for dr, dc in ORTHOGONAL:
            tr, tc = r + dr, c + dc
            if in_palace(red, tr, tc) and can_land(tr, tc):
                targets.append((tr, tc))
    elif kind == "A":
        for dr, dc in DIAGONAL:
            tr, tc = r + dr, c + dc
            if in_palace(red, tr, tc) and can_land(tr, tc):
                targets.append((tr, tc))
    elif kind == "E":
        for dr, dc in DIAGONAL:
            tr, tc = r + 2 * dr, c + 2 * dc
            if not in_bounds(tr, tc):
                continue
            eye = grid[r + dr][c + dc]
            if eye is None and own_side(red, tr) and can_land(tr, tc):
                targets.append((tr, tc))
    elif kind == "H":
        for dr, dc in ORTHOGONAL:
            lr, lc = r + dr, c + dc
            if not in_bounds(lr, lc) or grid[lr][lc] is not None:
                continue  # blocked horse leg
            if dr != 0:
                candidates = [(r + 2 * dr, c + 1), (r + 2 * dr, c - 1)]
            else:
                candidates = [(r + 1, c + 2 * dc), (r - 1, c + 2 * dc)]
            for tr, tc in candidates:
                if can_land(tr, tc):
                    targets.append((tr, tc))
    elif kind == "R":
        for dr, dc in ORTHOGONAL:
            tr, tc = r + dr, c + dc
            while in_bounds(tr, tc):
                target = grid[tr][tc]
                if target is None:
                    targets.append((tr, tc))
                else:
                    if target.isupper() != red:
                        targets.append((tr, tc))
                    break
                tr += dr
                tc += dc
    elif kind == "C":
        for dr, dc in ORTHOGONAL:
            tr, tc = r + dr, c + dc
            while in_bounds(tr, tc) and grid[tr][tc] is None:
                targets.append((tr, tc))
                tr += dr
                tc += dc
            tr += dr
            tc += dc
            while in_bounds(tr, tc) and grid[tr][tc] is None:
                tr += dr
                tc += dc
            if in_bounds(tr, tc) and grid[tr][tc] is not None and grid[tr][tc].isupper() != red:
                targets.append((tr, tc))
    elif kind == "P":
        forward = -1 if red else 1
        candidates = [(r + forward, c)]
        if crossed_river(red, r):
            candidates += [(r, c - 1), (r, c + 1)]
        for tr, tc in candidates:
            if can_land(tr, tc):
                targets.append((tr, tc))
    return targets


def find_king(grid, red):
    symbol = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == symbol:
                return (r, c)
    return None


def kings_face(grid):
    red_king = find_king(grid, True)
    black_king = find_king(grid, False)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    low, high = sorted((red_king[0], black_king[0]))
    for r in range(low + 1, high):
        if grid[r][col] is not None:
            return False
    return True


def is_in_check(grid, red):
    king = find_king(grid, red)
    if king is None:
        return True
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece.isupper() != red:
                if king in pseudo_targets(grid, r, c):
                    return True
    return kings_face(grid)


def apply_move_copy(grid, fr, fc, tr, tc):
    new = [row[:] for row in grid]
    new[tr][tc] = new[fr][fc]
    new[fr][fc] = None
    return new


def legal_moves(grid, red):
    moves = []
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or piece.isupper() != red:
                continue
            for tr, tc in pseudo_targets(grid, r, c):
                child = apply_move_copy(grid, r, c, tr, tc)
                if not is_in_check(child, red):
                    moves.append((r, c, tr, tc))
    return moves


def evaluate(grid):
    """Material plus river-crossing bonus; positive favours Red."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            red = piece.isupper()
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P" and crossed_river(red, r):
                value += 50
            score += value if red else -value
    return score


def minimax(grid, red_to_move, depth):
    if depth <= 0:
        return evaluate(grid)
    moves = legal_moves(grid, red_to_move)
    if not moves:
        return -MATE_SCORE if red_to_move else MATE_SCORE
    scores = [minimax(apply_move_copy(grid, *mv), not red_to_move, depth - 1) for mv in moves]
    return max(scores) if red_to_move else min(scores)


# ------------------------------------------------------------------ board
class XiangqiBoard:
    """10x9 board. grid[row][col]: uppercase = Red, lowercase = Black, None = empty.
    Row 0 is Black's back rank, row 9 is Red's back rank."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def setup_initial(self):
        for r, text in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(text):
                self.grid[r][c] = None if ch == "." else ch

    def place_piece(self, row, col, piece):
        if not in_bounds(row, col):
            raise ValueError("position out of bounds")
        previous = self.grid[row][col]
        self.grid[row][col] = piece
        return previous

    def copy(self):
        new = XiangqiBoard()
        new.grid = [row[:] for row in self.grid]
        return new

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        gap = style == "expanded"
        lines = ["   " + sep.join(f" {L}" for L in COLUMN_LETTERS)]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                cells.append(" +" if piece is None else display_name(piece))
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("      楚 河" + " " * 12 + "汉 界")
            elif gap and r != ROWS - 1:
                lines.append("")
        return "\n".join(lines)


# ------------------------------------------------------------------- game
class XiangqiGame:
    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1          # Red, moves first
        self.player2 = player2          # Black
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.board.setup_initial()
        self.turn = RED
        self.moves = []                 # list of (fr, fc, tr, tc, captured)
        self.operation_log = []
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.result_reason = ""

    # ------------------------------------------------------------ utilities
    def _log(self, message):
        self.operation_log.append(f"{time.strftime('%H:%M:%S')} {message}")

    def _player_for_side(self, side):
        return self.player1 if side == RED else self.player2

    def current_player(self):
        return self._player_for_side(self.turn)

    def move_sequence(self):
        return ";".join(self._move_text(*m[:4]) for m in self.moves)

    @staticmethod
    def _move_text(fr, fc, tr, tc):
        return f"{COLUMN_LETTERS[fc]}{fr}{COLUMN_LETTERS[tc]}{tr}"

    @staticmethod
    def _parse_move(text):
        if not isinstance(text, str):
            return None
        cleaned = re.sub(r"[\s\-]", "", text)
        match = MOVE_PATTERN.match(cleaned)
        if not match:
            return None
        fc = COLUMN_LETTERS.index(match.group(1).lower())
        fr = int(match.group(2))
        tc = COLUMN_LETTERS.index(match.group(3).lower())
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        if not all(in_bounds(r, c) for r, c in ((from_row, from_col), (to_row, to_col))):
            return False
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        red = self.turn == RED
        if piece.isupper() != red:
            return False
        if (to_row, to_col) not in pseudo_targets(grid, from_row, from_col):
            return False
        child = apply_move_copy(grid, from_row, from_col, to_row, to_col)
        return not is_in_check(child, red)

    def legal_moves(self, side=None):
        red = (self.turn == RED) if side is None else (side == RED)
        return legal_moves(self.board.grid, red)

    def is_in_check(self, side=None):
        red = (self.turn == RED) if side is None else (side == RED)
        return is_in_check(self.board.grid, red)

    def _apply_move(self, fr, fc, tr, tc):
        captured = self.board.grid[tr][tc]
        piece = self.board.grid[fr][fc]
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        self.moves.append((fr, fc, tr, tc, captured))
        self.turn = BLACK if self.turn == RED else RED
        self._log(f"{'红方' if piece.isupper() else '黑方'} 走子 {self._move_text(fr, fc, tr, tc)}")
        return captured

    def tip_allowed(self):
        """Minimax tips are only offered in the endgame phase."""
        count = sum(1 for row in self.board.grid for p in row
                    if p is not None and p.upper() != "K")
        return count <= TIP_PIECE_LIMIT

    def get_tip(self, depth=2):
        if not self.tip_allowed():
            return None
        red = self.turn == RED
        grid = self.board.grid
        moves = legal_moves(grid, red)
        if not moves:
            return None
        best, best_score = None, None
        for mv in moves:
            child = apply_move_copy(grid, *mv)
            score = minimax(child, not red, depth - 1)
            if best is None or (red and score > best_score) or (not red and score < best_score):
                best, best_score = mv, score
        return best

    def replay(self, move_texts):
        self.board = XiangqiBoard()
        self.board.setup_initial()
        self.turn = RED
        self.moves = []
        for text in move_texts:
            parsed = self._parse_move(text)
            if parsed is None or not self._is_valid_move(*parsed):
                raise ValueError(f"invalid move in record: {text}")
            self._apply_move(*parsed)
        self._log("对局恢复")

    def _ensure_record(self):
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db_manager.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time)
        self.flush()

    def flush(self):
        if self.game_id is not None:
            self.db_manager.update_game_progress(
                self.game_id, len(self.moves), self.move_sequence())

    def suspend(self):
        self.flush()
        self._log("对局暂存退出")

    def _finish(self, winner_side, reason):
        self.finished = True
        self.winner = self._player_for_side(winner_side) if winner_side else None
        self.result_reason = reason
        self._log(f"对局结束: {reason}")
        if self.game_id is None:
            self._ensure_record()
        self.db_manager.finish_game(
            self.game_id,
            self.winner.player_id if self.winner else None,
            int(time.time()),
            len(self.moves),
            self.move_sequence(),
            reason)

    def result_summary(self):
        if not self.finished:
            return "对局未结束"
        if self.winner is None:
            return f"平局（{self.result_reason}）"
        return f"{self.winner.name} 获胜（{self.result_reason}）"

    # ----------------------------------------------------------------- loop
    def _show_board(self):
        style = self.config_manager.get_board_style()
        print()
        print(self.board.render(style))
        print(f"步数: {len(self.moves)}")

    def run(self):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        self._ensure_record()
        try:
            while not self.finished:
                self._show_board()
                side_name = "红方" if self.turn == RED else "黑方"
                print(f"轮到 {self.current_player().name} 走子 ({side_name})")
                if self.is_in_check():
                    print("您正被将军！")
                raw = input("请输入走法(如 b9 b7)，或 提示 / 认输 / 存档: ").strip()
                command = raw.lower()
                if command in ("提示", "tip"):
                    tip = self.get_tip()
                    if tip is None:
                        print("当前仅在残局阶段提供提示，或暂无可用提示。")
                    else:
                        print(f"建议走法: {self._move_text(*tip)}")
                    continue
                if command in ("认输", "resign", "forfeit"):
                    self._finish(BLACK if self.turn == RED else RED, "认输")
                    break
                if command in ("存档", "存档退出", "save", "exit"):
                    self.suspend()
                    return "suspended"
                parsed = self._parse_move(raw)
                if parsed is None:
                    print("走法格式错误，请输入如 b9 b7 的走法（列a-i，行0-9）。")
                    continue
                if not self._is_valid_move(*parsed):
                    print("走法不合法（不符合棋子走法、会使己方被将军或王面对面）。")
                    continue
                mover = self.turn
                captured = self._apply_move(*parsed)
                if captured is not None:
                    print(f"吃掉 {display_name(captured)}")
                opponent_in_check = self.is_in_check()
                if opponent_in_check:
                    print("将军！")
                if not self.legal_moves():
                    if opponent_in_check:
                        self._finish(mover, "将死")
                    else:
                        self._finish(mover, "困毙（无子可动）")
                    break
                if len(self.moves) % SAVE_INTERVAL == 0:
                    self.flush()
        except (KeyboardInterrupt, EOFError):
            self.suspend()
            return "suspended"
        return "finished"
