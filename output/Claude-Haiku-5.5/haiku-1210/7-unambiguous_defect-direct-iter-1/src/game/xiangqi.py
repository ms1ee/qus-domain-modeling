"""Chinese chess (Xiangqi) rule engine on a 9x10 board with minimax tips."""
import re
import time

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
CACHE_INTERVAL = 5
MATE_SCORE = 100000
INF = float("inf")
COL_LETTERS = "abcdefghi"
PIECE_NAMES = {
    "K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵",
    "k": "將", "a": "士", "e": "象", "h": "馬", "r": "車", "c": "砲", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
_MOVE_RE = re.compile(r"^([a-iA-I])\s*(\d)\s*([a-iA-I])\s*(\d)$")


# ----- module-level rule helpers (operate on a 10x9 grid) ---------------------
def color_of(piece):
    return RED if piece.isupper() else BLACK


def opponent(color):
    return BLACK if color == RED else RED


def in_board(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, color):
    if not 3 <= col <= 5:
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def crossed_river(row, color):
    return row <= 4 if color == RED else row >= 5


def _pieces_between(grid, fr, fc, tr, tc):
    count = 0
    if fr == tr:
        step = 1 if tc > fc else -1
        for c in range(fc + step, tc, step):
            if grid[fr][c] is not None:
                count += 1
    elif fc == tc:
        step = 1 if tr > fr else -1
        for r in range(fr + step, tr, step):
            if grid[r][fc] is not None:
                count += 1
    return count


def pseudo_legal(grid, fr, fc, tr, tc):
    """Movement rule check for one piece, ignoring self-check and kings facing."""
    if not (in_board(fr, fc) and in_board(tr, tc)):
        return False
    if (fr, fc) == (tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    color = color_of(piece)
    if target is not None and color_of(target) == color:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()

    if kind == "K":
        return in_palace(tr, tc, color) and adr + adc == 1
    if kind == "A":
        return in_palace(tr, tc, color) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if color == RED and tr < 5:
            return False
        if color == BLACK and tr > 4:
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if (adr, adc) not in ((2, 1), (1, 2)):
            return False
        if adr == 2:
            leg_r, leg_c = fr + dr // 2, fc
        else:
            leg_r, leg_c = fr, fc + dc // 2
        return grid[leg_r][leg_c] is None
    if kind == "R":
        if not (dr == 0 or dc == 0):
            return False
        return _pieces_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if not (dr == 0 or dc == 0):
            return False
        between = _pieces_between(grid, fr, fc, tr, tc)
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if color == RED else 1
        if dr == forward and dc == 0:
            return True
        if dr == 0 and adc == 1:
            return crossed_river(fr, color)
        return False
    return False


def find_king(grid, color):
    symbol = "K" if color == RED else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == symbol:
                return r, c
    return None


def kings_facing(grid):
    red_king = find_king(grid, RED)
    black_king = find_king(grid, BLACK)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    lo, hi = sorted((red_king[0], black_king[0]))
    for r in range(lo + 1, hi):
        if grid[r][col] is not None:
            return False
    return True


def is_in_check(grid, color):
    king = find_king(grid, color)
    if king is None:
        return True
    kr, kc = king
    enemy = opponent(color)
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and color_of(piece) == enemy:
                if pseudo_legal(grid, r, c, kr, kc):
                    return True
    return False


def apply_move(grid, fr, fc, tr, tc):
    new = [row[:] for row in grid]
    new[tr][tc] = new[fr][fc]
    new[fr][fc] = None
    return new


def is_legal(grid, fr, fc, tr, tc):
    if not pseudo_legal(grid, fr, fc, tr, tc):
        return False
    color = color_of(grid[fr][fc])
    new = apply_move(grid, fr, fc, tr, tc)
    if kings_facing(new):
        return False
    return not is_in_check(new, color)


def legal_moves(grid, color):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or color_of(piece) != color:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_legal(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def evaluate(grid, color):
    """Static material evaluation from the perspective of `color`."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            owner = color_of(piece)
            if kind == "P" and crossed_river(r, owner):
                value += 15
            score += value if owner == color else -value
    return score


def minimax(grid, to_move, depth, alpha, beta, root):
    """Alpha-beta minimax; `root` is the colour the evaluation favours."""
    if depth == 0:
        return evaluate(grid, root)
    moves = legal_moves(grid, to_move)
    if not moves:
        # no legal move means the side to move is checkmated or stalemated (loses)
        return -MATE_SCORE if to_move == root else MATE_SCORE
    if to_move == root:
        best = -INF
        for fr, fc, tr, tc in moves:
            val = minimax(apply_move(grid, fr, fc, tr, tc), opponent(to_move),
                          depth - 1, alpha, beta, root)
            best = max(best, val)
            alpha = max(alpha, best)
            if alpha >= beta:
                break
        return best
    best = INF
    for fr, fc, tr, tc in moves:
        val = minimax(apply_move(grid, fr, fc, tr, tc), opponent(to_move),
                      depth - 1, alpha, beta, root)
        best = min(best, val)
        beta = min(beta, best)
        if alpha >= beta:
            break
    return best


def best_move(grid, color, depth=2):
    """Return ((fr, fc, tr, tc), score) for the best move found by minimax."""
    best = None
    best_score = -INF
    alpha = -INF
    for fr, fc, tr, tc in legal_moves(grid, color):
        score = minimax(apply_move(grid, fr, fc, tr, tc), opponent(color),
                        depth - 1, alpha, INF, color)
        if best is None or score > best_score:
            best, best_score = (fr, fc, tr, tc), score
        alpha = max(alpha, best_score)
    return best, best_score


def parse_move(text):
    if not isinstance(text, str):
        return None
    match = _MOVE_RE.match(text.strip())
    if not match:
        return None
    fc = COL_LETTERS.index(match.group(1).lower())
    fr = int(match.group(2))
    tc = COL_LETTERS.index(match.group(3).lower())
    tr = int(match.group(4))
    if not (in_board(fr, fc) and in_board(tr, tc)):
        return None
    return fr, fc, tr, tc


def format_move(fr, fc, tr, tc):
    return "%s%d%s%d" % (COL_LETTERS[fc], fr, COL_LETTERS[tc], tr)


def _board_style(config_manager):
    style = getattr(config_manager, "board_style", None) if config_manager is not None else None
    return style if style in SEPARATORS else "standard"


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank."""

    def __init__(self, empty=False):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if not empty:
            self.setup_initial()

    def setup_initial(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        back = "RHEAKAEHR"
        for c, piece in enumerate(back):
            self.grid[0][c] = piece.lower()
            self.grid[9][c] = piece
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for c in (0, 2, 4, 6, 8):
            self.grid[3][c] = "p"
            self.grid[6][c] = "P"

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece code at (row, col); None clears the cell."""
        self.grid[row][col] = piece

    def copy(self):
        clone = XiangqiBoard(empty=True)
        clone.grid = [row[:] for row in self.grid]
        return clone

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COL_LETTERS)]
        for r in range(ROWS):
            cells = sep.join(PIECE_NAMES[p] if p else "·" for p in self.grid[r])
            lines.append("%2d %s" % (r, cells))
            if r == 4:
                lines.append("   ═══════ 楚 河   汉 界 ═══════")
        return "\n".join(lines)


class XiangqiGame:
    """A two-player Xiangqi match. Constructing it does not start it."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.color_of_player = {player1.player_id: RED, player2.player_id: BLACK}
        self.current_player = player1
        self.current_color = RED
        self.moves = []
        self.game_id = None
        self.start_time = None
        self.winner = None
        self.finished = False
        self.operation_log = []
        self._unsaved = 0
        self._replaying = False

    # ----- lifecycle ---------------------------------------------------------
    def start(self):
        self.start_time = int(time.time())
        self.game_id = self.db_manager.create_game_record(
            "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time)
        self._log("start", "对局开始")
        return self.game_id

    def resume(self, game_id, start_time, move_sequence):
        self.game_id = game_id
        self.start_time = start_time
        self._replaying = True
        ok = True
        for token in (move_sequence or "").split():
            success, _ = self.make_move(token)
            if not success:
                ok = False
                break
        self._replaying = False
        self._unsaved = 0
        return ok

    def save_progress(self):
        self._flush(force=True)

    # ----- rules -------------------------------------------------------------
    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return is_legal(self.board.grid, from_row, from_col, to_row, to_col)

    def _player_for_color(self, color):
        return self.player1 if self.color_of_player[self.player1.player_id] == color else self.player2

    def _apply_move(self, fr, fc, tr, tc):
        mover_color = self.current_color
        captured = self.board.get(tr, tc)
        self.board.place_piece(tr, tc, self.board.get(fr, fc))
        self.board.place_piece(fr, fc, None)
        self.moves.append(format_move(fr, fc, tr, tc))
        self._unsaved += 1
        opp = opponent(mover_color)
        self.current_color = opp
        self.current_player = self._player_for_color(opp)
        if captured is not None and captured.upper() == "K":
            self._finish(self._player_for_color(mover_color))
        elif not legal_moves(self.board.grid, opp):
            # checkmate or stalemate (困毙): the side that cannot move loses
            self._finish(self._player_for_color(mover_color))
        self._maybe_flush()

    def make_move(self, text):
        if self.finished:
            return False, "对局已结束。"
        parsed = parse_move(text)
        if parsed is None:
            return False, "走法格式错误，请输入如 e3e4 的坐标（列a-i，行0-9）。"
        fr, fc, tr, tc = parsed
        piece = self.board.get(fr, fc)
        if piece is None:
            return False, "起点没有棋子。"
        if color_of(piece) != self.current_color:
            return False, "这不是你的棋子（当前轮到%s）。" % ("红方" if self.current_color == RED else "黑方")
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "不符合象棋走法规则，或会导致己方被将军/双方王帅照面。"
        mover = self.current_player
        self._apply_move(fr, fc, tr, tc)
        token = format_move(fr, fc, tr, tc)
        if self.finished:
            return True, "%s 走 %s，%s 获胜。" % (mover.name, token, self.winner.name)
        msg = "%s 走 %s。" % (mover.name, token)
        if is_in_check(self.board.grid, self.current_color):
            msg += " 将军！"
        return True, msg

    def tip(self):
        """Return a suggested move text using a depth-2 minimax search."""
        if self.finished:
            return "对局已结束，无提示。"
        move, score = best_move(self.board.grid, self.current_color, depth=2)
        if move is None:
            return "当前无可行走法。"
        text = format_move(*move)
        return "建议走法：%s（局面评估 %+d）" % (text, int(score) if score != INF else 0)

    def resign(self, player):
        if self.finished:
            return False, "对局已结束。"
        winner = self.player2 if player is self.player1 else self.player1
        self._log("resign", "%s 认输" % player.name)
        self._finish(winner)
        return True, "%s 认输，%s 获胜。" % (player.name, winner.name)

    def move_sequence_text(self):
        return " ".join(self.moves)

    def render(self):
        return self.board.render(_board_style(self.config_manager))

    # ----- persistence -------------------------------------------------------
    def _log(self, action, detail):
        stamp = time.strftime("%H:%M:%S")
        self.operation_log.append("[%s] %s: %s" % (stamp, action, detail))
        if self.game_id is not None and self.db_manager is not None:
            self.db_manager.append_log(self.game_id, action, detail)

    def _maybe_flush(self):
        if not self._replaying and self._unsaved >= CACHE_INTERVAL:
            self._flush()

    def _flush(self, force=False):
        if self.game_id is None or self.db_manager is None:
            return
        if self._unsaved == 0 and not force:
            return
        self.db_manager.update_game_progress(
            self.game_id, len(self.moves), self.move_sequence_text(), int(time.time()))
        self._unsaved = 0

    def _finish(self, winner):
        if self.finished:
            return
        self.finished = True
        self.winner = winner
        self._log("finish", "%s 获胜" % winner.name)
        if self.game_id is not None and self.db_manager is not None:
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id,
                int(time.time()),
                len(self.moves),
                self.move_sequence_text(),
            )
        self._unsaved = 0
