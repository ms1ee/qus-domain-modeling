"""Chinese chess (Xiangqi) battle module."""

import re
import time

RED = "R"
BLACK = "B"
ROWS = 10
COLS = 9
CACHE_INTERVAL = 5
TIP_MIN_MOVES = 10
MATE_SCORE = 100000
COL_LETTERS = "abcdefghi"
SPACING = {"compact": " ", "standard": "  ", "expanded": "   "}
COLOR_NAMES = {RED: "红方", BLACK: "黑方"}
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
_MOVE_RE = re.compile(r"\s*([a-iA-I])\s*([0-9])\s*[-\s]?\s*([a-iA-I])\s*([0-9])\s*")


def piece_color(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def other_color(color):
    return BLACK if color == RED else RED


def format_square(row, col):
    return f"{COL_LETTERS[col]}{row}"


def parse_move(text):
    """Parses 'b2 e2', 'b2-e2' or 'b2e2' into (from_row, from_col, to_row, to_col) or None."""
    if not isinstance(text, str):
        return None
    match = _MOVE_RE.fullmatch(text)
    if not match:
        return None
    fc = COL_LETTERS.index(match.group(1).lower())
    fr = int(match.group(2))
    tc = COL_LETTERS.index(match.group(3).lower())
    tr = int(match.group(4))
    return fr, fc, tr, tc


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank."""

    def __init__(self, empty=False):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if not empty:
            self.setup_initial()

    def copy(self):
        board = XiangqiBoard(empty=True)
        board.grid = [row[:] for row in self.grid]
        return board

    def setup_initial(self):
        back_rank = ["r", "h", "e", "a", "k", "a", "e", "h", "r"]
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
        return 0 <= row < ROWS and 0 <= col < COLS

    def get_piece(self, row, col):
        return self.grid[row][col] if self.in_bounds(row, col) else None

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError("coordinate out of bounds")
        if piece is not None and (not isinstance(piece, str) or piece.upper() not in PIECE_VALUES):
            raise ValueError(f"unknown piece code: {piece}")
        self.grid[row][col] = piece

    def find_king(self, color):
        king = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == king:
                    return r, c
        return None

    def _count_between(self, fr, fc, tr, tc):
        count = 0
        if fr == tr:
            for c in range(min(fc, tc) + 1, max(fc, tc)):
                if self.grid[fr][c] is not None:
                    count += 1
        elif fc == tc:
            for r in range(min(fr, tr) + 1, max(fr, tr)):
                if self.grid[r][fc] is not None:
                    count += 1
        return count

    def can_move(self, fr, fc, tr, tc):
        """Geometric rules of each piece (does not test whether own king is left in check)."""
        if not (self.in_bounds(fr, fc) and self.in_bounds(tr, tc)):
            return False
        if (fr, fc) == (tr, tc):
            return False
        piece = self.grid[fr][fc]
        if piece is None:
            return False
        target = self.grid[tr][tc]
        color = piece_color(piece)
        if target is not None and piece_color(target) == color:
            return False
        kind = piece.upper()
        dr = tr - fr
        dc = tc - fc
        adr = abs(dr)
        adc = abs(dc)

        if kind == "K":
            in_palace = 3 <= tc <= 5 and (tr <= 2 if color == BLACK else tr >= 7)
            return in_palace and adr + adc == 1

        if kind == "A":
            in_palace = 3 <= tc <= 5 and (tr <= 2 if color == BLACK else tr >= 7)
            return in_palace and adr == 1 and adc == 1

        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if (color == RED and tr < 5) or (color == BLACK and tr > 4):
                return False
            return self.grid[fr + dr // 2][fc + dc // 2] is None

        if kind == "H":
            if (adr, adc) == (2, 1):
                leg = (fr + dr // 2, fc)
            elif (adr, adc) == (1, 2):
                leg = (fr, fc + dc // 2)
            else:
                return False
            return self.grid[leg[0]][leg[1]] is None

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
            if adr + adc != 1:
                return False
            forward = -1 if color == RED else 1
            if dr == forward and dc == 0:
                return True
            crossed = fr <= 4 if color == RED else fr >= 5
            return dr == 0 and adc == 1 and crossed

        return False

    def kings_face(self):
        red_king = self.find_king(RED)
        black_king = self.find_king(BLACK)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self._count_between(red_king[0], red_king[1], black_king[0], black_king[1]) == 0

    def is_in_check(self, color):
        king = self.find_king(color)
        if king is None:
            return False
        kr, kc = king
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is not None and piece_color(piece) != color:
                    if self.can_move(r, c, kr, kc):
                        return True
        return False

    def is_legal(self, fr, fc, tr, tc):
        """Full legality: geometry plus no self-check and no facing kings afterwards."""
        if not self.can_move(fr, fc, tr, tc):
            return False
        moving = self.grid[fr][fc]
        color = piece_color(moving)
        captured = self.grid[tr][tc]
        self.grid[tr][tc] = moving
        self.grid[fr][fc] = None
        try:
            legal = not (self.is_in_check(color) or self.kings_face())
        finally:
            self.grid[fr][fc] = moving
            self.grid[tr][tc] = captured
        return legal

    def legal_moves(self, color):
        moves = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None or piece_color(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self.is_legal(r, c, tr, tc):
                            moves.append((r, c, tr, tc))
        return moves

    def make_move(self, fr, fc, tr, tc):
        moved = self.grid[fr][fc]
        captured = self.grid[tr][tc]
        self.grid[tr][tc] = moved
        self.grid[fr][fc] = None
        return moved, captured

    def undo_move(self, fr, fc, tr, tc, moved, captured):
        self.grid[fr][fc] = moved
        self.grid[tr][tc] = captured

    def evaluate(self):
        """Material score from Red's perspective (positive favours Red)."""
        score = 0
        for row in self.grid:
            for piece in row:
                if piece is None:
                    continue
                value = PIECE_VALUES[piece.upper()]
                score += value if piece_color(piece) == RED else -value
        return score

    def render(self, style="standard"):
        sep = SPACING.get(style, SPACING["standard"])
        lines = ["   " + sep.join(COL_LETTERS)]
        for r in range(ROWS):
            cells = [PIECE_NAMES[p] if p is not None else "+" for p in self.grid[r]]
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("   " + "-" * 6 + " 楚 河 " + "-" * 6 + " 汉 界 " + "-" * 6)
        return "\n".join(lines)


class XiangqiGame:
    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1  # Red, moves first
        self.player2 = player2  # Black
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.current_side = RED
        self.moves = []  # tokens such as 'b2e2'
        self.game_id = None
        self.start_time = None
        self.winner = None
        self.finished = False
        self.operation_log = []

    # ----- helpers --------------------------------------------------------
    def _player_of(self, color):
        return self.player1 if color == RED else self.player2

    def current_player(self):
        return self._player_of(self.current_side)

    def move_sequence_text(self):
        return " ".join(self.moves)

    def _log(self, message):
        self.operation_log.append(f"{time.strftime('%H:%M:%S')} {message}")

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return self.board.is_legal(from_row, from_col, to_row, to_col)

    # ----- move application -----------------------------------------------
    def _apply_move(self, fr, fc, tr, tc, persist=True):
        side = self.current_side
        moved, captured = self.board.make_move(fr, fc, tr, tc)
        token = format_square(fr, fc) + format_square(tr, tc)
        self.moves.append(token)
        self._log(f"第{len(self.moves)}步 {COLOR_NAMES[side]} {token}")
        self.current_side = other_color(side)
        if captured is not None and captured.upper() == "K":
            self.winner = self._player_of(side)
            self.finished = True
            self._log("吃掉对方将帅")
        elif not self.board.legal_moves(self.current_side):
            # No legal move: the side to move loses (stalemate counts as a loss).
            self.winner = self._player_of(side)
            self.finished = True
            if self.board.is_in_check(self.current_side):
                self._log("将死")
            else:
                self._log("困毙：对方无子可动")
        if persist and not self.finished and len(self.moves) % CACHE_INTERVAL == 0:
            self._save_progress()

    def _try_move(self, text):
        parsed = parse_move(text)
        if parsed is None:
            print("走法格式错误，请输入如 b2 e2 或 b2-e2。")
            return False
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            print("起点没有棋子。")
            return False
        if piece_color(piece) != self.current_side:
            print("这不是你的棋子。")
            return False
        if not self._is_valid_move(fr, fc, tr, tc):
            print("走法不合法（违反走子规则，或导致己方被将军 / 双方王见面）。")
            return False
        self._apply_move(fr, fc, tr, tc)
        return True

    def restore_from_record(self, game_id, start_time, move_tokens):
        self.game_id = game_id
        self.start_time = start_time
        for index, token in enumerate(move_tokens, 1):
            parsed = parse_move(token)
            if parsed is None or not self._is_valid_move(*parsed):
                raise ValueError(f"第{index}步 '{token}' 无效，对局记录可能已损坏")
            self._apply_move(*parsed, persist=False)
            if self.finished:
                break
        self.config.set("last_unfinished_game_id", self.game_id)

    # ----- tips (minimax, only used for tips after 10 moves) --------------
    def _minimax(self, board, depth, side, alpha, beta):
        if depth == 0:
            return board.evaluate(), None
        moves = board.legal_moves(side)
        if not moves:
            return (-MATE_SCORE if side == RED else MATE_SCORE), None
        best_move = None
        if side == RED:
            best = float("-inf")
            for move in moves:
                moved, captured = board.make_move(*move)
                score, _ = self._minimax(board, depth - 1, BLACK, alpha, beta)
                board.undo_move(*move, moved, captured)
                if score > best:
                    best, best_move = score, move
                alpha = max(alpha, best)
                if alpha >= beta:
                    break
        else:
            best = float("inf")
            for move in moves:
                moved, captured = board.make_move(*move)
                score, _ = self._minimax(board, depth - 1, RED, alpha, beta)
                board.undo_move(*move, moved, captured)
                if score < best:
                    best, best_move = score, move
                beta = min(beta, best)
                if alpha >= beta:
                    break
        return best, best_move

    def get_tip(self, depth=2):
        """Returns (move tuple or None, message) using a minimax search."""
        if len(self.moves) < TIP_MIN_MOVES:
            return None, f"提示功能需在走满 {TIP_MIN_MOVES} 步后使用。"
        board = self.board.copy()
        _, move = self._minimax(board, depth, self.current_side, float("-inf"), float("inf"))
        if move is None:
            return None, "当前没有合法走法。"
        fr, fc, tr, tc = move
        return move, f"建议走法: {format_square(fr, fc)} {format_square(tr, tc)}"

    # ----- persistence ----------------------------------------------------
    def _create_record(self):
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.config.set("last_unfinished_game_id", self.game_id)

    def _save_progress(self):
        if self.game_id is None:
            return
        self.db.update_game_progress(self.game_id, len(self.moves), self.move_sequence_text())

    def _finish_record(self):
        if self.game_id is None:
            return
        winner_id = self.winner.player_id if self.winner else None
        self.db.finish_game(
            self.game_id, winner_id, int(time.time()), len(self.moves), self.move_sequence_text()
        )
        if self.config.get("last_unfinished_game_id") == self.game_id:
            self.config.set("last_unfinished_game_id", None)

    # ----- interaction ----------------------------------------------------
    def show_board(self):
        print(self.board.render(self.config.get_board_style()))

    @staticmethod
    def _print_help():
        print("命令: 走法(如 b2 e2 或 b2-e2) | TIP/提示 | RESIGN/认输 | PAUSE/暂停 保存退出 | HELP/帮助")

    def _handle_input(self, text):
        cmd = text.strip().upper()
        if not cmd:
            return None
        if cmd in ("HELP", "帮助"):
            self._print_help()
        elif cmd in ("TIP", "提示"):
            _, message = self.get_tip()
            print(message)
        elif cmd in ("RESIGN", "认输"):
            self.winner = self._player_of(other_color(self.current_side))
            self.finished = True
            self._log(f"{COLOR_NAMES[self.current_side]} 认输")
        elif cmd in ("PAUSE", "暂停", "EXIT", "退出"):
            return "pause"
        else:
            if self._try_move(text):
                if self.board.is_in_check(self.current_side) and not self.finished:
                    print("将军！")
        return None

    def play(self):
        """Runs the interactive battle. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self._create_record()
        self._print_help()
        try:
            while not self.finished:
                self.show_board()
                player = self.current_player()
                print(f"当前回合: {COLOR_NAMES[self.current_side]} {player.name}")
                text = input("请输入走法: ")
                if self._handle_input(text) == "pause":
                    self._save_progress()
                    return "suspended"
        except (KeyboardInterrupt, EOFError):
            self._save_progress()
            return "suspended"
        self._finish_record()
        self.show_board()
        if self.winner is not None:
            print(f"对局结束: {self.winner.name} 获胜！")
        else:
            print("对局结束: 平局。")
        return "finished"
