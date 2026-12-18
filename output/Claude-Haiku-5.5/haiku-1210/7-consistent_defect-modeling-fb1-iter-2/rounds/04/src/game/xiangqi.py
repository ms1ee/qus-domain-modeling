"""Chinese Chess (Xiangqi) battle module on a 9x10 board."""

import re

from game.base import BattleSession

ROWS = 10
COLS = 9
COL_LETTERS = "abcdefghi"
NOTATION_RE = re.compile(r"\s*([a-iA-I])\s*(\d)\s*[-,\s]*\s*([a-iA-I])\s*(\d)\s*")
INF = float("inf")
MATE_SCORE = 100000
NO_CAPTURE_DRAW = 120

PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 1000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}

# row 0 = Black's back rank, row 9 = Red's back rank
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


def is_red(piece):
    return piece is not None and piece.isupper()


def same_side(a, b):
    return a is not None and b is not None and a.isupper() == b.isupper()


def in_palace(row, col, red):
    if not 3 <= col <= 5:
        return False
    return 7 <= row <= 9 if red else 0 <= row <= 2


def on_own_side(row, red):
    """True when the square is on the mover's own half (not across the river)."""
    return row >= 5 if red else row <= 4


def count_between(grid, fr, fc, tr, tc):
    count = 0
    if fr == tr:
        for c in range(min(fc, tc) + 1, max(fc, tc)):
            if grid[fr][c] is not None:
                count += 1
    elif fc == tc:
        for r in range(min(fr, tr) + 1, max(fr, tr)):
            if grid[r][fc] is not None:
                count += 1
    return count


def pattern_ok(grid, fr, fc, tr, tc):
    """Movement-pattern check for the piece at (fr, fc) moving to (tr, tc).
    Does not check ownership of the target or king safety."""
    piece = grid[fr][fc]
    if piece is None:
        return False
    if not (0 <= tr < ROWS and 0 <= tc < COLS):
        return False
    dr, dc = tr - fr, tc - fc
    if dr == 0 and dc == 0:
        return False
    red = piece.isupper()
    kind = piece.upper()

    if kind == "K":  # General / King
        return abs(dr) + abs(dc) == 1 and in_palace(tr, tc, red)
    if kind == "A":  # Advisor
        return abs(dr) == 1 and abs(dc) == 1 and in_palace(tr, tc, red)
    if kind == "E":  # Elephant: diagonal two, eye blocked, cannot cross river
        if abs(dr) != 2 or abs(dc) != 2 or not on_own_side(tr, red):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":  # Horse: L-shape, leg blocked
        if (abs(dr), abs(dc)) not in ((1, 2), (2, 1)):
            return False
        if abs(dc) == 2:
            leg = (fr, fc + dc // 2)
        else:
            leg = (fr + dr // 2, fc)
        return grid[leg[0]][leg[1]] is None
    if kind == "R":  # Chariot
        if dr != 0 and dc != 0:
            return False
        return count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":  # Cannon: moves like chariot, captures by jumping exactly one
        if dr != 0 and dc != 0:
            return False
        between = count_between(grid, fr, fc, tr, tc)
        if grid[tr][tc] is None:
            return between == 0
        return between == 1
    if kind == "P":  # Soldier: forward only, sideways after crossing the river
        forward = -1 if red else 1
        crossed = fr <= 4 if red else fr >= 5
        if dr == forward and dc == 0:
            return True
        return crossed and dr == 0 and abs(dc) == 1
    return False


class XiangqiBoard:
    """10 rows x 9 columns. grid[row][col] holds a piece code or None."""

    ROWS = ROWS
    COLS = COLS

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        for r, line in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]


class XiangqiGame(BattleSession):
    """A Chinese Chess battle. Player1 plays Red (moves first)."""

    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.no_capture_count = 0

    # ------------------------------------------------------------- rules
    @property
    def grid(self):
        return self.board.grid

    def _red_to_move(self):
        return self._red_or_first_turn()

    def find_king(self, red):
        target = "K" if red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return r, c
        return None

    def is_attacked(self, row, col, by_red):
        for r in range(ROWS):
            for c in range(COLS):
                p = self.grid[r][c]
                if p is not None and p.isupper() == by_red and pattern_ok(self.grid, r, c, row, col):
                    return True
        return False

    def in_check(self, red):
        """True when the king of `red` side is attacked, including the flying-generals rule.
        A side without a king on the board cannot be in check."""
        king = self.find_king(red)
        if king is None:
            return False
        kr, kc = king
        opp = self.find_king(not red)
        if opp is not None and opp[1] == kc and count_between(self.grid, kr, kc, opp[0], opp[1]) == 0:
            return True
        return self.is_attacked(kr, kc, by_red=not red)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not all(isinstance(v, int) for v in (from_row, from_col, to_row, to_col)):
            return False
        if not (0 <= from_row < ROWS and 0 <= from_col < COLS and
                0 <= to_row < ROWS and 0 <= to_col < COLS):
            return False
        piece = self.grid[from_row][from_col]
        if piece is None:
            return False
        target = self.grid[to_row][to_col]
        if same_side(piece, target):
            return False
        if not pattern_ok(self.grid, from_row, from_col, to_row, to_col):
            return False
        # Simulate and reject moves that leave the own king in check (or facing).
        self.grid[to_row][to_col] = piece
        self.grid[from_row][from_col] = None
        try:
            legal = not self.in_check(piece.isupper())
        finally:
            self.grid[from_row][from_col] = piece
            self.grid[to_row][to_col] = target
        return legal

    def legal_moves(self, red):
        moves = []
        for fr in range(ROWS):
            for fc in range(COLS):
                p = self.grid[fr][fc]
                if p is None or p.isupper() != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    # ----------------------------------------------------------- evaluation
    def evaluate(self):
        """Material evaluation from Red's perspective (positive favours Red)."""
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                p = self.grid[r][c]
                if p is None:
                    continue
                value = PIECE_VALUES[p.upper()]
                if p.upper() == "P" and (r <= 4 if p.isupper() else r >= 5):
                    value = 20
                score += value if p.isupper() else -value
        return score

    def _push(self, move):
        fr, fc, tr, tc = move
        moving = self.grid[fr][fc]
        captured = self.grid[tr][tc]
        self.grid[tr][tc] = moving
        self.grid[fr][fc] = None
        return moving, captured

    def _pop(self, move, undo):
        fr, fc, tr, tc = move
        moving, captured = undo
        self.grid[fr][fc] = moving
        self.grid[tr][tc] = captured

    def _search(self, depth, red_to_move, alpha, beta):
        """Minimax with alpha-beta pruning; returns score from Red's perspective."""
        if depth == 0:
            return self.evaluate()
        moves = self.legal_moves(red_to_move)
        if not moves:
            return -MATE_SCORE if red_to_move else MATE_SCORE
        if red_to_move:
            best = -INF
            for mv in moves:
                undo = self._push(mv)
                score = self._search(depth - 1, False, alpha, beta)
                self._pop(mv, undo)
                best = max(best, score)
                alpha = max(alpha, best)
                if beta <= alpha:
                    break
            return best
        best = INF
        for mv in moves:
            undo = self._push(mv)
            score = self._search(depth - 1, True, alpha, beta)
            self._pop(mv, undo)
            best = min(best, score)
            beta = min(beta, best)
            if beta <= alpha:
                break
        return best

    def get_tip(self, depth=2):
        """Advisory best move via minimax (not used for AI play).
        Returns (notation, score) or (None, None) if no legal move."""
        red = self._red_to_move()
        best_move, best_score = None, None
        for mv in self.legal_moves(red):
            undo = self._push(mv)
            score = self._search(depth - 1, not red, -INF, INF)
            self._pop(mv, undo)
            if best_score is None or (red and score > best_score) or (not red and score < best_score):
                best_move, best_score = mv, score
        if best_move is None:
            return None, None
        return self._notation(*best_move), best_score

    # ------------------------------------------------------------ actions
    def _notation(self, fr, fc, tr, tc):
        return f"{COL_LETTERS[fc]}{fr}{COL_LETTERS[tc]}{tr}"

    def _parse(self, text):
        if not isinstance(text, str):
            return None
        m = NOTATION_RE.fullmatch(text)
        if not m:
            return None
        fc = COL_LETTERS.index(m.group(1).lower())
        fr = int(m.group(2))
        tc = COL_LETTERS.index(m.group(3).lower())
        tr = int(m.group(4))
        return fr, fc, tr, tc

    def _apply(self, fr, fc, tr, tc):
        piece = self.grid[fr][fc]
        captured = self.grid[tr][tc]
        prev_count = self.no_capture_count
        self.grid[tr][tc] = piece
        self.grid[fr][fc] = None
        self._undo_info = (fr, fc, tr, tc, piece, captured, prev_count)
        self.no_capture_count = 0 if captured is not None else prev_count + 1

    def _apply_notation(self, notation):
        parsed = self._parse(notation)
        if parsed is None or not self._is_valid_move(*parsed):
            return False
        self._apply(*parsed)
        return True

    def undo(self):
        """Undo only the last move."""
        if not self.can_undo():
            return False
        fr, fc, tr, tc, piece, captured, prev_count = self._undo_info
        self.grid[fr][fc] = piece
        self.grid[tr][tc] = captured
        self.no_capture_count = prev_count
        self._undo_info = None
        self._drop_last_record()
        self.log("undo", self._notation(fr, fc, tr, tc))
        return True

    def play_move(self, text):
        """Process a user move; returns (ok, message)."""
        parsed = self._parse(text)
        if parsed is None:
            return False, "走法格式错误，请输入如 b2e2 或 b2 e2（列 a-i，行 0-9）。"
        fr, fc, tr, tc = parsed
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "不合法的走法（不符合棋子走法、被将军或王见王）。"
        mover = self.current_player()
        mover_red = is_red(self.grid[fr][fc])
        notation = self._notation(fr, fc, tr, tc)
        self._apply(fr, fc, tr, tc)
        self._record_move(notation)
        message = f"{mover.name} 走子 {notation}"
        opp_red = not mover_red
        if self.in_check(opp_red):
            message += "  将军！"
        if not self.legal_moves(opp_red):
            self.finish(mover, "finished", f"{mover.name} 获胜（对方被将死或无子可动）")
        elif self.no_capture_count >= NO_CAPTURE_DRAW:
            self.finish(None, "finished", "长时间无吃子，判和")
        return True, message

    # ------------------------------------------------------------ display
    def render_board(self):
        style = self._style()
        if style == "compact":
            width = 2
        elif style == "expanded":
            width = 6
        else:
            width = 4
        lines = ["    " + "".join(f"{c:<{width}}" for c in COL_LETTERS)]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                p = self.grid[r][c]
                if p is None:
                    text = "·"
                elif style == "compact":
                    text = p
                elif style == "expanded":
                    text = f"[{PIECE_NAMES[p]}]"
                else:
                    text = PIECE_NAMES[p]
                cells.append(text.ljust(width))
            lines.append(f"{r:>2}  " + "".join(cells).rstrip())
            if r == 4:
                lines.append("    " + "~" * 6 + " 楚 河 " + "~" * 6 + " 汉 界 " + "~" * 6)
        lines.append("    (Red: 大写 K A E H R C P   Black: 小写 k a e h r c p)")
        return "\n".join(lines)

    def _print_board(self):
        print(self.render_board())
        if self.records:
            seq, _, notation, _ = self.records[-1]
            print(f"上一手: 第{seq}手 {notation}")

    def _help(self):
        print("输入走法（如 b2e2 或 b2 e2），命令: u=悔棋(仅上一步) t=提示 r=认输 q=暂存退出 h=帮助")

    def run(self):
        """Interactive battle loop."""
        if self.game_id is None:
            self.start_new()
        print(f"对局开始  红方(先手): {self.player1.name}   黑方(后手): {self.player2.name}")
        self._help()
        try:
            while not self.finished:
                self._print_board()
                mover = self.current_player()
                side = "红" if self._red_to_move() else "黑"
                text = input(f"[{mover.name}·{side}] 请走子: ").strip()
                if not self._handle_command(text):
                    return
        except (EOFError, KeyboardInterrupt):
            print("\n检测到中断，对局进度已暂存，可通过“继续对局”恢复。")
            self.suspend()
            return
        self._print_board()
        print(f"对局结束：{self.result_text}")

    def _handle_command(self, text):
        """Returns False when the loop should stop (suspend)."""
        low = text.lower()
        if low == "q":
            self.suspend()
            print("对局已暂存。")
            return False
        if low == "u":
            print("已悔棋。" if self.undo() else "无法悔棋（仅可撤销上一步，且需存在上一手）。")
        elif low == "r":
            mover = self.current_player()
            self.finish(self.other_player(mover), "forfeited", f"{mover.name} 认输")
        elif low == "t":
            notation, score = self.get_tip()
            if notation is None:
                print("没有可用提示。")
            else:
                print(f"提示（minimax 深度2）: 建议走法 {notation}，局面评分 {score}")
        elif low == "h":
            self._help()
        else:
            _, message = self.play_move(text)
            print(message)
        return True
