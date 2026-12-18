"""Chinese Chess (Xiangqi) rules and terminal interaction."""
import re

from game.recorder import BattleRecorder

ROWS = 10
COLS = 9
FILE_LETTERS = "ABCDEFGHI"
RED = "red"
BLACK = "black"
PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MATE_SCORE = 100000
MOVE_PATTERN = re.compile(r"^([A-Ia-i])(\d)\s*-?\s*([A-Ia-i])(\d)$")
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
HELP_TEXT = (
    "命令: 走法如 B2-B5 或 B2 B5 | hint/提示 给出参考走法 | "
    "forfeit/认输 | exit/退出 保存并返回大厅 | help/帮助"
)


# ---------- pure rule engine ----------
def piece_color(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opposite_color(color):
    return BLACK if color == RED else RED


def _inside(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(color, row, col):
    if not 3 <= col <= 5:
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def on_own_side(color, row):
    return row >= 5 if color == RED else row <= 4


def crossed_river(color, row):
    return row <= 4 if color == RED else row >= 5


def _count_between(grid, fr, fc, tr, tc):
    count = 0
    if fr == tr:
        step = 1 if tc > fc else -1
        for c in range(fc + step, tc, step):
            if grid[fr][c] is not None:
                count += 1
    else:
        step = 1 if tr > fr else -1
        for r in range(fr + step, tr, step):
            if grid[r][fc] is not None:
                count += 1
    return count


def rule_allows(grid, fr, fc, tr, tc):
    """Movement rule of the piece at (fr, fc) without checking self-check."""
    if not (_inside(fr, fc) and _inside(tr, tc)) or (fr, fc) == (tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    color = piece_color(piece)
    kind = piece.upper()
    target = grid[tr][tc]
    if target is not None and piece_color(target) == color:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)

    if kind == "K":
        return adr + adc == 1 and in_palace(color, tr, tc)
    if kind == "A":
        return adr == 1 and adc == 1 and in_palace(color, tr, tc)
    if kind == "E":
        if adr != 2 or adc != 2 or not on_own_side(color, tr):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if (adr, adc) == (2, 1):
            leg_r, leg_c = fr + dr // 2, fc
        elif (adr, adc) == (1, 2):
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
        between = _count_between(grid, fr, fc, tr, tc)
        return between == 0 if target is None else between == 1
    if kind == "P":
        forward = -1 if color == RED else 1
        if dr == forward and dc == 0:
            return True
        if dr == 0 and adc == 1 and crossed_river(color, fr):
            return True
        return False
    return False


def find_king(grid, color):
    symbol = "K" if color == RED else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == symbol:
                return r, c
    return None


def kings_face(grid):
    red_king = find_king(grid, RED)
    black_king = find_king(grid, BLACK)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    lo, hi = sorted((red_king[0], black_king[0]))
    return all(grid[r][col] is None for r in range(lo + 1, hi))


def is_in_check(grid, color):
    king = find_king(grid, color)
    if king is None:
        return True
    enemy = opposite_color(color)
    kr, kc = king
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece_color(piece) == enemy and rule_allows(grid, r, c, kr, kc):
                return True
    return kings_face(grid)


def apply_on_copy(grid, fr, fc, tr, tc):
    new = [row[:] for row in grid]
    new[tr][tc] = new[fr][fc]
    new[fr][fc] = None
    return new


def is_legal_move(grid, fr, fc, tr, tc):
    if not rule_allows(grid, fr, fc, tr, tc):
        return False
    color = piece_color(grid[fr][fc])
    return not is_in_check(apply_on_copy(grid, fr, fc, tr, tc), color)


def generate_moves(grid, color, pseudo=False):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece_color(piece) != color:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    ok = rule_allows(grid, fr, fc, tr, tc) if pseudo else is_legal_move(grid, fr, fc, tr, tc)
                    if ok:
                        moves.append((fr, fc, tr, tc))
    return moves


def has_legal_move(grid, color):
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece_color(piece) != color:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_legal_move(grid, fr, fc, tr, tc):
                        return True
    return False


# ---------- minimax evaluation (tips only) ----------
def evaluate(grid):
    if find_king(grid, RED) is None:
        return -MATE_SCORE
    if find_king(grid, BLACK) is None:
        return MATE_SCORE
    score = 0
    for row in grid:
        for piece in row:
            if piece is None:
                continue
            value = PIECE_VALUES[piece.upper()]
            score += value if piece.isupper() else -value
    return score


def _minimax(grid, depth, color, alpha, beta):
    if depth == 0:
        return evaluate(grid)
    moves = generate_moves(grid, color, pseudo=True)
    if not moves:
        return -MATE_SCORE if color == RED else MATE_SCORE
    if color == RED:
        best = float("-inf")
        for fr, fc, tr, tc in moves:
            value = _minimax(apply_on_copy(grid, fr, fc, tr, tc), depth - 1, BLACK, alpha, beta)
            best = max(best, value)
            alpha = max(alpha, best)
            if alpha >= beta:
                break
        return best
    best = float("inf")
    for fr, fc, tr, tc in moves:
        value = _minimax(apply_on_copy(grid, fr, fc, tr, tc), depth - 1, RED, alpha, beta)
        best = min(best, value)
        beta = min(beta, best)
        if alpha >= beta:
            break
    return best


def suggest_move(grid, color, depth=2):
    """Return (score_from_red_view, (fr, fc, tr, tc)) or None. Used only for tips."""
    moves = generate_moves(grid, color)
    if not moves:
        return None
    best_move = None
    best_score = float("-inf") if color == RED else float("inf")
    for fr, fc, tr, tc in moves:
        child = apply_on_copy(grid, fr, fc, tr, tc)
        score = _minimax(child, depth - 1, opposite_color(color), float("-inf"), float("inf"))
        if (color == RED and score > best_score) or (color == BLACK and score < best_score):
            best_score, best_move = score, (fr, fc, tr, tc)
    return best_score, best_move


# ---------- board ----------
class XiangqiBoard:
    def __init__(self):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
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

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(FILE_LETTERS)]
        for r in range(ROWS):
            cells = [self.grid[r][c] or "+" for c in range(COLS)]
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("   ===== 楚 河 ===== 汉 界 =====")
        return "\n".join(lines)


class XiangqiGame:
    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1          # red, moves first
        self.player2 = player2          # black
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_type = "xiangqi"
        self.board = XiangqiBoard()
        self.current_color = RED
        self.move_history = []          # (fr, fc, tr, tc, captured)
        self.finished = False
        self.winner = None
        self.recorder = None

    @property
    def game_id(self):
        return self.recorder.game_id if self.recorder else None

    def _player_of(self, color):
        return self.player1 if color == RED else self.player2

    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        m = MOVE_PATTERN.match(text.strip())
        if not m:
            return None
        fc = FILE_LETTERS.index(m.group(1).upper())
        fr = int(m.group(2))
        tc = FILE_LETTERS.index(m.group(3).upper())
        tr = int(m.group(4))
        return fr, fc, tr, tc

    @staticmethod
    def _format_move(fr, fc, tr, tc):
        return f"{FILE_LETTERS[fc]}{fr}-{FILE_LETTERS[tc]}{tr}"

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        if self.board.get_piece(from_row, from_col) is None:
            return False
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    def _apply_move(self, fr, fc, tr, tc):
        captured = self.board.get_piece(tr, tc)
        piece = self.board.get_piece(fr, fc)
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        self.move_history.append((fr, fc, tr, tc, captured))
        self.current_color = opposite_color(piece_color(piece))
        return captured

    def _finish(self, winner_color, reason):
        self.finished = True
        self.winner = winner_color
        if self.recorder is not None:
            winner_id = self._player_of(winner_color).player_id if winner_color else None
            self.recorder.log(reason, f"winner={winner_color}")
            self.recorder.finish(winner_id)

    def _detect_end(self, mover):
        if not has_legal_move(self.board.grid, opposite_color(mover)):
            self._finish(mover, "no_legal_move")
            return True
        return False

    def _suspend(self):
        if self.recorder is not None:
            self.recorder.flush()
            self.recorder.log("suspend", f"moves={len(self.move_history)}")

    def _ensure_recorder(self):
        if self.recorder is None:
            self.recorder = BattleRecorder(
                self.db_manager, self.game_type,
                self.player1.player_id, self.player2.player_id,
                self.config_manager,
            )
            self.recorder.start()

    def replay_moves(self, moves):
        for token in moves:
            parsed = self._parse_move(token)
            if parsed is None:
                raise ValueError(f"无法解析走法: {token}")
            fr, fc, tr, tc = parsed
            mover = self.current_color
            if piece_color(self.board.get_piece(fr, fc)) != mover or not self._is_valid_move(fr, fc, tr, tc):
                raise ValueError(f"非法走法: {token}")
            self._apply_move(fr, fc, tr, tc)
            if self._detect_end(mover):
                break

    def restore(self, game_id, moves):
        self.replay_moves(moves)
        self.recorder = BattleRecorder(
            self.db_manager, self.game_type,
            self.player1.player_id, self.player2.player_id,
            self.config_manager, game_id=game_id, moves=moves,
        )
        if self.finished:
            winner_id = self._player_of(self.winner).player_id if self.winner else None
            self.recorder.finish(winner_id)

    def make_move(self, fr, fc, tr, tc):
        """Apply a validated move for the side to move; returns (ok, message)."""
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            return False, "起点没有棋子。"
        if piece_color(piece) != self.current_color:
            return False, "这不是你的棋子。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "走法不符合规则，或会导致己方将帅被攻击/将帅照面。"
        mover = self.current_color
        captured = self._apply_move(fr, fc, tr, tc)
        move_text = self._format_move(fr, fc, tr, tc)
        if self.recorder is not None:
            self.recorder.record_move(move_text)
            if captured:
                self.recorder.log("capture", f"{move_text} captured {captured}")
        message = f"{'红方' if mover == RED else '黑方'} 走子 {move_text}"
        if captured:
            message += f"，吃掉 {captured}"
        if self._detect_end(mover):
            message += "。对方无合法走法，本方获胜！"
        elif is_in_check(self.board.grid, self.current_color):
            message += "。将军！"
        return True, message

    def forfeit(self, color=None):
        color = color or self.current_color
        self._finish(opposite_color(color), "forfeit")

    def _show_board(self):
        style = self.config_manager.get_board_style() if self.config_manager else "standard"
        print(self.board.render(style))
        if not self.finished:
            side = "红方" if self.current_color == RED else "黑方"
            print(f"当前回合：{self._player_of(self.current_color).name} ({side})")

    def run(self):
        if self.finished:
            print("该对局已结束。")
            return "finished"
        self._ensure_recorder()
        try:
            return self._game_loop()
        except Exception:
            self._suspend()
            raise

    def _game_loop(self):
        print("中国象棋对局。" + HELP_TEXT)
        self._show_board()
        while not self.finished:
            color = self.current_color
            name = self._player_of(color).name
            side = "红方" if color == RED else "黑方"
            try:
                text = input(f"[{name} {side}] 请输入走法: ").strip()
            except EOFError:
                self._suspend()
                return "suspended"
            cmd = text.lower()
            if cmd in ("exit", "退出", "quit"):
                self._suspend()
                print("对局已保存，可通过“继续对局”恢复。")
                return "suspended"
            if cmd in ("forfeit", "认输"):
                self.forfeit(color)
                print(f"{name} 认输，{'黑方' if color == RED else '红方'}获胜！")
                break
            if cmd in ("help", "帮助"):
                print(HELP_TEXT)
                continue
            if cmd in ("hint", "提示"):
                result = suggest_move(self.board.grid, color)
                if result is None:
                    print("没有可用走法。")
                else:
                    score, (fr, fc, tr, tc) = result
                    print(f"提示：建议走法 {self._format_move(fr, fc, tr, tc)}"
                          f"（极小化极大评估分，红方视角: {score}，仅供参考）")
                continue
            if not text:
                continue
            parsed = self._parse_move(text)
            if parsed is None:
                print("走法格式无效，请使用类似 B2-B5 的格式（列 A-I，行 0-9）。")
                continue
            ok, message = self.make_move(*parsed)
            if not ok:
                print(message)
                continue
            print(message)
            self._show_board()
            if self.finished and self.winner:
                print(f"对局结束，{self._player_of(self.winner).name} 获胜！")
        return "finished"
