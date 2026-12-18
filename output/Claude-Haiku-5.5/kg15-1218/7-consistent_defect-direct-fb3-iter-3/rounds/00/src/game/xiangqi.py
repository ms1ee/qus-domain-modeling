"""Chinese chess (Xiangqi) battle module."""

import re
import time

RED = "red"
BLACK = "black"
ROWS = 10
COLS = 9
INF = 10 ** 6
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MOVE_PATTERN = re.compile(r"^([a-iA-I])(\d)\s*([a-iA-I])(\d)$")
GAPS = {"compact": 0, "standard": 1, "expanded": 2}
SIDE_NAMES = {RED: "红方", BLACK: "黑方"}

HELP_TEXT = (
    "命令说明：\n"
    "  走法：起点列行+终点列行，例如 b7b0（列 a-i，行 0-9，行 0 为黑方底线）\n"
    "  tip     ：提示（基于极小化极大搜索的推荐走法）\n"
    "  forfeit ：认输\n"
    "  pause   ：暂存对局并返回主菜单\n"
    "  help    ：显示本帮助"
)


# ----------------------------------------------------------------------
# pure helpers operating on a 10x9 grid
# ----------------------------------------------------------------------
def side_of(piece):
    return RED if piece.isupper() else BLACK


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, side):
    if not (3 <= col <= 5):
        return False
    if side == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def on_own_side(row, side):
    """Elephants may not cross the river."""
    if side == RED:
        return row >= 5
    return row <= 4


def crossed_river(row, side):
    """Soldiers gain sideways moves after crossing the river."""
    if side == RED:
        return row <= 4
    return row >= 5


def _count_between(grid, fr, fc, tr, tc):
    if fr == tr:
        lo, hi = sorted((fc, tc))
        return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
    lo, hi = sorted((fr, tr))
    return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)


def _find_king(grid, side):
    target = "K" if side == RED else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def _kings_face(grid):
    red = _find_king(grid, RED)
    black = _find_king(grid, BLACK)
    if red is None or black is None or red[1] != black[1]:
        return False
    lo, hi = sorted((red[0], black[0]))
    return all(grid[r][red[1]] is None for r in range(lo + 1, hi))


def _is_pattern_move(grid, fr, fc, tr, tc):
    """Movement-pattern check only (no check/self-facing validation)."""
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    piece = grid[fr][fc]
    if piece is None or (fr, fc) == (tr, tc):
        return False
    target = grid[tr][tc]
    side = side_of(piece)
    if target is not None and side_of(target) == side:
        return False
    kind = piece.upper()
    dr = tr - fr
    dc = tc - fc
    adr = abs(dr)
    adc = abs(dc)

    if kind == "K":
        return in_palace(tr, tc, side) and adr + adc == 1
    if kind == "A":
        return in_palace(tr, tc, side) and adr == 1 and adc == 1
    if kind == "E":
        if not (adr == 2 and adc == 2 and on_own_side(tr, side)):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if adr == 2 and adc == 1:
            leg = (fr + dr // 2, fc)
        elif adr == 1 and adc == 2:
            leg = (fr, fc + dc // 2)
        else:
            return False
        return grid[leg[0]][leg[1]] is None
    if kind in ("R", "C"):
        if fr != tr and fc != tc:
            return False
        between = _count_between(grid, fr, fc, tr, tc)
        if kind == "R":
            return between == 0
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = dr == -1 if side == RED else dr == 1
        if dc == 0 and adr == 1 and forward:
            return True
        if dr == 0 and adc == 1 and crossed_river(fr, side):
            return True
        return False
    return False


def _in_check(grid, side):
    king = _find_king(grid, side)
    if king is None:
        return False
    kr, kc = king
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and side_of(piece) != side:
                if _is_pattern_move(grid, r, c, kr, kc):
                    return True
    return False


def is_legal(grid, fr, fc, tr, tc):
    """Full legality: movement pattern, no kings facing, own king not left in check."""
    if not _is_pattern_move(grid, fr, fc, tr, tc):
        return False
    piece = grid[fr][fc]
    captured = grid[tr][tc]
    side = side_of(piece)
    grid[tr][tc] = piece
    grid[fr][fc] = None
    try:
        return not _kings_face(grid) and not _in_check(grid, side)
    finally:
        grid[fr][fc] = piece
        grid[tr][tc] = captured


def _iter_legal_moves(grid, side):
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or side_of(piece) != side:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_legal(grid, fr, fc, tr, tc):
                        yield (fr, fc, tr, tc)


def legal_moves(grid, side):
    return list(_iter_legal_moves(grid, side))


def has_legal_moves(grid, side):
    return any(True for _ in _iter_legal_moves(grid, side))


def evaluate(grid):
    """Material-based evaluation from Red's perspective."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P" and crossed_river(r, side_of(piece)):
                value += 10
            score += value if side_of(piece) == RED else -value
    return score


def minimax(grid, side, depth):
    """Minimax search used only for move tips. Returns score from Red's perspective."""
    if depth == 0:
        return evaluate(grid)
    moves = legal_moves(grid, side)
    if not moves:
        return -INF if side == RED else INF
    maximizing = side == RED
    best = -INF if maximizing else INF
    next_side = BLACK if maximizing else RED
    for fr, fc, tr, tc in moves:
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        try:
            value = minimax(grid, next_side, depth - 1)
        finally:
            grid[fr][fc] = piece
            grid[tr][tc] = captured
        if maximizing:
            best = max(best, value)
        else:
            best = min(best, value)
    return best


# ----------------------------------------------------------------------
# board and game
# ----------------------------------------------------------------------
class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank.

    Uppercase piece codes are Red, lowercase are Black.
    K king, A advisor, E elephant, H horse, R chariot, C cannon, P soldier.
    """

    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        back = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for c, piece in enumerate(back):
            self.grid[9][c] = piece
            self.grid[0][c] = piece.lower()
        for c in (1, 7):
            self.grid[7][c] = "C"
            self.grid[2][c] = "c"
        for c in (0, 2, 4, 6, 8):
            self.grid[6][c] = "P"
            self.grid[3][c] = "p"

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece (None clears the cell). Returns the previous content."""
        previous = self.grid[row][col]
        self.grid[row][col] = piece
        return previous

    def render(self, style="standard"):
        gap = " " * GAPS.get(style, 1)
        lines = ["   " + gap.join(chr(ord("a") + c) for c in range(COLS))]
        for r in range(ROWS):
            cells = [self.grid[r][c] or "·" for c in range(COLS)]
            lines.append("%2d " % r + gap.join(cells))
            if r == 4:
                lines.append("   " + "    楚 河" + "          汉 界")
        return "\n".join(lines)


class XiangqiGame:
    """Two-player Xiangqi match. Player1 plays Red (moves first), player2 plays Black."""

    GAME_TYPE = "xiangqi"
    SAVE_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager, game_id=None):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.game_id = game_id
        self.history = []
        self.operations = []
        self.winner = None
        self.result = None
        self.finished = False

    # ------------------------------------------------------------------
    # state helpers
    # ------------------------------------------------------------------
    def side_to_move(self):
        return RED if len(self.history) % 2 == 0 else BLACK

    def player_for_side(self, side):
        return self.player1 if side == RED else self.player2

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def _show_board(self):
        print(self.board.render(self._style()))

    def _log(self, text):
        self.operations.append(text)
        if self.game_id is not None:
            self.db_manager.log_operation(self.game_id, text)

    @staticmethod
    def _notation(fr, fc, tr, tc):
        return "%s%d%s%d" % (chr(ord("a") + fc), fr, chr(ord("a") + tc), tr)

    def parse_move(self, text):
        """Parse 'b7b0' into (from_row, from_col, to_row, to_col). Returns None if invalid."""
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.match(text.strip())
        if not match:
            return None
        fc = ord(match.group(1).lower()) - ord("a")
        fr = int(match.group(2))
        tc = ord(match.group(3).lower()) - ord("a")
        tr = int(match.group(4))
        if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
            return None
        return fr, fc, tr, tc

    # ------------------------------------------------------------------
    # validity
    # ------------------------------------------------------------------
    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """True if the move is legal for the piece on the start square under all Xiangqi rules."""
        return is_legal(self.board.grid, from_row, from_col, to_row, to_col)

    # ------------------------------------------------------------------
    # moves
    # ------------------------------------------------------------------
    def _apply(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        entry = {
            "fr": fr, "fc": fc, "tr": tr, "tc": tc,
            "piece": piece, "captured": captured,
            "notation": self._notation(fr, fc, tr, tc),
            "side": side_of(piece),
        }
        self.history.append(entry)
        return entry

    def replay(self, notations):
        """Rebuild the position from stored notations (used when resuming)."""
        for text in notations:
            move = self.parse_move(text)
            if move is None or not self._is_valid_move(*move):
                continue
            self._apply(*move)

    def _save_moves(self):
        if self.game_id is None:
            return
        self.db_manager.save_moves(self.game_id, [e["notation"] for e in self.history])

    def _create_record(self):
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, time.time()
        )
        self._log("开始对局：红方 %s，黑方 %s" % (self.player1.name, self.player2.name))

    def make_move(self, fr, fc, tr, tc):
        """Validate for the side to move and apply. Returns (ok, message)."""
        if self.finished:
            return False, "对局已结束。"
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False, "起点没有棋子。"
        side = side_of(piece)
        if side != self.side_to_move():
            return False, "这不是轮到你方走的棋子。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "走法不合规，请重新输入。"
        mover = self.player_for_side(side)
        entry = self._apply(fr, fc, tr, tc)
        self._log("%s %s 走 %s" % (SIDE_NAMES[side], mover.name, entry["notation"]))

        if entry["captured"] is not None and entry["captured"].upper() == "K":
            self._finish(mover, "win")
            return True, "吃掉对方将帅，%s 获胜！" % mover.name

        next_side = BLACK if side == RED else RED
        if not has_legal_moves(grid, next_side):
            self._finish(mover, "win")
            return True, "对方无子可动（困毙），%s 获胜！" % mover.name

        if len(self.history) % self.SAVE_INTERVAL == 0:
            self._save_moves()
        message = "走棋成功。"
        if _in_check(grid, next_side):
            message += " 将军！"
        return True, message

    def tip(self):
        """Recommend a move for the side to move using minimax with depth 2."""
        side = self.side_to_move()
        grid = self.board.grid
        best_move = None
        best_score = None
        for fr, fc, tr, tc in legal_moves(grid, side):
            piece = grid[fr][fc]
            captured = grid[tr][tc]
            grid[tr][tc] = piece
            grid[fr][fc] = None
            try:
                score = minimax(grid, BLACK if side == RED else RED, 1)
            finally:
                grid[fr][fc] = piece
                grid[tr][tc] = captured
            better = best_score is None or (score > best_score if side == RED else score < best_score)
            if better:
                best_score = score
                best_move = (fr, fc, tr, tc)
        return best_move

    def forfeit(self):
        loser = self.player_for_side(self.side_to_move())
        winner = self.player2 if loser.player_id == self.player1.player_id else self.player1
        self._log("%s 认输" % loser.name)
        print("%s 认输，%s 获胜。" % (loser.name, winner.name))
        self._finish(winner, "forfeit")
        return winner

    def _finish(self, winner, result):
        self.finished = True
        self.winner = winner
        self.result = result
        self._log("对局结束，结果：%s" % result)
        if self.game_id is not None:
            notations = [e["notation"] for e in self.history]
            self._save_moves()
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                time.time(),
                len(notations),
                notations,
                result=result,
            )

    def pause(self):
        if self.game_id is not None and not self.finished:
            self._log("暂停对局")
            self._save_moves()
            print("对局已暂存，可在【继续对局】中恢复。")

    # ------------------------------------------------------------------
    # interactive loop
    # ------------------------------------------------------------------
    def play(self):
        if self.game_id is None:
            self._create_record()
        else:
            print("继续未完成的中国象棋对局。")
        print("中国象棋：红方 %s  vs  黑方 %s" % (self.player1.name, self.player2.name))
        self._show_board()
        while not self.finished:
            side = self.side_to_move()
            player = self.player_for_side(side)
            try:
                raw = input("[%s %s] 请输入走法(如 b7b0)或命令: " % (SIDE_NAMES[side], player.name))
            except (EOFError, KeyboardInterrupt):
                print()
                self.pause()
                return None
            text = raw.strip()
            command = text.lower()
            if not command:
                continue
            if command == "help":
                print(HELP_TEXT)
                continue
            if command in ("pause", "exit", "quit"):
                self.pause()
                return None
            if command in ("forfeit", "giveup", "surrender"):
                self.forfeit()
                continue
            if command == "tip":
                move = self.tip()
                if move is None:
                    print("当前无可行走法。")
                else:
                    print("推荐走法：%s" % self._notation(*move))
                continue
            move = self.parse_move(text)
            if move is None:
                print("走法格式错误！请使用如 b7b0 的格式（列 a-i，行 0-9）。")
                continue
            ok, message = self.make_move(*move)
            print(message)
            if ok and not self.finished:
                self._show_board()
            elif ok:
                self._show_board()
        return self.winner
