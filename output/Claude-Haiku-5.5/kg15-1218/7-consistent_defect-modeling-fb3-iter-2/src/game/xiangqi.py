"""Chinese chess (xiangqi) rule engine, battle loop and minimax tip helper."""
import re
import time

from data.cache import BattleCache

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
FILE_LETTERS = "abcdefghi"
MOVE_PATTERN = re.compile(r"^([a-i])([0-9])([a-i])([0-9])$")
MATERIAL = {"K": 100000, "R": 900, "C": 450, "H": 420, "A": 200, "E": 200, "P": 100}
INF = 10 ** 9
ENDGAME_PIECE_THRESHOLD = 14
CELL_WIDTH = {"compact": 2, "standard": 3, "expanded": 4}


def side_of(piece):
    return RED if piece.isupper() else BLACK


def parse_move(text):
    """Parse 'h2e2' (from file+row, to file+row; row 0 is the top row) into (fr, fc, tr, tc)."""
    if not isinstance(text, str):
        return None
    match = MOVE_PATTERN.match(text.strip().lower())
    if not match:
        return None
    fc = FILE_LETTERS.index(match.group(1))
    fr = int(match.group(2))
    tc = FILE_LETTERS.index(match.group(3))
    tr = int(match.group(4))
    return (fr, fc, tr, tc)


def format_move(fr, fc, tr, tc):
    return f"{FILE_LETTERS[fc]}{fr}{FILE_LETTERS[tc]}{tr}"


class XiangqiBoard:
    def __init__(self, style="standard"):
        self.style = style
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def setup_initial(self):
        back_rank = "rheakaehr"
        for c, ch in enumerate(back_rank):
            self.grid[0][c] = ch
            self.grid[9][c] = ch.upper()
        for c in (1, 7):
            self.grid[2][c] = "c"
            self.grid[7][c] = "C"
        for c in (0, 2, 4, 6, 8):
            self.grid[3][c] = "p"
            self.grid[6][c] = "P"

    def render(self):
        width = CELL_WIDTH.get(self.style, 3)
        lines = ["    " + "".join(FILE_LETTERS[c].center(width) for c in range(COLS))]
        for r in range(ROWS):
            cells = "".join((self.grid[r][c] or "+").center(width) for c in range(COLS))
            lines.append(f"{r:>3} {cells}")
            if r == 4:
                lines.append("    " + "~" * (COLS * width // 2) + " 楚 河 ~ 汉 界 " + "~" * (COLS * width // 2))
        return "\n".join(lines)


class XiangqiGame:
    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        style = config_manager.board_display_style if config_manager else "standard"
        self.board = XiangqiBoard(style)
        self.board.setup_initial()
        self.current_side = RED
        self.moves = []
        self.winner_side = None
        self.winner = None
        self.game_id = None
        self.cache = None
        self.status = "in_progress"

    # ---------------- helpers ----------------
    def _player_of(self, side):
        return self.player1 if side == RED else self.player2

    @staticmethod
    def _other(side):
        return BLACK if side == RED else RED

    def move_sequence(self):
        return ",".join(self.moves)

    def _log(self, operation, details):
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.log_operation(self.game_id, operation, time.time(), details)

    @staticmethod
    def _in_palace(row, col, red):
        rows = range(7, 10) if red else range(0, 3)
        return row in rows and 3 <= col <= 5

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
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

    # ---------------- movement rules ----------------
    def _pattern_ok(self, fr, fc, tr, tc):
        """Check only the piece's own movement pattern (no self-check test)."""
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        red = piece.isupper()
        kind = piece.upper()
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        if kind == "K":
            return self._in_palace(tr, tc, red) and adr + adc == 1
        if kind == "A":
            return self._in_palace(tr, tc, red) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if (red and tr < 5) or ((not red) and tr > 4):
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
        if kind in ("R", "C"):
            if (dr != 0 and dc != 0) or (dr == 0 and dc == 0):
                return False
            between = self._count_between(fr, fc, tr, tc)
            if kind == "R":
                return between == 0
            if grid[tr][tc] is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if red else 1
            if dr == forward and dc == 0:
                return True
            crossed = fr <= 4 if red else fr >= 5
            return crossed and dr == 0 and adc == 1
        return False

    def _find_king(self, side):
        target = "K" if side == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.board.grid[r][c] == target:
                    return (r, c)
        return None

    def _kings_face(self):
        red_king = self._find_king(RED)
        black_king = self._find_king(BLACK)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self._count_between(red_king[0], red_king[1], black_king[0], black_king[1]) == 0

    def _is_attacked(self, row, col, by_side):
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and side_of(piece) == by_side and (r, c) != (row, col):
                    if self._pattern_ok(r, c, row, col):
                        return True
        return False

    def _in_check(self, side):
        king = self._find_king(side)
        if king is None:
            return True
        return self._is_attacked(king[0], king[1], self._other(side))

    def _safe_after_move(self, fr, fc, tr, tc):
        piece = self.board.grid[fr][fc]
        captured = self.board.grid[tr][tc]
        side = side_of(piece)
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        try:
            safe = not self._in_check(side) and not self._kings_face()
        finally:
            self.board.place_piece(fr, fc, piece)
            self.board.place_piece(tr, tc, captured)
        return safe

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        piece = self.board.grid[from_row][from_col]
        if piece is None:
            return False
        target = self.board.grid[to_row][to_col]
        if target is not None and side_of(target) == side_of(piece):
            return False
        if not self._pattern_ok(from_row, from_col, to_row, to_col):
            return False
        return self._safe_after_move(from_row, from_col, to_row, to_col)

    def get_legal_moves(self, side):
        moves = []
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or side_of(piece) != side:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def has_legal_move(self, side):
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or side_of(piece) != side:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            return True
        return False

    def make_move(self, from_row, from_col, to_row, to_col):
        """Apply a legal move for the side to move. Returns True if applied."""
        if self.winner_side is not None:
            return False
        piece = self.board.grid[from_row][from_col]
        if piece is None or side_of(piece) != self.current_side:
            return False
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        mover = self.current_side
        self.board.place_piece(to_row, to_col, piece)
        self.board.place_piece(from_row, from_col, None)
        self.moves.append(format_move(from_row, from_col, to_row, to_col))
        enemy = self._other(mover)
        if self._find_king(enemy) is None or not self.has_legal_move(enemy):
            self.winner_side = mover
        else:
            self.current_side = enemy
        return True

    # ---------------- minimax tip helper ----------------
    def evaluate(self):
        """Material evaluation from Red's perspective."""
        score = 0
        for row in self.board.grid:
            for piece in row:
                if piece is None:
                    continue
                value = MATERIAL[piece.upper()]
                score += value if piece.isupper() else -value
        return score

    def _raw_move(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        return piece, captured

    def _raw_undo(self, fr, fc, tr, tc, piece, captured):
        self.board.place_piece(fr, fc, piece)
        self.board.place_piece(tr, tc, captured)

    def _minimax(self, depth, side, alpha, beta):
        if depth == 0:
            return self.evaluate()
        moves = self.get_legal_moves(side)
        if not moves:
            return -INF if side == RED else INF
        if side == RED:
            value = -INF
            for fr, fc, tr, tc in moves:
                piece, captured = self._raw_move(fr, fc, tr, tc)
                child = self._minimax(depth - 1, BLACK, alpha, beta)
                self._raw_undo(fr, fc, tr, tc, piece, captured)
                value = max(value, child)
                alpha = max(alpha, value)
                if alpha >= beta:
                    break
        else:
            value = INF
            for fr, fc, tr, tc in moves:
                piece, captured = self._raw_move(fr, fc, tr, tc)
                child = self._minimax(depth - 1, RED, alpha, beta)
                self._raw_undo(fr, fc, tr, tc, piece, captured)
                value = min(value, child)
                beta = min(beta, value)
                if alpha >= beta:
                    break
        return value

    def is_endgame(self):
        count = sum(1 for row in self.board.grid for piece in row if piece is not None)
        return count <= ENDGAME_PIECE_THRESHOLD

    def suggest_tip(self):
        """Minimax (depth 2) tip, offered only in the endgame phase (last stage of play)."""
        if not self.is_endgame():
            return "当前尚未进入终局阶段（剩余棋子超过14枚），暂不提供提示。"
        side = self.current_side
        moves = self.get_legal_moves(side)
        if not moves:
            return "当前无合法走法。"
        best_move = None
        best_score = -INF if side == RED else INF
        for fr, fc, tr, tc in moves:
            piece, captured = self._raw_move(fr, fc, tr, tc)
            score = self._minimax(1, self._other(side), -INF, INF)
            self._raw_undo(fr, fc, tr, tc, piece, captured)
            better = score > best_score if side == RED else score < best_score
            if best_move is None or better:
                best_move, best_score = (fr, fc, tr, tc), score
        fr, fc, tr, tc = best_move
        return f"提示：推荐走法 {format_move(fr, fc, tr, tc)}（评估分值 {best_score}）"

    # ---------------- battle loop ----------------
    def _replay(self, texts):
        for text in texts:
            move = parse_move(text)
            if move is None or not self.make_move(*move):
                raise ValueError(f"无法恢复的走法记录: {text}")

    def run(self, game_id=None, resume_moves=None):
        """Run the battle. Returns the winner Player, or None if suspended."""
        if game_id is None:
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, time.time())
            self._log("start", f"新对局开始: {self.player1.name}(红) vs {self.player2.name}(黑)")
        else:
            self.game_id = game_id
            self._log("resume", "恢复对局")
        if resume_moves:
            try:
                self._replay(resume_moves)
            except ValueError as exc:
                print(str(exc))
                self.status = "suspended"
                return None
        self.cache = BattleCache(self.db_manager, self.game_id, flush_interval=5,
                                 next_move_number=len(self.moves) + 1)
        print("\n===== 中国象棋对战 =====")
        print(f"红方(大写): {self.player1.name}    黑方(小写): {self.player2.name}")
        try:
            outcome = self._game_loop()
        except (KeyboardInterrupt, EOFError):
            outcome = "suspended"
        self.cache.flush()
        if outcome == "suspended":
            self.status = "suspended"
            self._log("suspend", f"对局保存于第 {len(self.moves)} 手")
            return None
        self.winner = self._player_of(self.winner_side)
        self.status = "finished"
        self.db_manager.finish_game(self.game_id, self.winner.player_id, time.time(),
                                    len(self.moves), self.move_sequence())
        return self.winner

    def _game_loop(self):
        while True:
            if self.winner_side is not None:
                return "finished"
            side_name = "红方" if self.current_side == RED else "黑方"
            print()
            print(self.board.render())
            print(f"第 {len(self.moves) + 1} 手 | 轮到: {self._player_of(self.current_side).name}（{side_name}）")
            text = input("请输入走法(如 h2e2，行号从上到下0-9)，指令: t=提示 q=认输 x=保存退出: ").strip().lower()
            if text == "x":
                return "suspended"
            if text == "q":
                self.winner_side = self._other(self.current_side)
                self._log("forfeit", f"{self._player_of(self.current_side).name} 认输")
                print(f"{self._player_of(self.current_side).name} 认输。")
                continue
            if text == "t":
                print(self.suggest_tip())
                continue
            move = parse_move(text)
            if move is None:
                print("走法格式错误，请使用如 h2e2 的格式。")
                continue
            fr, fc, tr, tc = move
            piece = self.board.grid[fr][fc]
            if piece is None or side_of(piece) != self.current_side:
                print("该位置没有己方棋子。")
                continue
            if not self._is_valid_move(fr, fc, tr, tc):
                print("走法不合规（棋子走法、阻挡、将帅安全等规则不允许）。")
                continue
            self.make_move(fr, fc, tr, tc)
            self.cache.add_move(len(self.moves), self.moves[-1], time.time())
            if self.winner_side is not None:
                print(f"对局结束！{self._player_of(self.winner_side).name} 获胜！")
            elif self._in_check(self.current_side):
                print("将军！")
