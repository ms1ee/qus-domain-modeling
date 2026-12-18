"""Chinese Chess (Xiangqi) battle module."""

import time

from data.battle_cache import BattleCache
from game.minimax import MinimaxEvaluator
from utils.config import DEFAULT_BOARD_STYLE

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
SIDE_NAMES = {RED: "红方", BLACK: "黑方"}
PIECE_TYPES = {
    "K": "帅/将", "A": "仕/士", "E": "相/象", "H": "马",
    "R": "车", "C": "炮", "P": "兵/卒",
}
VALID_PIECE_CODES = set("KAEHRCPkaehrcp")
COLUMN_LETTERS = "abcdefghi"
EMPTY_SYMBOL = "+"
RIVER_TEXT = "楚  河          汉  界"
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
TIP_MIN_MOVES = 40  # tips are offered only in the closing phase of a battle


def side_of(piece):
    return RED if piece.isupper() else BLACK


def opponent_of(side):
    return BLACK if side == RED else RED


def in_palace(row, col, side):
    if not (3 <= col <= 5):
        return False
    return 7 <= row <= 9 if side == RED else 0 <= row <= 2


class XiangqiBoard:
    """10 rows x 9 columns. grid[row][col]; row 0 is Black's back rank."""

    def __init__(self):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        layout = {
            0: "rheakaehr",
            2: " c     c ",
            3: "p p p p p",
            6: "P P P P P",
            7: " C     C ",
            9: "RHEAKAEHR",
        }
        for row, text in layout.items():
            for col, code in enumerate(text):
                self.grid[row][col] = None if code == " " else code

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece code at (row, col); None clears the cell."""
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of board: ({row}, {col})")
        if piece is not None and piece not in VALID_PIECE_CODES:
            raise ValueError(f"invalid piece code: {piece}")
        self.grid[row][col] = piece

    def find_king(self, side):
        target = "K" if side == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return r, c
        return None

    def render(self, style=DEFAULT_BOARD_STYLE):
        sep = STYLE_SEPARATORS.get(style, STYLE_SEPARATORS[DEFAULT_BOARD_STYLE])
        lines = ["   " + "".join(letter + sep for letter in COLUMN_LETTERS).rstrip()]
        for r in range(ROWS):
            cells = "".join((self.grid[r][c] or EMPTY_SYMBOL) + sep for c in range(COLS))
            lines.append((f"{r:>2} " + cells).rstrip())
            if r == 4:
                lines.append("   " + RIVER_TEXT)
            if style == "expanded":
                lines.append("")
        return "\n".join(lines)


class XiangqiGame:
    """Two-player Xiangqi. Player1 plays Red (moves first), player2 plays Black."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.current_side = RED
        self.moves = []  # list of (fr, fc, tr, tc, piece, captured)
        self.is_stalemate = False
        self.winner = None
        self.winner_side = None
        self.finished = False
        self.forfeited = False
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.cache = None
        self.operation_log = []
        self.evaluator = MinimaxEvaluator(search_depth=2)
        self.last_tip = None
        self.suspended = False
        self._closed = False

    # ------------------------------------------------------------------
    # State helpers
    # ------------------------------------------------------------------
    def _style(self):
        if self.config_manager is None:
            return DEFAULT_BOARD_STYLE
        return self.config_manager.get_board_style()

    def _persisting(self):
        return self.db_manager is not None and self.game_id is not None and self.cache is not None

    def player_for_side(self, side):
        return self.player1 if side == RED else self.player2

    def current_player(self):
        return self.player_for_side(self.current_side)

    @staticmethod
    def _format_move(fr, fc, tr, tc):
        return f"{COLUMN_LETTERS[fc]}{fr}{COLUMN_LETTERS[tc]}{tr}"

    def move_notations(self):
        return [self._format_move(m[0], m[1], m[2], m[3]) for m in self.moves]

    @staticmethod
    def parse_move(text):
        """Parse 'b2b4' (also 'b2 b4' or 'b2-b4') into (fr, fc, tr, tc) or None."""
        if not isinstance(text, str):
            return None
        cleaned = text.strip().lower().replace(" ", "").replace("-", "")
        if len(cleaned) != 4:
            return None
        if cleaned[0] not in COLUMN_LETTERS or cleaned[2] not in COLUMN_LETTERS:
            return None
        if not (cleaned[1].isdigit() and cleaned[3].isdigit()):
            return None
        return (int(cleaned[1]), COLUMN_LETTERS.index(cleaned[0]),
                int(cleaned[3]), COLUMN_LETTERS.index(cleaned[2]))

    def _log(self, operation, details):
        self.operation_log.append((time.time(), operation, details))
        if self._persisting():
            self.db_manager.add_operation_log(self.game_id, operation, details)

    # ------------------------------------------------------------------
    # Rule engine
    # ------------------------------------------------------------------
    def _count_between(self, fr, fc, tr, tc):
        """Number of pieces strictly between two squares on a line, -1 if not a line."""
        grid = self.board.grid
        if fr == tr and fc != tc:
            step = 1 if tc > fc else -1
            return sum(1 for c in range(fc + step, tc, step) if grid[fr][c] is not None)
        if fc == tc and fr != tr:
            step = 1 if tr > fr else -1
            return sum(1 for r in range(fr + step, tr, step) if grid[r][fc] is not None)
        return -1

    def _pseudo_legal(self, fr, fc, tr, tc):
        """Movement rule check ignoring whether the mover's own king is exposed."""
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None or (fr, fc) == (tr, tc):
            return False
        target = grid[tr][tc]
        side = side_of(piece)
        if target is not None and side_of(target) == side:
            return False
        dr, dc = tr - fr, tc - fc
        kind = piece.upper()
        if kind == "K":
            return in_palace(tr, tc, side) and abs(dr) + abs(dc) == 1
        if kind == "A":
            return in_palace(tr, tc, side) and abs(dr) == 1 and abs(dc) == 1
        if kind == "E":
            if abs(dr) != 2 or abs(dc) != 2:
                return False
            if (side == RED and tr < 5) or (side == BLACK and tr > 4):
                return False  # elephants cannot cross the river
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if abs(dr) == 2 and abs(dc) == 1:
                leg = (fr + dr // 2, fc)
            elif abs(dr) == 1 and abs(dc) == 2:
                leg = (fr, fc + dc // 2)
            else:
                return False
            return grid[leg[0]][leg[1]] is None
        if kind == "R":
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            between = self._count_between(fr, fc, tr, tc)
            if between < 0:
                return False
            return between == 0 if target is None else between == 1
        if kind == "P":
            forward = -1 if side == RED else 1
            crossed = fr <= 4 if side == RED else fr >= 5
            if dc == 0 and dr == forward:
                return True
            return crossed and dr == 0 and abs(dc) == 1
        return False

    def _find_pieces(self, side):
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is not None and side_of(piece) == side:
                    yield r, c

    def _kings_face(self):
        red_king = self.board.find_king(RED)
        black_king = self.board.find_king(BLACK)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        return self._count_between(red_king[0], red_king[1], black_king[0], black_king[1]) == 0

    def in_check(self, side):
        king = self.board.find_king(side)
        if king is None:
            return False
        kr, kc = king
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is not None and side_of(piece) == opponent_of(side):
                    if self._pseudo_legal(r, c, kr, kc):
                        return True
        return False

    def _exposes_own_king(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        side = side_of(piece)
        grid[tr][tc] = piece
        grid[fr][fc] = None
        try:
            return self.in_check(side) or self._kings_face()
        finally:
            grid[fr][fc] = piece
            grid[tr][tc] = captured

    def _is_legal(self, fr, fc, tr, tc):
        if not self._pseudo_legal(fr, fc, tr, tc):
            return False
        return not self._exposes_own_king(fr, fc, tr, tc)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return False
        piece = self.board.get(from_row, from_col)
        if piece is None or side_of(piece) != self.current_side:
            return False
        return self._is_legal(from_row, from_col, to_row, to_col)

    def legal_moves(self, side=None):
        side = side or self.current_side
        moves = []
        for fr, fc in list(self._find_pieces(side)):
            for tr in range(ROWS):
                for tc in range(COLS):
                    if self._is_legal(fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
        return moves

    def has_legal_move(self, side=None):
        side = side or self.current_side
        for fr, fc in list(self._find_pieces(side)):
            for tr in range(ROWS):
                for tc in range(COLS):
                    if self._is_legal(fr, fc, tr, tc):
                        return True
        return False

    # Raw move helpers used by the minimax evaluator.
    def _raw_move(self, move):
        fr, fc, tr, tc = move
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def _raw_undo(self, move, captured):
        fr, fc, tr, tc = move
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured

    # ------------------------------------------------------------------
    # Moves
    # ------------------------------------------------------------------
    def _apply_move(self, fr, fc, tr, tc):
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        mover = self.current_side
        grid[tr][tc] = piece
        grid[fr][fc] = None
        self.moves.append((fr, fc, tr, tc, piece, captured))
        self.current_side = opponent_of(mover)
        self.is_stalemate = False
        if not self.has_legal_move(self.current_side):
            # No legal move (checkmate or stalemate) means the side to move loses.
            self.finished = True
            self.winner_side = mover
            self.winner = self.player_for_side(mover)
            self.is_stalemate = not self.in_check(self.current_side)
            self.end_time = time.time()
        return True

    def make_move(self, from_row, from_col, to_row, to_col):
        if not self._apply_move(from_row, from_col, to_row, to_col):
            return False
        if self._persisting():
            self.cache.add_move(self.move_notations())
        if self.finished:
            self._record_end()
        return True

    def replay(self, notations):
        for text in notations:
            parsed = self.parse_move(text)
            if parsed is None or not self._apply_move(*parsed):
                raise ValueError(f"非法走法记录: {text}")
        return len(self.moves)

    def forfeit(self):
        if self.finished:
            return False
        loser = self.current_side
        self.winner_side = opponent_of(loser)
        self.winner = self.player_for_side(self.winner_side)
        self.forfeited = True
        self.finished = True
        self.end_time = time.time()
        self._log("forfeit", f"{SIDE_NAMES[loser]} 认输")
        self._record_end()
        return True

    def tip(self):
        """Minimax suggestion; only available in the closing phase of a battle."""
        if self.finished:
            return "对局已经结束，无法提供提示。"
        if len(self.moves) < TIP_MIN_MOVES:
            return f"提示功能仅在对局后期（第 {TIP_MIN_MOVES} 手起）开放。"
        best, score = self.evaluator.best_move(self, self.current_side)
        if best is None:
            return "当前无合法走法。"
        self.last_tip = best
        return (f"建议走法: {self._format_move(*best)} "
                f"(评估分数 {score:+.0f}, 仅供参考)")

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def attach_record(self, game_id, start_time=None):
        self.game_id = game_id
        self.start_time = start_time or time.time()
        if self.db_manager is not None:
            self.cache = BattleCache(self.db_manager, game_id)

    def create_record(self):
        if self.db_manager is None or self.game_id is not None:
            return
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.cache = BattleCache(self.db_manager, self.game_id)
        self._log("start", f"{self.player1.name}(红) vs {self.player2.name}(黑)")

    def _record_end(self):
        if self._closed or not self._persisting():
            return
        notations = self.move_notations()
        if self.end_time is None:
            self.end_time = time.time()
        self.cache.flush(notations)
        winner_id = self.winner.player_id if self.winner else None
        self.db_manager.finish_game(self.game_id, winner_id, self.end_time, len(notations), notations)
        self._closed = True

    def suspend(self):
        self.suspended = True
        if self._persisting() and not self.finished:
            self._log("suspend", f"第 {len(self.moves)} 手后保存退出")
            self.cache.flush(self.move_notations())

    # ------------------------------------------------------------------
    # Interaction
    # ------------------------------------------------------------------
    @staticmethod
    def _print_help():
        print("走法格式: 起点列行 终点列行，如 b2b4（列 a-i，行 0-9，行0为黑方底线）")
        print("命令: tip 提示(后期开放) | resign 认输 | quit 保存并返回 | help 帮助")

    def _print_result(self):
        if self.winner is not None:
            suffix = "（对方认输）" if self.forfeited else ""
            if self.is_stalemate:
                reason = "（对方无子可动，困毙）"
            else:
                reason = "（将死对方）" if not self.forfeited else ""
            print(f"对局结束：{self.winner.name}（{SIDE_NAMES[self.winner_side]}）获胜{suffix}{reason}")
        else:
            print("对局结束。")

    def run(self):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.create_record()
        if self.finished:
            self._record_end()
            self._print_result()
            return "finished"
        print("\n===== 中国象棋对局 =====")
        self._print_help()
        while not self.finished:
            print()
            print(self.board.render(self._style()))
            side = self.current_side
            print(f"第 {len(self.moves) + 1} 手 | 轮到 {self.current_player().name}（{SIDE_NAMES[side]}）")
            if self.in_check(side):
                print("当前处于被将军状态！")
            try:
                raw = input("请输入走法或命令: ")
            except (EOFError, KeyboardInterrupt):
                print()
                self.suspend()
                return "suspended"
            command = raw.strip().lower()
            if not command:
                continue
            if command == "help":
                self._print_help()
                continue
            if command in ("quit", "exit", "save"):
                self.suspend()
                print("对局已保存，返回主菜单。")
                return "suspended"
            if command in ("resign", "forfeit"):
                self.forfeit()
                continue
            if command == "tip":
                print(self.tip())
                continue
            parsed = self.parse_move(raw)
            if parsed is None:
                print("走法格式错误，请输入如 b2b4 的走法。")
                continue
            if not self.make_move(*parsed):
                print("非法走法，请检查棋子规则、阻挡关系及是否会使己方将帅被将军。")
                continue
            if not self.finished and self.in_check(self.current_side):
                print("将军！")
        print(self.board.render(self._style()))
        self._print_result()
        return "finished"
