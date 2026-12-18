"""Chinese chess (xiangqi) battle module."""

import re
import time

ROWS = 10
COLS = 9
COL_LETTERS = "ABCDEFGHI"
RED_NAMES = {"K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵"}
BLACK_NAMES = {"k": "將", "a": "士", "e": "象", "h": "馬", "r": "車", "c": "砲", "p": "卒"}
PIECE_VALUES = {"K": 10000, "R": 900, "C": 450, "H": 400, "E": 200, "A": 200, "P": 100}
VALID_PIECE_CODES = set("KAEHRCPkaehrcp")
MATE_SCORE = 100000
INF = float("inf")
TIP_DEPTH = 2
TIP_MOVE_THRESHOLD = 50

# row 0 = Black's back rank, row 9 = Red's back rank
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

_MOVE_PATTERN = re.compile(r"^\s*([A-Ia-i])\s*(\d)\s*[-\s>]*\s*([A-Ia-i])\s*(\d)\s*$")


def format_xiangqi_move(fr, fc, tr, tc):
    return f"{COL_LETTERS[fc]}{fr}-{COL_LETTERS[tc]}{tr}"


def parse_xiangqi_move(text):
    """Parse 'A3-A4' into (from_row, from_col, to_row, to_col) or None."""
    if not isinstance(text, str):
        return None
    m = _MOVE_PATTERN.match(text)
    if not m:
        return None
    fc = COL_LETTERS.index(m.group(1).upper())
    fr = int(m.group(2))
    tc = COL_LETTERS.index(m.group(3).upper())
    tr = int(m.group(4))
    return fr, fc, tr, tc


def _in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def _in_palace(row, col, red):
    if not (3 <= col <= 5):
        return False
    return 7 <= row <= 9 if red else 0 <= row <= 2


def _count_between(grid, fr, fc, tr, tc):
    """Pieces strictly between two squares on a straight line; -1 if not straight."""
    if fr == tr:
        step = 1 if tc > fc else -1
        return sum(1 for c in range(fc + step, tc, step) if grid[fr][c] is not None)
    if fc == tc:
        step = 1 if tr > fr else -1
        return sum(1 for r in range(fr + step, tr, step) if grid[r][fc] is not None)
    return -1


def _pseudo_legal(grid, fr, fc, tr, tc):
    """Movement rule check for one piece (ignores whether own king is left in check)."""
    if not (_in_bounds(fr, fc) and _in_bounds(tr, tc)):
        return False
    if (fr, fc) == (tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    red = piece.isupper()
    target = grid[tr][tc]
    if target is not None and target.isupper() == red:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()

    if kind == "K":
        return _in_palace(tr, tc, red) and adr + adc == 1
    if kind == "A":
        return _in_palace(tr, tc, red) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if (red and tr < 5) or (not red and tr > 4):
            return False  # elephants may not cross the river
        return grid[fr + dr // 2][fc + dc // 2] is None  # blocked eye
    if kind == "H":
        if (adr, adc) not in ((2, 1), (1, 2)):
            return False
        if adr == 2:
            leg = (fr + dr // 2, fc)
        else:
            leg = (fr, fc + dc // 2)
        return grid[leg[0]][leg[1]] is None
    if kind == "R":
        return _count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        between = _count_between(grid, fr, fc, tr, tc)
        if between < 0:
            return False
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if red else 1
        crossed = fr <= 4 if red else fr >= 5
        if dr == forward and dc == 0:
            return True
        if crossed and dr == 0 and adc == 1:
            return True
        return False
    return False


def _find_king(grid, red):
    target = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return (r, c)
    return None


def _apply_move(grid, fr, fc, tr, tc):
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def is_king_attacked(grid, red):
    """True if the king of side `red` is attacked (including the flying-general rule).
    A missing king counts as attacked."""
    king = _find_king(grid, red)
    if king is None:
        return True
    kr, kc = king
    opp_king = _find_king(grid, not red)
    if opp_king is not None and opp_king[1] == kc:
        if _count_between(grid, opp_king[0], opp_king[1], kr, kc) == 0:
            return True
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece.isupper() != red:
                if _pseudo_legal(grid, r, c, kr, kc):
                    return True
    return False


def generate_legal_moves(grid, red):
    """All legal moves (fr, fc, tr, tc) for side `red`."""
    moves = []
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or piece.isupper() != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if _pseudo_legal(grid, r, c, tr, tc):
                        sim = _apply_move(grid, r, c, tr, tc)
                        if not is_king_attacked(sim, red):
                            moves.append((r, c, tr, tc))
    return moves


def evaluate(grid):
    """Material evaluation from Red's perspective (positive favours Red)."""
    score = 0
    for row in grid:
        for piece in row:
            if piece is not None:
                value = PIECE_VALUES[piece.upper()]
                score += value if piece.isupper() else -value
    return score


def _minimax(grid, red_to_move, depth, alpha, beta):
    if depth == 0:
        return evaluate(grid)
    moves = generate_legal_moves(grid, red_to_move)
    if not moves:
        return -MATE_SCORE if red_to_move else MATE_SCORE
    if red_to_move:
        best = -INF
        for fr, fc, tr, tc in moves:
            score = _minimax(_apply_move(grid, fr, fc, tr, tc), False, depth - 1, alpha, beta)
            if score > best:
                best = score
            if best > alpha:
                alpha = best
            if alpha >= beta:
                break
        return best
    best = INF
    for fr, fc, tr, tc in moves:
        score = _minimax(_apply_move(grid, fr, fc, tr, tc), True, depth - 1, alpha, beta)
        if score < best:
            best = score
        if best < beta:
            beta = best
        if alpha >= beta:
            break
    return best


def _render_grid(grid, style):
    lines = []
    if style == "compact":
        header = "   " + "".join(COL_LETTERS)
    elif style == "expanded":
        header = "   " + "".join(f"{L}   " for L in COL_LETTERS)
    else:
        header = "   " + "".join(f"{L} " for L in COL_LETTERS)
    lines.append(header)

    def cell(piece):
        if style == "compact":
            return "." if piece is None else piece
        if piece is None:
            text = "· "
        else:
            text = RED_NAMES.get(piece) or BLACK_NAMES.get(piece, piece)
        return text + "  " if style == "expanded" else text

    for r in range(ROWS):
        lines.append(f"{r:>2} " + "".join(cell(grid[r][c]) for c in range(COLS)))
        if r == 4:
            if style == "compact":
                lines.append("   ----- river -----")
            else:
                lines.append("   ~~~~~~ 楚河 ~~~~~~ 漢界 ~~~~~~")
        elif style == "expanded" and r < ROWS - 1:
            lines.append("")
    return "\n".join(lines)


class XiangqiBoard:
    """9x10 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's.
    Pieces: uppercase = Red, lowercase = Black; None = empty."""

    ROWS = ROWS
    COLS = COLS

    def __init__(self, initial=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if initial:
            self.setup_initial()

    def setup_initial(self):
        for r, row in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(row):
                self.grid[r][c] = None if ch == "." else ch

    def in_bounds(self, row, col):
        return _in_bounds(row, col)

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError(f"coordinate out of board: ({row}, {col})")
        if piece is not None and piece not in VALID_PIECE_CODES:
            raise ValueError(f"invalid piece code: {piece}")
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col] if self.in_bounds(row, col) else None

    def find_king(self, red):
        return _find_king(self.grid, red)

    def copy(self):
        board = XiangqiBoard(initial=False)
        board.grid = [row[:] for row in self.grid]
        return board

    def render(self, style="standard"):
        return _render_grid(self.grid, style)


class XiangqiGame:
    """Two-player xiangqi game. Red (player1) moves first."""

    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.moves = []              # list of (fr, fc, tr, tc)
        self.game_id = None
        self.red_to_move = True
        self.finished = False
        self.winner = None
        self.result_type = None
        self.suspended = False
        self.start_time = None
        self.operation_log = []

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def player_of_side(self, red):
        return self.player1 if red else self.player2

    def current_player(self):
        return self.player_of_side(self.red_to_move)

    def _parse_move(self, text):
        return parse_xiangqi_move(text)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        if not (_in_bounds(from_row, from_col) and _in_bounds(to_row, to_col)):
            return False
        piece = self.board.grid[from_row][from_col]
        if piece is None:
            return False
        if piece.isupper() != self.red_to_move:
            return False
        if not _pseudo_legal(self.board.grid, from_row, from_col, to_row, to_col):
            return False
        sim = _apply_move(self.board.grid, from_row, from_col, to_row, to_col)
        return not is_king_attacked(sim, piece.isupper())

    def to_sequence(self):
        return ";".join(format_xiangqi_move(*m) for m in self.moves)

    def _log(self, action, detail=""):
        self.operation_log.append((int(time.time()), action, detail))
        if self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, action, detail)

    # ------------------------------------------------------------------
    # Moves and end conditions
    # ------------------------------------------------------------------
    def make_move(self, from_row, from_col, to_row, to_col):
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        captured = grid[to_row][to_col]
        self.board.place_piece(to_row, to_col, piece)
        self.board.place_piece(from_row, from_col, None)
        self.moves.append((from_row, from_col, to_row, to_col))
        mover_red = piece.isupper()
        if captured is not None and captured.upper() == "K":
            self._end(mover_red)
        elif not generate_legal_moves(self.board.grid, not mover_red):
            # checkmate or stalemate: the side to move loses
            self._end(mover_red)
        else:
            self.red_to_move = not self.red_to_move
        return True

    def _end(self, winner_red, result_type="win"):
        self.finished = True
        self.winner = self.player_of_side(winner_red)
        self.result_type = result_type

    def forfeit(self):
        if self.finished:
            return
        self._end(not self.red_to_move, result_type="forfeit")

    def in_check(self, red):
        return is_king_attacked(self.board.grid, red)

    def can_request_tip(self):
        return (not self.finished) and len(self.moves) >= TIP_MOVE_THRESHOLD

    def get_tip(self):
        """Minimax suggestion (depth-limited). Only available in the late phase.
        Returns (fr, fc, tr, tc) or None."""
        if not self.can_request_tip():
            return None
        red = self.red_to_move
        moves = generate_legal_moves(self.board.grid, red)
        if not moves:
            return None
        best_move = None
        best_score = -INF if red else INF
        for fr, fc, tr, tc in moves:
            sim = _apply_move(self.board.grid, fr, fc, tr, tc)
            score = _minimax(sim, not red, TIP_DEPTH - 1, -INF, INF)
            if (red and score > best_score) or (not red and score < best_score):
                best_score = score
                best_move = (fr, fc, tr, tc)
        return best_move

    def replay(self, move_sequence):
        self.board = XiangqiBoard()
        self.moves = []
        self.red_to_move = True
        self.finished = False
        self.winner = None
        self.result_type = None
        for token in (move_sequence or "").split(";"):
            if not token.strip():
                continue
            move = self._parse_move(token)
            if move is None or not self.make_move(*move):
                raise ValueError(f"invalid move in history: {token}")

    def restore(self, game_id, move_sequence):
        self.game_id = game_id
        self.replay(move_sequence)
        self._log("恢复对局", f"已恢复 {len(self.moves)} 手")

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def _persist(self, force=False):
        if self.game_id is None:
            return
        if force or len(self.moves) % 5 == 0:
            self.db_manager.update_progress(self.game_id, len(self.moves), self.to_sequence())

    def _finish_record(self):
        if self.game_id is None:
            return
        winner_id = self.winner.player_id if self.winner else None
        self.db_manager.finish_game(
            self.game_id, winner_id, int(time.time()), len(self.moves),
            self.to_sequence(), result_type=self.result_type,
        )
        self._log("对局结束", self.result_type or "")

    # ------------------------------------------------------------------
    # Interactive loop
    # ------------------------------------------------------------------
    def _show_status(self, style):
        print()
        print(self.board.render(style))
        side = "红方" if self.red_to_move else "黑方"
        print(f"第 {len(self.moves) + 1} 手 - 轮到 {self.current_player().name} ({side})")
        if self.in_check(self.red_to_move):
            print("【将军】")

    def run(self):
        """Run the interactive game. Returns the winner Player, or None with
        self.suspended=True if the game was saved and paused."""
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id,
                self.start_time,
            )
            self._log("开始对局", f"{self.player1.name}(红) vs {self.player2.name}(黑)")
        style = self.config_manager.get_board_style()
        print("输入走法如 B2-B4；命令: 提示 / 认输 / 保存退出")
        try:
            while not self.finished:
                self._show_status(style)
                text = input("请输入走法或命令: ").strip()
                cmd = text.lower()
                if cmd in ("认输", "forfeit"):
                    self.forfeit()
                    self._log("认输", self.current_player().name)
                    break
                if cmd in ("保存退出", "保存", "save", "q", "quit"):
                    self._persist(force=True)
                    self._log("保存退出", f"{len(self.moves)} 手")
                    self.suspended = True
                    print("对局已保存，可通过'继续对局'恢复。")
                    return None
                if cmd in ("提示", "tip"):
                    if not self.can_request_tip():
                        print(f"提示功能仅在第 {TIP_MOVE_THRESHOLD} 手之后开放。")
                    else:
                        tip = self.get_tip()
                        if tip is None:
                            print("暂无可用提示。")
                        else:
                            print(f"建议走法: {format_xiangqi_move(*tip)}")
                    continue
                move = self._parse_move(text)
                if move is None:
                    print("走法格式错误，请输入类似 A3-A4 的走法（列 A-I，行 0-9）。")
                    continue
                if not self._is_valid_move(*move):
                    print("走法不合法，请重新输入。")
                    continue
                self.make_move(*move)
                self._log("走子", format_xiangqi_move(*move))
                self._persist()
        except (EOFError, KeyboardInterrupt):
            print("\n输入中断，对局已自动保存。")
            self._persist(force=True)
            self.suspended = True
            return None

        self._finish_record()
        if self.winner:
            print(f"对局结束！恭喜 {self.winner.name} 获胜！")
        else:
            print("对局结束。")
        print(self.board.render(style))
        return self.winner
