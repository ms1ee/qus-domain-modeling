"""Chinese Chess (Xiangqi) battle module on a 9x10 board."""
import re
import time

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COLUMN_LETTERS = "abcdefghi"
RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"}
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
MOVE_PATTERN = re.compile(r"^\s*([a-iA-I])(\d)\s*[-\s]?\s*([a-iA-I])(\d)\s*$")
MINIMAX_DEPTH = 2
TIP_PIECE_LIMIT = 12   # tips are only offered in the endgame phase (<= 12 pieces on board)
SAVE_INTERVAL = 5
MATE_SCORE = 100000
INF = float("inf")
HELP_TEXT = ("命令: 走法如 b2e2（列a-i，行0-9，行号从上到下）| tip/提示 | "
             "forfeit/认输 | save/保存退出 | help/帮助")


def is_red(piece):
    return piece is not None and piece.isupper()


def is_black(piece):
    return piece is not None and piece.islower()


def same_side(a, b):
    return a is not None and b is not None and a.isupper() == b.isupper()


def piece_name(piece):
    if piece is None:
        return "+"
    if is_red(piece):
        return RED_NAMES[piece.upper()]
    return BLACK_NAMES[piece.upper()]


def _sign(value):
    return (value > 0) - (value < 0)


class XiangqiBoard:
    """grid[row][col]: row 0 is Black's back rank, row 9 is Red's back rank.

    Uppercase codes are Red, lowercase are Black; None is an empty cell.
    """

    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        back = "RHEAKAEHR"
        for c, code in enumerate(back):
            self.grid[0][c] = code.lower()
            self.grid[9][c] = code
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for c in (0, 2, 4, 6, 8):
            self.grid[3][c] = "p"
            self.grid[6][c] = "P"

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        if 0 <= row < ROWS and 0 <= col < COLS:
            return self.grid[row][col]
        return None

    def find_king(self, red):
        target = "K" if red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return r, c
        return None

    def piece_count(self):
        return sum(1 for row in self.grid for cell in row if cell is not None)

    def render(self, style="standard"):
        sep = {"compact": "", "standard": " ", "expanded": "  "}.get(style, " ")
        lines = ["   " + sep.join(COLUMN_LETTERS)]
        for r in range(ROWS):
            cells = [piece_name(self.grid[r][c]) for c in range(COLS)]
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("   ~~~~~ 楚 河 ~~~~~ 漢 界 ~~~~~")
            if style == "expanded" and r < ROWS - 1:
                lines.append("")
        return "\n".join(lines)


class XiangqiGame:
    """A Xiangqi battle. Player1 plays Red and moves first; player2 plays Black."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.current_color = RED
        self.move_history = []  # (fr, fc, tr, tc, piece, captured)
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.finished = False
        self.winner = None
        self.result_reason = None
        self.operation_log = []

    # ----- helpers -----
    @property
    def current_player(self):
        return self._player_by_color(self.current_color)

    def _player_by_color(self, color):
        return self.player1 if color == RED else self.player2

    def _opponent_color(self, color):
        return BLACK if color == RED else RED

    def _board_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def _log(self, text):
        ts = int(time.time())
        self.operation_log.append(f"{ts} {text}")
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, text, ts)

    def _ensure_record(self):
        """Create the battle record in the database if it does not exist yet."""
        if self.game_id is None and self.db_manager is not None:
            self.start_time = int(time.time())
            self.game_id = self.db_manager.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time)
            self._log("对局开始")

    @staticmethod
    def _in_bounds(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    @staticmethod
    def _in_palace(row, col, red):
        if not (3 <= col <= 5):
            return False
        return (7 <= row <= 9) if red else (0 <= row <= 2)

    @staticmethod
    def _on_own_side(row, red):
        return row >= 5 if red else row <= 4

    @staticmethod
    def _crossed_river(row, red):
        return row <= 4 if red else row >= 5

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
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

    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.match(text)
        if not match:
            return None
        fc = COLUMN_LETTERS.index(match.group(1).lower())
        fr = int(match.group(2))
        tc = COLUMN_LETTERS.index(match.group(3).lower())
        tr = int(match.group(4))
        if not (self._in_bounds(fr, fc) and self._in_bounds(tr, tc)):
            return None
        return fr, fc, tr, tc

    @staticmethod
    def _token(fr, fc, tr, tc):
        return f"{COLUMN_LETTERS[fc]}{fr}{COLUMN_LETTERS[tc]}{tr}"

    # ----- rule engine -----
    def _is_pseudo_valid(self, fr, fc, tr, tc):
        """Piece movement geometry and blocking rules, ignoring check."""
        grid = self.board.grid
        if not (self._in_bounds(fr, fc) and self._in_bounds(tr, tc)):
            return False
        if fr == tr and fc == tc:
            return False
        piece = grid[fr][fc]
        if piece is None:
            return False
        target = grid[tr][tc]
        if same_side(piece, target):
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
            if not self._on_own_side(tr, red):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
                return False
            leg_r = fr + (_sign(dr) if adr == 2 else 0)
            leg_c = fc + (_sign(dc) if adc == 2 else 0)
            return grid[leg_r][leg_c] is None
        if kind == "R":
            if dr != 0 and dc != 0:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(fr, fc, tr, tc)
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if red else 1
            if dr == forward and dc == 0:
                return True
            if dr == 0 and adc == 1 and self._crossed_river(fr, red):
                return True
            return False
        return False

    def _kings_face(self):
        red_king = self.board.find_king(True)
        black_king = self.board.find_king(False)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        col = red_king[1]
        low, high = sorted((red_king[0], black_king[0]))
        for r in range(low + 1, high):
            if self.board.grid[r][col] is not None:
                return False
        return True

    def is_in_check(self, color):
        """True if the general of `color` is attacked (or the generals face each other)."""
        red = color == RED
        king = self.board.find_king(red)
        if king is None:
            return True
        if self._kings_face():
            return True
        kr, kc = king
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and is_red(piece) != red:
                    if self._is_pseudo_valid(r, c, kr, kc):
                        return True
        return False

    def _push(self, move):
        fr, fc, tr, tc = move
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        return (fr, fc, tr, tc, piece, captured)

    def _pop(self, record):
        fr, fc, tr, tc, piece, captured = record
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality: piece rules, blocking, palace/river rules, and no self-check or facing generals."""
        if not self._is_pseudo_valid(from_row, from_col, to_row, to_col):
            return False
        piece = self.board.grid[from_row][from_col]
        color = RED if is_red(piece) else BLACK
        record = self._push((from_row, from_col, to_row, to_col))
        try:
            legal = not self.is_in_check(color)
        finally:
            self._pop(record)
        return legal

    def legal_moves(self, color):
        moves = []
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or (is_red(piece) != (color == RED)):
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(r, c, tr, tc):
                            moves.append((r, c, tr, tc))
        return moves

    def has_legal_moves(self, color):
        return bool(self.legal_moves(color))

    def make_move(self, fr, fc, tr, tc):
        """Apply a move to the game (records history and switches the turn)."""
        record = self._push((fr, fc, tr, tc))
        self.move_history.append(record)
        self.current_color = self._opponent_color(self.current_color)
        return record[5]

    # ----- evaluation and minimax (tips only) -----
    def evaluate(self):
        """Material and simple positional score from Red's point of view."""
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is None:
                    continue
                value = PIECE_VALUES[piece.upper()]
                if piece.upper() == "P" and self._crossed_river(r, is_red(piece)):
                    value += 50
                score += value if is_red(piece) else -value
        return score

    def _minimax(self, depth, color, alpha, beta):
        if depth == 0:
            return self.evaluate()
        moves = self.legal_moves(color)
        if not moves:
            return -MATE_SCORE if color == RED else MATE_SCORE
        next_color = self._opponent_color(color)
        if color == RED:
            best = -INF
            for move in moves:
                record = self._push(move)
                score = self._minimax(depth - 1, next_color, alpha, beta)
                self._pop(record)
                best = max(best, score)
                alpha = max(alpha, best)
                if beta <= alpha:
                    break
            return best
        best = INF
        for move in moves:
            record = self._push(move)
            score = self._minimax(depth - 1, next_color, alpha, beta)
            self._pop(record)
            best = min(best, score)
            beta = min(beta, best)
            if beta <= alpha:
                break
        return best

    def best_move(self, depth=MINIMAX_DEPTH):
        """Return ((fr, fc, tr, tc), score) for the side to move, or None."""
        color = self.current_color
        moves = self.legal_moves(color)
        if not moves:
            return None
        next_color = self._opponent_color(color)
        best = None
        best_score = -INF if color == RED else INF
        for move in moves:
            record = self._push(move)
            score = self._minimax(depth - 1, next_color, -INF, INF)
            self._pop(record)
            if (color == RED and score > best_score) or (color == BLACK and score < best_score):
                best_score = score
                best = move
        return best, best_score

    def tip_available(self):
        return self.board.piece_count() <= TIP_PIECE_LIMIT

    # ----- lifecycle -----
    def _player_color_check(self, piece):
        return (is_red(piece) and self.current_color == RED) or \
               (is_black(piece) and self.current_color == BLACK)

    def _finish(self, winner, reason):
        self._ensure_record()
        self.finished = True
        self.winner = winner
        self.result_reason = reason
        self.end_time = int(time.time())
        if self.db_manager is not None and self.game_id is not None:
            winner_id = winner.player_id if winner is not None else None
            self.db_manager.finish_game(self.game_id, winner_id, self.end_time,
                                        len(self.move_history), self._move_sequence(),
                                        result_reason=reason)
        if winner is None:
            print(f"对局结束：{reason}。")
        else:
            print(f"对局结束：{winner.name} 获胜（{reason}）。")

    def _move_sequence(self):
        return " ".join(self._token(fr, fc, tr, tc) for fr, fc, tr, tc, _, _ in self.move_history)

    def save_progress(self):
        if self.db_manager is None or self.game_id is None or self.finished:
            return
        self.db_manager.save_progress(self.game_id, len(self.move_history), self._move_sequence())

    def suspend(self):
        self._ensure_record()
        self.save_progress()

    def forfeit(self):
        loser = self.current_player
        winner = self._player_by_color(self._opponent_color(self.current_color))
        self._log(f"{loser.name} 认输")
        self._finish(winner, "认输")

    def start(self):
        self._ensure_record()
        self.play()

    def replay(self, moves):
        """Replay stored move tokens (e.g. 'b2e2') without prompting."""
        if isinstance(moves, str):
            moves = moves.split()
        for token in moves:
            parsed = self._parse_move(token)
            if parsed is None or not self._is_valid_move(*parsed):
                raise ValueError(f"无效的历史走法: {token}")
            mover = self.current_color
            self.make_move(*parsed)
            if not self.has_legal_moves(self.current_color):
                self._finish(self._player_by_color(mover), "对方无子可动（困毙）")
                return

    def play(self):
        self._ensure_record()
        try:
            while not self.finished:
                self._show_board()
                player = self.current_player
                side = "红方" if self.current_color == RED else "黑方"
                text = input(f"[{side}] {player.name} 请输入走法(如 b2e2)，或输入 help 查看命令: ").strip()
                lowered = text.lower()
                if lowered in ("help", "帮助"):
                    print(HELP_TEXT)
                elif lowered in ("tip", "提示"):
                    self._show_tip()
                elif lowered in ("forfeit", "认输"):
                    self.forfeit()
                elif lowered in ("save", "保存退出"):
                    self.suspend()
                    print("对局已保存，可在“继续对局”中恢复。")
                    return
                else:
                    self._handle_move_text(text)
        except (EOFError, KeyboardInterrupt):
            print("\n对局已中断，进度已保存。")
            self.suspend()

    def _show_tip(self):
        if not self.tip_available():
            print(f"提示功能仅在残局阶段开放（棋盘棋子数不超过 {TIP_PIECE_LIMIT} 枚）。")
            return
        result = self.best_move()
        if result is None:
            print("当前无合法走法。")
            return
        move, score = result
        print(f"建议走法: {self._token(*move)}（局面评估 {score:+.0f}，红方视角）")

    def _handle_move_text(self, text):
        parsed = self._parse_move(text)
        if parsed is None:
            print("走法格式错误，请输入如 b2e2 的格式（列 a-i，行 0-9）。")
            return
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            print("起点没有棋子。")
            return
        if not self._player_color_check(piece):
            print("这不是你的棋子。")
            return
        if not self._is_valid_move(fr, fc, tr, tc):
            print("该走法不符合规则（或会导致己方被将军 / 将帅照面）。")
            return
        self._ensure_record()
        mover_color = self.current_color
        mover = self.current_player
        self._log(f"{mover.name} 走棋 {self._token(fr, fc, tr, tc)}")
        captured = self.make_move(fr, fc, tr, tc)
        if captured is not None:
            self._log(f"吃掉 {piece_name(captured)}")
        if self.is_in_check(self.current_color):
            print("将军！")
        if not self.has_legal_moves(self.current_color):
            self._finish(self._player_by_color(mover_color), "对方无子可动（困毙）")
            return
        if len(self.move_history) % SAVE_INTERVAL == 0:
            self.save_progress()

    def _show_board(self):
        print(self.board.render(self._board_style()))
        side = "红方先行" if len(self.move_history) == 0 else f"第 {len(self.move_history) + 1} 手"
        print(side)
