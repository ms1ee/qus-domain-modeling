"""Chinese chess (xiangqi) battle module on a 9x10 board with minimax hints."""
import re

from game.base import BaseGame

ROWS = 10
COLS = 9
COL_LETTERS = "abcdefghi"
EMPTY_SYMBOL = "+"
MATE = 100000
INF = float("inf")
MOVE_PATTERN = re.compile(r"\s*([a-iA-I])\s*(\d)\s*[-\s,]*\s*([a-iA-I])\s*(\d)\s*")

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


def is_red(piece):
    return piece.isupper()


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, red):
    if not (3 <= col <= 5):
        return False
    return 7 <= row <= 9 if red else 0 <= row <= 2


def count_between(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two squares on the same row or column."""
    step_r = (tr > fr) - (tr < fr)
    step_c = (tc > fc) - (tc < fc)
    r, c = fr + step_r, fc + step_c
    n = 0
    while (r, c) != (tr, tc):
        if grid[r][c] is not None:
            n += 1
        r += step_r
        c += step_c
    return n


class XiangqiBoard:
    def __init__(self, layout=INITIAL_LAYOUT):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        for r, line in enumerate(layout):
            for c, ch in enumerate(line):
                if ch != ".":
                    self.grid[r][c] = ch

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    SUPPORTS_UNDO = False
    PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ---- rule engine ----
    def _pseudo_ok(self, grid, fr, fc, tr, tc):
        """Movement-pattern legality (ignores whether own king is left in check)."""
        if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
            return False
        if fr == tr and fc == tc:
            return False
        piece = grid[fr][fc]
        if piece is None:
            return False
        target = grid[tr][tc]
        red = is_red(piece)
        if target is not None and is_red(target) == red:
            return False
        dr = tr - fr
        dc = tc - fc
        kind = piece.upper()
        if kind == "K":
            return in_palace(tr, tc, red) and abs(dr) + abs(dc) == 1
        if kind == "A":
            return in_palace(tr, tc, red) and abs(dr) == 1 and abs(dc) == 1
        if kind == "E":
            if abs(dr) != 2 or abs(dc) != 2:
                return False
            if (red and tr < 5) or ((not red) and tr > 4):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if (abs(dr), abs(dc)) == (2, 1):
                leg = (fr + dr // 2, fc)
            elif (abs(dr), abs(dc)) == (1, 2):
                leg = (fr, fc + dc // 2)
            else:
                return False
            return grid[leg[0]][leg[1]] is None
        if kind == "R":
            if dr != 0 and dc != 0:
                return False
            return count_between(grid, fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            n = count_between(grid, fr, fc, tr, tc)
            return n == 1 if target is not None else n == 0
        if kind == "P":
            forward = -1 if red else 1
            if dr == forward and dc == 0:
                return True
            crossed = fr <= 4 if red else fr >= 5
            return crossed and dr == 0 and abs(dc) == 1
        return False

    def _find_king(self, grid, red):
        target = "K" if red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if grid[r][c] == target:
                    return (r, c)
        return None

    def _kings_face(self, grid):
        rk = self._find_king(grid, True)
        bk = self._find_king(grid, False)
        if rk is None or bk is None or rk[1] != bk[1]:
            return False
        col = rk[1]
        lo, hi = sorted((rk[0], bk[0]))
        for r in range(lo + 1, hi):
            if grid[r][col] is not None:
                return False
        return True

    def _is_attacked(self, grid, row, col, by_red):
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and is_red(piece) == by_red:
                    if self._pseudo_ok(grid, r, c, row, col):
                        return True
        return False

    def _in_check(self, grid, red):
        king = self._find_king(grid, red)
        if king is None:
            # No king on the board: nothing to protect, so it cannot be in check.
            return False
        if self._kings_face(grid):
            return True
        return self._is_attacked(grid, king[0], king[1], not red)

    def _is_legal_after(self, grid, fr, fc, tr, tc):
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        try:
            return not self._in_check(grid, is_red(piece))
        finally:
            grid[fr][fc] = piece
            grid[tr][tc] = captured

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        if not self._pseudo_ok(grid, from_row, from_col, to_row, to_col):
            return False
        return self._is_legal_after(grid, from_row, from_col, to_row, to_col)

    def _legal_moves_on(self, grid, red):
        moves = []
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or is_red(piece) != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._pseudo_ok(grid, fr, fc, tr, tc) and \
                                self._is_legal_after(grid, fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def legal_moves(self, red):
        return self._legal_moves_on(self.board.grid, red)

    # ---- notation ----
    def _format_move(self, mv):
        fr, fc, tr, tc = mv
        return f"{COL_LETTERS[fc]}{fr}{COL_LETTERS[tc]}{tr}"

    def _parse_move(self, text):
        """Parse 'b9b7' into (from_row, from_col, to_row, to_col). None if malformed."""
        if not isinstance(text, str):
            return None
        m = MOVE_PATTERN.fullmatch(text)
        if m is None:
            return None
        return (int(m.group(2)), COL_LETTERS.index(m.group(1).lower()),
                int(m.group(4)), COL_LETTERS.index(m.group(3).lower()))

    def _turn_is_red(self):
        return len(self.moves) % 2 == 0

    # ---- move application ----
    def _apply(self, grid, mv):
        fr, fc, tr, tc = mv
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None

    def _make(self, grid, mv):
        fr, fc, tr, tc = mv
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def _unmake(self, grid, mv, captured):
        fr, fc, tr, tc = mv
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured

    def _replay_move(self, coordinate, player_id, timestamp):
        mv = self._parse_move(coordinate)
        if mv is None:
            raise ValueError(f"无效的历史走法: {coordinate}")
        player = self.current_player()
        self._apply(self.board.grid, mv)
        self._record_move(coordinate, player, timestamp=timestamp, persist=False)

    # ---- evaluation and minimax ----
    def _evaluate(self, grid):
        """Material score from Red's perspective, with a bonus for crossed soldiers."""
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                value = self.PIECE_VALUES[kind]
                red = is_red(piece)
                if kind == "P" and ((red and r <= 4) or ((not red) and r >= 5)):
                    value += 15
                score += value if red else -value
        return score

    def _minimax(self, grid, depth, alpha, beta, red_turn):
        moves = self._legal_moves_on(grid, red_turn)
        if not moves:
            return -MATE if red_turn else MATE
        if depth <= 0:
            return self._evaluate(grid)
        if red_turn:
            best = -INF
            for mv in moves:
                captured = self._make(grid, mv)
                score = self._minimax(grid, depth - 1, alpha, beta, False)
                self._unmake(grid, mv, captured)
                best = max(best, score)
                alpha = max(alpha, best)
                if beta <= alpha:
                    break
        else:
            best = INF
            for mv in moves:
                captured = self._make(grid, mv)
                score = self._minimax(grid, depth - 1, alpha, beta, True)
                self._unmake(grid, mv, captured)
                best = min(best, score)
                beta = min(beta, best)
                if beta <= alpha:
                    break
        return best

    def suggest_move(self, depth=2):
        """Minimax tip for the side to move. Returns (move tuple, score) or None."""
        grid = self.board.grid
        red = self._turn_is_red()
        moves = self._legal_moves_on(grid, red)
        if not moves:
            return None
        best_move = None
        best_score = -INF if red else INF
        for mv in moves:
            captured = self._make(grid, mv)
            score = self._minimax(grid, depth - 1, -INF, INF, not red)
            self._unmake(grid, mv, captured)
            if (red and score > best_score) or ((not red) and score < best_score):
                best_move, best_score = mv, score
        return best_move, best_score

    def _show_hint(self):
        result = self.suggest_move(depth=2)
        if result is None:
            self._say("没有可行走法")
            return
        mv, score = result
        self._say(f"提示: 推荐走法 {self._format_move(mv)}，局面评分(红方视角) {score:.0f}"
                  "（极小极大搜索深度2，仅供参考）")

    # ---- input ----
    def handle_input(self, text):
        if text.strip().lower() in ("hint", "提示"):
            self._show_hint()
            return True
        mv = self._parse_move(text)
        if mv is None:
            self._say("输入无效：格式为 起点+终点，如 b9b7；或输入 hint / forfeit / exit")
            return False
        fr, fc, tr, tc = mv
        grid = self.board.grid
        piece = grid[fr][fc]
        red = self._turn_is_red()
        if piece is None:
            self._say("起点没有棋子")
            return False
        if is_red(piece) != red:
            self._say("这不是你的棋子")
            return False
        if not self._is_valid_move(fr, fc, tr, tc):
            self._say("走法不合规（请检查走法规则，且不能让己方被将军或王见面）")
            return False
        player = self.current_player()
        opponent_red = not red
        coordinate = self._format_move(mv)
        self._apply(grid, mv)
        self._record_move(coordinate, player)
        self._say(f"{player.name} 走子 {coordinate}")
        if not self._legal_moves_on(grid, opponent_red):
            if self._in_check(grid, opponent_red):
                self._conclude(player, f"{player.name} 将死对方，获胜")
            else:
                self._conclude(player, "对方无子可动（困毙），判对方负")
            return True
        if self._in_check(grid, opponent_red):
            self._say("将军！")
        return True

    # ---- rendering ----
    def render_lines(self):
        spacing = " " * self._spacing()
        lines = [f"黑方(小写) {self.player2.name} 在上 / 红方(大写) {self.player1.name} 在下",
                 "   " + spacing.join(COL_LETTERS)]
        for r in range(ROWS):
            cells = [self.board.grid[r][c] or EMPTY_SYMBOL for c in range(COLS)]
            lines.append(f"{r:>2} " + spacing.join(cells))
            if r == 4:
                lines.append("   ~~~~~~~~ 楚河 ~~~~~~~~ 汉界 ~~~~~~~~")
        return lines
