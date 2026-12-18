"""Chinese Chess (Xiangqi) battle module."""
import re
import time

ROWS = 10
COLUMNS = 9
RED = "red"
BLACK = "black"
COLOR_NAMES = {RED: "红方", BLACK: "黑方"}
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
COLUMN_LETTERS = "abcdefghi"
FLUSH_INTERVAL = 5
TIP_MIN_MOVES = 40
MINIMAX_DEPTH = 2
MATE_SCORE = 100000
_MOVE_PATTERN = re.compile(r"\s*([a-iA-I])\s*(\d)\s*[-\s]?\s*([a-iA-I])\s*(\d)\s*")
_POSITION_PATTERN = re.compile(r"\s*([a-iA-I])\s*(\d)\s*")


def piece_color(piece):
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def in_palace(color, row, col):
    if not (3 <= col <= 5):
        return False
    return 7 <= row <= 9 if color == RED else 0 <= row <= 2


def crossed_river(color, row):
    return row <= 4 if color == RED else row >= 5


class XiangqiBoard:
    def __init__(self):
        self.rows = ROWS
        self.columns = COLUMNS
        self.grid = [[None] * COLUMNS for _ in range(ROWS)]
        self.setup_initial_layout()

    def setup_initial_layout(self):
        back_rank = "rheakaehr"
        for col, piece in enumerate(back_rank):
            self.grid[0][col] = piece
            self.grid[9][col] = piece.upper()
        for col in (1, 7):
            self.grid[2][col] = "c"
            self.grid[7][col] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLUMNS

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece; piece None clears the cell."""
        self.grid[row][col] = piece

    def find_king(self, color):
        target = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLUMNS):
                if self.grid[r][c] == target:
                    return r, c
        return None

    def render(self, style="standard"):
        sep = "  " if style == "expanded" else " "
        width = 1 if style == "compact" else 2

        def cell_text(piece):
            if style == "compact":
                return piece or "."
            return PIECE_NAMES[piece] if piece else "+ "

        header_letters = [letter if width == 1 else letter + " " for letter in COLUMN_LETTERS]
        lines = ["   " + sep.join(header_letters)]
        for r in range(ROWS):
            lines.append(f"{r:>2} " + sep.join(cell_text(self.grid[r][c]) for c in range(COLUMNS)))
            if r == 4:
                lines.append("   ~~~~~~~~~~  楚 河      汉 界  ~~~~~~~~~~")
        return "\n".join(lines)


class XiangqiGame:
    game_type = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1          # red
        self.player2 = player2          # black
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.current_turn = RED
        self.status = "ready"
        self.game_id = None
        self.start_time = None
        self.moves = []
        self.winner = None
        self.draw = False
        self.unsaved_count = 0
        self.last_message = ""

    # ----- helpers -----
    def _player_for_color(self, color):
        return self.player1 if color == RED else self.player2

    @staticmethod
    def _make_token(fr, fc, tr, tc):
        return f"{COLUMN_LETTERS[fc]}{fr}{COLUMN_LETTERS[tc]}{tr}"

    def _move_sequence(self):
        return " ".join(move["token"] for move in self.moves)

    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        match = _POSITION_PATTERN.fullmatch(text)
        if not match:
            return None
        return int(match.group(2)), COLUMN_LETTERS.index(match.group(1).lower())

    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = _MOVE_PATTERN.fullmatch(text)
        if not match:
            return None
        fc = COLUMN_LETTERS.index(match.group(1).lower())
        fr = int(match.group(2))
        tc = COLUMN_LETTERS.index(match.group(3).lower())
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def _pieces_between(self, fr, fc, tr, tc):
        grid = self.board.grid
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

    def _pattern_ok(self, piece, fr, fc, tr, tc):
        """Movement rule of the piece only (does not check own-piece capture or check)."""
        if not self.board.in_bounds(tr, tc) or (fr, fc) == (tr, tc):
            return False
        grid = self.board.grid
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()
        color = piece_color(piece)
        if kind == "K":
            return in_palace(color, tr, tc) and adr + adc == 1
        if kind == "A":
            return in_palace(color, tr, tc) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if (color == RED and tr < 5) or (color == BLACK and tr > 4):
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
            if dr != 0 and dc != 0:
                return False
            return self._pieces_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._pieces_between(fr, fc, tr, tc)
            if grid[tr][tc] is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if color == RED else 1
            if dr == forward and dc == 0:
                return True
            if dr == 0 and adc == 1:
                return crossed_river(color, fr)
            return False
        return False

    def _kings_face(self):
        red = self.board.find_king(RED)
        black = self.board.find_king(BLACK)
        if red is None or black is None or red[1] != black[1]:
            return False
        col = red[1]
        lo, hi = sorted((red[0], black[0]))
        return all(self.board.grid[r][col] is None for r in range(lo + 1, hi))

    def is_in_check(self, color):
        king = self.board.find_king(color)
        if king is None:
            return True
        if self._kings_face():
            return True
        kr, kc = king
        enemy = opposite(color)
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLUMNS):
                piece = grid[r][c]
                if piece is not None and piece_color(piece) == enemy and \
                        self._pattern_ok(piece, r, c, kr, kc):
                    return True
        return False

    def _leaves_king_in_danger(self, color, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        try:
            return self.is_in_check(color)
        finally:
            grid[fr][fc] = piece
            grid[tr][tc] = captured

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        piece = self.board.get_piece(from_row, from_col)
        if piece is None:
            return False
        target = self.board.get_piece(to_row, to_col)
        if target is not None and piece_color(target) == piece_color(piece):
            return False
        if not self._pattern_ok(piece, from_row, from_col, to_row, to_col):
            return False
        return not self._leaves_king_in_danger(piece_color(piece), from_row, from_col,
                                               to_row, to_col)

    def generate_legal_moves(self, color):
        moves = []
        for fr in range(ROWS):
            for fc in range(COLUMNS):
                piece = self.board.get_piece(fr, fc)
                if piece is None or piece_color(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLUMNS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def _pseudo_moves(self, color):
        """Movement-pattern moves ignoring check (used by the minimax tip search)."""
        moves = []
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLUMNS):
                piece = grid[fr][fc]
                if piece is None or piece_color(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLUMNS):
                        target = grid[tr][tc]
                        if target is not None and piece_color(target) == color:
                            continue
                        if self._pattern_ok(piece, fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def _apply_move(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        mover = piece_color(piece)
        grid[tr][tc] = piece
        grid[fr][fc] = None
        self.moves.append({"from": (fr, fc), "to": (tr, tc), "piece": piece,
                           "captured": captured, "color": mover,
                           "token": self._make_token(fr, fc, tr, tc),
                           "timestamp": time.time()})
        self.current_turn = opposite(mover)
        return captured

    def _check_game_end(self):
        """Side to move with no legal moves loses (stalemate/checkmate)."""
        if self.status != "in_progress":
            return
        if not self.generate_legal_moves(self.current_turn):
            self.winner = opposite(self.current_turn)
            self.status = "finished"
            self._finish()

    def _finish(self):
        if self.game_id is None:
            return
        winner_id = self._player_for_color(self.winner).player_id if self.winner else None
        self.db.finish_game(self.game_id, winner_id, time.time(), len(self.moves),
                            self._move_sequence())
        self.unsaved_count = 0

    def _maybe_flush(self):
        if self.unsaved_count >= FLUSH_INTERVAL:
            self.save_progress()

    def save_progress(self):
        if self.game_id is None or self.status != "in_progress":
            return
        self.db.update_game_progress(self.game_id, len(self.moves), self._move_sequence())
        self.unsaved_count = 0

    # ----- lifecycle -----
    def start(self):
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.game_type, self.player1.player_id, self.player2.player_id, self.start_time)
        self.status = "in_progress"

    def resume(self, game_id, move_tokens, start_time=None):
        self.game_id = game_id
        self.start_time = start_time
        self.status = "in_progress"
        for token in move_tokens:
            move = self._parse_move(token)
            if move is None or not self._is_valid_move(*move):
                break
            fr, fc, tr, tc = move
            if self.board.get_piece(fr, fc) is None or \
                    piece_color(self.board.get_piece(fr, fc)) != self.current_turn:
                break
            self._apply_move(fr, fc, tr, tc)
        self._check_game_end()

    def make_move(self, fr, fc, tr, tc):
        """Validate and play a move for the side to move. Returns (success, message)."""
        if self.status != "in_progress":
            return False, "对局已结束。"
        if not self.board.in_bounds(fr, fc) or not self.board.in_bounds(tr, tc):
            return False, "坐标超出棋盘范围。"
        piece = self.board.get_piece(fr, fc)
        if piece is None or piece_color(piece) != self.current_turn:
            return False, "请选择当前行棋方的棋子。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "走法不合法，请检查该棋子的走法规则及是否会导致己方被将军。"
        mover = self.current_turn
        captured = self._apply_move(fr, fc, tr, tc)
        self.unsaved_count += 1
        message = f"{COLOR_NAMES[mover]} 走子 {self.moves[-1]['token']}"
        if captured is not None and captured.upper() == "K":
            self.winner = mover
            self.status = "finished"
            self._finish()
            return True, message + "，吃掉对方主帅，获胜！"
        if self.is_in_check(self.current_turn):
            message += "，将军！"
        self._check_game_end()
        if self.status == "finished":
            self._finish()
            message += f"，对方无子可动（困毙），{COLOR_NAMES[mover]}获胜！"
        self._maybe_flush()
        return True, message

    def forfeit(self, color=None):
        if self.status != "in_progress":
            return False, "对局已结束。"
        color = color or self.current_turn
        self.winner = opposite(color)
        self.status = "finished"
        self._finish()
        return True, f"{COLOR_NAMES[color]}认输，{COLOR_NAMES[self.winner]}获胜。"

    # ----- minimax tips -----
    def evaluate(self, color):
        """Material-based evaluation from the perspective of `color`."""
        score = 0
        for r in range(ROWS):
            for c in range(COLUMNS):
                piece = self.board.get_piece(r, c)
                if piece is None:
                    continue
                owner = piece_color(piece)
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P" and crossed_river(owner, r):
                    value += 50
                score += value if owner == color else -value
        return score

    def _minimax(self, depth, to_move, root_color, alpha, beta):
        if depth == 0:
            return self.evaluate(root_color)
        moves = self._pseudo_moves(to_move)
        if not moves:
            return -MATE_SCORE if to_move == root_color else MATE_SCORE
        maximizing = to_move == root_color
        best = float("-inf") if maximizing else float("inf")
        grid = self.board.grid
        for fr, fc, tr, tc in moves:
            piece = grid[fr][fc]
            captured = grid[tr][tc]
            grid[tr][tc] = piece
            grid[fr][fc] = None
            try:
                if captured is not None and captured.upper() == "K":
                    score = MATE_SCORE if to_move == root_color else -MATE_SCORE
                else:
                    score = self._minimax(depth - 1, opposite(to_move), root_color, alpha, beta)
            finally:
                grid[fr][fc] = piece
                grid[tr][tc] = captured
            if maximizing:
                best = max(best, score)
                alpha = max(alpha, best)
            else:
                best = min(best, score)
                beta = min(beta, best)
            if beta <= alpha:
                break
        return best

    def suggest_move(self, depth=MINIMAX_DEPTH):
        """Minimax-based tip for the side to move. Returns ((fr, fc, tr, tc), score) or None."""
        color = self.current_turn
        best_move, best_score = None, float("-inf")
        grid = self.board.grid
        for fr, fc, tr, tc in self.generate_legal_moves(color):
            piece = grid[fr][fc]
            captured = grid[tr][tc]
            grid[tr][tc] = piece
            grid[fr][fc] = None
            try:
                if captured is not None and captured.upper() == "K":
                    score = MATE_SCORE
                else:
                    score = self._minimax(depth - 1, opposite(color), color,
                                          float("-inf"), float("inf"))
            finally:
                grid[fr][fc] = piece
                grid[tr][tc] = captured
            if score > best_score:
                best_move, best_score = (fr, fc, tr, tc), score
        if best_move is None:
            return None
        return best_move, best_score

    # ----- console interaction -----
    def _show_tip(self):
        if len(self.moves) < TIP_MIN_MOVES:
            print(f"提示功能仅在终局阶段开放（已走满 {TIP_MIN_MOVES} 步）。")
            return
        result = self.suggest_move()
        if result is None:
            print("暂无可用提示。")
            return
        (fr, fc, tr, tc), score = result
        print(f"提示（极小化极大搜索，深度 {MINIMAX_DEPTH}）：建议走 "
              f"{self._make_token(fr, fc, tr, tc)}，评估分 {score}")

    def result_text(self):
        if self.winner:
            return f"对局结束：{COLOR_NAMES[self.winner]}（{self._player_for_color(self.winner).name}）获胜！"
        return "对局已存档，可通过 Continue Battle 继续。"

    def play(self):
        """Interactive loop. Returns 'finished' or 'saved'."""
        style = self.config.board_display_style
        print(f"\n===== 中国象棋对局 #{self.game_id} =====")
        print(f"红方: {self.player1.name}    黑方: {self.player2.name}")
        try:
            while self.status == "in_progress":
                print(self.board.render(style))
                if self.last_message:
                    print(self.last_message)
                    self.last_message = ""
                color = self.current_turn
                raw = input(f"[{COLOR_NAMES[color]} {self._player_for_color(color).name}] "
                            "请走子(如 b7 b4)，h提示 f认输 q存档退出: ").strip()
                command = raw.lower()
                if command == "q":
                    self.save_progress()
                    print("对局已存档。")
                    return "saved"
                if command == "f":
                    _, message = self.forfeit()
                    print(message)
                    break
                if command == "h":
                    self._show_tip()
                    continue
                move = self._parse_move(raw)
                if move is None:
                    print("走法格式错误，请输入如 b7 b4 的格式（列 a-i，行 0-9）。")
                    continue
                ok, message = self.make_move(*move)
                if ok:
                    self.last_message = message
                else:
                    print(message)
        except (EOFError, KeyboardInterrupt):
            print()
            self.save_progress()
            return "saved"
        print(self.board.render(style))
        print(self.result_text())
        return "finished"
