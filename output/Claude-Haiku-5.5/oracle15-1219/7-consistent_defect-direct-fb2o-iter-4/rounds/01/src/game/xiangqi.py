"""Chinese Chess (Xiangqi) battle module with rule engine and minimax tips."""
import re

from game.base import BaseGame

ROWS = 10
COLS = 9
MATE_SCORE = 100000
TIP_MOVE_THRESHOLD = 40
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 420, "R": 900, "C": 460, "P": 100}
SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
HELP_TEXT = (
    "帮助: 走法格式为 起点列行+终点列行，例如 h2e2 (列 a-i，行 0-9，0 为黑方底线，9 为红方底线)。"
    " 指令: tip 提示 | forfeit 认输 | save 保存退出"
)


def _in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, red):
    if not (3 <= col <= 5):
        return False
    return 7 <= row <= 9 if red else 0 <= row <= 2


def _count_between(grid, fr, fc, tr, tc):
    """Pieces strictly between two squares on the same line; -1 when not aligned."""
    if fr == tr:
        step = 1 if tc > fc else -1
        return sum(1 for c in range(fc + step, tc, step) if grid[fr][c] is not None)
    if fc == tc:
        step = 1 if tr > fr else -1
        return sum(1 for r in range(fr + step, tr, step) if grid[r][fc] is not None)
    return -1


def move_is_pattern_legal(grid, fr, fc, tr, tc):
    """Check the piece's own movement pattern, blocking and capture rules (no check test)."""
    if not (_in_bounds(fr, fc) and _in_bounds(tr, tc)) or (fr, fc) == (tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    red = piece.isupper()
    kind = piece.upper()
    target = grid[tr][tc]
    if target is not None and target.isupper() == red:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)

    if kind == "K":
        return in_palace(tr, tc, red) and adr + adc == 1
    if kind == "A":
        return in_palace(tr, tc, red) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if (red and tr < 5) or (not red and tr > 4):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
            return False
        leg = (fr + dr // 2, fc) if adr == 2 else (fr, fc + dc // 2)
        return grid[leg[0]][leg[1]] is None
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
        if red:
            if dr == -1 and dc == 0:
                return True
            return fr <= 4 and dr == 0 and adc == 1
        if dr == 1 and dc == 0:
            return True
        return fr >= 5 and dr == 0 and adc == 1
    return False


def find_king(grid, red):
    symbol = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == symbol:
                return (r, c)
    return None


def kings_face(grid):
    """True when the two generals face each other with no piece between them."""
    red_king = find_king(grid, True)
    black_king = find_king(grid, False)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    lo, hi = sorted((red_king[0], black_king[0]))
    return all(grid[r][col] is None for r in range(lo + 1, hi))


def is_in_check(grid, red):
    king = find_king(grid, red)
    if king is None:
        return True
    kr, kc = king
    for r in range(ROWS):
        for c in range(COLS):
            p = grid[r][c]
            if p is None or p.isupper() == red:
                continue
            if move_is_pattern_legal(grid, r, c, kr, kc):
                return True
    return False


def apply_move_to_grid(grid, fr, fc, tr, tc):
    new = [row[:] for row in grid]
    new[tr][tc] = new[fr][fc]
    new[fr][fc] = None
    return new


def is_legal_move(grid, fr, fc, tr, tc, red):
    if not (_in_bounds(fr, fc) and _in_bounds(tr, tc)):
        return False
    piece = grid[fr][fc]
    if piece is None or piece.isupper() != red:
        return False
    if not move_is_pattern_legal(grid, fr, fc, tr, tc):
        return False
    new = apply_move_to_grid(grid, fr, fc, tr, tc)
    if kings_face(new):
        return False
    return not is_in_check(new, red)


def generate_moves(grid, red):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece.isupper() != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_legal_move(grid, fr, fc, tr, tc, red):
                        moves.append((fr, fc, tr, tc))
    return moves


def has_legal_move(grid, red):
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece.isupper() != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_legal_move(grid, fr, fc, tr, tc, red):
                        return True
    return False


def evaluate(grid):
    """Material-based evaluation from Red's perspective."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            p = grid[r][c]
            if p is None:
                continue
            kind = p.upper()
            value = PIECE_VALUES[kind]
            if kind == "P" and ((p.isupper() and r <= 4) or (p.islower() and r >= 5)):
                value += 40
            score += value if p.isupper() else -value
    return score


def minimax(grid, depth, red_to_move, alpha=-MATE_SCORE * 10, beta=MATE_SCORE * 10):
    """Minimax with alpha-beta pruning. Returns (score for Red, best move or None)."""
    if depth == 0:
        return evaluate(grid), None
    moves = generate_moves(grid, red_to_move)
    if not moves:
        return (-MATE_SCORE if red_to_move else MATE_SCORE), None
    best = None
    if red_to_move:
        value = -MATE_SCORE * 10
        for move in moves:
            score, _ = minimax(apply_move_to_grid(grid, *move), depth - 1, False, alpha, beta)
            if score > value:
                value, best = score, move
            alpha = max(alpha, value)
            if alpha >= beta:
                break
    else:
        value = MATE_SCORE * 10
        for move in moves:
            score, _ = minimax(apply_move_to_grid(grid, *move), depth - 1, True, alpha, beta)
            if score < value:
                value, best = score, move
            beta = min(beta, value)
            if alpha >= beta:
                break
    return value, best


def format_move(fr, fc, tr, tc):
    return f"{chr(ord('a') + fc)}{fr}{chr(ord('a') + tc)}{tr}"


class XiangqiBoard:
    """9 columns x 10 rows. grid[0] is Black's back rank, grid[9] is Red's."""

    ROWS = ROWS
    COLS = COLS

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial_position()

    def setup_initial_position(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        back_rank = "RHEAKAEHR"
        for col, piece in enumerate(back_rank):
            self.grid[9][col] = piece
            self.grid[0][col] = piece.lower()
        for col in (1, 7):
            self.grid[7][col] = "C"
            self.grid[2][col] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece if piece else None

    def piece_at(self, row, col):
        return self.grid[row][col]

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(chr(ord("a") + c) for c in range(COLS))]
        for r in range(ROWS):
            cells = sep.join(self.grid[r][c] or "+" for c in range(COLS))
            lines.append(f"{r:>2} {cells}")
            if r == 4:
                lines.append("   ~~~~~~ 楚河  汉界 ~~~~~~")
            elif style == "expanded" and r < ROWS - 1:
                lines.append("")
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    def _is_red_turn(self):
        return self.current == 0

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col, self._is_red_turn())

    def _parse_move(self, text):
        m = re.fullmatch(r"\s*([a-iA-I])([0-9])\s*-?\s*([a-iA-I])([0-9])\s*", text)
        if not m:
            return None
        fc = ord(m.group(1).lower()) - ord("a")
        fr = int(m.group(2))
        tc = ord(m.group(3).lower()) - ord("a")
        tr = int(m.group(4))
        return fr, fc, tr, tc

    def _apply_move(self, fr, fc, tr, tc):
        grid = self.board.grid
        captured = grid[tr][tc]
        self.board.place_piece(tr, tc, grid[fr][fc])
        self.board.place_piece(fr, fc, None)
        return captured

    def _replay_move(self, text):
        parsed = self._parse_move(text)
        if parsed is None or not self._is_valid_move(*parsed):
            return False
        self._apply_move(*parsed)
        self.moves.append(format_move(*parsed))
        self._switch_turn()
        return True

    def get_tip(self):
        """Minimax suggestion, only offered in the late phase of the game."""
        if len(self.moves) < TIP_MOVE_THRESHOLD:
            return None
        red = self._is_red_turn()
        score, move = minimax(self.board.grid, 2, red)
        if move is None:
            return "当前无可用走法。"
        mover_score = score if red else -score
        return f"提示走法: {format_move(*move)} (局面评估 {mover_score:+d})"

    def _forfeit(self):
        loser = self.current_player().name
        winner_index = 1 - self.current
        self.message = f"{loser} 认输，{self.players[winner_index].name} 获胜！"
        self.log_operation(f"{loser} forfeited")
        self.finish(winner_index)

    def handle_input(self, text):
        self.message = ""
        cmd = text.strip().lower()
        if cmd in ("forfeit", "resign", "giveup"):
            self._forfeit()
            return
        if cmd in ("save", "quit", "exit"):
            self.quit_requested = True
            self.message = "对局已保存，可稍后通过 Continue Battle 继续。"
            return
        if cmd in ("tip", "hint"):
            self.message = self.get_tip() or f"提示功能在第 {TIP_MOVE_THRESHOLD} 手后开放。"
            return
        if cmd in ("help", "h", "?"):
            self.message = HELP_TEXT
            return

        parsed = self._parse_move(text)
        if parsed is None:
            self.message = "走法格式错误，请输入如 h2e2 的格式（列 a-i，行 0-9）。"
            return
        if not self._is_valid_move(*parsed):
            self.message = "非法走法：请检查棋子走法、阻挡、将帅照面，以及是否会被将军。"
            return

        mover = self.current
        mover_name = self.current_player().name
        fr, fc, tr, tc = parsed
        captured = self._apply_move(fr, fc, tr, tc)
        notation = format_move(fr, fc, tr, tc)
        self.moves.append(notation)
        extra = f" 吃子 {captured}" if captured else ""
        self.log_operation(f"{mover_name} {notation}{extra}")
        self._switch_turn()

        grid = self.board.grid
        opponent_red = self._is_red_turn()
        if captured and captured.upper() == "K":
            self.message = f"{mover_name} 吃掉了将帅，获得胜利！"
            self.finish(mover)
            return
        if not has_legal_move(grid, opponent_red):
            if is_in_check(grid, opponent_red):
                self.message = f"将死！{self.current_player().name} 无路可走，{mover_name} 获胜。"
            else:
                self.message = f"困毙！{self.current_player().name} 无子可动，判负，{mover_name} 获胜。"
            self.finish(mover)
            return
        if is_in_check(grid, opponent_red):
            self.message = "将军！"
        self._record_change()

    def render(self):
        p1, p2 = self.player1, self.player2
        print("\n========== 中国象棋 Xiangqi ==========")
        print(f"红方(大写): {p1.name} (ID {p1.player_id})    黑方(小写): {p2.name} (ID {p2.player_id})")
        print(self.board.render(self._board_style()))
        if not self.finished:
            side = "红方" if self._is_red_turn() else "黑方"
            print(f"当前回合: {self.current_player().name} ({side})  已走 {len(self.moves)} 手")
        if self.message:
            print(self.message)
        if not self.finished:
            print("指令: h2e2 走子 | tip 提示 | forfeit 认输 | save 保存退出 | help 帮助")
