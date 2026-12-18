"""Chinese Chess (Xiangqi) battle module with a full movement rule engine."""
import re
import time

from game.evaluator import BLACK, RED, MinimaxEvaluator

ROWS = 10
COLS = 9
COLUMN_LABELS = "ABCDEFGHI"
FLUSH_INTERVAL = 5
SPACING = {"compact": 0, "standard": 1, "expanded": 2}
RED_GLYPHS = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_GLYPHS = {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"}
HELP_TEXT = (
    "命令: 走子如 B2-B6 或 B2 B6（列A-I，行0-9，行0为黑方底线）  "
    "u=悔棋(仅上一步)  t=提示  f=认输  s=暂存退出  h=帮助"
)


def _read_input(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        return "s"


def side_of(piece):
    return RED if piece.isupper() else BLACK


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(side, row, col):
    row_range = (7, 9) if side == RED else (0, 2)
    return row_range[0] <= row <= row_range[1] and 3 <= col <= 5


def crossed_river(side, row):
    return row <= 4 if side == RED else row >= 5


def own_half(side, row):
    return not crossed_river(side, row)


def _sign(value):
    return (value > 0) - (value < 0)


def parse_move(text):
    """Parse 'B2-B6', 'B2 B6' or 'B2B6' into (from_row, from_col, to_row, to_col)."""
    if not isinstance(text, str):
        return None
    match = re.fullmatch(r"\s*([A-Ia-i])\s*(\d)\s*[-\s]?\s*([A-Ia-i])\s*(\d)\s*", text)
    if not match:
        return None
    fc = COLUMN_LABELS.index(match.group(1).upper())
    fr = int(match.group(2))
    tc = COLUMN_LABELS.index(match.group(3).upper())
    tr = int(match.group(4))
    return (fr, fc, tr, tc)


class XiangqiBoard:
    def __init__(self):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        back_rank = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for c, piece in enumerate(back_rank):
            self.grid[0][c] = piece.lower()
            self.grid[9][c] = piece
        self.grid[2][1] = "c"
        self.grid[2][7] = "c"
        self.grid[7][1] = "C"
        self.grid[7][7] = "C"
        for c in (0, 2, 4, 6, 8):
            self.grid[3][c] = "p"
            self.grid[6][c] = "P"

    def place_piece(self, row, col, piece):
        if not in_bounds(row, col):
            raise ValueError("position out of board")
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render(self, style="standard"):
        gap = " " * SPACING.get(style, 1)
        lines = ["   " + "".join(label + gap for label in COLUMN_LABELS).rstrip()]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None:
                    cells.append("+")
                elif style == "compact":
                    cells.append(piece)
                elif piece.isupper():
                    cells.append(RED_GLYPHS[piece])
                else:
                    cells.append(BLACK_GLYPHS[piece.upper()])
            lines.append("%2d %s" % (r, gap.join(cells) if gap else "".join(cells)))
            if r == 4:
                lines.append("   楚  河" + " " * 8 + "汉  界")
        return "\n".join(lines)


class XiangqiGame:
    game_type = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1          # red side, moves first
        self.player2 = player2          # black side
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.current_side = RED
        self.moves = []                 # list of ((fr, fc, tr, tc), captured_piece)
        self.eval_history = []
        self.evaluator = MinimaxEvaluator()
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.end_reason = ""
        self.undo_available = False
        self.unflushed = 0
        self.operation_log = []
        self._record_finished = False

    # ---------- piece movement rules ----------
    def _pieces_between(self, fr, fc, tr, tc):
        """Number of pieces strictly between two squares on a straight line, -1 if not straight."""
        grid = self.board.grid
        count = 0
        if fr == tr and fc != tc:
            for c in range(min(fc, tc) + 1, max(fc, tc)):
                if grid[fr][c] is not None:
                    count += 1
            return count
        if fc == tc and fr != tr:
            for r in range(min(fr, tr) + 1, max(fr, tr)):
                if grid[r][fc] is not None:
                    count += 1
            return count
        return -1

    def _piece_can_move(self, fr, fc, tr, tc):
        """Movement geometry of the piece at (fr, fc) to (tr, tc), ignoring check."""
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None or not in_bounds(tr, tc) or (fr, fc) == (tr, tc):
            return False
        side = side_of(piece)
        kind = piece.upper()
        dr = tr - fr
        dc = tc - fc
        adr = abs(dr)
        adc = abs(dc)

        if kind == "K":
            return in_palace(side, tr, tc) and adr + adc == 1
        if kind == "A":
            return in_palace(side, tr, tc) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2 or not own_half(side, tr):
                return False
            return grid[fr + _sign(dr)][fc + _sign(dc)] is None
        if kind == "H":
            if (adr, adc) == (2, 1):
                leg = (fr + _sign(dr), fc)
            elif (adr, adc) == (1, 2):
                leg = (fr, fc + _sign(dc))
            else:
                return False
            return grid[leg[0]][leg[1]] is None
        if kind == "R":
            return self._pieces_between(fr, fc, tr, tc) == 0
        if kind == "C":
            between = self._pieces_between(fr, fc, tr, tc)
            if between < 0:
                return False
            if grid[tr][tc] is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if side == RED else 1
            if dr == forward and dc == 0:
                return True
            if dr == 0 and adc == 1 and crossed_river(side, fr):
                return True
            return False
        return False

    # ---------- check and legality ----------
    def _find_king(self, side):
        target = "K" if side == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.board.grid[r][c] == target:
                    return (r, c)
        return None

    def _kings_facing(self):
        red = self._find_king(RED)
        black = self._find_king(BLACK)
        if red is None or black is None or red[1] != black[1]:
            return False
        return self._pieces_between(red[0], red[1], black[0], black[1]) == 0

    def _is_attacked(self, square, by_side):
        tr, tc = square
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and side_of(piece) == by_side:
                    if self._piece_can_move(r, c, tr, tc):
                        return True
        return False

    def _in_check(self, side):
        king = self._find_king(side)
        if king is None:
            return True
        if self._kings_facing():
            return True
        opponent = BLACK if side == RED else RED
        return self._is_attacked(king, opponent)

    def in_check(self):
        return self._in_check(self.current_side)

    def _is_legal_after(self, move):
        fr, fc, tr, tc = move
        grid = self.board.grid
        piece = grid[fr][fc]
        target = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        try:
            return not self._in_check(side_of(piece))
        finally:
            grid[fr][fc] = piece
            grid[tr][tc] = target

    def _pseudo_moves(self, side):
        grid = self.board.grid
        moves = []
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or side_of(piece) != side:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        target = grid[tr][tc]
                        if target is not None and side_of(target) == side:
                            continue
                        if self._piece_can_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def legal_moves(self, side):
        return [move for move in self._pseudo_moves(side) if self._is_legal_after(move)]

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        target = grid[to_row][to_col]
        if target is not None and side_of(target) == side_of(piece):
            return False
        if not self._piece_can_move(from_row, from_col, to_row, to_col):
            return False
        return self._is_legal_after((from_row, from_col, to_row, to_col))

    # ---------- raw apply/undo (used by search too) ----------
    def _apply_raw(self, move):
        fr, fc, tr, tc = move
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        return captured

    def _undo_raw(self, move, captured):
        fr, fc, tr, tc = move
        grid = self.board.grid
        piece = grid[tr][tc]
        grid[fr][fc] = piece
        grid[tr][tc] = captured

    # ---------- game operations ----------
    @staticmethod
    def format_move(move):
        fr, fc, tr, tc = move
        return "%s%d-%s%d" % (COLUMN_LABELS[fc], fr, COLUMN_LABELS[tc], tr)

    def move_sequence(self):
        return " ".join(self.format_move(mv) for mv, _ in self.moves)

    def _end(self, winner_side, reason):
        self.finished = True
        self.winner = self.player1 if winner_side == RED else self.player2
        self.end_reason = reason

    def apply_move(self, from_row, from_col, to_row, to_col):
        if self.finished or not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        self._ensure_record()
        move = (from_row, from_col, to_row, to_col)
        mover = side_of(self.board.grid[from_row][from_col])
        captured = self._apply_raw(move)
        self.moves.append((move, captured))
        self.undo_available = True
        self.unflushed += 1
        next_side = BLACK if mover == RED else RED
        self.current_side = next_side
        self.eval_history.append(self.evaluator.evaluate(self, RED))
        if captured is not None and captured.upper() == "K":
            self._end(mover, "吃掉对方将帅")
        elif not self.legal_moves(next_side):
            self._end(mover, "对方无合法走法（被将死或困毙）")
        if self.finished:
            self._finish()
        return True

    def undo_last_move(self):
        if self.finished or not self.undo_available or not self.moves:
            return False
        move, captured = self.moves.pop()
        self._undo_raw(move, captured)
        fr, fc, _, _ = move
        self.current_side = side_of(self.board.grid[fr][fc])
        if self.eval_history:
            self.eval_history.pop()
        self.undo_available = False
        self.unflushed += 1
        return True

    def get_tip(self):
        return self.evaluator.advise(self)

    def resume(self, game_id, tokens):
        """Restore a stored battle from move tokens. Returns number of moves restored."""
        self.game_id = game_id
        restored = 0
        for token in tokens:
            move = parse_move(token)
            if move is None or not self.apply_move(*move):
                break
            restored += 1
        self.unflushed = 0
        return restored

    # ---------- persistence and logging ----------
    def _ensure_record(self):
        """Create the battle record on the first accepted move (once)."""
        if self.game_id is None:
            self.start_time = time.time()
            self.game_id = self.db.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time)
            self._log("start", "%s(红) vs %s(黑)" % (self.player1.name, self.player2.name))

    def _log(self, operation, details):
        self.operation_log.append((time.time(), operation, details))
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, operation, details, time.time())

    def _flush(self):
        if self.game_id is not None:
            self.db.update_progress(self.game_id, len(self.moves), self.move_sequence())
        self.unflushed = 0

    def _finish(self):
        if self._record_finished:
            return
        self._record_finished = True
        winner_id = self.winner.player_id if self.winner else None
        if self.game_id is not None:
            self.db.finish_game(self.game_id, winner_id, time.time(),
                                len(self.moves), self.move_sequence())
        self._log("finish", "胜者: %s (%s)" % (self.winner.name if self.winner else "和局",
                                             self.end_reason))

    def _show(self):
        style = self.config.get_display_style() if self.config else "standard"
        print(self.board.render(style))

    # ---------- interactive loop ----------
    def run(self):
        """Run the interactive battle. Returns the winner Player, or None if suspended."""
        if self.game_id is None:
            self._ensure_record()
        else:
            self._log("resume", "从第%d手恢复对局" % len(self.moves))
        self._flush()
        print(HELP_TEXT)

        while not self.finished:
            self._show()
            if self.in_check():
                print("当前方被将军！")
            player = self.player1 if self.current_side == RED else self.player2
            side_text = "红方" if self.current_side == RED else "黑方"
            raw = _read_input("[%s] %s 走子 > " % (side_text, player.name))
            cmd = raw.lower()
            if cmd == "s":
                self._flush()
                self._log("suspend", "对局暂存退出")
                print("对局已暂存，可通过【继续对局】恢复。")
                return None
            if cmd == "f":
                loser = self.current_side
                self._end(BLACK if loser == RED else RED, "认输")
                self._log("forfeit", "%s 认输" % player.name)
                break
            if cmd == "u":
                if self.undo_last_move():
                    self._log("undo", "悔棋一步")
                    print("已悔棋。")
                else:
                    print("只能悔棋上一步（且仅一次）。")
                continue
            if cmd == "t":
                print(self.get_tip())
                continue
            if cmd in ("h", "help"):
                print(HELP_TEXT)
                continue
            move = parse_move(raw)
            if move is None:
                print("输入格式错误，请使用如 B2-B6 的格式。")
                continue
            if not self.apply_move(*move):
                print("走法不合法，请检查棋子走法或是否使己方将帅被将军。")
                continue
            self._log("move", self.format_move(move))
            if self.finished:
                break
            if self.unflushed >= FLUSH_INTERVAL:
                self._flush()

        self._show()
        self._finish()
        if self.winner:
            print("对局结束，胜者: %s（%s）" % (self.winner.name, self.end_reason))
        return self.winner
