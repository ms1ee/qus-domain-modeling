"""Chinese Chess (Xiangqi) battle module with a full movement rule engine."""

import re

from game.base import GameBase

ROWS = 10
COLS = 9
PIECE_CODES = "KAEHRCP"
COL_LETTERS = "ABCDEFGHI"
TIP_PHASE_START = 50
MATE = 100000
INF = float("inf")
PIECE_VALUES = {"A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
_BACK_RANK = "RHEAKAEHR"
_MOVE_RE = re.compile(r"\s*([A-Za-z])\s*(\d)\s*[-\s,]?\s*([A-Za-z])\s*(\d)\s*")

HELP_TEXT = (
    "走法格式: 起点+终点，如 C7-C4 或 C7 C4（列 A-I，行 0-9；行0为黑方底线，行9为红方底线）\n"
    "命令: tip 提示(残局阶段) | resign 认输 | save 保存并退出 | help 帮助"
)


def _in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def _in_palace(row, col, red):
    if not 3 <= col <= 5:
        return False
    if red:
        return 7 <= row <= 9
    return 0 <= row <= 2


def _count_between(grid, fr, fc, tr, tc):
    """Count pieces strictly between two squares on the same rank or file."""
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


def pattern_ok(grid, fr, fc, tr, tc):
    """Check the movement rule of the piece at (fr, fc) to (tr, tc), ignoring self-check."""
    if not (_in_bounds(fr, fc) and _in_bounds(tr, tc)):
        return False
    if (fr, fc) == (tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    red = piece.isupper()
    if target is not None and target.isupper() == red:
        return False
    dr = tr - fr
    dc = tc - fc
    adr = abs(dr)
    adc = abs(dc)
    kind = piece.upper()

    if kind == "K":
        return adr + adc == 1 and _in_palace(tr, tc, red)

    if kind == "A":
        return adr == 1 and adc == 1 and _in_palace(tr, tc, red)

    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if (red and tr < 5) or (not red and tr > 4):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None

    if kind == "H":
        if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
            return False
        leg_r = fr + (dr // 2 if adr == 2 else 0)
        leg_c = fc + (dc // 2 if adc == 2 else 0)
        return grid[leg_r][leg_c] is None

    if kind == "R":
        if dr != 0 and dc != 0:
            return False
        return _count_between(grid, fr, fc, tr, tc) == 0

    if kind == "C":
        if dr != 0 and dc != 0:
            return False
        between = _count_between(grid, fr, fc, tr, tc)
        if target is None:
            return between == 0
        return between == 1

    if kind == "P":
        forward = -1 if red else 1
        if dr == forward and dc == 0:
            return True
        crossed = fr <= 4 if red else fr >= 5
        return bool(crossed and dr == 0 and adc == 1)

    return False


def find_king(grid, red):
    target = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return (r, c)
    return None


def is_in_check(grid, red):
    """True if the king of colour `red` is attacked (including the flying-general rule)."""
    king = find_king(grid, red)
    if king is None:
        return False
    kr, kc = king
    opp_king = find_king(grid, not red)
    if opp_king is not None and opp_king[1] == kc:
        if _count_between(grid, opp_king[0], kc, kr, kc) == 0:
            return True
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece.isupper() != red:
                if pattern_ok(grid, r, c, kr, kc):
                    return True
    return False


def _apply_to_copy(grid, move):
    fr, fc, tr, tc = move
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def is_legal_move(grid, fr, fc, tr, tc):
    """Movement rule plus the requirement not to leave one's own king in check."""
    if not pattern_ok(grid, fr, fc, tr, tc):
        return False
    red = grid[fr][fc].isupper()
    child = _apply_to_copy(grid, (fr, fc, tr, tc))
    return not is_in_check(child, red)


def legal_moves(grid, red):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece.isupper() != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_legal_move(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def evaluate(grid):
    """Static evaluation from Red's perspective (positive favours Red)."""
    score = 0
    red_king = False
    black_king = False
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            red = piece.isupper()
            kind = piece.upper()
            if kind == "K":
                if red:
                    red_king = True
                else:
                    black_king = True
                continue
            sign = 1 if red else -1
            value = PIECE_VALUES[kind]
            if kind == "P" and ((red and r <= 4) or (not red and r >= 5)):
                value += 10
            if kind in ("H", "C") and 2 <= c <= 6:
                value += 5
            score += sign * value
    if not red_king:
        score -= MATE
    if not black_king:
        score += MATE
    return score


def minimax(grid, depth, red_to_move, alpha, beta):
    """Depth-limited minimax with alpha-beta pruning; returns Red-perspective score."""
    moves = legal_moves(grid, red_to_move)
    if not moves:
        return -MATE if red_to_move else MATE
    if depth == 0:
        return evaluate(grid)
    if red_to_move:
        best = -INF
        for move in moves:
            value = minimax(_apply_to_copy(grid, move), depth - 1, False, alpha, beta)
            best = max(best, value)
            alpha = max(alpha, best)
            if alpha >= beta:
                break
        return best
    best = INF
    for move in moves:
        value = minimax(_apply_to_copy(grid, move), depth - 1, True, alpha, beta)
        best = min(best, value)
        beta = min(beta, best)
        if alpha >= beta:
            break
    return best


def suggest_move(grid, red, depth=2):
    """Return ((fr, fc, tr, tc), red_perspective_score) for the best move, or (None, score)."""
    moves = legal_moves(grid, red)
    if not moves:
        return None, (-MATE if red else MATE)
    best_move = None
    best_score = -INF if red else INF
    for move in moves:
        value = minimax(_apply_to_copy(grid, move), depth - 1, not red, -INF, INF)
        if (red and value > best_score) or (not red and value < best_score):
            best_score = value
            best_move = move
    return best_move, best_score


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        for col, code in enumerate(_BACK_RANK):
            self.grid[0][col] = code.lower()
            self.grid[9][col] = code
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def in_bounds(self, row, col):
        return _in_bounds(row, col)

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of bounds: {row}, {col}")
        if piece is None or piece == "":
            self.grid[row][col] = None
            return
        if not isinstance(piece, str) or len(piece) != 1 or piece.upper() not in PIECE_CODES:
            raise ValueError(f"unknown xiangqi piece code: {piece!r}")
        self.grid[row][col] = piece

    def render(self, style="standard"):
        width = {"compact": 2, "standard": 3, "expanded": 4}.get(style, 3)
        lines = ["    " + "".join(ch.ljust(width) for ch in COL_LETTERS).rstrip()]
        for r in range(ROWS):
            cells = "".join((self.grid[r][c] or "+").ljust(width) for c in range(COLS))
            lines.append(f"{r:>2}  {cells.rstrip()}")
            if r == 4:
                half = COLS * width // 2
                river = "楚河".center(half) + "汉界".center(COLS * width - half)
                lines.append("    " + river.rstrip())
        return "\n".join(lines)


class XiangqiGame(GameBase):
    """Two-player Xiangqi. Player1 plays Red (first), player2 plays Black."""

    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ----- notation -----
    @staticmethod
    def _parse_move(text):
        if not isinstance(text, str):
            return None
        match = _MOVE_RE.fullmatch(text)
        if not match:
            return None
        fc = ord(match.group(1).upper()) - ord("A")
        fr = int(match.group(2))
        tc = ord(match.group(3).upper()) - ord("A")
        tr = int(match.group(4))
        if not (0 <= fc < COLS and 0 <= tc < COLS):
            return None
        return (fr, fc, tr, tc)

    @staticmethod
    def _format_move(fr, fc, tr, tc):
        return f"{COL_LETTERS[fc]}{fr}-{COL_LETTERS[tc]}{tr}"

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (_in_bounds(from_row, from_col) and _in_bounds(to_row, to_col)):
            return False
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    def _current_is_red(self):
        return self.current_index() == 0

    # ----- move application -----
    def _apply_move(self, token):
        parsed = self._parse_move(token)
        if parsed is None:
            return False
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(fr, fc)
        if piece is None or piece.isupper() != self._current_is_red():
            return False
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        self.board.grid[tr][tc] = piece
        self.board.grid[fr][fc] = None
        return True

    def _undo_move(self):
        # Undo is not offered for Xiangqi; kept for interface completeness.
        raise NotImplementedError("undo is not supported in Xiangqi")

    # ----- tips -----
    def _show_tip(self):
        if len(self.move_tokens) < TIP_PHASE_START:
            print(f"提示功能仅在残局阶段（第{TIP_PHASE_START}手之后，即最后10手阶段）开放。")
            return
        red = self._current_is_red()
        move, score = suggest_move(self.board.grid, red)
        if move is None:
            print("当前无合法走法。")
            return
        own_score = score if red else -score
        print(f"建议走法：{self._format_move(*move)}（局面评估 {own_score}，正值表示己方占优）")

    # ----- interactive loop -----
    def run(self):
        if self.game_id is None:
            self.start_record()
        print(f"\n===== 中国象棋对局 #{self.game_id} =====")
        print(f"红方(先手): {self.player1.name}    黑方: {self.player2.name}")
        print(HELP_TEXT)
        while not self.finished:
            print()
            print(self.board.render(self.config.get_board_style()))
            idx = self.current_index()
            red = idx == 0
            player = self.players[idx]
            side = "红方" if red else "黑方"
            if is_in_check(self.board.grid, red):
                print("您正被将军！")
            raw = input(f"[{side}] {player.name} 走子: ").strip()
            if not raw:
                continue
            command = raw.lower()
            if command in ("help", "?"):
                print(HELP_TEXT)
                continue
            if command in ("save", "quit", "exit"):
                self.suspend()
                print("对局已保存，可稍后通过“继续对局”恢复。")
                return "suspended"
            if command in ("resign", "forfeit"):
                if self._confirm("确认认输吗？(y/n): "):
                    self.finish(1 - idx, "resign")
                    break
                continue
            if command in ("tip", "hint"):
                self._show_tip()
                continue
            parsed = self._parse_move(raw)
            if parsed is None:
                print("走法格式错误，请输入如 C7-C4 或 C7 C4 的格式。")
                continue
            fr, fc, tr, tc = parsed
            piece = self.board.get_piece(fr, fc)
            if piece is None:
                print("起点没有棋子。")
                continue
            if piece.isupper() != red:
                print("这不是你的棋子。")
                continue
            if not self._is_valid_move(fr, fc, tr, tc):
                print("走法不符合规则，或会导致己方将帅被将军。")
                continue
            token = self._format_move(fr, fc, tr, tc)
            self._apply_move(token)
            self._commit(token)
            opp_red = not red
            if not legal_moves(self.board.grid, opp_red):
                if is_in_check(self.board.grid, opp_red):
                    print(f"将死！{player.name} 获胜。")
                    self.finish(idx, "checkmate")
                else:
                    print("对方无子可动，困毙获胜。")
                    self.finish(idx, "stalemate")
                break
            if is_in_check(self.board.grid, opp_red):
                print("将军！")
        return "finished" if self.finished else "suspended"
