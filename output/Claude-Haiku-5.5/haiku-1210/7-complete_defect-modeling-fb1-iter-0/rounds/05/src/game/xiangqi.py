"""Chinese chess (xiangqi) rule engine and battle controller."""
import re
import time

from game.battle_log import BattleLog
from game.renderer import render_board

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
INITIAL_ROWS = {
    0: "rheakaehr",
    2: "-c-----c-",
    3: "p-p-p-p-p",
    6: "P-P-P-P-P",
    7: "-C-----C-",
    9: "RHEAKAEHR",
}
COL_LABELS = [chr(ord("a") + c) + " " for c in range(COLS)]
ROW_LABELS = [str(r) for r in range(ROWS)]
RIVER_LINE = "    楚 河          汉 界"
TIP_MIN_MOVES = 30
MATE_SCORE = 100000
UNDO_COMMANDS = ("undo", "悔棋")
FORFEIT_COMMANDS = ("forfeit", "认输")
QUIT_COMMANDS = ("quit", "exit", "save", "退出", "保存退出")
TIP_COMMANDS = ("tip", "提示")
HELP_COMMANDS = ("help", "帮助", "?")
HELP_TEXT = (
    "命令说明：\n"
    "  走子：起点列行 终点列行，例如 b2 b4 或 b2-b4（列 a-i，行 0-9，0 为黑方底线）\n"
    "  undo / 悔棋：撤销上一步（仅一步）\n"
    "  forfeit / 认输：认输并判对方获胜\n"
    "  tip / 提示：残局提示（至少 30 手后可用，基于两层极小化极大搜索）\n"
    "  quit / 退出：保存并返回主菜单，可通过“继续对战”恢复"
)
_MOVE_PATTERN = re.compile(r"\s*([a-iA-I])\s*(\d)\s*[-\s]?\s*([a-iA-I])\s*(\d)\s*")


def side_of(piece):
    return RED if piece.isupper() else BLACK


def _opponent(side):
    return BLACK if side == RED else RED


class XiangqiBoard:
    """9 columns x 10 rows; grid[row][col] is None or a piece code.

    Row 0 is Black's back rank, row 9 is Red's back rank.
    Uppercase codes are Red, lowercase are Black: K/k, A/a, E/e, H/h, R/r, C/c, P/p.
    """

    def __init__(self):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None for _ in range(COLS)] for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        self.grid = [[None for _ in range(COLS)] for _ in range(ROWS)]
        for r, layout in INITIAL_ROWS.items():
            for c, ch in enumerate(layout):
                self.grid[r][c] = None if ch == "-" else ch

    def place_piece(self, row, col, piece):
        if not (0 <= row < ROWS and 0 <= col < COLS):
            raise IndexError("position outside the board")
        self.grid[row][col] = piece

    def render(self, style):
        def cell(r, c):
            piece = self.grid[r][c]
            return PIECE_NAMES[piece] if piece else "+ "
        return render_board(ROWS, COLS, cell, style, COL_LABELS, ROW_LABELS,
                            extra_after={4: RIVER_LINE})


class XiangqiGame:
    """A xiangqi battle; player1 plays Red (moves first), player2 plays Black."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.current_side = RED
        self.history = []  # (fr, fc, tr, tc, moved, captured)
        self.tokens = []
        self.game_id = None
        self.start_time = None
        self.log = None
        self.finished = False
        self.winner_side = None
        self.result_text = ""
        self.warnings = []

    # ----------------------------------------------------------- geometry
    @staticmethod
    def _in_board(r, c):
        return 0 <= r < ROWS and 0 <= c < COLS

    @staticmethod
    def _in_palace(r, c, side):
        if not (3 <= c <= 5):
            return False
        return (0 <= r <= 2) if side == BLACK else (7 <= r <= 9)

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
        else:
            return -1
        return count

    def _player_of(self, side):
        return self.player1 if side == RED else self.player2

    # ------------------------------------------------------------- rules
    def _is_pseudo_valid(self, fr, fc, tr, tc):
        """Movement rule of the piece only (ignores whether own king is left in check)."""
        if not (self._in_board(fr, fc) and self._in_board(tr, tc)):
            return False
        if fr == tr and fc == tc:
            return False
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        target = grid[tr][tc]
        side = side_of(piece)
        if target is not None and side_of(target) == side:
            return False
        kind = piece.upper()
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)

        if kind == "K":
            if dc == 0 and target is not None and target.upper() == "K":
                # flying general: kings face each other on an open file
                return self._count_between(fr, fc, tr, tc) == 0
            return adr + adc == 1 and self._in_palace(tr, tc, side)
        if kind == "A":
            return adr == 1 and adc == 1 and self._in_palace(tr, tc, side)
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if (side == RED and tr < 5) or (side == BLACK and tr > 4):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if (adr, adc) == (2, 1):
                leg = (fr + dr // 2, fc)
            elif (adr, adc) == (1, 2):
                leg = (fr, fc + dc // 2)
            else:
                return False
            return grid[leg[0]][leg[1]] is None
        if kind == "R":
            if dr != 0 and dc != 0:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(fr, fc, tr, tc)
            return between == 0 if target is None else between == 1
        if kind == "P":
            if adr + adc != 1:
                return False
            forward = -1 if side == RED else 1
            if dr == forward and dc == 0:
                return True
            crossed = fr <= 4 if side == RED else fr >= 5
            return crossed and dr == 0 and adc == 1
        return False

    def _find_king(self, side):
        code = "K" if side == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.board.grid[r][c] == code:
                    return r, c
        return None

    def _is_in_check(self, side):
        """True when the side's king exists and is attacked. A missing king is not 'in check'."""
        king = self._find_king(side)
        if king is None:
            return False
        kr, kc = king
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and side_of(piece) != side and self._is_pseudo_valid(r, c, kr, kc):
                    return True
        return False

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not self._is_pseudo_valid(from_row, from_col, to_row, to_col):
            return False
        grid = self.board.grid
        moved = grid[from_row][from_col]
        captured = grid[to_row][to_col]
        grid[to_row][to_col] = moved
        grid[from_row][from_col] = None
        try:
            in_check = self._is_in_check(side_of(moved))
        finally:
            grid[from_row][from_col] = moved
            grid[to_row][to_col] = captured
        return not in_check

    def legal_moves(self, side):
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

    # ---------------------------------------------------- move utilities
    @staticmethod
    def parse_move(text):
        """Parses 'b2 b4', 'b2b4' or 'b2-b4' into (fr, fc, tr, tc); None when invalid."""
        if not isinstance(text, str):
            return None
        match = _MOVE_PATTERN.fullmatch(text)
        if not match:
            return None
        fc = ord(match.group(1).lower()) - ord("a")
        fr = int(match.group(2))
        tc = ord(match.group(3).lower()) - ord("a")
        tr = int(match.group(4))
        if not (ROWS > fr >= 0 and ROWS > tr >= 0 and COLS > fc >= 0 and COLS > tc >= 0):
            return None
        return fr, fc, tr, tc

    @staticmethod
    def token(fr, fc, tr, tc):
        return f"{chr(ord('a') + fc)}{fr}-{chr(ord('a') + tc)}{tr}"

    def _raw_move(self, fr, fc, tr, tc):
        grid = self.board.grid
        moved = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = moved
        grid[fr][fc] = None
        return moved, captured

    def _raw_undo(self, fr, fc, tr, tc, moved, captured):
        grid = self.board.grid
        grid[fr][fc] = moved
        grid[tr][tc] = captured

    def _play(self, fr, fc, tr, tc):
        """Applies a validated move. Returns a terminal reason or None."""
        moved, captured = self._raw_move(fr, fc, tr, tc)
        mover = side_of(moved)
        self.history.append((fr, fc, tr, tc, moved, captured))
        self.tokens.append(self.token(fr, fc, tr, tc))
        self.current_side = _opponent(mover)
        self.warnings = []
        if captured is not None and captured.upper() == "K":
            self.winner_side = mover
            return "general captured"
        if not self.legal_moves(self.current_side):
            self.winner_side = mover
            if self._is_in_check(self.current_side):
                return "checkmate"
            return "opponent has no legal move"
        if self._is_in_check(self.current_side):
            self.warnings.append("【提示】将军！")
        return None

    # --------------------------------------------------------- evaluation
    def _evaluate(self, side):
        score = 0
        for row in self.board.grid:
            for piece in row:
                if piece is None:
                    continue
                value = PIECE_VALUES[piece.upper()]
                score += value if side_of(piece) == side else -value
        return score

    def _negamax(self, side, depth):
        if depth == 0:
            return self._evaluate(side)
        moves = self.legal_moves(side)
        if not moves:
            return -MATE_SCORE
        best = None
        for fr, fc, tr, tc in moves:
            moved, captured = self._raw_move(fr, fc, tr, tc)
            try:
                if captured is not None and captured.upper() == "K":
                    score = MATE_SCORE
                else:
                    score = -self._negamax(_opponent(side), depth - 1)
            finally:
                self._raw_undo(fr, fc, tr, tc, moved, captured)
            if best is None or score > best:
                best = score
        return best

    def get_tip(self):
        """Two-ply minimax suggestion for the side to move (late-game only).

        Returns ((fr, fc, tr, tc), score) or None when unavailable.
        """
        if len(self.tokens) < TIP_MIN_MOVES:
            return None
        side = self.current_side
        opponent = _opponent(side)
        best_move, best_score = None, None
        for fr, fc, tr, tc in self.legal_moves(side):
            moved, captured = self._raw_move(fr, fc, tr, tc)
            try:
                if captured is not None and captured.upper() == "K":
                    score = MATE_SCORE
                else:
                    score = -self._negamax(opponent, 1)
            finally:
                self._raw_undo(fr, fc, tr, tc, moved, captured)
            if best_score is None or score > best_score:
                best_move, best_score = (fr, fc, tr, tc), score
        if best_move is None:
            return None
        return best_move, best_score

    # ---------------------------------------------------------- lifecycle
    def start(self):
        if self.game_id is not None:
            return
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time)
        self.log = BattleLog(self.db, self.game_id)
        self.log.log_operation("start", f"红方 {self.player1.name} vs 黑方 {self.player2.name}")
        self.config_manager.set_unfinished_battle(self.game_id)

    def resume(self, game_id, start_time, tokens):
        self.game_id = game_id
        self.start_time = start_time
        self.log = BattleLog(self.db, game_id)
        for token in tokens:
            parsed = self.parse_move(token)
            if parsed is None or not self._is_valid_move(*parsed):
                raise ValueError(f"invalid recorded move: {token}")
            reason = self._play(*parsed)
            if reason is not None:
                self.finished = True
                break
        self.config_manager.set_unfinished_battle(game_id)

    def make_move(self, fr, fc, tr, tc):
        """Makes a validated move. Returns True when the battle is finished."""
        if self.finished:
            raise RuntimeError("the battle is already finished")
        token = self.token(fr, fc, tr, tc)
        reason = self._play(fr, fc, tr, tc)
        self.log.record_move(len(self.tokens), token)
        if reason is not None:
            self._finish(self.winner_side, reason)
            return True
        return False

    def undo(self):
        """Undoes only the last move."""
        if not self.history or self.finished:
            return False
        fr, fc, tr, tc, moved, captured = self.history.pop()
        self._raw_undo(fr, fc, tr, tc, moved, captured)
        self.tokens.pop()
        self.current_side = side_of(moved)
        self.warnings = []
        self.log.undo_last(len(self.tokens) + 1)
        self.log.log_operation("undo", self.token(fr, fc, tr, tc))
        return True

    def forfeit(self):
        if self.finished:
            return
        loser = self.current_side
        self._finish(_opponent(loser), f"{self._player_of(loser).name} 认输")

    def _finish(self, winner_side, reason):
        self.finished = True
        self.winner_side = winner_side
        winner_id = self._player_of(winner_side).player_id if winner_side else None
        end_time = time.time()
        self.log.log_operation("finish", reason)
        self.log.flush()
        self.db.finish_game(self.game_id, winner_id, end_time, len(self.tokens), " ".join(self.tokens))
        self.config_manager.set_unfinished_battle(None)
        if winner_side is None:
            self.result_text = f"对战结束：平局。（{reason}）"
        else:
            self.result_text = f"对战结束：{self._player_of(winner_side).name} 获胜！（{reason}）"

    def suspend(self):
        if self.finished or self.log is None:
            return
        self.log.flush()
        self.log.log_operation("suspend", f"手数 {len(self.tokens)}")
        self.config_manager.set_unfinished_battle(self.game_id)

    # --------------------------------------------------------- interaction
    def _side_label(self, side):
        return "红方" if side == RED else "黑方"

    def run(self):
        if self.game_id is None:
            self.start()
        print("\n=== 中国象棋对战 ===  输入 help 查看命令")
        while not self.finished:
            print(self.board.render(self.config_manager.board_style))
            print(f"当前手数: {len(self.tokens)}  轮到: {self._side_label(self.current_side)}")
            for message in self.warnings:
                print(message)
            text = input(f"[{self._side_label(self.current_side)}] 请走子: ").strip()
            if not text:
                continue
            command = text.lower()
            if command in UNDO_COMMANDS:
                print("已悔棋。" if self.undo() else "当前没有可以悔的棋。")
                continue
            if command in FORFEIT_COMMANDS:
                self.forfeit()
                continue
            if command in QUIT_COMMANDS:
                self.suspend()
                return "suspended"
            if command in TIP_COMMANDS:
                if len(self.tokens) < TIP_MIN_MOVES:
                    print(f"残局提示在至少 {TIP_MIN_MOVES} 手后开放，当前 {len(self.tokens)} 手。")
                else:
                    tip = self.get_tip()
                    if tip is None:
                        print("没有可供提示的走法。")
                    else:
                        (fr, fc, tr, tc), score = tip
                        print(f"建议走法: {self.token(fr, fc, tr, tc)}（评估分 {score}）")
                continue
            if command in HELP_COMMANDS:
                print(HELP_TEXT)
                continue
            parsed = self.parse_move(text)
            if parsed is None:
                print("走法格式错误，请使用如 b2 b4 或 b2-b4 的格式（列 a-i，行 0-9）。")
                continue
            fr, fc, tr, tc = parsed
            piece = self.board.grid[fr][fc]
            if piece is None or side_of(piece) != self.current_side:
                print("起点没有属于你的棋子，请重新输入。")
                continue
            if not self._is_valid_move(fr, fc, tr, tc):
                print("非法走法：不符合该棋子的走法规则，或会导致己方被将军。")
                continue
            self.make_move(fr, fc, tr, tc)
        print(self.board.render(self.config_manager.board_style))
        print(self.result_text)
        return "finished"
