"""Chinese chess (xiangqi) battle module with full movement rules and minimax tips."""

import re
import time

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COLUMN_LETTERS = "abcdefghi"
SPACING = {"compact": "", "standard": " ", "expanded": "  "}
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
WIN_SCORE = 100000
MOVE_PATTERN = re.compile(r"^([a-i])(\d)\s*([a-i])(\d)$")
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
INITIAL_LAYOUT = [
    "rheakaehr",
    ".........",
    ".c.....c.",
    "p.p.p.p.p",
    ".........",
    ".........",
    "P.P.P.P.P",
    ".C.....C.",
    ".........",
    "RHEAKAEHR",
]


def piece_color(piece):
    return RED if piece.isupper() else BLACK


def opposing(color):
    return BLACK if color == RED else RED


def in_palace(color, row, col):
    if not (3 <= col <= 5):
        return False
    return 7 <= row <= 9 if color == RED else 0 <= row <= 2


def on_own_side(color, row):
    return row >= 5 if color == RED else row <= 4


def crossed_river(color, row):
    return row <= 4 if color == RED else row >= 5


class XiangqiBoard:
    """10x9 xiangqi board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's."""

    def __init__(self):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        for r, line in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def pieces_between(self, fr, fc, tr, tc):
        """Count pieces strictly between two points on the same row or column."""
        count = 0
        if fr == tr:
            step = 1 if tc > fc else -1
            for c in range(fc + step, tc, step):
                if self.grid[fr][c] is not None:
                    count += 1
        elif fc == tc:
            step = 1 if tr > fr else -1
            for r in range(fr + step, tr, step):
                if self.grid[r][fc] is not None:
                    count += 1
        return count

    def geometric_ok(self, fr, fc, tr, tc):
        """Movement rule for the piece at (fr, fc) ignoring the target's color."""
        piece = self.grid[fr][fc]
        if piece is None or (fr, fc) == (tr, tc):
            return False
        color = piece_color(piece)
        kind = piece.upper()
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        if kind == "K":
            return in_palace(color, tr, tc) and adr + adc == 1
        if kind == "A":
            return in_palace(color, tr, tc) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2 or not on_own_side(color, tr):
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
        if kind in ("R", "C"):
            if dr != 0 and dc != 0:
                return False
            between = self.pieces_between(fr, fc, tr, tc)
            if kind == "R":
                return between == 0
            if self.grid[tr][tc] is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if color == RED else 1
            if dr == forward and dc == 0:
                return True
            return dr == 0 and adc == 1 and crossed_river(color, fr)
        return False

    def is_pseudo_legal(self, fr, fc, tr, tc):
        if not all(self.in_bounds(r, c) for r, c in ((fr, fc), (tr, tc))):
            return False
        piece = self.grid[fr][fc]
        if piece is None:
            return False
        target = self.grid[tr][tc]
        if target is not None and piece_color(target) == piece_color(piece):
            return False
        return self.geometric_ok(fr, fc, tr, tc)

    def apply_move(self, fr, fc, tr, tc):
        captured = self.grid[tr][tc]
        self.grid[tr][tc] = self.grid[fr][fc]
        self.grid[fr][fc] = None
        return captured

    def undo_move(self, fr, fc, tr, tc, captured):
        self.grid[fr][fc] = self.grid[tr][tc]
        self.grid[tr][tc] = captured

    def find_king(self, color):
        target = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return r, c
        return None

    def is_attacked(self, row, col, by_color):
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece and piece_color(piece) == by_color and self.geometric_ok(r, c, row, col):
                    return True
        return False

    def king_in_check(self, color):
        king = self.find_king(color)
        if king is None:
            return True
        enemy = opposing(color)
        if self.is_attacked(king[0], king[1], enemy):
            return True
        enemy_king = self.find_king(enemy)
        if enemy_king and enemy_king[1] == king[1]:
            if self.pieces_between(enemy_king[0], enemy_king[1], king[0], king[1]) == 0:
                return True
        return False

    def is_legal_move(self, fr, fc, tr, tc):
        if not self.is_pseudo_legal(fr, fc, tr, tc):
            return False
        color = piece_color(self.grid[fr][fc])
        captured = self.apply_move(fr, fc, tr, tc)
        try:
            return not self.king_in_check(color)
        finally:
            self.undo_move(fr, fc, tr, tc, captured)

    def generate_pseudo_moves(self, color):
        moves = []
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = self.grid[fr][fc]
                if piece is None or piece_color(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self.is_pseudo_legal(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def generate_legal_moves(self, color):
        return [m for m in self.generate_pseudo_moves(color) if self.is_legal_move(*m)]

    def has_legal_move(self, color):
        for move in self.generate_pseudo_moves(color):
            if self.is_legal_move(*move):
                return True
        return False

    # ------------------------------------------------------------------
    # Situation evaluation and minimax (used only for tips)
    # ------------------------------------------------------------------
    def evaluate(self):
        """Material score from Red's perspective."""
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece:
                    value = PIECE_VALUES[piece.upper()]
                    score += value if piece.isupper() else -value
        return score

    def minimax(self, depth, side):
        if depth == 0:
            return self.evaluate()
        moves = self.generate_pseudo_moves(side)
        if not moves:
            return self.evaluate()
        best = float("-inf") if side == RED else float("inf")
        for move in moves:
            captured = self.apply_move(*move)
            if captured is not None and captured.upper() == "K":
                score = WIN_SCORE if side == RED else -WIN_SCORE
            else:
                score = self.minimax(depth - 1, opposing(side))
            self.undo_move(*move, captured)
            best = max(best, score) if side == RED else min(best, score)
        return best

    def best_tip(self, color, depth=2):
        """Return (move, score) of the best legal move found by minimax, or (None, None)."""
        best_move, best_score = None, None
        for move in self.generate_legal_moves(color):
            captured = self.apply_move(*move)
            if captured is not None and captured.upper() == "K":
                score = WIN_SCORE if color == RED else -WIN_SCORE
            else:
                score = self.minimax(depth - 1, opposing(color))
            self.undo_move(*move, captured)
            if best_move is None or (color == RED and score > best_score) or \
                    (color == BLACK and score < best_score):
                best_move, best_score = move, score
        return best_move, best_score

    def render(self, style="standard"):
        sep = SPACING.get(style, " ")
        lines = ["   " + sep.join(COLUMN_LETTERS)]
        for r in range(ROWS):
            cells = ["+" if self.grid[r][c] is None else PIECE_NAMES[self.grid[r][c]]
                     for c in range(COLS)]
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("   ~~~~~~~~ 楚 河      汉 界 ~~~~~~~~")
        return "\n".join(lines)


class XiangqiGame:
    """Two-player xiangqi match. Player1 plays Red and moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.moves = []              # (fr, fc, tr, tc, captured, mover_color)
        self.current_color = RED
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.result = None
        self.winner = None
        self.last_undo_allowed = False

    # ------------------------------------------------------------------
    # Rules wrappers
    # ------------------------------------------------------------------
    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return self.board.is_legal_move(from_row, from_col, to_row, to_col)

    @staticmethod
    def _parse_move(text):
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.match(text.strip().lower())
        if not match:
            return None
        fc = COLUMN_LETTERS.index(match.group(1))
        fr = int(match.group(2))
        tc = COLUMN_LETTERS.index(match.group(3))
        tr = int(match.group(4))
        return fr, fc, tr, tc

    @staticmethod
    def _move_text(fr, fc, tr, tc):
        return f"{COLUMN_LETTERS[fc]}{fr}{COLUMN_LETTERS[tc]}{tr}"

    def _player_of(self, color):
        return self.player1 if color == RED else self.player2

    def play_move(self, from_row, from_col, to_row, to_col):
        if self.finished or not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        mover = self.current_color
        captured = self.board.apply_move(from_row, from_col, to_row, to_col)
        self.moves.append((from_row, from_col, to_row, to_col, captured, mover))
        self.last_undo_allowed = True
        self.current_color = opposing(mover)
        if captured is not None and captured.upper() == "K":
            self._set_win(mover)
        elif not self.board.has_legal_move(self.current_color):
            self._set_win(mover)
        return True

    def _set_win(self, winner_color):
        self.finished = True
        self.result = "win"
        self.winner = self._player_of(winner_color)

    def undo(self):
        """Undo only the last move."""
        if self.finished or not self.last_undo_allowed or not self.moves:
            return False
        fr, fc, tr, tc, captured, mover = self.moves.pop()
        self.board.undo_move(fr, fc, tr, tc, captured)
        self.current_color = mover
        self.last_undo_allowed = False
        return True

    def move_sequence(self):
        return " ".join(self._move_text(fr, fc, tr, tc) for fr, fc, tr, tc, _, _ in self.moves)

    def restore_from_sequence(self, sequence):
        for token in (sequence.split() if sequence else []):
            move = self._parse_move(token)
            if move is None or not self.play_move(*move):
                raise ValueError(f"无法恢复走法: {token}")
        self.last_undo_allowed = False

    # ------------------------------------------------------------------
    # Persistence and logging
    # ------------------------------------------------------------------
    def start(self):
        self.start_time = int(time.time())
        self.game_id = self.db_manager.create_game_record(
            "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time)
        self._log("start", f"象棋对局开始: {self.player1.name} vs {self.player2.name}")

    def _log(self, operation, description):
        if self.game_id is not None:
            self.db_manager.log_operation(self.game_id, operation, description)

    def _save_progress(self):
        if self.game_id is not None:
            self.db_manager.update_progress(self.game_id, len(self.moves), self.move_sequence())

    def _persist_result(self):
        winner_id = self.winner.player_id if self.winner else None
        end_time = int(time.time())
        total = len(self.moves)
        sequence = self.move_sequence()
        if self.result == "forfeit":
            self.db_manager.abandon_game(self.game_id, winner_id, end_time, total, sequence)
        else:
            self.db_manager.finish_game(self.game_id, winner_id, end_time, total, sequence)
        self._log("finish", f"结果: {self.result}, 胜者: {self.winner.name if self.winner else '无'}")

    # ------------------------------------------------------------------
    # Interaction
    # ------------------------------------------------------------------
    def _show(self):
        style = self.config_manager.get_display_style() if self.config_manager else "standard"
        print(self.board.render(style))
        mover = self._player_of(self.current_color)
        side = "红方" if self.current_color == RED else "黑方"
        print(f"当前走子: {mover.name} ({side})  已走步数: {len(self.moves)}")

    def run(self):
        """Run the interactive match loop. Returns 'win', 'forfeit', or 'suspended'."""
        if self.game_id is None:
            self.start()
        if self.finished:
            return self.result
        print("中国象棋对局开始！输入走法如 b2b4（列a-i，行0-9），t=提示，u=悔棋，q=认输，s=暂存退出。")
        try:
            while not self.finished:
                self._show()
                text = input("请输入走法: ").strip()
                command = text.lower()
                if command == "s":
                    self._save_progress()
                    self._log("suspend", "对局暂存退出")
                    return "suspended"
                if command == "q":
                    loser = self.current_color
                    self.finished = True
                    self.result = "forfeit"
                    self.winner = self._player_of(opposing(loser))
                    self._log("forfeit", f"{self._player_of(loser).name} 认输")
                    break
                if command == "u":
                    if self.undo():
                        self._log("undo", "悔棋一步")
                        self._save_progress()
                        print("已悔棋。")
                    else:
                        print("当前无法悔棋（仅可撤销上一步）。")
                    continue
                if command == "t":
                    if len(self.moves) < 10:
                        print("提示功能仅在对局后期（至少10步之后）开放。")
                    else:
                        move, score = self.board.best_tip(self.current_color)
                        if move is None:
                            print("暂无可用提示。")
                        else:
                            print(f"提示走法: {self._move_text(*move)} (评估分数 {score})")
                    continue
                move = self._parse_move(text)
                if move is None:
                    print("走法格式错误，请输入如 b2b4 的格式（列a-i，行0-9）。")
                    continue
                if not self._is_valid_move(*move):
                    print("走法不合法，请重新输入。")
                    continue
                self.play_move(*move)
                self._log("move", f"走子 {self._move_text(*move)}")
                if self.finished:
                    break
                if self.board.king_in_check(self.current_color):
                    print("将军！")
                if len(self.moves) % 5 == 0:
                    self._save_progress()
        except (EOFError, KeyboardInterrupt):
            self._save_progress()
            raise
        self._persist_result()
        self._save_progress()
        self._show()
        if self.winner is not None:
            print(f"对局结束，胜者: {self.winner.name}")
        return self.result
