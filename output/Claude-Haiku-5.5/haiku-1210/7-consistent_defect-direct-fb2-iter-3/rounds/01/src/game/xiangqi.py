"""Xiangqi (Chinese Chess) battle module."""
import re
import time

from utils.board_render import render_xiangqi

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
INF = 10 ** 9
SYNC_INTERVAL = 5
TIP_MIN_MOVES = 10
MINIMAX_DEPTH = 2


# ----------------------------------------------------------------- helpers
def color_of(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def opposite(color):
    return BLACK if color == RED else RED


def _in_palace(row, col, color):
    if not (3 <= col <= 5):
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def _on_own_side(row, color):
    return row >= 5 if color == RED else row <= 4


def _crossed_river(row, color):
    return row <= 4 if color == RED else row >= 5


def _count_between(grid, fr, fc, tr, tc):
    """Pieces strictly between two squares on a straight line, -1 if not straight."""
    if fr == tr:
        step = 1 if tc > fc else -1
        return sum(1 for c in range(fc + step, tc, step) if grid[fr][c] is not None)
    if fc == tc:
        step = 1 if tr > fr else -1
        return sum(1 for r in range(fr + step, tr, step) if grid[r][fc] is not None)
    return -1


def initial_grid():
    grid = [[None] * COLS for _ in range(ROWS)]
    back = "RHEAKAEHR"
    for col, piece in enumerate(back):
        grid[9][col] = piece
        grid[0][col] = piece.lower()
    for col in (1, 7):
        grid[7][col] = "C"
        grid[2][col] = "c"
    for col in (0, 2, 4, 6, 8):
        grid[6][col] = "P"
        grid[3][col] = "p"
    return grid


def find_king_in(grid, color):
    target = "K" if color == RED else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return (r, c)
    return None


def is_pattern_legal(grid, fr, fc, tr, tc):
    """Check the movement pattern of the piece at (fr, fc) only (no self-check test)."""
    if not in_bounds(fr, fc) or not in_bounds(tr, tc):
        return False
    if fr == tr and fc == tc:
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    color = color_of(piece)
    target = grid[tr][tc]
    if target is not None and color_of(target) == color:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()

    if kind == "K":
        return _in_palace(tr, tc, color) and adr + adc == 1
    if kind == "A":
        return _in_palace(tr, tc, color) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if not _on_own_side(tr, color):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if adr == 2 and adc == 1:
            leg_r, leg_c = fr + dr // 2, fc
        elif adr == 1 and adc == 2:
            leg_r, leg_c = fr, fc + dc // 2
        else:
            return False
        return grid[leg_r][leg_c] is None
    if kind == "R":
        if dr != 0 and dc != 0:
            return False
        return _count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if dr != 0 and dc != 0:
            return False
        blockers = _count_between(grid, fr, fc, tr, tc)
        if target is None:
            return blockers == 0
        return blockers == 1
    if kind == "P":
        forward = -1 if color == RED else 1
        if dr == forward and dc == 0:
            return True
        if _crossed_river(fr, color) and dr == 0 and adc == 1:
            return True
        return False
    return False


def kings_face(grid):
    red_king = find_king_in(grid, RED)
    black_king = find_king_in(grid, BLACK)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    return _count_between(grid, red_king[0], red_king[1], black_king[0], black_king[1]) == 0


def in_check(grid, color):
    king = find_king_in(grid, color)
    if king is None:
        return True
    if kings_face(grid):
        return True
    kr, kc = king
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and color_of(piece) != color:
                if is_pattern_legal(grid, r, c, kr, kc):
                    return True
    return False


def apply_move(grid, fr, fc, tr, tc):
    moved = grid[fr][fc]
    captured = grid[tr][tc]
    grid[tr][tc] = moved
    grid[fr][fc] = None
    return moved, captured


def undo_move(grid, fr, fc, tr, tc, moved, captured):
    grid[fr][fc] = moved
    grid[tr][tc] = captured


def is_move_legal(grid, fr, fc, tr, tc, color):
    if not in_bounds(fr, fc) or not in_bounds(tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None or color_of(piece) != color:
        return False
    if not is_pattern_legal(grid, fr, fc, tr, tc):
        return False
    moved, captured = apply_move(grid, fr, fc, tr, tc)
    try:
        return not in_check(grid, color)
    finally:
        undo_move(grid, fr, fc, tr, tc, moved, captured)


def legal_moves(grid, color):
    moves = []
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or color_of(piece) != color:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_move_legal(grid, r, c, tr, tc, color):
                        moves.append((r, c, tr, tc))
    return moves


def has_legal_move(grid, color):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or color_of(piece) != color:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_move_legal(grid, r, c, tr, tc, color):
                        return True
    return False


def evaluate(grid):
    """Static evaluation from Red's perspective (positive favours Red)."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            kind = piece.upper()
            color = color_of(piece)
            value = PIECE_VALUES[kind]
            if kind == "P" and _crossed_river(r, color):
                value += 40
            score += value if color == RED else -value
    return score


def parse_move_text(text):
    """Parse inputs such as 'B2 B3', 'b2b3' or 'B2-B3' into (fr, fc, tr, tc)."""
    if not isinstance(text, str):
        return None
    cleaned = re.sub(r"[\s\-,]", "", text)
    match = re.fullmatch(r"([A-Ia-i])(\d)([A-Ia-i])(\d)", cleaned)
    if not match:
        return None
    fc = ord(match.group(1).upper()) - ord("A")
    fr = int(match.group(2))
    tc = ord(match.group(3).upper()) - ord("A")
    tr = int(match.group(4))
    return fr, fc, tr, tc


def _label(row, col):
    return "%s%d" % (chr(ord("A") + col), row)


# ------------------------------------------------------------------- board
class XiangqiBoard:
    def __init__(self):
        self.grid = initial_grid()

    def setup_initial(self):
        self.grid = initial_grid()

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        if in_bounds(row, col):
            return self.grid[row][col]
        return None

    def find_king(self, color):
        return find_king_in(self.grid, color)


# -------------------------------------------------------------------- game
class XiangqiGame:
    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1          # Red, moves first
        self.player2 = player2          # Black
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.turn = RED
        self.history = []               # (fr, fc, tr, tc, moved, captured)
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.result_reason = ""
        self.can_undo = False
        self.operation_log = []

    # ----------------------------------------------------------- bookkeeping
    def _log(self, text):
        self.operation_log.append("[%s] %s" % (time.strftime("%H:%M:%S"), text))

    def _style(self):
        return self.config.get("board_style", "standard") if self.config else "standard"

    def _player_for_color(self, color):
        return self.player1 if color == RED else self.player2

    def current_player(self):
        return self._player_for_color(self.turn)

    def move_sequence(self):
        return " ".join("%d,%d,%d,%d" % (fr, fc, tr, tc) for fr, fc, tr, tc, _, _ in self.history)

    def start(self):
        if self.game_id is None:
            self.start_time = time.time()
            self.game_id = self.db.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time
            )
            self._log("对局开始 / Battle started")
        return self.game_id

    def resume(self, game_id, move_sequence):
        """Rebuild the position from a cached move sequence (crash recovery)."""
        self.game_id = game_id
        grid = self.board.grid
        for token in (move_sequence or "").split():
            parts = token.split(",")
            if len(parts) != 4:
                continue
            try:
                fr, fc, tr, tc = (int(x) for x in parts)
            except ValueError:
                continue
            if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
                continue
            moved, captured = apply_move(grid, fr, fc, tr, tc)
            self.history.append((fr, fc, tr, tc, moved, captured))
            self.turn = opposite(self.turn)
        self.can_undo = False
        self._log("对局已从日志恢复 / Battle recovered from log (%d moves)" % len(self.history))

    def sync_progress(self):
        if self.game_id is not None and not self.finished:
            self.db.update_game_progress(self.game_id, len(self.history), self.move_sequence())

    def suspend(self):
        self.sync_progress()
        self._log("对局暂存 / Battle suspended")

    # ------------------------------------------------------------- rules
    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        return is_move_legal(self.board.grid, from_row, from_col, to_row, to_col, self.turn)

    def _finish(self, winner_color, reason):
        self.finished = True
        self.winner = self._player_for_color(winner_color) if winner_color else None
        self.result_reason = reason
        if self.game_id is not None:
            self.db.finish_game(
                self.game_id,
                self.winner.player_id if self.winner else None,
                time.time(),
                len(self.history),
                self.move_sequence(),
            )
        self._log("对局结束 / Battle finished: %s" % reason)

    # ---------------------------------------------------------- actions
    def play_move(self, from_row, from_col, to_row, to_col):
        """Make a move for the side to move. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束 / The game is over."
        if self.game_id is None:
            self.start()
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False, "非法走法：棋子不能这样走，或会导致己方被将军/王面对面。"
        mover_color = self.turn
        mover = self.current_player()
        moved, captured = apply_move(self.board.grid, from_row, from_col, to_row, to_col)
        self.history.append((from_row, from_col, to_row, to_col, moved, captured))
        self.can_undo = True
        self.turn = opposite(self.turn)
        move_text = "%s-%s" % (_label(from_row, from_col), _label(to_row, to_col))
        self._log("%s 走 %s / %s plays %s" % (mover.name, move_text, mover.name, move_text))

        if captured is not None and captured.upper() == "K":
            self._finish(mover_color, "擒王 / King captured")
            return True, "%s 获胜！/ %s wins!" % (mover.name, mover.name)

        if not has_legal_move(self.board.grid, self.turn):
            if in_check(self.board.grid, self.turn):
                reason = "将死 / Checkmate"
            else:
                reason = "困毙 / Stalemate: side to move has no legal moves"
            self._finish(mover_color, reason)
            return True, "%s 获胜（%s）" % (mover.name, reason)

        if self.history and len(self.history) % SYNC_INTERVAL == 0:
            self.sync_progress()
        message = "%s 走 %s" % (mover.name, move_text)
        if in_check(self.board.grid, self.turn):
            message += "\n将军! / Check!"
        return True, message

    def undo(self):
        """Undo only the last move."""
        if self.finished:
            return False, "对局已结束，无法撤销 / Cannot undo after the game ended."
        if not self.history:
            return False, "没有可撤销的走法 / Nothing to undo."
        if not self.can_undo:
            return False, "只能撤销最后一步 / Only the last move can be undone."
        fr, fc, tr, tc, moved, captured = self.history.pop()
        undo_move(self.board.grid, fr, fc, tr, tc, moved, captured)
        self.turn = color_of(moved)
        self.can_undo = False
        self._log("撤销走法 / Undo last move")
        self.sync_progress()
        return True, "已撤销最后一步 / Last move undone."

    def resign(self, color=None):
        if self.finished:
            return False, "对局已结束 / The game is over."
        if self.game_id is None:
            self.start()
        loser = color or self.turn
        winner = opposite(loser)
        self._finish(winner, "认输 / Resignation by %s" % loser)
        return True, "%s 认输，%s 获胜。" % (self._player_for_color(loser).name,
                                          self._player_for_color(winner).name)

    def _minimax(self, grid, color, depth, alpha, beta):
        """Minimax with alpha-beta pruning; returns score from Red's perspective."""
        if depth == 0:
            return evaluate(grid)
        moves = legal_moves(grid, color)
        if not moves:
            return -INF if color == RED else INF
        if color == RED:
            value = -INF
            for fr, fc, tr, tc in moves:
                moved, captured = apply_move(grid, fr, fc, tr, tc)
                try:
                    value = max(value, self._minimax(grid, BLACK, depth - 1, alpha, beta))
                finally:
                    undo_move(grid, fr, fc, tr, tc, moved, captured)
                alpha = max(alpha, value)
                if alpha >= beta:
                    break
            return value
        value = INF
        for fr, fc, tr, tc in moves:
            moved, captured = apply_move(grid, fr, fc, tr, tc)
            try:
                value = min(value, self._minimax(grid, RED, depth - 1, alpha, beta))
            finally:
                undo_move(grid, fr, fc, tr, tc, moved, captured)
            beta = min(beta, value)
            if alpha >= beta:
                break
        return value

    def get_tip(self):
        """Minimax suggestion. Tips are only provided once the game has reached
        the recent-move phase (at least TIP_MIN_MOVES moves). Returns
        ((fr, fc, tr, tc), score) or None."""
        if self.finished or len(self.history) < TIP_MIN_MOVES:
            return None
        grid = self.board.grid
        best_move, best_score = None, None
        for fr, fc, tr, tc in legal_moves(grid, self.turn):
            moved, captured = apply_move(grid, fr, fc, tr, tc)
            try:
                score = self._minimax(grid, opposite(self.turn), MINIMAX_DEPTH - 1, -INF, INF)
            finally:
                undo_move(grid, fr, fc, tr, tc, moved, captured)
            better = best_score is None or (
                score > best_score if self.turn == RED else score < best_score
            )
            if better:
                best_move, best_score = (fr, fc, tr, tc), score
        if best_move is None:
            return None
        return best_move, best_score

    # ------------------------------------------------------------ UI loop
    def _show_status(self):
        print("当前走棋: %s (%s)  已走 %d 步" % (
            self.current_player().name, "红 Red" if self.turn == RED else "黑 Black",
            len(self.history)))
        if in_check(self.board.grid, self.turn):
            print("  * 当前处于被将军状态 / You are in check!")
        for entry in self.operation_log[-3:]:
            print("  " + entry)

    def run(self):
        """Interactive battle loop. Returns the winner Player, or None if suspended."""
        self.start()
        print("输入走法如 B2 B3 (列A-I 行0-9)，命令: undo / tip / resign / save")
        while not self.finished:
            print(render_xiangqi(self.board.grid, self._style()))
            self._show_status()
            try:
                text = input("> ").strip()
            except (EOFError, KeyboardInterrupt):
                self.suspend()
                print("\n对局已暂存 / Battle saved.")
                return None
            command = text.lower()
            if command in ("save", "quit", "exit", "q"):
                self.suspend()
                print("对局已保存，可在'继续对局'中恢复。")
                return None
            if command in ("undo", "u"):
                _, message = self.undo()
            elif command in ("resign", "forfeit"):
                _, message = self.resign()
            elif command in ("tip", "hint", "t"):
                tip = self.get_tip()
                if tip is None:
                    message = "提示仅在至少走过 %d 步后提供。" % TIP_MIN_MOVES
                else:
                    (fr, fc, tr, tc), score = tip
                    message = "建议走法 / Suggested: %s %s (评估 %d)" % (
                        _label(fr, fc), _label(tr, tc), score)
            else:
                move = parse_move_text(text)
                if move is None:
                    message = "格式错误，请输入如 B2 B3 的走法。"
                else:
                    _, message = self.play_move(*move)
            print(message)
        print(render_xiangqi(self.board.grid, self._style()))
        print("对局结束(%s)，胜者: %s" % (self.result_reason,
                                      self.winner.name if self.winner else "无"))
        return self.winner
