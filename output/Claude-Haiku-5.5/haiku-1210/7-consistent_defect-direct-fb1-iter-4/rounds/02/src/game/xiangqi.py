"""Chinese chess (xiangqi) battle module on a 10x9 board."""
import re

from game.base import BaseBattle

ROWS = 10
COLS = 9
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MATE_SCORE = 100000
INF = 10 ** 9
TIP_PIECE_LIMIT = 12
CELL_WIDTH = {"compact": 2, "standard": 3, "expanded": 4}
_SQUARE = re.compile(r"^([a-i])(\d)([a-i])(\d)$")


def _in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def _in_palace(red, row, col):
    if not 3 <= col <= 5:
        return False
    return 7 <= row <= 9 if red else 0 <= row <= 2


def _straight_gap(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two squares on one line, or -1 if not aligned."""
    if fr == tr:
        lo, hi = sorted((fc, tc))
        return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
    if fc == tc:
        lo, hi = sorted((fr, tr))
        return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)
    return -1


def _pattern_ok(grid, fr, fc, tr, tc):
    """Movement rule of the piece at (fr, fc) only; ignores check safety."""
    piece = grid[fr][fc]
    if piece is None or not _in_bounds(fr, fc) or not _in_bounds(tr, tc):
        return False
    if (fr, fc) == (tr, tc):
        return False
    target = grid[tr][tc]
    red = piece.isupper()
    if target is not None and target.isupper() == red:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()

    if kind == "K":
        return (_in_palace(red, fr, fc) and _in_palace(red, tr, tc)
                and adr + adc == 1)
    if kind == "A":
        return (_in_palace(red, fr, fc) and _in_palace(red, tr, tc)
                and adr == 1 and adc == 1)
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if red and tr < 5:
            return False
        if not red and tr > 4:
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if (adr, adc) == (2, 1):
            leg = (fr + dr // 2, fc)
        elif (adr, adc) == (1, 2):
            leg = (fr, fc + dc // 2)
        else:
            return False
        return grid[leg[0]][leg[1]] is None
    if kind == "R":
        return _straight_gap(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        gap = _straight_gap(grid, fr, fc, tr, tc)
        if gap < 0:
            return False
        if target is None:
            return gap == 0
        return gap == 1
    if kind == "P":
        forward = -1 if red else 1
        if dr == forward and dc == 0:
            return True
        crossed = fr <= 4 if red else fr >= 5
        return crossed and dr == 0 and adc == 1
    return False


def _find_king(grid, red):
    target = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def _kings_face(grid):
    red_king = _find_king(grid, True)
    black_king = _find_king(grid, False)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    lo, hi = sorted((red_king[0], black_king[0]))
    return all(grid[r][col] is None for r in range(lo + 1, hi))


def _in_check(grid, red):
    """True when the side `red` king is attacked or the kings face each other.

    A side without a king on the board is not considered in check, so partial
    boards (e.g. endgame setups or unit-test positions) behave by movement rules.
    """
    king = _find_king(grid, red)
    if king is None:
        return False
    if _kings_face(grid):
        return True
    kr, kc = king
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece.isupper() != red:
                if _pattern_ok(grid, r, c, kr, kc):
                    return True
    return False


def _after_move(grid, fr, fc, tr, tc):
    new = [row[:] for row in grid]
    new[tr][tc] = new[fr][fc]
    new[fr][fc] = None
    return new


def _is_valid_on(grid, fr, fc, tr, tc):
    if not (_in_bounds(fr, fc) and _in_bounds(tr, tc)):
        return False
    if not _pattern_ok(grid, fr, fc, tr, tc):
        return False
    piece = grid[fr][fc]
    child = _after_move(grid, fr, fc, tr, tc)
    return not _in_check(child, piece.isupper())


def _legal_moves_on(grid, red):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece.isupper() != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if _is_valid_on(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def _evaluate(grid):
    """Material score from red's point of view (positive favours red)."""
    score = 0
    for row in grid:
        for piece in row:
            if piece is None:
                continue
            value = PIECE_VALUES[piece.upper()]
            score += value if piece.isupper() else -value
    return score


def _encode(fr, fc, tr, tc):
    return f"{chr(97 + fc)}{fr}{chr(97 + tc)}{tr}"


def _decode(text):
    """Decode 'c3e3' into (from_row, from_col, to_row, to_col), or None."""
    match = _SQUARE.fullmatch(text.strip().lower())
    if not match:
        return None
    fc = ord(match.group(1)) - 97
    fr = int(match.group(2))
    tc = ord(match.group(3)) - 97
    tr = int(match.group(4))
    if not (_in_bounds(fr, fc) and _in_bounds(tr, tc)):
        return None
    return fr, fc, tr, tc


class XiangqiBoard:
    """10x9 grid. grid[row][col]; row 0 is Black's back rank, row 9 is Red's."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial_position()

    def setup_initial_position(self):
        back = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for col, piece in enumerate(back):
            self.grid[9][col] = piece
            self.grid[0][col] = piece.lower()
        self.grid[7][1] = self.grid[7][7] = "C"
        self.grid[2][1] = self.grid[2][7] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def copy_grid(self):
        return [row[:] for row in self.grid]


class XiangqiGame(BaseBattle):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self._reset_state()

    def _reset_state(self):
        self.board = XiangqiBoard()

    def _red_to_move(self):
        return len(self.moves) % 2 == 0

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Checks movement rules and that the mover's own king is not left in check."""
        return _is_valid_on(self.board.grid, from_row, from_col, to_row, to_col)

    def _apply_move(self, fr, fc, tr, tc):
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        self.moves.append(_encode(fr, fc, tr, tc))
        return captured

    def _apply_token(self, token):
        decoded = _decode(token)
        if decoded is None:
            return False
        fr, fc, tr, tc = decoded
        piece = self.board.grid[fr][fc]
        if piece is None or piece.isupper() != self._red_to_move():
            return False
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        self._apply_move(fr, fc, tr, tc)
        return True

    def _piece_count(self):
        return sum(1 for row in self.board.grid for piece in row if piece is not None)

    def _play_move(self, fr, fc, tr, tc):
        mover = self.current_player()
        mover_red = self._red_to_move()
        token = _encode(fr, fc, tr, tc)
        captured = self._apply_move(fr, fc, tr, tc)
        self._log(f"{mover.name} 走子 {token}")
        if captured in ("K", "k"):
            print("吃掉对方将帅！")
            self._finish(mover)
            return
        opponent_red = not mover_red
        if not _legal_moves_on(self.board.grid, opponent_red):
            print("对方已无合法走法（困毙/无子可动），判定对方败北。")
            self._finish(mover)
            return
        if _in_check(self.board.grid, opponent_red):
            print("将军！")
        self._checkpoint()

    def _minimax(self, grid, depth, red, alpha, beta):
        if depth == 0:
            return _evaluate(grid)
        moves = _legal_moves_on(grid, red)
        if not moves:
            return -MATE_SCORE if red else MATE_SCORE
        if red:
            best = -INF
            for fr, fc, tr, tc in moves:
                value = self._minimax(_after_move(grid, fr, fc, tr, tc), depth - 1, False, alpha, beta)
                best = max(best, value)
                alpha = max(alpha, best)
                if beta <= alpha:
                    break
            return best
        best = INF
        for fr, fc, tr, tc in moves:
            value = self._minimax(_after_move(grid, fr, fc, tr, tc), depth - 1, True, alpha, beta)
            best = min(best, value)
            beta = min(beta, best)
            if beta <= alpha:
                break
        return best

    def suggest_move(self):
        """Minimax (depth 2 plies, alpha-beta) suggestion. Returns (token, score) or None."""
        red = self._red_to_move()
        grid = self.board.grid
        best_move = None
        best_score = None
        for fr, fc, tr, tc in _legal_moves_on(grid, red):
            if grid[tr][tc] in ("K", "k"):
                score = MATE_SCORE if red else -MATE_SCORE
            else:
                child = _after_move(grid, fr, fc, tr, tc)
                score = self._minimax(child, 1, not red, -INF, INF)
            if (best_score is None or (red and score > best_score)
                    or (not red and score < best_score)):
                best_move, best_score = (fr, fc, tr, tc), score
        if best_move is None:
            return None
        return _encode(*best_move), int(best_score)

    def _show_tip(self):
        if self._piece_count() > TIP_PIECE_LIMIT:
            print(f"提示功能仅在残局阶段开放（棋子总数不超过 {TIP_PIECE_LIMIT} 枚）。")
            return
        result = self.suggest_move()
        if result is None:
            print("当前没有合法走法。")
            return
        token, score = result
        print(f"AI 提示（极小极大搜索）：建议走法 {token}，局面评估 {score:+d}（红方视角）。")

    def _glyph(self, piece):
        return piece if piece is not None else "+"

    def _render(self):
        width = CELL_WIDTH.get(self._board_style(), 3)
        lines = ["   " + "".join(chr(97 + c).ljust(width) for c in range(COLS))]
        for r in range(ROWS):
            cells = "".join(self._glyph(p).ljust(width) for p in self.board.grid[r])
            lines.append(f"{r:>2} {cells}")
            if r == 4:
                lines.append("   " + "楚 河".center(4 * width) + "汉 界".center(5 * width))
        print("\n".join(lines))

    @staticmethod
    def _print_help():
        print("命令：输入走法如 c3e3（列a-i + 行0-9 到 列a-i + 行0-9）；")
        print("      tip 残局提示；forfeit 认输；quit 暂存并返回菜单；help 帮助。")
        print("说明：大写字母为红方，小写字母为黑方。K帅/将 A仕/士 E相/象 H马 R车 C炮 P兵/卒")

    def _game_loop(self):
        self._print_help()
        while not self.finished:
            self._render()
            red = self._red_to_move()
            player = self.current_player()
            side = "红方" if red else "黑方"
            raw = self._ask(f"{player.name}({side}) 请输入走法或命令: ")
            cmd = raw.strip().lower()
            if not cmd:
                continue
            if cmd in self.CANCEL_COMMANDS:
                self._log(f"{player.name} 暂存对局")
                print("对局已暂存，可通过【继续对局】恢复。")
                return
            if cmd in self.FORFEIT_COMMANDS:
                self._log(f"{player.name} 认输")
                print(f"{player.name} 认输。")
                self._finish(self.opponent_of(player))
                return
            if cmd == "help":
                self._print_help()
                continue
            if cmd == "tip":
                self._show_tip()
                continue
            decoded = _decode(cmd.replace(" ", ""))
            if decoded is None:
                print("走法格式错误，请输入如 c3e3 的格式。")
                continue
            fr, fc, tr, tc = decoded
            piece = self.board.grid[fr][fc]
            if piece is None:
                print("起点没有棋子。")
                continue
            if piece.isupper() != red:
                print("该棋子不属于当前走棋方。")
                continue
            if not self._is_valid_move(fr, fc, tr, tc):
                print("走法不符合该棋子的走法规则，或会使己方将帅被攻击/照面。")
                continue
            self._play_move(fr, fc, tr, tc)
