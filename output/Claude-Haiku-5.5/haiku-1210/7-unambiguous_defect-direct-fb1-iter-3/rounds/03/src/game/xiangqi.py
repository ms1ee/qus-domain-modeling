"""Chinese Chess (Xiangqi) battle module with a complete movement rule engine."""

import re
import time

ROWS = 10
COLS = 9
COLUMN_LETTERS = "abcdefghi"
PALACE_COLS = (3, 4, 5)
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MATE_SCORE = 100000
INF = 10 ** 9
SAVE_INTERVAL = 5
MOVE_PATTERN = re.compile(r"^([a-i])(\d)-?([a-i])(\d)$")
RESULT_FINISHED = "finished"
RESULT_SUSPENDED = "suspended"
TIP_WINDOW = 10


# ----------------------------------------------------------------------
# Rule helpers (operate on a 10x9 grid; row 0 = Black back rank)
# ----------------------------------------------------------------------
def is_red(piece):
    return piece.isupper()


def _inside(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def _in_palace(row, col, red):
    if col not in PALACE_COLS:
        return False
    if red:
        return 7 <= row <= 9
    return 0 <= row <= 2


def _own_side(row, red):
    return row >= 5 if red else row <= 4


def _count_between(grid, fr, fc, tr, tc):
    """Count pieces strictly between two squares on the same row or column."""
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


def piece_can_move(grid, fr, fc, tr, tc):
    """Movement rule for each of the 7 piece kinds (ignores self-check)."""
    if not (_inside(fr, fc) and _inside(tr, tc)) or (fr, fc) == (tr, tc):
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
    adr = abs(dr)
    adc = abs(dc)
    kind = piece.upper()

    if kind == "K":
        if target is not None and target.upper() == "K":
            # Flying general: kings capture each other along an empty file.
            return fc == tc and _count_between(grid, fr, fc, tr, tc) == 0
        return adr + adc == 1 and _in_palace(tr, tc, red)
    if kind == "A":
        return adr == 1 and adc == 1 and _in_palace(tr, tc, red)
    if kind == "E":
        if adr != 2 or adc != 2 or not _own_side(tr, red):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if (adr, adc) == (2, 1):
            return grid[fr + dr // 2][fc] is None
        if (adr, adc) == (1, 2):
            return grid[fr][fc + dc // 2] is None
        return False
    if kind == "R":
        if fr != tr and fc != tc:
            return False
        return _count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if fr != tr and fc != tc:
            return False
        between = _count_between(grid, fr, fc, tr, tc)
        return between == 1 if target is not None else between == 0
    if kind == "P":
        forward = -1 if red else 1
        crossed = fr <= 4 if red else fr >= 5
        if dr == forward and dc == 0:
            return True
        return crossed and dr == 0 and adc == 1
    return False


def find_king(grid, red):
    target = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return (r, c)
    return None


def is_square_attacked(grid, row, col, by_red):
    for sr in range(ROWS):
        for sc in range(COLS):
            piece = grid[sr][sc]
            if piece is not None and is_red(piece) == by_red and piece_can_move(grid, sr, sc, row, col):
                return True
    return False


def in_check(grid, red):
    king = find_king(grid, red)
    if king is None:
        return False
    return is_square_attacked(grid, king[0], king[1], not red)


def _make_move(grid, move):
    fr, fc, tr, tc = move
    captured = grid[tr][tc]
    grid[tr][tc] = grid[fr][fc]
    grid[fr][fc] = None
    return captured


def _unmake_move(grid, move, captured):
    fr, fc, tr, tc = move
    grid[fr][fc] = grid[tr][tc]
    grid[tr][tc] = captured


def _legal_after_move(grid, move, red):
    captured = _make_move(grid, move)
    try:
        return not in_check(grid, red)
    finally:
        _unmake_move(grid, move, captured)


def _iter_moves(grid, red, legal=True):
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or is_red(piece) != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if not piece_can_move(grid, fr, fc, tr, tc):
                        continue
                    move = (fr, fc, tr, tc)
                    if legal and not _legal_after_move(grid, move, red):
                        continue
                    yield move


def generate_moves(grid, red, legal=True):
    return list(_iter_moves(grid, red, legal))


def has_legal_moves(grid, red):
    return any(True for _ in _iter_moves(grid, red, True))


def evaluate(grid):
    """Static material/position evaluation from Red's perspective."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            red = is_red(piece)
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P" and (r <= 4 if red else r >= 5):
                value += 10
            if kind in ("H", "C"):
                value += 4 - abs(c - 4)
            score += value if red else -value
    return score


def minimax(grid, depth, alpha, beta, red_to_move):
    """Alpha-beta minimax over pseudo-legal moves."""
    if depth == 0:
        return evaluate(grid)
    moves = generate_moves(grid, red_to_move, legal=False)
    if not moves:
        return -MATE_SCORE if red_to_move else MATE_SCORE
    if red_to_move:
        best = -INF
        for move in moves:
            captured = _make_move(grid, move)
            value = minimax(grid, depth - 1, alpha, beta, False)
            _unmake_move(grid, move, captured)
            best = max(best, value)
            alpha = max(alpha, best)
            if alpha >= beta:
                break
        return best
    best = INF
    for move in moves:
        captured = _make_move(grid, move)
        value = minimax(grid, depth - 1, alpha, beta, True)
        _unmake_move(grid, move, captured)
        best = min(best, value)
        beta = min(beta, best)
        if alpha >= beta:
            break
    return best


def best_move(grid, red, depth=2):
    """Suggest the best legal move for `red` using minimax. Returns (move, score)."""
    moves = generate_moves(grid, red, legal=True)
    if not moves:
        return None, 0
    best = None
    best_value = -INF if red else INF
    for move in moves:
        captured = _make_move(grid, move)
        value = minimax(grid, depth - 1, -INF, INF, not red)
        _unmake_move(grid, move, captured)
        if (red and value > best_value) or (not red and value < best_value):
            best, best_value = move, value
    return best, best_value


def move_token(fr, fc, tr, tc):
    return f"{COLUMN_LETTERS[fc]}{fr}-{COLUMN_LETTERS[tc]}{tr}"


# ----------------------------------------------------------------------
# Board
# ----------------------------------------------------------------------
class XiangqiBoard:
    """10x9 board. grid[row][col] is a piece code or None.

    Uppercase = Red (K A E H R C P), lowercase = Black.
    Row 0 = Black's back rank, row 9 = Red's back rank.
    """

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial_position()

    def setup_initial_position(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        back_rank = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for c, piece in enumerate(back_rank):
            self.grid[0][c] = piece.lower()
            self.grid[9][c] = piece
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for c in (0, 2, 4, 6, 8):
            self.grid[3][c] = "p"
            self.grid[6][c] = "P"

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COLUMN_LETTERS)]
        for r in range(ROWS):
            cells = [self.grid[r][c] or "+" for c in range(COLS)]
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("   ----------- 楚 河 ----------- 汉 界 -----------")
        return "\n".join(lines)


# ----------------------------------------------------------------------
# Game
# ----------------------------------------------------------------------
class XiangqiGame:
    """Two-player Chinese Chess match. Red (player1) moves first."""

    LEGEND = ("红方(大写): K帥 A仕 E相 H傌 R俥 C炮 P兵 | "
              "黑方(小写): k將 a士 e象 h馬 r車 c砲 p卒")

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.move_list = []   # (fr, fc, tr, tc, captured_piece)
        self.scores = []      # minimax score after each move (None if unknown)
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.message = ""

    # ------------------------------------------------------------------
    # Turn helpers
    # ------------------------------------------------------------------
    def current_red(self):
        return len(self.move_list) % 2 == 0

    def current_player(self):
        return self.player1 if self.current_red() else self.player2

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------
    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality check for a move of the piece on the start square."""
        grid = self.board.grid
        if not (_inside(from_row, from_col) and _inside(to_row, to_col)):
            return False
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        if not piece_can_move(grid, from_row, from_col, to_row, to_col):
            return False
        return _legal_after_move(grid, (from_row, from_col, to_row, to_col), is_red(piece))

    @staticmethod
    def _parse_move(text):
        if not isinstance(text, str):
            return None
        compact = re.sub(r"\s+", "", text.lower())
        match = MOVE_PATTERN.match(compact)
        if not match:
            return None
        fc = ord(match.group(1)) - ord("a")
        fr = int(match.group(2))
        tc = ord(match.group(3)) - ord("a")
        tr = int(match.group(4))
        return (fr, fc, tr, tc)

    # ------------------------------------------------------------------
    # Persistence helpers
    # ------------------------------------------------------------------
    def move_sequence(self):
        return " ".join(move_token(fr, fc, tr, tc) for fr, fc, tr, tc, _ in self.move_list)

    def _log(self, action, detail=""):
        if self.game_id is not None:
            self.db_manager.log_operation(self.game_id, action, detail)

    def start_new(self):
        self.start_time = int(time.time())
        self.game_id = self.db_manager.create_game_record(
            "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time
        )
        self._log("start", f"{self.player1.name}(红) vs {self.player2.name}(黑)")
        self.config_manager.add_active_game(self.game_id)

    def restore(self, game_id, start_time, move_tokens):
        """Rebuild an unfinished battle from stored move tokens."""
        self.game_id = game_id
        self.start_time = start_time
        self.board = XiangqiBoard()
        self.move_list = []
        self.scores = []
        self.finished = False
        self.winner = None
        for token in move_tokens:
            move = self._parse_move(token)
            if move is None or not self._is_valid_move(*move):
                raise ValueError(f"Invalid stored move: {token}")
            fr, fc, tr, tc = move
            captured = _make_move(self.board.grid, move)
            self.move_list.append((fr, fc, tr, tc, captured))
            self.scores.append(None)
        self._log("restore", f"resumed after {len(self.move_list)} moves")

    def save_progress(self):
        if self.game_id is None or self.finished:
            return
        self.db_manager.update_game_progress(self.game_id, len(self.move_list), self.move_sequence())

    def _finish(self, winner):
        self.finished = True
        self.winner = winner
        if self.game_id is None:
            return
        self.db_manager.finish_game(
            self.game_id, winner.player_id, int(time.time()), len(self.move_list), self.move_sequence()
        )
        self._log("finish", f"winner={winner.name}")
        self.config_manager.remove_active_game(self.game_id)

    # ------------------------------------------------------------------
    # Moves
    # ------------------------------------------------------------------
    def make_move(self, from_row, from_col, to_row, to_col):
        """Apply a move for the side to move. Returns True if accepted."""
        if self.finished:
            self.message = "对局已结束。"
            return False
        piece = self.board.get_piece(from_row, from_col) if _inside(from_row, from_col) else None
        if piece is None:
            self.message = "起点没有棋子。"
            return False
        red = is_red(piece)
        if red != self.current_red():
            self.message = "现在不是该方走棋。"
            return False
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            self.message = "该走法不符合规则（或会导致己方被将军/将帅照面）。"
            return False
        if self.game_id is None:
            self.start_new()

        mover = self.current_player()
        move = (from_row, from_col, to_row, to_col)
        captured = _make_move(self.board.grid, move)
        self.move_list.append((from_row, from_col, to_row, to_col, captured))
        score = minimax(self.board.grid, 1, -INF, INF, not red)
        self.scores.append(score)
        token = move_token(from_row, from_col, to_row, to_col)
        self._log("move", f"{mover.name} {token}")

        opponent_red = not red
        if not has_legal_moves(self.board.grid, opponent_red):
            checkmate = in_check(self.board.grid, opponent_red)
            reason = "将死" if checkmate else "困毙（无子可动）"
            self.message = f"{token}：{reason}，{mover.name} 获胜！"
            self._finish(mover)
            return True

        if in_check(self.board.grid, opponent_red):
            self.message = f"{mover.name} 走 {token}，形成将军！"
        else:
            self.message = f"{mover.name} 走 {token}。"
        if len(self.move_list) % SAVE_INTERVAL == 0:
            self.save_progress()
        return True

    def resign(self):
        if self.finished:
            return
        loser = self.current_player()
        winner = self.player2 if loser is self.player1 else self.player1
        self._log("resign", f"{loser.name} resigned")
        self.message = f"{loser.name} 认输，{winner.name} 获胜。"
        self._finish(winner)

    # ------------------------------------------------------------------
    # Tips (minimax, limited to the recent-move window)
    # ------------------------------------------------------------------
    def tip(self):
        """Suggest the best move for the side to move using minimax (depth 2)."""
        move, value = best_move(self.board.grid, self.current_red(), depth=2)
        if move is None:
            return "当前无合法走法。"
        return f"提示：推荐走法 {move_token(*move)}（搜索评分 {value}）"

    def review_recent(self, count=TIP_WINDOW):
        """Show evaluation swings for the last `count` moves."""
        if not self.move_list:
            return "暂无走子记录。"
        start = max(0, len(self.move_list) - count)
        lines = [f"最近 {len(self.move_list) - start} 手局面评估："]
        for idx in range(start, len(self.move_list)):
            fr, fc, tr, tc, _ = self.move_list[idx]
            side = "红方" if idx % 2 == 0 else "黑方"
            score = self.scores[idx]
            previous = self.scores[idx - 1] if idx > 0 else 0
            token = move_token(fr, fc, tr, tc)
            if score is None or previous is None:
                lines.append(f"第{idx + 1}手 {side} {token} 评分未知")
                continue
            delta = score - previous
            if delta > 0:
                favour = "红方占优"
            elif delta < 0:
                favour = "黑方占优"
            else:
                favour = "局势均衡"
            lines.append(f"第{idx + 1}手 {side} {token} 评分 {score:+d}（变化 {delta:+d}，{favour}）")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Interactive loop
    # ------------------------------------------------------------------
    def _show(self):
        style = self.config_manager.get_board_style()
        print()
        print(f"红方：{self.player1.name}    黑方：{self.player2.name}    已走 {len(self.move_list)} 手")
        print(self.board.render(style))
        print(self.LEGEND)
        if not self.finished:
            side = "红方" if self.current_red() else "黑方"
            print(f"轮到：{self.current_player().name}（{side}）")

    @staticmethod
    def _print_help():
        print("走法格式：b2 e2 或 b2-e2（列 a-i，行 0-9，行 0 为黑方底线）")
        print("指令：tip 推荐走法 | review 最近10手评估 | resign 认输 | quit 保存并返回菜单 | help 帮助")

    def run(self):
        if self.game_id is None:
            self.start_new()
        print("中国象棋对局开始！红方先手。输入 help 查看指令。")
        while not self.finished:
            self._show()
            side = "红" if self.current_red() else "黑"
            try:
                text = input(f"[{self.current_player().name} 执{side}] 请输入走法: ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                print()
                self.save_progress()
                print("对局已自动保存，可稍后通过“继续对局”恢复。")
                return RESULT_SUSPENDED
            if not text:
                continue
            if text in ("quit", "exit", "q", "menu"):
                self.save_progress()
                print("对局已保存，可稍后通过“继续对局”恢复。")
                return RESULT_SUSPENDED
            if text in ("help", "h", "?"):
                self._print_help()
                continue
            if text in ("tip", "t"):
                print(self.tip())
                continue
            if text in ("review", "r"):
                print(self.review_recent())
                continue
            if text in ("resign", "forfeit", "giveup"):
                self.resign()
                print(self.message)
                continue
            move = self._parse_move(text)
            if move is None:
                print("走法格式错误，请输入类似 b2 e2 的走法。")
                continue
            if not self.make_move(*move):
                print(self.message)
                continue
            print(self.message)

        self._show()
        if self.winner is not None:
            print(f"对局结束：{self.winner.name} 获胜！")
        return RESULT_FINISHED
