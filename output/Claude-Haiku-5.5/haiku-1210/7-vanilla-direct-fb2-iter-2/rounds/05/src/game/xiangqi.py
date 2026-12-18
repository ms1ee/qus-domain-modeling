"""Chinese Chess (Xiangqi) battle module."""
import re
import time

RED = "R"
BLACK = "B"
ROWS = 10
COLS = 9
INF = 10 ** 9
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
SPACING = {"compact": 1, "standard": 2, "expanded": 3}
MOVE_PATTERN = re.compile(r"^([a-i])(\d)([a-i])(\d)$")


def color_of(piece):
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def _sign(value):
    return (value > 0) - (value < 0)


class XiangqiBoard:
    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def init_standard(self):
        for r in range(ROWS):
            for c in range(COLS):
                self.grid[r][c] = None
        back_rank = "RHEAKAEHR"
        for col, piece in enumerate(back_rank):
            self.grid[0][col] = piece.lower()
            self.grid[9][col] = piece
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def render(self, style="standard"):
        spacing = SPACING.get(style, SPACING["standard"])
        header = "".join(chr(97 + c).ljust(spacing) for c in range(COLS))
        lines = ["   " + header.rstrip()]
        for r in range(ROWS):
            cells = "".join((self.grid[r][c] or "+").ljust(spacing) for c in range(COLS))
            lines.append("%2d " % r + cells.rstrip())
            if r == 4:
                lines.append("   ---------- 楚河    汉界 ----------")
        return "\n".join(lines)


class XiangqiGame:
    TIP_MIN_MOVES = 10  # tips (minimax) are offered only from the 10th move onward

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1  # Red, moves first
        self.player2 = player2  # Black
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.board.init_standard()
        self.turn = RED
        self.move_strings = []
        self.game_id = None
        self.finished = False
        self.winner = None
        self.last_captured = None
        self.last_move = None
        self.operation_log = []

    # ----- helpers -----
    @property
    def total_moves(self):
        return len(self.move_strings)

    def player_for_color(self, color):
        return self.player1 if color == RED else self.player2

    def _style(self):
        if self.config is None:
            return "standard"
        return getattr(self.config, "board_style", "standard")

    def _format_move(self, fr, fc, tr, tc):
        return "%s%d%s%d" % (chr(97 + fc), fr, chr(97 + tc), tr)

    def _log(self, text):
        self.operation_log.append("%s %s" % (time.strftime("%H:%M:%S"), text))

    def find_king(self, color):
        target = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.board.grid[r][c] == target:
                    return (r, c)
        return None

    @staticmethod
    def _in_palace(color, row, col):
        if not (3 <= col <= 5):
            return False
        if color == RED:
            return 7 <= row <= 9
        return 0 <= row <= 2

    def _count_between(self, fr, fc, tr, tc):
        """Counts pieces strictly between two squares on the same row or column."""
        sr, sc = _sign(tr - fr), _sign(tc - fc)
        r, c = fr + sr, fc + sc
        count = 0
        grid = self.board.grid
        while (r, c) != (tr, tc):
            if grid[r][c] is not None:
                count += 1
            r += sr
            c += sc
        return count

    def _pattern_ok(self, piece, fr, fc, tr, tc):
        """Movement rule of the piece, ignoring the target's ownership and check status."""
        grid = self.board.grid
        color = color_of(piece)
        kind = piece.upper()
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        if kind == "K":
            return self._in_palace(color, tr, tc) and adr + adc == 1
        if kind == "A":
            return self._in_palace(color, tr, tc) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if grid[fr + dr // 2][fc + dc // 2] is not None:
                return False
            if color == RED:
                return tr >= 5
            return tr <= 4
        if kind == "H":
            if adr == 2 and adc == 1:
                leg = (fr + _sign(dr), fc)
            elif adr == 1 and adc == 2:
                leg = (fr, fc + _sign(dc))
            else:
                return False
            return grid[leg[0]][leg[1]] is None
        if kind == "R":
            if fr != tr and fc != tc:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if fr != tr and fc != tc:
                return False
            between = self._count_between(fr, fc, tr, tc)
            if grid[tr][tc] is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if color == RED else 1
            if dr == forward and dc == 0:
                return True
            if dr == 0 and adc == 1:
                crossed = fr <= 4 if color == RED else fr >= 5
                return crossed
            return False
        return False

    def kings_face_each_other(self):
        red_king = self.find_king(RED)
        black_king = self.find_king(BLACK)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        return self._count_between(black_king[0], black_king[1], red_king[0], red_king[1]) == 0

    def is_in_check(self, color):
        king = self.find_king(color)
        if king is None:
            return False
        kr, kc = king
        enemy = opposite(color)
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is not None and color_of(piece) == enemy and self._pattern_ok(piece, r, c, kr, kc):
                    return True
        return False

    def _apply(self, fr, fc, tr, tc):
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def _revert(self, fr, fc, tr, tc, captured):
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured

    def _safe_after(self, fr, fc, tr, tc):
        piece = self.board.grid[fr][fc]
        captured = self._apply(fr, fc, tr, tc)
        try:
            color = color_of(piece)
            safe = not self.kings_face_each_other() and not self.is_in_check(color)
        finally:
            self._revert(fr, fc, tr, tc, captured)
        return safe

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not all(0 <= v < n for v, n in ((from_row, ROWS), (to_row, ROWS), (from_col, COLS), (to_col, COLS))):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        target = grid[to_row][to_col]
        if target is not None and color_of(target) == color_of(piece):
            return False
        if not self._pattern_ok(piece, from_row, from_col, to_row, to_col):
            return False
        return self._safe_after(from_row, from_col, to_row, to_col)

    def _iter_legal_moves(self, color):
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or color_of(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            yield (fr, fc, tr, tc)

    def legal_moves(self, color):
        return list(self._iter_legal_moves(color))

    def has_legal_move(self, color):
        return any(True for _ in self._iter_legal_moves(color))

    # ----- minimax evaluation (tips only) -----
    def evaluate(self, root):
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P":
                    if (piece.isupper() and r <= 4) or (piece.islower() and r >= 5):
                        value += 10
                score += value if color_of(piece) == RED else -value
        return score if root == RED else -score

    def _minimax(self, depth, color, root):
        if depth == 0:
            return self.evaluate(root)
        maximizing = color == root
        moves = self.legal_moves(color)
        if not moves:
            # Stalemate / no legal move: the side to move loses.
            return -INF if maximizing else INF
        best = None
        for fr, fc, tr, tc in moves:
            target = self.board.grid[tr][tc]
            if target is not None and target.upper() == "K":
                score = INF if maximizing else -INF
            else:
                captured = self._apply(fr, fc, tr, tc)
                score = self._minimax(depth - 1, opposite(color), root)
                self._revert(fr, fc, tr, tc, captured)
            if best is None or (maximizing and score > best) or (not maximizing and score < best):
                best = score
        return best

    def get_tip(self, depth=2):
        """Suggests a move for the side to move using minimax; available from move 10 onward."""
        if self.finished or self.total_moves < self.TIP_MIN_MOVES:
            return None
        root = self.turn
        best_move = None
        best_score = None
        for fr, fc, tr, tc in self.legal_moves(root):
            target = self.board.grid[tr][tc]
            if target is not None and target.upper() == "K":
                score = INF
            else:
                captured = self._apply(fr, fc, tr, tc)
                score = self._minimax(depth - 1, opposite(root), root)
                self._revert(fr, fc, tr, tc, captured)
            if best_score is None or score > best_score:
                best_score = score
                best_move = (fr, fc, tr, tc)
        if best_move is None:
            return None
        return self._format_move(*best_move)

    # ----- move execution -----
    def make_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        piece = self.board.grid[from_row][from_col] if self._in_board(from_row, from_col) else None
        if piece is None or color_of(piece) != self.turn:
            return False
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        mover = self.turn
        self.last_captured = self._apply(from_row, from_col, to_row, to_col)
        self.move_strings.append(self._format_move(from_row, from_col, to_row, to_col))
        self.last_move = (from_row, from_col, to_row, to_col)
        self.turn = opposite(mover)
        self._log("%s %s" % (self.player_for_color(mover).name, self.move_strings[-1]))
        return True

    @staticmethod
    def _in_board(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def check_game_over(self):
        """Returns the winning colour after the last move, or None if the game goes on."""
        mover = opposite(self.turn)
        if self.last_captured is not None and self.last_captured.upper() == "K":
            return mover
        if not self.has_legal_move(self.turn):
            return mover  # checkmate or stalemate: side to move loses
        return None

    def _finish(self, winner_color, result):
        self.finished = True
        winner_player = self.player_for_color(winner_color) if winner_color is not None else None
        self.winner = winner_player
        self._log("对局结束: %s" % result)
        if self.game_id is not None:
            self.db.finish_game(
                self.game_id,
                winner_player.player_id if winner_player is not None else None,
                time.time(),
                self.total_moves,
                ";".join(self.move_strings),
                result,
            )

    def forfeit(self):
        winner_color = opposite(self.turn)
        self._finish(winner_color, "forfeit")
        return self.player_for_color(winner_color)

    # ----- persistence -----
    def start(self):
        if self.game_id is None:
            self.game_id = self.db.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, time.time()
            )
        return self.game_id

    def save_progress(self):
        if self.game_id is not None and not self.finished:
            self.db.save_progress(self.game_id, self.total_moves, ";".join(self.move_strings))

    def restore(self, game_id, move_strings):
        self.game_id = game_id
        for text in move_strings:
            parsed = MOVE_PATTERN.match(text.strip().lower())
            if not parsed:
                raise ValueError("无效走法: %s" % text)
            fc, fr = ord(parsed.group(1)) - 97, int(parsed.group(2))
            tc, tr = ord(parsed.group(3)) - 97, int(parsed.group(4))
            if not self.make_move(fr, fc, tr, tc):
                raise ValueError("无效走法: %s" % text)
        self.last_captured = None

    # ----- interaction loop -----
    def _show_status(self, output_func):
        output_func(self.board.render(self._style()))
        output_func("大写=红方 小写=黑方 | K帅/将 A士 E象/相 H马 R车 C炮 P兵/卒")
        color = self.turn
        player = self.player_for_color(color)
        side = "红方" if color == RED else "黑方"
        output_func("第 %d 手 | 当前回合: %s（%s）" % (self.total_moves + 1, player.name, side))
        if self.last_move is not None:
            output_func("上一步: %s" % self._format_move(*self.last_move))
        if self.is_in_check(color):
            output_func("将军！")

    def run(self, input_func=input, output_func=print):
        """Runs the interactive loop. Returns 'finished' or 'suspended'."""
        self.start()
        while not self.finished:
            self._show_status(output_func)
            text = input_func("请输入走法(如 e9e8)，t=提示，q=认输，b=暂存并返回菜单: ").strip()
            cmd = text.lower().replace(" ", "")
            if cmd == "b":
                self.save_progress()
                output_func("对局已暂存，可在'继续对局'中恢复。")
                return "suspended"
            if cmd == "q":
                loser = self.player_for_color(self.turn)
                winner = self.forfeit()
                output_func("%s 认输，%s 获胜。" % (loser.name, winner.name))
                return "finished"
            if cmd == "t":
                tip = self.get_tip()
                if tip is None:
                    if self.total_moves < self.TIP_MIN_MOVES:
                        output_func("提示功能在第%d手之后开放。" % (self.TIP_MIN_MOVES + 1))
                    else:
                        output_func("暂无可用提示。")
                else:
                    output_func("提示（仅供参考）: 建议走法 %s" % tip)
                continue
            parsed = MOVE_PATTERN.match(cmd)
            if not parsed:
                output_func("格式错误，请输入如 e9e8 的走法（列a-i，行0-9）。")
                continue
            fc, fr = ord(parsed.group(1)) - 97, int(parsed.group(2))
            tc, tr = ord(parsed.group(3)) - 97, int(parsed.group(4))
            piece = self.board.grid[fr][fc]
            if piece is None:
                output_func("起点没有棋子。")
                continue
            if color_of(piece) != self.turn:
                output_func("该棋子不属于你，请选择己方棋子。")
                continue
            if not self._is_valid_move(fr, fc, tr, tc):
                output_func("非法走法：请检查走子规则，且不能使己方将帅被攻击或将帅照面。")
                continue
            mover_color = self.turn
            self.make_move(fr, fc, tr, tc)
            winner_color = self.check_game_over()
            if winner_color is not None:
                self._finish(winner_color, "win")
                output_func("%s 获胜！" % self.player_for_color(winner_color).name)
                break
            if self.total_moves % 5 == 0:
                self.save_progress()
            _ = mover_color
        return "finished"
