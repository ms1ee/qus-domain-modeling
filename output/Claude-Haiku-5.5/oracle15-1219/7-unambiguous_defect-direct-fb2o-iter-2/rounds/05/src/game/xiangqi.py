"""Chinese Chess (Xiangqi) battle module."""

import logging
import re
import time

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
FILE_LETTERS = "abcdefghi"
PERSIST_INTERVAL = 5
TIP_MIN_MOVES = 10
SEARCH_DEPTH = 2
MATE_SCORE = 100000
SOLDIER_CROSSED_BONUS = 50
RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"}
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
ORTHOGONAL = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIAGONAL = ((1, 1), (1, -1), (-1, 1), (-1, -1))
ELEPHANT_MOVES = ((2, 2), (2, -2), (-2, 2), (-2, -2))
# (row delta, col delta, leg row delta, leg col delta)
HORSE_MOVES = (
    (-2, -1, -1, 0), (-2, 1, -1, 0), (2, -1, 1, 0), (2, 1, 1, 0),
    (-1, -2, 0, -1), (1, -2, 0, -1), (-1, 2, 0, 1), (1, 2, 0, 1),
)
_MOVE_RE = re.compile(r"^([a-iA-I])(\d)([a-iA-I])(\d)$")
HELP_TEXT = (
    "命令 / Commands: 走法如 b2e2(列a-i 行0-9, 从->到) | T 提示 | "
    "F 认输 | Q 暂停并保存 | H 帮助"
)
logger = logging.getLogger("xiangqi")


def piece_color(piece):
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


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


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's."""

    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial_position()

    def setup_initial_position(self):
        back_rank = "RHEAKAEHR"
        for col, kind in enumerate(back_rank):
            self.grid[0][col] = kind.lower()
            self.grid[9][col] = kind
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece code (uppercase Red, lowercase Black); None clears the cell."""
        if not self.in_bounds(row, col):
            raise ValueError("position outside the board")
        if piece is None:
            self.grid[row][col] = None
            return
        if len(piece) != 1 or piece.upper() not in RED_NAMES:
            raise ValueError(f"unknown piece code: {piece!r}")
        self.grid[row][col] = piece

    def find_king(self, color):
        target = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return (r, c)
        return None

    def copy(self):
        board = XiangqiBoard(setup=False)
        board.grid = [row[:] for row in self.grid]
        return board

    def render(self, style="standard"):
        gap = {"compact": "", "expanded": "   "}.get(style, " ")
        lines = ["  " + gap.join(FILE_LETTERS)]
        for r in range(ROWS):
            cells = gap.join(self._cell_text(self.grid[r][c]) for c in range(COLS))
            lines.append(f"{r} {cells}")
            if r == 4:
                lines.append("  楚 河" + " " * 12 + "汉 界")
        return "\n".join(lines)

    @staticmethod
    def _cell_text(piece):
        if piece is None:
            return "·"
        names = RED_NAMES if piece.isupper() else BLACK_NAMES
        return names[piece.upper()]


class XiangqiGame:
    """Two-player Xiangqi match with full movement rules and a minimax tip engine."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1          # Red, moves first
        self.player2 = player2          # Black
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.turn = RED
        self.moves = []                 # list of (from_row, from_col, to_row, to_col)
        self.game_id = None
        self.start_time = None
        self.winner = None
        self.finished = False
        self.operation_log = []

    # ----- helpers -----
    def _player_for(self, color):
        return self.player1 if color == RED else self.player2

    @staticmethod
    def _other(color):
        return opposite(color)

    @staticmethod
    def _move_text(fr, fc, tr, tc):
        return f"{FILE_LETTERS[fc]}{fr}{FILE_LETTERS[tc]}{tr}"

    def move_sequence_text(self):
        return " ".join(self._move_text(*move) for move in self.moves)

    @staticmethod
    def _parse_move(text):
        if not isinstance(text, str):
            return None
        match = _MOVE_RE.match(text.strip())
        if not match:
            return None
        fc = FILE_LETTERS.index(match.group(1).lower())
        fr = int(match.group(2))
        tc = FILE_LETTERS.index(match.group(3).lower())
        tr = int(match.group(4))
        return (fr, fc, tr, tc)

    def _record_operation(self, text):
        self.operation_log.append(f"{time.strftime('%H:%M:%S')} {text}")
        logger.info("game=%s %s", self.game_id, text)

    def _ensure_record(self):
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time
            )

    def persist(self):
        if self.game_id is None or self.finished:
            return
        self.db.save_progress(self.game_id, self.move_sequence_text(), len(self.moves))

    def _finish(self, winner_player):
        self.finished = True
        self.winner = winner_player
        self._ensure_record()
        self.db.finish_game(self.game_id, winner_player.player_id, int(time.time()),
                            len(self.moves), self.move_sequence_text())

    def render_board(self):
        style = self.config.get_board_style() if self.config is not None else "standard"
        return self.board.render(style)

    # ----- movement rules -----
    def _targets(self, board, row, col):
        """Pseudo-legal destinations of the piece at (row, col) on `board`."""
        piece = board.grid[row][col]
        if piece is None:
            return []
        color = piece_color(piece)
        kind = piece.upper()
        grid = board.grid
        result = []

        def landable(r, c):
            if not board.in_bounds(r, c):
                return False
            target = grid[r][c]
            return target is None or piece_color(target) != color

        if kind == "K":
            for dr, dc in ORTHOGONAL:
                r, c = row + dr, col + dc
                if in_palace(color, r, c) and landable(r, c):
                    result.append((r, c))
        elif kind == "A":
            for dr, dc in DIAGONAL:
                r, c = row + dr, col + dc
                if in_palace(color, r, c) and landable(r, c):
                    result.append((r, c))
        elif kind == "E":
            for dr, dc in ELEPHANT_MOVES:
                r, c = row + dr, col + dc
                eye_r, eye_c = row + dr // 2, col + dc // 2
                if (board.in_bounds(r, c) and on_own_side(color, r)
                        and grid[eye_r][eye_c] is None and landable(r, c)):
                    result.append((r, c))
        elif kind == "H":
            for dr, dc, lr, lc in HORSE_MOVES:
                r, c = row + dr, col + dc
                if board.in_bounds(r, c) and grid[row + lr][col + lc] is None and landable(r, c):
                    result.append((r, c))
        elif kind == "R":
            for dr, dc in ORTHOGONAL:
                r, c = row + dr, col + dc
                while board.in_bounds(r, c):
                    target = grid[r][c]
                    if target is None:
                        result.append((r, c))
                    else:
                        if piece_color(target) != color:
                            result.append((r, c))
                        break
                    r, c = r + dr, c + dc
        elif kind == "C":
            for dr, dc in ORTHOGONAL:
                r, c = row + dr, col + dc
                screen = False
                while board.in_bounds(r, c):
                    target = grid[r][c]
                    if not screen:
                        if target is None:
                            result.append((r, c))
                        else:
                            screen = True
                    elif target is not None:
                        if piece_color(target) != color:
                            result.append((r, c))
                        break
                    r, c = r + dr, c + dc
        elif kind == "P":
            forward = -1 if color == RED else 1
            candidates = [(row + forward, col)]
            if crossed_river(color, row):
                candidates += [(row, col - 1), (row, col + 1)]
            for r, c in candidates:
                if landable(r, c):
                    result.append((r, c))
        return result

    def _kings_face(self, board):
        red_king = board.find_king(RED)
        black_king = board.find_king(BLACK)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        col = red_king[1]
        low, high = sorted((red_king[0], black_king[0]))
        for r in range(low + 1, high):
            if board.grid[r][col] is not None:
                return False
        return True

    def _in_check(self, board, color):
        king = board.find_king(color)
        if king is None or self._kings_face(board):
            return True
        attacker = opposite(color)
        for r in range(ROWS):
            for c in range(COLS):
                piece = board.grid[r][c]
                if piece is not None and piece_color(piece) == attacker:
                    if king in self._targets(board, r, c):
                        return True
        return False

    @staticmethod
    def _apply_on(board, fr, fc, tr, tc):
        board.grid[tr][tc] = board.grid[fr][fc]
        board.grid[fr][fc] = None

    def _is_move_legal(self, board, fr, fc, tr, tc):
        color = piece_color(board.grid[fr][fc])
        trial = board.copy()
        self._apply_on(trial, fr, fc, tr, tc)
        return not self._in_check(trial, color)

    def _legal_moves(self, board, color):
        moves = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = board.grid[r][c]
                if piece is None or piece_color(piece) != color:
                    continue
                for tr, tc in self._targets(board, r, c):
                    if self._is_move_legal(board, r, c, tr, tc):
                        moves.append((r, c, tr, tc))
        return moves

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        if not self.board.in_bounds(from_row, from_col) or not self.board.in_bounds(to_row, to_col):
            return False
        if self.board.get_piece(from_row, from_col) is None:
            return False
        if (to_row, to_col) not in self._targets(self.board, from_row, from_col):
            return False
        return self._is_move_legal(self.board, from_row, from_col, to_row, to_col)

    # ----- evaluation and minimax (tips only) -----
    def evaluate(self, board, perspective):
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = board.grid[r][c]
                if piece is None:
                    continue
                color = piece_color(piece)
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P" and crossed_river(color, r):
                    value += SOLDIER_CROSSED_BONUS
                score += value if color == perspective else -value
        return score

    def _minimax(self, board, color, depth, alpha, beta, root):
        if depth <= 0:
            return self.evaluate(board, root)
        moves = self._legal_moves(board, color)
        if not moves:
            return -MATE_SCORE if color == root else MATE_SCORE
        if color == root:
            value = float("-inf")
            for fr, fc, tr, tc in moves:
                child = board.copy()
                self._apply_on(child, fr, fc, tr, tc)
                value = max(value, self._minimax(child, opposite(color), depth - 1, alpha, beta, root))
                alpha = max(alpha, value)
                if alpha >= beta:
                    break
            return value
        value = float("inf")
        for fr, fc, tr, tc in moves:
            child = board.copy()
            self._apply_on(child, fr, fc, tr, tc)
            value = min(value, self._minimax(child, opposite(color), depth - 1, alpha, beta, root))
            beta = min(beta, value)
            if alpha >= beta:
                break
        return value

    def suggest_move(self, depth=SEARCH_DEPTH):
        color = self.turn
        best_move = None
        best_score = float("-inf")
        for fr, fc, tr, tc in self._legal_moves(self.board, color):
            child = self.board.copy()
            self._apply_on(child, fr, fc, tr, tc)
            score = self._minimax(child, opposite(color), depth - 1,
                                  float("-inf"), float("inf"), color)
            if score > best_score:
                best_score = score
                best_move = (fr, fc, tr, tc)
        return best_move

    def tip(self):
        if len(self.moves) < TIP_MIN_MOVES:
            return f"提示将在对局进行至 {TIP_MIN_MOVES} 步后开放（当前 {len(self.moves)} 步）。"
        move = self.suggest_move()
        if move is None:
            return "当前没有可用走法。"
        return f"提示（极小极大搜索，深度{SEARCH_DEPTH}）：建议走法 {self._move_text(*move)}"

    # ----- state changes -----
    def _advance(self, fr, fc, tr, tc):
        mover = piece_color(self.board.grid[fr][fc])
        self._apply_on(self.board, fr, fc, tr, tc)
        self.moves.append((fr, fc, tr, tc))
        self.turn = opposite(mover)
        self._record_operation(f"{self._player_for(mover).name} {self._move_text(fr, fc, tr, tc)}")

    def play_move(self, from_row, from_col, to_row, to_col):
        if self.finished or not self.board.in_bounds(from_row, from_col):
            return False
        piece = self.board.get_piece(from_row, from_col)
        if piece is None or piece_color(piece) != self.turn:
            return False
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        self._ensure_record()
        mover = self.turn
        self._advance(from_row, from_col, to_row, to_col)
        opponent = self.turn
        if not self._legal_moves(self.board, opponent):
            if self._in_check(self.board, opponent):
                self._record_operation("将死 checkmate")
            else:
                self._record_operation("困毙 stalemate: no legal move, side loses")
            self._finish(self._player_for(mover))
        elif not self.finished and len(self.moves) % PERSIST_INTERVAL == 0:
            self.persist()
        return True

    def forfeit(self, color=None):
        if self.finished:
            return False
        loser = color or self.turn
        self._record_operation(f"{self._player_for(loser).name} forfeits")
        self._finish(self._player_for(opposite(loser)))
        return True

    def resume(self, game_id):
        record = self.db.get_game(game_id)
        if record is None or record["status"] != "ongoing":
            raise ValueError("该对局不存在或已结束")
        if record["game_type"] != "xiangqi":
            raise ValueError("对局类型不匹配")
        self.game_id = record["game_id"]
        self.start_time = record["start_time"]
        for token in (record["move_sequence"] or "").split():
            move = self._parse_move(token)
            if move is None or not self._is_valid_move(*move):
                raise ValueError(f"存档走法无效: {token}")
            self._advance(*move)
        return self

    # ----- interaction -----
    def _show_board(self):
        print(self.render_board())
        side = "红方" if self.turn == RED else "黑方"
        print(f"轮到: {self._player_for(self.turn).name} ({side})")

    def _result_text(self):
        return f"对局结束，胜者：{self.winner.name}"

    def _handle_input(self, raw):
        upper = raw.upper()
        if upper in ("Q", "QUIT"):
            return "quit"
        if upper in ("F", "FORFEIT", "RESIGN"):
            answer = input("确认认输? (y/n): ").strip().lower()
            if answer == "y":
                self.forfeit()
            return None
        if upper in ("T", "TIP"):
            print(self.tip())
            return None
        if upper in ("H", "HELP"):
            print(HELP_TEXT)
            return None
        move = self._parse_move(raw)
        if move is None:
            print("走法格式错误，请输入如 b2e2 的走法（列 a-i，行 0-9）。")
            return None
        if not self.play_move(*move):
            print("非法走法或不是您的回合，请重新输入。")
            return None
        if not self.finished and self._in_check(self.board, self.turn):
            print("将军！")
        return None

    def run(self):
        """Interactive game loop. Returns the winning Player, or None."""
        self._ensure_record()
        print("\n===== 中国象棋 Chinese Chess =====")
        print(f"红方: {self.player1.name}    黑方: {self.player2.name}")
        print(HELP_TEXT)
        try:
            while not self.finished:
                self._show_board()
                raw = input("请输入走法: ").strip()
                if self._handle_input(raw) == "quit":
                    print("对局已暂停并保存，可通过'继续对局'恢复。")
                    break
        finally:
            if not self.finished:
                self.persist()
        if self.finished:
            self._show_board()
            print(self._result_text())
        return self.winner
