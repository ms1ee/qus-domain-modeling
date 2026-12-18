"""Chinese chess (Xiangqi) battle module on a 9x10 board."""
import re
import time

from utils.console import ask, ExitRequested

ROWS = 10
COLS = 9
RED = "R"
BLACK = "B"
COLUMN_LETTERS = "ABCDEFGHI"
EMPTY_SYMBOL = "."
ALL_PIECE_CODES = frozenset("KAEHRCPkaehrcp")
PIECE_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
               "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒"}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
SIDE_NAMES = {RED: "红方", BLACK: "黑方"}
WIN_SCORE = 100000
SAVE_INTERVAL = 5
TIP_MIN_MOVES = 10
STYLE_SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "   "}
MOVE_PATTERN = re.compile(r"\s*([A-Ia-i])\s*(\d)\s*[-\s]?\s*([A-Ia-i])\s*(\d)\s*")

INITIAL_LAYOUT = {
    (0, 0): "r", (0, 1): "h", (0, 2): "e", (0, 3): "a", (0, 4): "k",
    (0, 5): "a", (0, 6): "e", (0, 7): "h", (0, 8): "r",
    (2, 1): "c", (2, 7): "c",
    (3, 0): "p", (3, 2): "p", (3, 4): "p", (3, 6): "p", (3, 8): "p",
    (6, 0): "P", (6, 2): "P", (6, 4): "P", (6, 6): "P", (6, 8): "P",
    (7, 1): "C", (7, 7): "C",
    (9, 0): "R", (9, 1): "H", (9, 2): "E", (9, 3): "A", (9, 4): "K",
    (9, 5): "A", (9, 6): "E", (9, 7): "H", (9, 8): "R",
}


def side_of(piece):
    return RED if piece.isupper() else BLACK


class XiangqiBoard:
    """9 columns x 10 rows. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank."""

    def __init__(self, empty=False):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if not empty:
            self.setup_initial_layout()

    def setup_initial_layout(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        for (row, col), piece in INITIAL_LAYOUT.items():
            self.grid[row][col] = piece

    def place_piece(self, row, col, piece):
        if piece is not None and piece not in ALL_PIECE_CODES:
            raise ValueError(f"unknown piece code: {piece}")
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, STYLE_SEPARATORS["standard"])
        lines = ["   " + sep.join(COLUMN_LETTERS)]
        for r in range(ROWS):
            cells = [self.grid[r][c] or EMPTY_SYMBOL for c in range(COLS)]
            lines.append(f"{9 - r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("   ---- 楚 河 ---- 汉 界 ----")
        lines.append("   (大写=红方 小写=黑方；行号 0 为红方底线，9 为黑方底线)")
        return "\n".join(lines)


class XiangqiGame:
    """A two-player Xiangqi match. Player1 plays Red (moves first), player2 plays Black."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_type = "xiangqi"
        self.board = XiangqiBoard()
        self.current_side = RED
        self.moves = []
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.finished = False
        self.forfeited = False
        self.winner = None

    @property
    def move_count(self):
        return len(self.moves)

    # ----- geometry and rule helpers -----
    @staticmethod
    def _in_bounds(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    @staticmethod
    def _in_palace(row, col, side):
        if not (0 <= row < ROWS and 3 <= col <= 5):
            return False
        if side == RED:
            return 7 <= row <= 9
        return 0 <= row <= 2

    @staticmethod
    def _crossed_river(row, side):
        return row <= 4 if side == RED else row >= 5

    @staticmethod
    def _on_own_side(row, side):
        return row >= 5 if side == RED else row <= 4

    @staticmethod
    def _opponent(side):
        return BLACK if side == RED else RED

    def _player_for(self, side):
        return self.player1 if side == RED else self.player2

    @staticmethod
    def _count_between(grid, fr, fc, tr, tc):
        count = 0
        if fr == tr:
            step = 1 if tc > fc else -1
            for col in range(fc + step, tc, step):
                if grid[fr][col] is not None:
                    count += 1
        else:
            step = 1 if tr > fr else -1
            for row in range(fr + step, tr, step):
                if grid[row][fc] is not None:
                    count += 1
        return count

    def _pseudo_legal(self, grid, fr, fc, tr, tc):
        """Movement rule check for one piece, ignoring whether its own king is left in check."""
        if not (self._in_bounds(fr, fc) and self._in_bounds(tr, tc)):
            return False
        if fr == tr and fc == tc:
            return False
        piece = grid[fr][fc]
        if piece is None:
            return False
        side = side_of(piece)
        target = grid[tr][tc]
        if target is not None and side_of(target) == side:
            return False
        dr = tr - fr
        dc = tc - fc
        adr = abs(dr)
        adc = abs(dc)
        kind = piece.upper()
        if kind == "K":
            return adr + adc == 1 and self._in_palace(tr, tc, side)
        if kind == "A":
            return adr == 1 and adc == 1 and self._in_palace(tr, tc, side)
        if kind == "E":
            if adr != 2 or adc != 2 or not self._on_own_side(tr, side):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
                return False
            if adr == 2:
                leg_row, leg_col = fr + dr // 2, fc
            else:
                leg_row, leg_col = fr, fc + dc // 2
            return grid[leg_row][leg_col] is None
        if kind == "R":
            if dr != 0 and dc != 0:
                return False
            return self._count_between(grid, fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(grid, fr, fc, tr, tc)
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if side == RED else 1
            if dr == forward and dc == 0:
                return True
            if dr == 0 and adc == 1 and self._crossed_river(fr, side):
                return True
            return False
        return False

    @staticmethod
    def _find_king(grid, side):
        king = "K" if side == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if grid[r][c] == king:
                    return (r, c)
        return None

    def _kings_face_each_other(self, grid):
        red_king = self._find_king(grid, RED)
        black_king = self._find_king(grid, BLACK)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        col = red_king[1]
        top, bottom = sorted((red_king[0], black_king[0]))
        for r in range(top + 1, bottom):
            if grid[r][col] is not None:
                return False
        return True

    def _is_attacked(self, grid, row, col, by_side):
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and side_of(piece) == by_side:
                    if self._pseudo_legal(grid, r, c, row, col):
                        return True
        return False

    def _in_check_on(self, grid, side):
        king = self._find_king(grid, side)
        if king is None:
            return False
        return self._is_attacked(grid, king[0], king[1], self._opponent(side))

    def _position_legal(self, grid, side):
        return not self._in_check_on(grid, side) and not self._kings_face_each_other(grid)

    @staticmethod
    def _apply(grid, fr, fc, tr, tc):
        new_grid = [line[:] for line in grid]
        new_grid[tr][tc] = new_grid[fr][fc]
        new_grid[fr][fc] = None
        return new_grid

    def _is_legal_after(self, grid, fr, fc, tr, tc, side):
        return self._position_legal(self._apply(grid, fr, fc, tr, tc), side)

    def _legal_moves(self, grid, side):
        moves = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or side_of(piece) != side:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._pseudo_legal(grid, r, c, tr, tc) and \
                                self._is_legal_after(grid, r, c, tr, tc, side):
                            moves.append((r, c, tr, tc))
        return moves

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        if not (self._in_bounds(from_row, from_col) and self._in_bounds(to_row, to_col)):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None or side_of(piece) != self.current_side:
            return False
        if not self._pseudo_legal(grid, from_row, from_col, to_row, to_col):
            return False
        return self._is_legal_after(grid, from_row, from_col, to_row, to_col, self.current_side)

    def has_legal_moves(self, side=None):
        side = side or self.current_side
        return bool(self._legal_moves(self.board.grid, side))

    def in_check(self, side=None):
        return self._in_check_on(self.board.grid, side or self.current_side)

    # ----- notation -----
    @staticmethod
    def _format_move(fr, fc, tr, tc):
        return f"{COLUMN_LETTERS[fc]}{9 - fr}-{COLUMN_LETTERS[tc]}{9 - tr}"

    @staticmethod
    def _parse_move(text):
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.fullmatch(text)
        if not match:
            return None
        fc = ord(match.group(1).upper()) - ord("A")
        fr = 9 - int(match.group(2))
        tc = ord(match.group(3).upper()) - ord("A")
        tr = 9 - int(match.group(4))
        return (fr, fc, tr, tc)

    def _sequence_string(self):
        return " ".join(self.moves)

    def _log(self, operation_type, details):
        if self.game_id is None or self.db_manager is None:
            return
        self.db_manager.insert_operation_log(self.game_id, operation_type, time.time(), details)

    def _save_progress(self):
        if self.game_id is None or self.db_manager is None:
            return
        self.db_manager.save_progress(self.game_id, self.move_count, self._sequence_string(),
                                      self._player_for(self.current_side).player_id, time.time())

    # ----- evaluation and tips (minimax, used only for late-game tips) -----
    def _evaluate(self, grid, root_side):
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None:
                    continue
                side = side_of(piece)
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P" and self._crossed_river(r, side):
                    value += 10
                score += value if side == root_side else -value
        return score

    def _minimax(self, grid, side, depth, root_side):
        if depth == 0:
            return self._evaluate(grid, root_side)
        moves = self._legal_moves(grid, side)
        if not moves:
            return -WIN_SCORE if side == root_side else WIN_SCORE
        maximizing = side == root_side
        best = None
        for fr, fc, tr, tc in moves:
            child = self._apply(grid, fr, fc, tr, tc)
            score = self._minimax(child, self._opponent(side), depth - 1, root_side)
            if best is None or (maximizing and score > best) or (not maximizing and score < best):
                best = score
        return best

    def search_best_move(self, side=None, depth=2):
        side = side or self.current_side
        best_move = None
        best_score = None
        for move in self._legal_moves(self.board.grid, side):
            child = self._apply(self.board.grid, *move)
            score = self._minimax(child, self._opponent(side), depth - 1, side)
            if best_score is None or score > best_score:
                best_score = score
                best_move = move
        return best_move, best_score

    def get_tip(self):
        """Tips are offered only in the late phase of the game (at least 10 moves played)."""
        if self.finished:
            return None
        if self.move_count < TIP_MIN_MOVES:
            return "提示功能仅在对局后期（已走满10步之后）开放。"
        move, score = self.search_best_move(self.current_side, depth=2)
        if move is None:
            return "当前没有合法走法。"
        return f"建议走法：{self._format_move(*move)}（minimax 深度2，评估分 {score:+d}）"

    # ----- rule actions -----
    def make_move(self, from_row, from_col, to_row, to_col):
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        grid = self.board.grid
        mover = self.current_side
        piece = grid[from_row][from_col]
        captured = grid[to_row][to_col]
        self.board.place_piece(to_row, to_col, piece)
        self.board.place_piece(from_row, from_col, None)
        notation = self._format_move(from_row, from_col, to_row, to_col)
        self.moves.append(notation)
        self.current_side = self._opponent(mover)
        detail = f"{SIDE_NAMES[mover]} {PIECE_NAMES[piece.upper() if mover == RED else piece]} {notation}"
        if captured is not None:
            detail += f" 吃{PIECE_NAMES[captured]}"
        self._log("move", detail)
        if not self.has_legal_moves(self.current_side):
            self._finish(self._player_for(mover), False)
        elif self.move_count % SAVE_INTERVAL == 0:
            self._save_progress()
        return True

    def forfeit(self, side=None):
        if self.finished:
            return False
        side = side or self.current_side
        self._log("forfeit", f"{SIDE_NAMES[side]} 认输")
        self._finish(self._player_for(self._opponent(side)), True)
        return True

    def _finish(self, winner, forfeited):
        self.finished = True
        self.winner = winner
        self.forfeited = forfeited
        self.end_time = time.time()
        if self.game_id is not None and self.db_manager is not None:
            if forfeited:
                self.db_manager.set_forfeited(self.game_id, True)
            winner_id = winner.player_id if winner is not None else None
            self.db_manager.finish_game(self.game_id, winner_id, self.end_time,
                                        self.move_count, self._sequence_string())
            self._log("finish", f"winner={winner_id} forfeited={forfeited}")

    def restore(self, move_sequence):
        tokens = move_sequence.split() if move_sequence else []
        for token in tokens:
            move = self._parse_move(token)
            if move is None or not self.make_move(*move):
                raise ValueError(f"无法恢复对局：非法走法 {token}")

    # ----- session flow -----
    def start(self):
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            self.game_type, self.player1.player_id, self.player2.player_id, self.start_time)
        self._log("start", f"{self.player1.name}(红) vs {self.player2.name}(黑)")
        return self._run_loop()

    def resume(self, game_id, move_sequence, start_time=None):
        self.restore(move_sequence)
        self.game_id = game_id
        self.start_time = start_time if start_time is not None else time.time()
        self.db_manager.mark_recovered(game_id)
        self._log("resume", f"recovered after {self.move_count} moves")
        return self._run_loop()

    def _display_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    def _print_status(self):
        print(self.board.render(self._display_style()))
        player = self._player_for(self.current_side)
        last = f"上一手: {self.moves[-1]}" if self.moves else "尚未走棋"
        print(f"第 {self.move_count + 1} 手 | 轮到 {player.name} ({SIDE_NAMES[self.current_side]}) | {last}")
        if self.in_check():
            print("当前处于被将军状态！")

    def _handle_input(self, text):
        lowered = text.lower()
        if lowered in ("认输", "forfeit"):
            self.forfeit()
        elif lowered in ("提示", "tip"):
            print(self.get_tip())
        elif lowered in ("帮助", "help"):
            print("走法格式：起点+终点，如 B2-E2（列 A-I，行 0-9）；命令：提示、认输、帮助、退出。")
        elif lowered in ("退出", "exit"):
            raise ExitRequested()
        else:
            move = self._parse_move(text)
            if move is None:
                print("走法格式无效，请使用如 B2-E2 的格式（列字母 A-I，行号 0-9）。")
                return
            if not self._is_valid_move(*move):
                print("该走法不合法（请检查棋子归属、走法规则，或是否导致被将军/王见面）。")
                return
            self.make_move(*move)

    def _print_result(self):
        if self.winner is None:
            return
        if self.forfeited:
            print(f"对局结束！{self.winner.name} 获胜（对方认输）。")
        else:
            print(f"对局结束！{self.winner.name} 获胜（对方无子可动，困毙）。")

    def _run_loop(self):
        print("=" * 40)
        print(f"中国象棋对局 #{self.game_id}：{self.player1.name}(红) vs {self.player2.name}(黑)")
        print("=" * 40)
        try:
            while not self.finished:
                self._print_status()
                text = ask("请输入走法(如 B2-E2)，或 提示/认输/帮助/退出: ").strip()
                self._handle_input(text)
        except ExitRequested:
            self._save_progress()
            self._log("suspend", "battle suspended by user")
            print("对局已保存，可在主菜单【继续对局】中恢复。")
            return False
        self._print_result()
        return True
