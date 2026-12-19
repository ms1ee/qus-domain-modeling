"""Chinese chess (xiangqi) game: board, 16-piece rule engine, special rules and battle flow."""

import re
import time

from game.evaluator import MinimaxEvaluator

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COL_LETTERS = "ABCDEFGHI"
TOKEN_RE = re.compile(r"^([A-I])([0-9])([A-I])([0-9])$")
DISPLAY = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
SPACING = {"compact": 1, "standard": 2, "expanded": 3}
CACHE_INTERVAL = 5
TIP_WINDOW_MOVES = 10
HELP_TEXT = (
    "操作说明:\n"
    "  走子格式: 起点列字母+行号+终点列字母+行号，例如 B2E2 (列 A-I，行 0-9)\n"
    "  行号从上到下为 0-9；红方在下方(行 9)，黑方在上方(行 0)\n"
    "  T: 获取走法提示及近10手局势回顾\n"
    "  Q: 认输\n"
    "  H: 显示帮助"
)


def color_of(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


class XiangqiBoard:
    def __init__(self, empty=False):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if not empty:
            self.setup_initial()

    def setup_initial(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        back_rank = "rheakaehr"
        for col, code in enumerate(back_rank):
            self.grid[0][col] = code
            self.grid[9][col] = code.upper()
        for col in (1, 7):
            self.grid[2][col] = "c"
            self.grid[7][col] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    @staticmethod
    def in_bounds(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def copy(self):
        board = XiangqiBoard(empty=True)
        board.grid = [line[:] for line in self.grid]
        return board

    def find_king(self, color):
        target = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return (r, c)
        return None

    @staticmethod
    def in_palace(color, row, col):
        if not (3 <= col <= 5):
            return False
        if color == RED:
            return 7 <= row <= 9
        return 0 <= row <= 2

    @staticmethod
    def on_own_side(color, row):
        """Elephants may not cross the river."""
        if color == RED:
            return row >= 5
        return row <= 4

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

    def pseudo_legal(self, fr, fc, tr, tc):
        """Movement rules only (no check/self-check validation)."""
        if not (self.in_bounds(fr, fc) and self.in_bounds(tr, tc)):
            return False
        if (fr, fc) == (tr, tc):
            return False
        piece = self.grid[fr][fc]
        if piece is None:
            return False
        color = color_of(piece)
        target = self.grid[tr][tc]
        if target is not None and color_of(target) == color:
            return False
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()
        if kind == "K":
            return adr + adc == 1 and self.in_palace(color, tr, tc)
        if kind == "A":
            return adr == 1 and adc == 1 and self.in_palace(color, tr, tc)
        if kind == "E":
            if adr != 2 or adc != 2 or not self.on_own_side(color, tr):
                return False
            return self.grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if adr == 2 and adc == 1:
                leg = (fr + dr // 2, fc)
            elif adr == 1 and adc == 2:
                leg = (fr, fc + dc // 2)
            else:
                return False
            return self.grid[leg[0]][leg[1]] is None
        if kind == "R":
            if fr != tr and fc != tc:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if fr != tr and fc != tc:
                return False
            between = self._count_between(fr, fc, tr, tc)
            return between == 0 if target is None else between == 1
        if kind == "P":
            forward = -1 if color == RED else 1
            if dr == forward and dc == 0:
                return True
            crossed = fr <= 4 if color == RED else fr >= 5
            return crossed and adr == 0 and adc == 1
        return False

    def kings_face_each_other(self):
        red_king = self.find_king(RED)
        black_king = self.find_king(BLACK)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self._count_between(red_king[0], red_king[1],
                                   black_king[0], black_king[1]) == 0

    def is_attacked(self, row, col, by_color):
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is not None and color_of(piece) == by_color:
                    if self.pseudo_legal(r, c, row, col):
                        return True
        return False

    def in_check(self, color):
        pos = self.find_king(color)
        if pos is None:
            return False
        return self.is_attacked(pos[0], pos[1], opposite(color))

    def apply_move(self, fr, fc, tr, tc):
        captured = self.grid[tr][tc]
        self.grid[tr][tc] = self.grid[fr][fc]
        self.grid[fr][fc] = None
        return captured

    def undo_move(self, fr, fc, tr, tc, captured):
        self.grid[fr][fc] = self.grid[tr][tc]
        self.grid[tr][tc] = captured

    def is_legal_move(self, fr, fc, tr, tc):
        if not self.pseudo_legal(fr, fc, tr, tc):
            return False
        color = color_of(self.grid[fr][fc])
        captured = self.apply_move(fr, fc, tr, tc)
        try:
            legal = (not self.in_check(color)) and (not self.kings_face_each_other())
        finally:
            self.undo_move(fr, fc, tr, tc, captured)
        return legal

    def legal_moves(self, color):
        moves = []
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = self.grid[fr][fc]
                if piece is None or color_of(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self.is_legal_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def render(self, style="standard"):
        sep = " " * SPACING.get(style, SPACING["standard"])
        lines = ["   " + sep.join(COL_LETTERS)]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                cells.append("+" if piece is None else DISPLAY.get(piece, piece))
            lines.append("%2d " % r + sep.join(cells))
            if r == 4:
                lines.append("   ~~~~~~~~~~ 楚 河 ~~~~~~~~~ 汉 界 ~~~~~~~~~~")
        return "\n".join(lines)


class XiangqiGame:
    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1          # plays Red
        self.player2 = player2          # plays Black
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.turn = RED
        self.moves = []                 # list of (fr, fc, tr, tc)
        self.score_history = []         # material evaluation after each move
        self.evaluator = MinimaxEvaluator(search_depth=2, tip_window_moves=TIP_WINDOW_MOVES)
        self.game_id = None
        self.finished = False
        self.winner_id = None
        self.pending_moves = 0
        self.message = ""
        self.result_text = ""

    # ----- helpers --------------------------------------------------------

    def _player_of(self, color):
        return self.player1 if color == RED else self.player2

    @staticmethod
    def _to_token(fr, fc, tr, tc):
        return "%s%d%s%d" % (COL_LETTERS[fc], fr, COL_LETTERS[tc], tr)

    @staticmethod
    def _parse_token(text):
        if not text:
            return None
        match = TOKEN_RE.match(text.strip().upper())
        if not match:
            return None
        fc = COL_LETTERS.index(match.group(1))
        fr = int(match.group(2))
        tc = COL_LETTERS.index(match.group(3))
        tr = int(match.group(4))
        return (fr, fc, tr, tc)

    def move_sequence(self):
        return " ".join(self._to_token(*m) for m in self.moves)

    def _log(self, operation, details=""):
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, operation, details)

    def _flush(self):
        self.pending_moves = 0
        if self.game_id is not None:
            self.db.save_progress(self.game_id, len(self.moves), self.move_sequence())

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return self.board.is_legal_move(from_row, from_col, to_row, to_col)

    # ----- game actions ---------------------------------------------------

    def make_move(self, fr, fc, tr, tc):
        if self.finished:
            return False
        piece = self.board.get_piece(fr, fc)
        if piece is None or color_of(piece) != self.turn:
            return False
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        captured = self.board.apply_move(fr, fc, tr, tc)
        self.moves.append((fr, fc, tr, tc))
        mover = self.turn
        self.turn = opposite(mover)
        self.score_history.append(self.evaluator.evaluate(self.board, RED))
        self.pending_moves += 1
        self.message = ""
        self._log("MOVE", "%s %s" % (self._player_of(mover).name, self._to_token(fr, fc, tr, tc)))
        if captured is not None and captured.upper() == "K":
            self._finish(mover, "吃掉老将")
        elif not self.board.legal_moves(self.turn):
            if self.board.in_check(self.turn):
                self._finish(mover, "将死")
            else:
                self._finish(mover, "困毙（无子可动，判负）")
        else:
            if self.board.in_check(self.turn):
                self.message = "将军!"
        if not self.finished and self.pending_moves >= CACHE_INTERVAL:
            self._flush()
        return True

    def request_tip(self):
        """Minimax suggestion for the side to move plus recent situation review."""
        if self.finished:
            return "对局已结束，无法提供提示。"
        move, score = self.evaluator.best_move(self.board, self.turn)
        lines = []
        if move is None:
            lines.append("当前无合法走法。")
        else:
            lines.append("提示走法: %s (评估分 %+d)" % (self._to_token(*move), score))
        recent = self.score_history[-self.evaluator.tip_window_moves:]
        if recent:
            lines.append("近%d手局势变化(红方优势为正): %s" % (
                len(recent), " ".join("%+d" % s for s in recent)))
        return "\n".join(lines)

    def forfeit(self, color=None):
        if self.finished:
            return
        loser = color if color is not None else self.turn
        self._log("FORFEIT", "%s 认输" % self._player_of(loser).name)
        self._finish(opposite(loser), "%s 认输" % self._player_of(loser).name)

    def _finish(self, winner_color, reason):
        self.finished = True
        self.result_text = "%s 胜，%s" % (self._player_of(winner_color).name, reason)
        self.winner_id = self._player_of(winner_color).player_id
        self.pending_moves = 0
        if self.game_id is not None:
            self.db.finish_game(self.game_id, self.winner_id, time.time(),
                                len(self.moves), self.move_sequence())
            self._log("FINISH", self.result_text)

    def load_moves(self, tokens):
        """Replay stored move tokens for recovery of unfinished battles."""
        for token in tokens:
            parsed = self._parse_token(token)
            if parsed is None or not self.make_move(*parsed):
                return False
        return True

    # ----- interactive loop -----------------------------------------------

    def _show(self):
        style = self.config.get_display_style() if self.config else "standard"
        print(self.board.render(style))
        if self.finished:
            print("对局结束: %s" % self.result_text)
        else:
            side = "红方" if self.turn == RED else "黑方"
            print("当前轮到: %s %s  已走 %d 手" % (self._player_of(self.turn).name, side, len(self.moves)))
        if self.message:
            print(self.message)

    def start(self, resume_game_id=None):
        if resume_game_id is None:
            self.game_id = self.db.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, time.time())
            self._log("START", "%s(红) vs %s(黑)" % (self.player1.name, self.player2.name))
        else:
            self.game_id = resume_game_id
            self._log("RESUME", "从第 %d 手继续" % len(self.moves))
        print(HELP_TEXT)
        try:
            while not self.finished:
                self._show()
                raw = input("请输入走法(如 B2E2)/T提示/Q认输/H帮助: ").strip()
                cmd = raw.upper()
                if cmd == "Q":
                    self.forfeit()
                    continue
                if cmd == "T":
                    print(self.request_tip())
                    continue
                if cmd == "H":
                    print(HELP_TEXT)
                    continue
                parsed = self._parse_token(raw)
                if parsed is None:
                    print("走法格式错误，请输入如 B2E2 的格式（列 A-I，行 0-9）。")
                    continue
                fr, fc, tr, tc = parsed
                piece = self.board.get_piece(fr, fc)
                if piece is None:
                    print("起点没有棋子。")
                    continue
                if color_of(piece) != self.turn:
                    print("这不是你的棋子，请选择己方棋子。")
                    continue
                if not self.make_move(fr, fc, tr, tc):
                    print("走法不合规：请遵守棋子走法规则，且不能使己方老将被将军或双将照面。")
        except (EOFError, KeyboardInterrupt):
            print("\n对局被中断，已保存当前进度，可通过“继续对局”恢复。")
            self._flush()
            self._log("INTERRUPTED", "对局被异常中断")
            return None
        self._show()
        return self.winner_id
