"""Chinese chess (xiangqi) rule engine, minimax hints and battle loop."""

import re
import time

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COLUMN_LETTERS = "abcdefghi"
INITIAL_BACK_RANK = "RHEAKAEHR"
RED_PALACE_ROWS = (7, 8, 9)
BLACK_PALACE_ROWS = (0, 1, 2)
PALACE_COLS = (3, 4, 5)
MATERIAL_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400,
                   "R": 900, "C": 450, "P": 100}
CHECKMATE_SCORE = 100000
SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "   "}
CACHE_INTERVAL = 5
_MOVE_PATTERN = re.compile(r"^([a-iA-I])(\d)([a-iA-I])(\d)$")


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def piece_color(piece):
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def in_palace(row, col, color):
    rows = RED_PALACE_ROWS if color == RED else BLACK_PALACE_ROWS
    return row in rows and col in PALACE_COLS


def on_own_side(row, color):
    """True if the row lies on the given color's half of the board."""
    return row >= 5 if color == RED else row <= 4


def has_crossed_river(row, color):
    return row <= 4 if color == RED else row >= 5


def find_king(grid, color):
    code = "K" if color == RED else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == code:
                return r, c
    return None


def kings_face(grid):
    """True if both generals stand on the same file with no piece between them."""
    red_king = find_king(grid, RED)
    black_king = find_king(grid, BLACK)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    low, high = sorted((red_king[0], black_king[0]))
    for r in range(low + 1, high):
        if grid[r][red_king[1]] is not None:
            return False
    return True


def parse_move(text):
    """Parse e.g. 'b2e2' or 'b2 e2' into (from_row, from_col, to_row, to_col)."""
    if not isinstance(text, str):
        return None
    cleaned = re.sub(r"[\s\-]", "", text)
    match = _MOVE_PATTERN.match(cleaned)
    if not match:
        return None
    from_col = COLUMN_LETTERS.index(match.group(1).lower())
    from_row = int(match.group(2))
    to_col = COLUMN_LETTERS.index(match.group(3).lower())
    to_row = int(match.group(4))
    if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
        return None
    return from_row, from_col, to_row, to_col


def format_move(from_row, from_col, to_row, to_col):
    return "%s%d%s%d" % (COLUMN_LETTERS[from_col], from_row,
                         COLUMN_LETTERS[to_col], to_row)


class XiangqiBoard:
    """10x9 board. grid[row][col]: None = empty, uppercase = Red, lowercase = Black.

    Row 0 is Black's back rank, row 9 is Red's back rank.
    Codes: K king, A advisor, E elephant, H horse, R chariot, C cannon, P soldier.
    """

    def __init__(self, empty=False):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if not empty:
            self.setup_initial_position()

    def setup_initial_position(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        for col, code in enumerate(INITIAL_BACK_RANK):
            self.grid[0][col] = code.lower()
            self.grid[9][col] = code
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def place_piece(self, row, col, piece):
        if not in_bounds(row, col):
            raise ValueError("position out of bounds")
        self.grid[row][col] = piece if piece else None

    def get_piece(self, row, col):
        if not in_bounds(row, col):
            return None
        return self.grid[row][col]

    def find_king(self, color):
        return find_king(self.grid, color)

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, SEPARATORS["standard"])
        lines = ["   " + sep.join(COLUMN_LETTERS)]
        for row in range(ROWS):
            cells = [cell if cell else "." for cell in self.grid[row]]
            lines.append("%2d " % row + sep.join(cells))
            if row == 4:
                lines.append("   ~~~~~~~~ 楚 河 ～～ 汉 界 ~~~~~~~~")
            if style == "expanded" and row < ROWS - 1 and row != 4:
                lines.append("")
        return "\n".join(lines)


class XiangqiGame:
    """A xiangqi battle. player1 plays Red (moves first), player2 plays Black."""

    HELP_TEXT = (
        "命令说明: 输入走法如 b2e2（列a-i，行0-9，表示从b2到e2）; undo 撤销上一步;\n"
        "          resign 认输; tip 极小极大提示; log 操作日志; help 帮助; exit 暂存退出"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.current_side = RED
        self.game_id = None
        self.history = []   # (from_row, from_col, to_row, to_col, moved, captured)
        self.operation_log = []
        self.start_time = None
        self.finished = False
        self.winner = None
        self.result = None

    # ----- helpers --------------------------------------------------------

    def _player_for(self, color):
        return self.player1 if color == RED else self.player2

    def current_player(self):
        return self._player_for(self.current_side)

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def _log(self, message):
        self.operation_log.append("[%s] %s" % (time.strftime("%H:%M:%S"), message))

    def _pattern_ok(self, grid, from_row, from_col, to_row, to_col):
        """Check the movement pattern of the piece at the origin (no self-check test)."""
        if not in_bounds(from_row, from_col) or not in_bounds(to_row, to_col):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        color = piece_color(piece)
        target = grid[to_row][to_col]
        if target is not None and piece_color(target) == color:
            return False
        kind = piece.upper()
        d_row = to_row - from_row
        d_col = to_col - from_col
        abs_row, abs_col = abs(d_row), abs(d_col)

        if kind == "K":
            return in_palace(to_row, to_col, color) and abs_row + abs_col == 1
        if kind == "A":
            return in_palace(to_row, to_col, color) and abs_row == 1 and abs_col == 1
        if kind == "E":
            if abs_row != 2 or abs_col != 2:
                return False
            if not on_own_side(to_row, color):
                return False
            return grid[from_row + d_row // 2][from_col + d_col // 2] is None
        if kind == "H":
            if not ((abs_row == 2 and abs_col == 1) or (abs_row == 1 and abs_col == 2)):
                return False
            if abs_row == 2:
                leg_row, leg_col = from_row + d_row // 2, from_col
            else:
                leg_row, leg_col = from_row, from_col + d_col // 2
            return grid[leg_row][leg_col] is None
        if kind == "R":
            if d_row != 0 and d_col != 0:
                return False
            return self._count_between(grid, from_row, from_col, to_row, to_col) == 0
        if kind == "C":
            if d_row != 0 and d_col != 0:
                return False
            between = self._count_between(grid, from_row, from_col, to_row, to_col)
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if color == RED else 1
            if d_row == forward and d_col == 0:
                return True
            if d_row == 0 and abs_col == 1 and has_crossed_river(from_row, color):
                return True
            return False
        return False

    @staticmethod
    def _count_between(grid, from_row, from_col, to_row, to_col):
        count = 0
        if from_row == to_row:
            step = 1 if to_col > from_col else -1
            for col in range(from_col + step, to_col, step):
                if grid[from_row][col] is not None:
                    count += 1
        elif from_col == to_col:
            step = 1 if to_row > from_row else -1
            for row in range(from_row + step, to_row, step):
                if grid[row][from_col] is not None:
                    count += 1
        return count

    def _in_check(self, grid, color):
        king = find_king(grid, color)
        if king is None:
            return False
        king_row, king_col = king
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and piece_color(piece) != color:
                    if self._pattern_ok(grid, r, c, king_row, king_col):
                        return True
        return False

    def _is_safe_for(self, grid, color):
        if kings_face(grid):
            return False
        return not self._in_check(grid, color)

    def _leaves_safe(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        piece = grid[from_row][from_col]
        captured = grid[to_row][to_col]
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        try:
            return self._is_safe_for(grid, piece_color(piece))
        finally:
            grid[from_row][from_col] = piece
            grid[to_row][to_col] = captured

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality check: movement pattern, target, and no self-check/face-to-face."""
        grid = self.board.grid
        if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        if not self._pattern_ok(grid, from_row, from_col, to_row, to_col):
            return False
        return self._leaves_safe(from_row, from_col, to_row, to_col)

    def legal_moves(self, color):
        grid = self.board.grid
        moves = []
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or piece_color(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._pattern_ok(grid, fr, fc, tr, tc) and \
                                self._leaves_safe(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    # ----- move execution -------------------------------------------------

    def make_move(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        moved = grid[from_row][from_col]
        captured = grid[to_row][to_col]
        grid[to_row][to_col] = moved
        grid[from_row][from_col] = None
        self.history.append((from_row, from_col, to_row, to_col, moved, captured))
        self.current_side = opposite(piece_color(moved))
        return captured

    def undo_last_move(self):
        if not self.history:
            return False
        from_row, from_col, to_row, to_col, moved, captured = self.history.pop()
        grid = self.board.grid
        grid[from_row][from_col] = moved
        grid[to_row][to_col] = captured
        self.current_side = piece_color(moved)
        return True

    def _apply_raw(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        moved = grid[from_row][from_col]
        captured = grid[to_row][to_col]
        grid[to_row][to_col] = moved
        grid[from_row][from_col] = None
        return moved, captured

    def _revert_raw(self, from_row, from_col, to_row, to_col, moved, captured):
        grid = self.board.grid
        grid[from_row][from_col] = moved
        grid[to_row][to_col] = captured

    def move_sequence_text(self):
        return " ".join(format_move(fr, fc, tr, tc)
                        for fr, fc, tr, tc, _, _ in self.history)

    def restore_from_sequence(self, game_id, move_sequence):
        """Replay a cached move sequence. Returns the number of restored moves."""
        self.game_id = game_id
        self.board = XiangqiBoard()
        self.current_side = RED
        self.history = []
        for token in (move_sequence or "").split():
            move = parse_move(token)
            if move is None:
                continue
            fr, fc, tr, tc = move
            piece = self.board.grid[fr][fc]
            if piece is None or piece_color(piece) != self.current_side:
                continue
            if not self._is_valid_move(fr, fc, tr, tc):
                continue
            self.make_move(fr, fc, tr, tc)
        self._log("从缓存恢复对局，已有 %d 手" % len(self.history))
        return len(self.history)

    # ----- evaluation and minimax (hints only) ----------------------------

    def evaluate(self, color):
        """Static evaluation from the perspective of `color`."""
        score = 0
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                side = piece_color(piece)
                value = MATERIAL_VALUES[kind]
                if kind == "P" and has_crossed_river(r, side):
                    value += 100
                if 3 <= c <= 5:
                    value += 5
                score += value if side == RED else -value
        return score if color == RED else -score

    def _negamax(self, color, depth, alpha, beta):
        if find_king(self.board.grid, color) is None:
            return -CHECKMATE_SCORE
        moves = self.legal_moves(color)
        if not moves:
            return -CHECKMATE_SCORE
        if depth <= 0:
            return self.evaluate(color)
        best = float("-inf")
        for fr, fc, tr, tc in moves:
            moved, captured = self._apply_raw(fr, fc, tr, tc)
            score = -self._negamax(opposite(color), depth - 1, -beta, -alpha)
            self._revert_raw(fr, fc, tr, tc, moved, captured)
            if score > best:
                best = score
            if best > alpha:
                alpha = best
            if alpha >= beta:
                break
        return best

    def get_hint(self, depth=2):
        """Minimax suggestion for the side to move. Returns (move, score) or (None, None)."""
        side = self.current_side
        best_move = None
        best_score = float("-inf")
        for fr, fc, tr, tc in self.legal_moves(side):
            moved, captured = self._apply_raw(fr, fc, tr, tc)
            score = -self._negamax(opposite(side), depth - 1, float("-inf"), float("inf"))
            self._revert_raw(fr, fc, tr, tc, moved, captured)
            if score > best_score:
                best_score = score
                best_move = (fr, fc, tr, tc)
        if best_move is None:
            return None, None
        return best_move, best_score

    # ----- persistence ----------------------------------------------------

    def _save_progress(self):
        if self.game_id is not None:
            self.db_manager.update_game_progress(
                self.game_id, len(self.history), self.move_sequence_text())

    def _finish(self, winner_player, result):
        self.db_manager.finish_game(
            self.game_id,
            winner_player.player_id if winner_player is not None else None,
            int(time.time()),
            len(self.history),
            self.move_sequence_text(),
            result=result,
        )
        self.finished = True
        self.winner = winner_player
        self.result = result

    # ----- display and main loop ------------------------------------------

    def _show_board(self):
        print()
        print(self.board.render(self._style()))
        print("红方(大写): %s    黑方(小写): %s" % (self.player1.name, self.player2.name))
        print("当前行棋方: %s (%s)    已走 %d 手" % (
            self.current_player().name, "红方" if self.current_side == RED else "黑方",
            len(self.history)))

    def run(self):
        """Run the interactive battle. Returns 'finished' or 'suspended'."""
        if self.finished:
            return "finished"
        if self.start_time is None:
            self.start_time = int(time.time())
        if self.game_id is None:
            self.game_id = self.db_manager.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time)
            self._save_progress()
            self._log("对局开始 (编号 %s)" % self.game_id)
        else:
            self._log("对局继续 (编号 %s)" % self.game_id)
        print(self.HELP_TEXT)

        while True:
            self._show_board()
            if self._in_check(self.board.grid, self.current_side):
                print("提示：当前行棋方被将军！")
            try:
                raw = input("[%s] 请输入走法或命令: " % self.current_player().name).strip()
            except (EOFError, KeyboardInterrupt):
                print()
                self._save_progress()
                print("对局已暂存，可通过“继续对局”恢复。")
                return "suspended"

            if not raw:
                continue
            command = raw.lower()

            if command in ("exit", "quit", "menu", "save"):
                self._save_progress()
                self._log("对局暂存退出")
                print("对局已暂存，可通过“继续对局”恢复。")
                return "suspended"

            if command in ("resign", "forfeit", "giveup"):
                loser = self.current_player()
                winner = self._player_for(opposite(self.current_side))
                self._log("%s 认输" % loser.name)
                self._finish(winner, "forfeit")
                print("%s 认输，%s 获胜！" % (loser.name, winner.name))
                return "finished"

            if command == "undo":
                if self.undo_last_move():
                    self._log("撤销上一步")
                    self._save_progress()
                    print("已撤销上一步。")
                else:
                    print("当前没有可撤销的步骤。")
                continue

            if command == "tip":
                move, score = self.get_hint()
                if move is None:
                    print("没有可用的提示走法。")
                else:
                    print("提示（极小极大算法，仅供参考）：建议走 %s" % format_move(*move))
                continue

            if command == "log":
                print("---- 操作日志 ----")
                for entry in self.operation_log:
                    print(entry)
                print("------------------")
                continue

            if command == "help":
                print(self.HELP_TEXT)
                continue

            move = parse_move(raw)
            if move is None:
                print("走法格式错误，请使用如 b2e2 的格式（列 a-i，行 0-9）。")
                continue
            fr, fc, tr, tc = move
            piece = self.board.grid[fr][fc]
            if piece is None:
                print("起点没有棋子。")
                continue
            if piece_color(piece) != self.current_side:
                print("这不是你的棋子。")
                continue
            if not self._is_valid_move(fr, fc, tr, tc):
                print("走法不合法（不符合棋子走法、被阻挡，或会导致己方被将军/将帅照面）。")
                continue

            mover = self.current_player()
            captured = self.make_move(fr, fc, tr, tc)
            message = "%s 走子 %s" % (mover.name, format_move(fr, fc, tr, tc))
            if captured is not None:
                message += "（吃掉 %s）" % captured
            self._log(message)

            if captured is not None and captured.upper() == "K":
                self._show_board()
                self._finish(mover, "win")
                print("吃掉对方将帅，%s 获胜！" % mover.name)
                return "finished"

            if len(self.history) % CACHE_INTERVAL == 0:
                self._save_progress()

            if not self.legal_moves(self.current_side):
                self._show_board()
                self._finish(mover, "win")
                print("%s 无合法走法（将死或困毙），%s 获胜！" % (
                    self.current_player().name, mover.name))
                return "finished"
