"""Chinese Chess (Xiangqi) battle module."""

import re
import time

from utils.config import STYLE_SPACING

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
CACHE_INTERVAL = 5
MATE_SCORE = 100000
TIP_DEPTH = 2
ENDGAME_PIECE_LIMIT = 10
MOVE_RE = re.compile(r"^([a-i])(\d)([a-i])(\d)$")

NAMES = {
    RED: {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"},
    BLACK: {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"},
}
MATERIAL = {"K": 1000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}

HELP_TEXT = (
    "命令说明:\n"
    "  走子: 起点列+行 终点列+行，例如 b9e9 或 b9 e9（列 a-i，行 0-9）\n"
    "  undo    : 撤销上一步（仅一步）\n"
    "  forfeit : 认输\n"
    "  tip     : 残局提示（仅棋子数不超过10时可用，基于极小化极大搜索）\n"
    "  save    : 保存进度并返回菜单\n"
    "  log     : 查看操作日志\n"
    "  help    : 显示帮助"
)


# ----- geometry and rule helpers (grid-based, reusable for search) -----
def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def side_of(piece):
    return RED if piece.isupper() else BLACK


def opposite(side):
    return BLACK if side == RED else RED


def in_palace(side, row, col):
    rows = (7, 8, 9) if side == RED else (0, 1, 2)
    return row in rows and 3 <= col <= 5


def crossed_river(side, row):
    return row <= 4 if side == RED else row >= 5


def count_between(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two points on the same row or column."""
    count = 0
    if fr == tr:
        low, high = sorted((fc, tc))
        for col in range(low + 1, high):
            if grid[fr][col] is not None:
                count += 1
    elif fc == tc:
        low, high = sorted((fr, tr))
        for row in range(low + 1, high):
            if grid[row][fc] is not None:
                count += 1
    return count


def find_general(grid, side):
    target = "K" if side == RED else "k"
    for row in range(ROWS):
        for col in range(COLS):
            if grid[row][col] == target:
                return row, col
    return None


def generals_face(grid):
    red = find_general(grid, RED)
    black = find_general(grid, BLACK)
    if red is None or black is None or red[1] != black[1]:
        return False
    return count_between(grid, red[0], red[1], black[0], black[1]) == 0


def pattern_ok(grid, fr, fc, tr, tc):
    """Check whether the piece at (fr, fc) may move to (tr, tc) by its movement pattern."""
    if not in_bounds(fr, fc) or not in_bounds(tr, tc):
        return False
    if (fr, fc) == (tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    side = side_of(piece)
    if target is not None and side_of(target) == side:
        return False
    d_row, d_col = tr - fr, tc - fc
    abs_r, abs_c = abs(d_row), abs(d_col)
    kind = piece.upper()
    if kind == "K":
        return in_palace(side, tr, tc) and abs_r + abs_c == 1
    if kind == "A":
        return in_palace(side, tr, tc) and abs_r == 1 and abs_c == 1
    if kind == "E":
        if (abs_r, abs_c) != (2, 2):
            return False
        if side == RED and tr < 5:
            return False
        if side == BLACK and tr > 4:
            return False
        return grid[fr + d_row // 2][fc + d_col // 2] is None
    if kind == "H":
        if (abs_r, abs_c) not in ((1, 2), (2, 1)):
            return False
        if abs_c == 2:
            leg_row, leg_col = fr, fc + d_col // 2
        else:
            leg_row, leg_col = fr + d_row // 2, fc
        return grid[leg_row][leg_col] is None
    if kind == "R":
        if d_row != 0 and d_col != 0:
            return False
        return count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if d_row != 0 and d_col != 0:
            return False
        between = count_between(grid, fr, fc, tr, tc)
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if side == RED else 1
        if d_row == forward and d_col == 0:
            return True
        if d_row == 0 and abs_c == 1 and crossed_river(side, fr):
            return True
        return False
    return False


def in_check(grid, side):
    general = find_general(grid, side)
    if general is None:
        return False
    g_row, g_col = general
    for row in range(ROWS):
        for col in range(COLS):
            piece = grid[row][col]
            if piece is not None and side_of(piece) != side:
                if pattern_ok(grid, row, col, g_row, g_col):
                    return True
    return False


def apply_on_copy(grid, fr, fc, tr, tc):
    new = [line[:] for line in grid]
    new[tr][tc] = new[fr][fc]
    new[fr][fc] = None
    return new


def leaves_king_safe(grid, fr, fc, tr, tc):
    side = side_of(grid[fr][fc])
    new = apply_on_copy(grid, fr, fc, tr, tc)
    return not in_check(new, side) and not generals_face(new)


def is_legal_move(grid, fr, fc, tr, tc):
    return pattern_ok(grid, fr, fc, tr, tc) and leaves_king_safe(grid, fr, fc, tr, tc)


def pseudo_moves(grid, side):
    """All moves that follow movement patterns (ignores self-check)."""
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or side_of(piece) != side:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if pattern_ok(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def legal_moves(grid, side):
    return [move for move in pseudo_moves(grid, side) if leaves_king_safe(grid, *move)]


def has_legal_move(grid, side):
    return any(leaves_king_safe(grid, *move) for move in pseudo_moves(grid, side))


def format_move(fr, fc, tr, tc):
    return f"{chr(ord('a') + fc)}{fr}{chr(ord('a') + tc)}{tr}"


def parse_move(text):
    """Parse 'b9e9' or 'b9 e9' into (from_row, from_col, to_row, to_col)."""
    if not isinstance(text, str):
        return None
    compact = text.strip().lower().replace(" ", "")
    match = MOVE_RE.match(compact)
    if not match:
        return None
    return int(match.group(2)), ord(match.group(1)) - ord("a"), int(match.group(4)), ord(match.group(3)) - ord("a")


def piece_symbol(piece):
    if piece is None:
        return "+"
    return NAMES[side_of(piece)][piece.upper()]


# ----- evaluation and search -----
def evaluate(grid):
    """Material plus a soldier bonus for crossing the river. Positive favours Red."""
    score = 0
    for row in range(ROWS):
        for col in range(COLS):
            piece = grid[row][col]
            if piece is None:
                continue
            side = side_of(piece)
            value = MATERIAL[piece.upper()]
            if piece.upper() == "P" and crossed_river(side, row):
                value += 10
            score += value if side == RED else -value
    return score


def minimax(grid, side, depth):
    """Minimax search returning the evaluation from Red's perspective."""
    if find_general(grid, RED) is None:
        return -MATE_SCORE
    if find_general(grid, BLACK) is None:
        return MATE_SCORE
    if depth == 0:
        return evaluate(grid)
    moves = pseudo_moves(grid, side)
    if not moves:
        return -MATE_SCORE if side == RED else MATE_SCORE
    best = None
    for fr, fc, tr, tc in moves:
        score = minimax(apply_on_copy(grid, fr, fc, tr, tc), opposite(side), depth - 1)
        if best is None or (side == RED and score > best) or (side == BLACK and score < best):
            best = score
    return best


# ----- board and game -----
class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 is Black's back rank, row 9 is Red's."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        back = "RHEAKAEHR"
        for col, code in enumerate(back):
            self.grid[9][col] = code
            self.grid[0][col] = code.lower()
        for col in (1, 7):
            self.grid[7][col] = "C"
            self.grid[2][col] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not in_bounds(row, col):
            raise ValueError("position out of board")
        self.grid[row][col] = piece

    def count_pieces(self):
        return sum(1 for line in self.grid for cell in line if cell is not None)

    def render(self, style="standard"):
        spacing = " " * STYLE_SPACING.get(style, 1)
        header = "   " + "".join(chr(ord("a") + col) + spacing for col in range(COLS)).rstrip()
        lines = [header]
        for row in range(ROWS):
            cells = "".join(piece_symbol(self.grid[row][col]) + spacing for col in range(COLS)).rstrip()
            lines.append(f"{row:>2} {cells}")
        return "\n".join(lines)


class XiangqiGame:
    """A two-player Xiangqi match. Player1 plays Red and moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.current_side = RED
        self.move_texts = []
        self.history = []          # (fr, fc, tr, tc, moved piece, captured piece, mover side)
        self.operation_log = []
        self.game_id = None
        self.start_time = None
        self.winner = None
        self.finished = False
        self.suspended = False
        self._undo_available = False

    # ----- helpers -----
    def player_of(self, side):
        return self.player1 if side == RED else self.player2

    def current_player(self):
        return self.player_of(self.current_side)

    def _style(self):
        return self.config.board_style if self.config is not None else "standard"

    def _log(self, message):
        self.operation_log.append(f"[{time.strftime('%H:%M:%S')}] {message}")

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Movement-pattern validity plus the rule that one's own general must not be exposed."""
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    def is_endgame_phase(self):
        return self.board.count_pieces() <= ENDGAME_PIECE_LIMIT

    def get_tip(self):
        """Best move for the side to move using minimax. Only available in the endgame phase.

        Returns (move text, evaluation) or None.
        """
        if not self.is_endgame_phase():
            return None
        best_move = None
        best_score = None
        side = self.current_side
        for move in legal_moves(self.board.grid, side):
            child = apply_on_copy(self.board.grid, *move)
            score = minimax(child, opposite(side), TIP_DEPTH - 1)
            if best_score is None or (side == RED and score > best_score) or (side == BLACK and score < best_score):
                best_move, best_score = move, score
        if best_move is None:
            return None
        return format_move(*best_move), best_score

    # ----- move handling -----
    def _apply(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        self.history.append((fr, fc, tr, tc, piece, captured, self.current_side))
        self.move_texts.append(format_move(fr, fc, tr, tc))
        self.current_side = opposite(self.current_side)

    def _maybe_cache(self):
        if self.game_id is not None and self.move_texts and len(self.move_texts) % CACHE_INTERVAL == 0:
            self.db.cache_moves(self.game_id, self.move_texts)

    def make_move(self, text):
        """Process a move command. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束。"
        parsed = parse_move(text)
        if parsed is None:
            return False, "坐标格式错误，请输入类似 b9e9 的走子指令（列 a-i，行 0-9）。"
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            return False, "起点没有棋子。"
        if side_of(piece) != self.current_side:
            return False, "该棋子不属于当前行动方。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "走法不合规（不符合棋子走法、蹩马腿/塞象眼/炮架限制，或导致将帅照面/己方被将军）。"
        mover = self.current_player()
        label = format_move(fr, fc, tr, tc)
        captured = self.board.get_piece(tr, tc)
        self._apply(fr, fc, tr, tc)
        self._undo_available = True
        self._log(f"{mover.name} 走子 {label}")
        message = f"{mover.name} 走子 {label}。"
        if captured is not None and captured.upper() == "K":
            self._finish(mover)
            return True, message + " 吃掉老将，获胜！"
        opponent = self.current_side
        if not has_legal_move(self.board.grid, opponent):
            self._finish(mover)
            return True, message + " 对方无合法走法（困毙），判负。"
        self._maybe_cache()
        if in_check(self.board.grid, opponent):
            message += " 将军！"
        return True, message

    def undo(self):
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self.history or not self._undo_available:
            return False, "只能撤销上一步操作，且每步走子后仅可撤销一次。"
        fr, fc, tr, tc, piece, captured, side = self.history.pop()
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured
        self.move_texts.pop()
        self.current_side = side
        self._undo_available = False
        self._log("撤销上一步走子")
        return True, "已撤销上一步。"

    def forfeit(self):
        if self.finished:
            return False, "对局已结束。"
        loser = self.current_player()
        winner = self.player_of(opposite(self.current_side))
        self._log(f"{loser.name} 认输")
        self._finish(winner)
        return True, f"{loser.name} 认输，{winner.name} 获胜。"

    # ----- persistence -----
    def _ensure_record(self):
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time
            )

    def _finish(self, winner):
        self.winner = winner
        self.finished = True
        self._ensure_record()
        self.db.cache_moves(self.game_id, self.move_texts)
        self.db.finish_game(
            self.game_id,
            winner.player_id if winner is not None else None,
            int(time.time()),
            len(self.move_texts),
            self.move_texts,
        )

    def save_progress(self):
        self._ensure_record()
        self.db.cache_moves(self.game_id, self.move_texts)

    def restore(self, game_id, moves, start_time=None):
        """Rebuild the position from stored moves. Raises ValueError on illegal moves."""
        self.game_id = game_id
        self.start_time = start_time
        self.board = XiangqiBoard()
        self.current_side = RED
        self.move_texts = []
        self.history = []
        for text in moves:
            parsed = parse_move(text)
            if parsed is None:
                raise ValueError(f"非法走法: {text}")
            fr, fc, tr, tc = parsed
            piece = self.board.get_piece(fr, fc)
            if piece is None or side_of(piece) != self.current_side or not self._is_valid_move(fr, fc, tr, tc):
                raise ValueError(f"非法走法: {text}")
            mover = self.current_player()
            captured = self.board.get_piece(tr, tc)
            self._apply(fr, fc, tr, tc)
            if captured is not None and captured.upper() == "K":
                self.winner = mover
                self.finished = True
                break
        self._undo_available = False
        self._log("从存档恢复对局")

    # ----- interactive loop -----
    def run(self):
        """Run the interactive battle. Returns the winner Player, or None if suspended/draw."""
        self._ensure_record()
        print(f"\n===== 中国象棋对局: {self.player1.name}(红方) vs {self.player2.name}(黑方) =====")
        print("红方先行。输入 help 查看命令。")
        try:
            while not self.finished and not self.suspended:
                print(self.board.render(self._style()))
                mover = self.current_player()
                side_name = "红方" if self.current_side == RED else "黑方"
                command = input(f"[{mover.name} {side_name}] 请输入命令或走子指令: ").strip()
                lowered = command.lower()
                if lowered in ("save", "exit", "quit"):
                    self.save_progress()
                    self.suspended = True
                    print("对局进度已保存，可通过“继续对局”恢复。")
                    break
                if lowered == "undo":
                    _, message = self.undo()
                elif lowered in ("forfeit", "giveup", "resign"):
                    _, message = self.forfeit()
                elif lowered == "tip":
                    if not self.is_endgame_phase():
                        message = "提示仅在残局阶段（棋子数不超过10）可用。"
                    else:
                        tip = self.get_tip()
                        message = (f"推荐走法: {tip[0]} (评估分数: {tip[1]})" if tip
                                   else "当前没有可推荐的走法。")
                elif lowered in ("help", "?"):
                    message = HELP_TEXT
                elif lowered == "log":
                    message = "\n".join(self.operation_log[-10:]) or "暂无日志。"
                else:
                    _, message = self.make_move(command)
                print(message)
        except (EOFError, KeyboardInterrupt):
            print("\n检测到中断，对局进度已保存。")
            self.save_progress()
            self.suspended = True
            return None
        if self.finished:
            print(self.board.render(self._style()))
            if self.winner is None:
                print("对局结束：平局。")
            else:
                print(f"对局结束：{self.winner.name} 获胜！")
        return self.winner
