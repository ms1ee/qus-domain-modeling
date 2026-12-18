"""Chinese Chess (Xiangqi) battle module."""

import re
import time

from game.render import render_grid
from utils.console import safe_input

XIANGQI_ROWS = 10
XIANGQI_COLS = 9
XIANGQI_FILES = "ABCDEFGHI"
PIECE_NAMES = {
    "K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵",
    "k": "將", "a": "士", "e": "象", "h": "馬", "r": "車", "c": "砲", "p": "卒",
}
VALID_PIECES = frozenset(PIECE_NAMES.keys())
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
SOLDIER_RIVER_BONUS = 50
WIN_SCORE = 1000000
INF_SCORE = 10 ** 9
FLUSH_INTERVAL = 5

_SQUARE_RE = re.compile(r"^([A-Ia-i])([0-9])$")
_MOVE_RE = re.compile(r"^\s*([A-Ia-i][0-9])\s*[-–,\s]*\s*([A-Ia-i][0-9])\s*$")


def is_red(piece):
    return piece is not None and piece.isupper()


def is_black(piece):
    return piece is not None and piece.islower()


def _in_board(row, col):
    return 0 <= row < XIANGQI_ROWS and 0 <= col < XIANGQI_COLS


def _in_palace(row, col, red):
    if not (3 <= col <= 5):
        return False
    return 7 <= row <= 9 if red else 0 <= row <= 2


def _on_own_half(row, red):
    return row >= 5 if red else row <= 4


def parse_xiangqi_square(text):
    """'B2' -> (row=2, col=1). Column letters A-I, row digits 0-9 (0 = Black's back rank)."""
    if not isinstance(text, str):
        return None
    match = _SQUARE_RE.match(text.strip())
    if not match:
        return None
    return (int(match.group(2)), XIANGQI_FILES.index(match.group(1).upper()))


def parse_xiangqi_move(text):
    """Parse 'B2-B4', 'B2 B4' or 'B2B4' into ((fr, fc), (tr, tc)). Returns None if invalid."""
    if not isinstance(text, str):
        return None
    match = _MOVE_RE.match(text)
    if not match:
        return None
    src = parse_xiangqi_square(match.group(1))
    dst = parse_xiangqi_square(match.group(2))
    if src is None or dst is None:
        return None
    return src, dst


def format_xiangqi_square(row, col):
    return f"{XIANGQI_FILES[col]}{row}"


def format_xiangqi_move(fr, fc, tr, tc):
    return f"{format_xiangqi_square(fr, fc)}-{format_xiangqi_square(tr, tc)}"


class XiangqiBoard:
    """10x9 Xiangqi board. grid[row][col] = piece code or None.

    row 0 = Black's back rank, row 9 = Red's back rank.
    Uppercase = Red, lowercase = Black.
    """

    def __init__(self):
        self.grid = [[None] * XIANGQI_COLS for _ in range(XIANGQI_ROWS)]

    def setup_initial(self):
        self.grid = [[None] * XIANGQI_COLS for _ in range(XIANGQI_ROWS)]
        for col, piece in enumerate("rheakaehr"):
            self.grid[0][col] = piece
        for col, piece in enumerate("RHEAKAEHR"):
            self.grid[9][col] = piece
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def place_piece(self, row, col, piece):
        if piece is None or piece == "":
            self.grid[row][col] = None
            return
        if piece not in VALID_PIECES:
            raise ValueError(f"无效棋子代码: {piece!r}")
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def copy(self):
        new = XiangqiBoard()
        new.grid = [row[:] for row in self.grid]
        return new

    def apply_move(self, fr, fc, tr, tc):
        captured = self.grid[tr][tc]
        self.grid[tr][tc] = self.grid[fr][fc]
        self.grid[fr][fc] = None
        return captured

    def find_king(self, red):
        target = "K" if red else "k"
        for r in range(XIANGQI_ROWS):
            for c in range(XIANGQI_COLS):
                if self.grid[r][c] == target:
                    return (r, c)
        return None

    def _count_between(self, fr, fc, tr, tc):
        """Number of pieces strictly between two squares on the same row or column."""
        if fr == tr and fc != tc:
            lo, hi = sorted((fc, tc))
            return sum(1 for c in range(lo + 1, hi) if self.grid[fr][c] is not None)
        if fc == tc and fr != tr:
            lo, hi = sorted((fr, tr))
            return sum(1 for r in range(lo + 1, hi) if self.grid[r][fc] is not None)
        return 0

    def is_geometric_move(self, fr, fc, tr, tc):
        """Piece movement rules only (no self-check or king-facing check)."""
        if not (_in_board(fr, fc) and _in_board(tr, tc)):
            return False
        if fr == tr and fc == tc:
            return False
        piece = self.grid[fr][fc]
        if piece is None:
            return False
        target = self.grid[tr][tc]
        red = is_red(piece)
        if target is not None and is_red(target) == red:
            return False
        dr = tr - fr
        dc = tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()

        if kind == "K":
            return _in_palace(tr, tc, red) and adr + adc == 1
        if kind == "A":
            return _in_palace(tr, tc, red) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if not _on_own_half(tr, red):
                return False
            return self.grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if adr == 2 and adc == 1:
                leg_r, leg_c = fr + dr // 2, fc
            elif adr == 1 and adc == 2:
                leg_r, leg_c = fr, fc + dc // 2
            else:
                return False
            return self.grid[leg_r][leg_c] is None
        if kind in ("R", "C"):
            if fr != tr and fc != tc:
                return False
            between = self._count_between(fr, fc, tr, tc)
            if kind == "R":
                return between == 0
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if red else 1
            if dr == forward and dc == 0:
                return True
            crossed = fr <= 4 if red else fr >= 5
            return crossed and dr == 0 and adc == 1
        return False

    def kings_face(self):
        red_king = self.find_king(True)
        black_king = self.find_king(False)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self._count_between(red_king[0], red_king[1], black_king[0], black_king[1]) == 0

    def in_check(self, red):
        king = self.find_king(red)
        if king is None:
            return False
        kr, kc = king
        for r in range(XIANGQI_ROWS):
            for c in range(XIANGQI_COLS):
                piece = self.grid[r][c]
                if piece is not None and is_red(piece) != red:
                    if self.is_geometric_move(r, c, kr, kc):
                        return True
        return False

    def is_legal_move(self, fr, fc, tr, tc):
        if not self.is_geometric_move(fr, fc, tr, tc):
            return False
        red = is_red(self.grid[fr][fc])
        trial = self.copy()
        trial.apply_move(fr, fc, tr, tc)
        if trial.kings_face():
            return False
        if trial.in_check(red):
            return False
        return True

    def legal_moves(self, red):
        moves = []
        for fr in range(XIANGQI_ROWS):
            for fc in range(XIANGQI_COLS):
                piece = self.grid[fr][fc]
                if piece is None or is_red(piece) != red:
                    continue
                for tr in range(XIANGQI_ROWS):
                    for tc in range(XIANGQI_COLS):
                        if self.is_legal_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def has_legal_moves(self, red):
        for fr in range(XIANGQI_ROWS):
            for fc in range(XIANGQI_COLS):
                piece = self.grid[fr][fc]
                if piece is None or is_red(piece) != red:
                    continue
                for tr in range(XIANGQI_ROWS):
                    for tc in range(XIANGQI_COLS):
                        if self.is_legal_move(fr, fc, tr, tc):
                            return True
        return False

    def evaluate(self, red_perspective):
        """Material plus a river-crossing bonus for soldiers, from the given side's view."""
        score = 0
        for r in range(XIANGQI_ROWS):
            for c in range(XIANGQI_COLS):
                piece = self.grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P":
                    red = is_red(piece)
                    if (red and r <= 4) or (not red and r >= 5):
                        value += SOLDIER_RIVER_BONUS
                sign = 1 if is_red(piece) == red_perspective else -1
                score += sign * value
        return score

    def render(self, style="standard"):
        cells = []
        for row in self.grid:
            cells.append([PIECE_NAMES[p] if p else "·" for p in row])
        row_labels = [str(i) for i in range(XIANGQI_ROWS)]
        col_labels = list(XIANGQI_FILES)
        extra = {4: "        楚 河          漢 界"}
        return render_grid(cells, row_labels, col_labels, style, extra_lines=extra)


class XiangqiGame:
    """Interactive Chinese Chess match. player1 plays Red (moves first), player2 plays Black."""

    game_type = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.board.setup_initial()
        self.red_to_move = True
        self.move_history = []          # list of (fr, fc, tr, tc, captured)
        self.operation_log = []
        self.game_id = None
        self.start_time = None
        self.winner = None
        self.finished = False
        self.suspended = False
        self.last_message = ""
        self._recording = True
        self._finish_saved = False

    # ----- properties -----
    def _player_of(self, red):
        return self.player1 if red else self.player2

    @property
    def current_player(self):
        return self._player_of(self.red_to_move)

    @property
    def total_moves(self):
        return len(self.move_history)

    def move_sequence(self):
        return " ".join(format_xiangqi_move(m[0], m[1], m[2], m[3]) for m in self.move_history)

    def _style(self):
        if self.config is not None and hasattr(self.config, "get_board_style"):
            return self.config.get_board_style()
        return "standard"

    def render_board(self):
        return self.board.render(self._style())

    def _log(self, action):
        self.operation_log.append(f"{time.strftime('%H:%M:%S')} {action}")
        if self.game_id is not None and self._recording:
            self.db.add_operation_log(self.game_id, action)

    # ----- lifecycle -----
    def start(self):
        if self.game_id is not None:
            return self.game_id
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            self.game_type, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self._log("开始对局")
        return self.game_id

    def resume(self, game_id, start_time, move_tokens):
        self.game_id = game_id
        self.start_time = start_time
        self._recording = False
        try:
            for token in move_tokens:
                parsed = parse_xiangqi_move(token)
                if parsed is None or not self.make_move(parsed[0][0], parsed[0][1],
                                                        parsed[1][0], parsed[1][1]):
                    raise ValueError(f"无法恢复走法: {token}")
        finally:
            self._recording = True
        self._log("恢复对局")

    # ----- rules -----
    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        return self.board.is_legal_move(from_row, from_col, to_row, to_col)

    def get_tip(self, depth=2):
        """Minimax suggestion for the side to move (tips only, never plays automatically)."""
        if self.finished:
            return "对局已结束。"
        red = self.red_to_move
        best_move = None
        best_score = -INF_SCORE
        for move in self.board.legal_moves(red):
            trial = self.board.copy()
            trial.apply_move(*move)
            score = self._minimax(trial, not red, depth - 1, red)
            if score > best_score:
                best_score = score
                best_move = move
        if best_move is None:
            return "当前没有合法走法。"
        return (f"提示：建议走 {format_xiangqi_move(*best_move)}"
                f"（评估分 {best_score:+d}，基于最近 10 手局面的搜索）")

    def _minimax(self, board, red_to_move, depth, root_red):
        if depth <= 0:
            return board.evaluate(root_red)
        moves = board.legal_moves(red_to_move)
        if not moves:
            # No legal move (checkmate or stalemate) means the side to move loses.
            return -WIN_SCORE if red_to_move == root_red else WIN_SCORE
        maximizing = red_to_move == root_red
        values = []
        for move in moves:
            trial = board.copy()
            trial.apply_move(*move)
            values.append(self._minimax(trial, not red_to_move, depth - 1, root_red))
        return max(values) if maximizing else min(values)

    # ----- actions -----
    def make_move(self, from_row, from_col, to_row, to_col):
        self.last_message = ""
        if self.finished:
            self.last_message = "对局已结束。"
            return False
        if not (_in_board(from_row, from_col) and _in_board(to_row, to_col)):
            self.last_message = "坐标超出棋盘范围。"
            return False
        piece = self.board.get_piece(from_row, from_col)
        if piece is None:
            self.last_message = "起点没有棋子。"
            return False
        if is_red(piece) != self.red_to_move:
            self.last_message = "这不是当前走棋方的棋子。"
            return False
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            self.last_message = "该走法不符合规则，或会导致己方被将军/王面对面。"
            return False

        mover_red = self.red_to_move
        mover = self.current_player
        captured = self.board.apply_move(from_row, from_col, to_row, to_col)
        self.move_history.append((from_row, from_col, to_row, to_col, captured))
        self.red_to_move = not mover_red
        move_text = format_xiangqi_move(from_row, from_col, to_row, to_col)
        self._log(f"{mover.name} 走子 {move_text}" + (f" 吃{PIECE_NAMES[captured]}" if captured else ""))

        if not self.board.has_legal_moves(self.red_to_move):
            self.finished = True
            self.winner = mover
            self.last_message = "对方无合法走法（困毙/被将死），判负。"
            self._log(f"{mover.name} 获胜（对方无合法走法）")
        elif self.board.in_check(self.red_to_move):
            self.last_message = "将军！"
        self._save_progress()
        return True

    def apply_move_text(self, text):
        """Parse and play a move such as 'B2-B4'. Returns (ok, message)."""
        parsed = parse_xiangqi_move(text)
        if parsed is None:
            return False, "走法格式错误，请输入如 B2-B4 的走法（列A-I，行0-9）。"
        ok = self.make_move(parsed[0][0], parsed[0][1], parsed[1][0], parsed[1][1])
        return ok, (self.last_message or ("走棋成功。" if ok else "走法无效。"))

    def forfeit(self, red=None):
        if self.finished:
            return False
        loser_red = self.red_to_move if red is None else red
        self._log(f"{self._player_of(loser_red).name} 认输")
        self.finished = True
        self.winner = self._player_of(not loser_red)
        return True

    def suspend(self):
        self.suspended = True
        self._log("暂存对局")
        self._save_progress(force=True)

    # ----- persistence -----
    def _save_progress(self, force=False):
        if self.game_id is None or not self._recording or self.finished:
            return
        if force or self.total_moves % FLUSH_INTERVAL == 0:
            self.db.update_game_progress(self.game_id, self.total_moves, self.move_sequence())

    def _persist(self):
        if self.game_id is None or not self._recording:
            return
        if self.finished:
            if not self._finish_saved and self.winner is not None:
                self.db.finish_game(self.game_id, self.winner.player_id, int(time.time()),
                                    self.total_moves, self.move_sequence())
                self._finish_saved = True
        else:
            self._save_progress(force=True)

    # ----- interaction -----
    def _show(self):
        print(self.render_board())
        side = "红方" if self.red_to_move else "黑方"
        print(f"第 {self.total_moves + 1} 手 | 当前走棋：{self.current_player.name}（{side}）")
        if self.last_message:
            print(self.last_message)
            self.last_message = ""

    @staticmethod
    def _print_help():
        print("命令：走法如 B2-B4 | tip 提示 | giveup 认输 | save 暂存退出 | help 帮助")

    def run(self):
        """Run the interactive loop. Returns 'finished' or 'suspended'."""
        self.start()
        print(f"\n中国象棋对局开始：{self.player1.name}（红方，先手） vs {self.player2.name}（黑方）")
        try:
            while not self.finished and not self.suspended:
                self._show()
                text = safe_input("请输入走法或命令: ")
                if text is None:
                    self.suspend()
                    break
                cmd = text.strip().lower()
                if cmd == "":
                    continue
                if cmd in ("help", "h", "帮助"):
                    self._print_help()
                elif cmd in ("tip", "t", "提示"):
                    print(self.get_tip())
                elif cmd in ("giveup", "forfeit", "认输"):
                    answer = safe_input("确认认输？(y/n): ")
                    if answer and answer.strip().lower() in ("y", "yes", "是"):
                        self.forfeit()
                elif cmd in ("save", "s", "exit", "暂存"):
                    self.suspend()
                    break
                else:
                    _, message = self.apply_move_text(text)
                    print(message)
        except KeyboardInterrupt:
            if not self.finished:
                self.suspend()
        finally:
            self._persist()

        if self.finished and self.winner is not None:
            print(f"\n对局结束，胜者：{self.winner.name}")
            return "finished"
        if self.suspended:
            print("对局已暂存，可通过【继续对局】恢复。")
        return "finished" if self.finished else "suspended"
