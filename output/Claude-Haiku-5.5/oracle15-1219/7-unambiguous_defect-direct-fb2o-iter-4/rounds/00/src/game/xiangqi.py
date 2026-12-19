"""Chinese chess (xiangqi) battle module."""
from __future__ import annotations

import re
import time

from utils.logger import record_operation

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COL_LETTERS = "abcdefghi"
RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"}
COLOR_NAMES = {RED: "红方", BLACK: "黑方"}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MOVE_PATTERN = re.compile(r"^([a-iA-I])(\d)\s*([a-iA-I])(\d)$")
INF = 10 ** 6
SAVE_INTERVAL = 5
REVIEW_COUNT = 10
EXIT_COMMANDS = ("exit", "quit", "q", "退出", "save")
GIVEUP_COMMANDS = ("giveup", "forfeit", "resign", "认输")
TIP_COMMANDS = ("tip", "提示")
REVIEW_COMMANDS = ("review", "复盘")


def piece_color(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank.
    Uppercase piece codes are Red, lowercase are Black; None is empty."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        back = "RHEAKAEHR"
        for col, code in enumerate(back):
            self.grid[9][col] = code
            self.grid[0][col] = code.lower()
        for col in (1, 7):
            self.grid[7][col] = "C"
            self.grid[2][col] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    def place_piece(self, row, col, piece):
        """piece None clears the cell."""
        self.grid[row][col] = piece if piece else None

    def get_piece(self, row, col):
        return self.grid[row][col]

    def find_king(self, color):
        code = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == code:
                    return r, c
        return None

    @staticmethod
    def _cell_symbol(piece):
        if piece is None:
            return "+"
        if piece.isupper():
            return RED_NAMES[piece]
        return BLACK_NAMES[piece.upper()]

    def render(self, spacing=1):
        sep = " " * spacing
        lines = ["   " + sep.join(COL_LETTERS)]
        for r in range(ROWS):
            cells = [self._cell_symbol(self.grid[r][c]) for c in range(COLS)]
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("   ===== 楚 河 ===== 汉 界 =====")
        return "\n".join(lines)


class XiangqiGame:
    """A xiangqi match: player1 plays Red (moves first), player2 plays Black."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.current_color = RED
        self.moves = []    # (from_row, from_col, to_row, to_col, color)
        self.history = []  # (token, color, material gain for the mover)
        self.game_id = None
        self.start_time = None
        self.winner = None
        self.finished = False
        self.operation_log = []

    # ----- helpers -------------------------------------------------------------
    def player_of(self, color):
        return self.player1 if color == RED else self.player2

    def current_player(self):
        return self.player_of(self.current_color)

    def _log_path(self):
        return getattr(self.config, "operation_log_path", None)

    def _log(self, message):
        line = record_operation(f"xiangqi game={self.game_id} {message}", self._log_path())
        self.operation_log.append(line)

    @staticmethod
    def _in_bounds(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    @staticmethod
    def _token(fr, fc, tr, tc):
        return f"{COL_LETTERS[fc]}{fr}{COL_LETTERS[tc]}{tr}"

    def move_sequence(self):
        return ",".join(self._token(*m[:4]) for m in self.moves)

    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.match(text.strip())
        if not match:
            return None
        fc = ord(match.group(1).lower()) - ord("a")
        fr = int(match.group(2))
        tc = ord(match.group(3).lower()) - ord("a")
        tr = int(match.group(4))
        if not (self._in_bounds(fr, fc) and self._in_bounds(tr, tc)):
            return None
        return fr, fc, tr, tc

    def _ensure_record(self):
        if self.game_id is None and self.db is not None:
            self.start_time = int(time.time())
            self.game_id = self.db.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time)

    def save_progress(self):
        if self.db is None or self.finished:
            return
        self._ensure_record()
        self.db.update_progress(self.game_id, len(self.moves), self.move_sequence())

    # ----- movement rules -----------------------------------------------------
    @staticmethod
    def _in_palace(row, col, color):
        rows = (7, 9) if color == RED else (0, 2)
        return rows[0] <= row <= rows[1] and 3 <= col <= 5

    @staticmethod
    def _crossed_river(row, color):
        """True if a piece of `color` on `row` has crossed into the enemy half."""
        return row <= 4 if color == RED else row >= 5

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        if fr == tr:
            lo, hi = sorted((fc, tc))
            return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
        if fc == tc:
            lo, hi = sorted((fr, tr))
            return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)
        return -1

    def _pattern_ok(self, fr, fc, tr, tc):
        """Movement/capture geometry for the piece at (fr, fc); ignores own-king safety."""
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        kind = piece.upper()
        color = piece_color(piece)
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)

        if kind == "K":
            return self._in_palace(tr, tc, color) and adr + adc == 1
        if kind == "A":
            return self._in_palace(tr, tc, color) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if self._crossed_river(tr, color):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
                return False
            if adr == 2:
                leg = (fr + dr // 2, fc)
            else:
                leg = (fr, fc + dc // 2)
            return grid[leg[0]][leg[1]] is None
        if kind == "R":
            if dr != 0 and dc != 0:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(fr, fc, tr, tc)
            if grid[tr][tc] is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if color == RED else 1
            if dr == forward and dc == 0:
                return True
            if self._crossed_river(fr, color) and dr == 0 and adc == 1:
                return True
            return False
        return False

    def _is_attacked(self, row, col, color):
        """True if any enemy piece of `color`'s opponent can capture on (row, col)."""
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and piece_color(piece) != color:
                    if self._pattern_ok(r, c, row, col):
                        return True
        return False

    def is_in_check(self, color):
        king = self.board.find_king(color)
        if king is None:
            return False
        return self._is_attacked(king[0], king[1], color)

    def kings_face(self):
        """Flying-general rule: kings on the same file with no piece between."""
        red_king = self.board.find_king(RED)
        black_king = self.board.find_king(BLACK)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        lo, hi = sorted((red_king[0], black_king[0]))
        grid = self.board.grid
        return all(grid[r][red_king[1]] is None for r in range(lo + 1, hi))

    def _leaves_king_exposed(self, fr, fc, tr, tc):
        grid = self.board.grid
        color = piece_color(grid[fr][fc])
        moving = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = moving
        grid[fr][fc] = None
        try:
            return self.is_in_check(color) or self.kings_face()
        finally:
            grid[fr][fc] = moving
            grid[tr][tc] = captured

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality check of a move (geometry, captures, own king safety)."""
        if not (self._in_bounds(from_row, from_col) and self._in_bounds(to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        target = grid[to_row][to_col]
        if target is not None and piece_color(target) == piece_color(piece):
            return False
        if not self._pattern_ok(from_row, from_col, to_row, to_col):
            return False
        return not self._leaves_king_exposed(from_row, from_col, to_row, to_col)

    def _pseudo_moves(self, color):
        """Moves obeying piece geometry only (used inside minimax for speed)."""
        grid = self.board.grid
        moves = []
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or piece_color(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        target = grid[tr][tc]
                        if target is not None and piece_color(target) == color:
                            continue
                        if self._pattern_ok(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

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
                        if self._is_valid_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def has_legal_moves(self, color):
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or piece_color(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            return True
        return False

    def _check_game_over(self):
        """Return the winning colour if the game has ended, else None.

        A missing king loses; a side to move with no legal moves (checkmate or
        stalemate under Chinese chess rules) loses.
        """
        if self.board.find_king(RED) is None:
            return BLACK
        if self.board.find_king(BLACK) is None:
            return RED
        if not self.has_legal_moves(self.current_color):
            return opposite(self.current_color)
        return None

    # ----- evaluation and minimax ---------------------------------------------
    def evaluate(self):
        """Material score from Red's perspective (positive favours Red)."""
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is None:
                    continue
                value = PIECE_VALUES[piece.upper()]
                if piece == "P" and r <= 4:
                    value += 10
                elif piece == "p" and r >= 5:
                    value += 10
                score += value if piece.isupper() else -value
        return score

    def _apply_raw(self, move):
        fr, fc, tr, tc = move
        grid = self.board.grid
        moving = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = moving
        grid[fr][fc] = None
        return fr, fc, tr, tc, moving, captured

    def _undo_raw(self, state):
        fr, fc, tr, tc, moving, captured = state
        grid = self.board.grid
        grid[fr][fc] = moving
        grid[tr][tc] = captured

    def minimax(self, depth, maximizing):
        """Plain minimax over geometry-legal moves; Red maximises, Black minimises."""
        if depth == 0:
            return self.evaluate()
        color = RED if maximizing else BLACK
        moves = self._pseudo_moves(color)
        if not moves:
            return -INF if maximizing else INF
        best = -INF if maximizing else INF
        for move in moves:
            state = self._apply_raw(move)
            if state[5] is not None and state[5].upper() == "K":
                score = INF if maximizing else -INF
            else:
                score = self.minimax(depth - 1, not maximizing)
            self._undo_raw(state)
            best = max(best, score) if maximizing else min(best, score)
        return best

    def best_tip(self):
        """Best legal move for the side to move (2-ply minimax). Returns (move, score) or None."""
        color = self.current_color
        legal = self.legal_moves(color)
        if not legal:
            return None
        red_to_move = color == RED
        best_move = None
        best_score = None
        for move in legal:
            state = self._apply_raw(move)
            if state[5] is not None and state[5].upper() == "K":
                score = INF if red_to_move else -INF
            else:
                score = self.minimax(1, not red_to_move)
            self._undo_raw(state)
            if best_score is None or (score > best_score if red_to_move else score < best_score):
                best_move, best_score = move, score
        return best_move, best_score

    def review_last_moves(self, count=REVIEW_COUNT):
        """Evaluate the most recent moves (material gain for the mover)."""
        lines = []
        start = max(0, len(self.history) - count)
        for idx in range(start, len(self.history)):
            token, color, gain = self.history[idx]
            if gain >= 50:
                verdict = "好棋"
            elif gain <= -50:
                verdict = "失误"
            else:
                verdict = "一般"
            lines.append(f"第{idx + 1}手 {COLOR_NAMES[color]} {token} 得失 {gain:+d} -> {verdict}")
        return lines

    # ----- state changes --------------------------------------------------------
    def make_move(self, from_row, from_col, to_row, to_col):
        """Apply a legal move for the side to move. Returns False if rejected."""
        if self.finished or not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        grid = self.board.grid
        if piece_color(grid[from_row][from_col]) != self.current_color:
            return False

        mover = self.current_color
        before = self.evaluate()
        moving = grid[from_row][from_col]
        self.board.place_piece(to_row, to_col, moving)
        self.board.place_piece(from_row, from_col, None)
        after = self.evaluate()
        gain = (after - before) if mover == RED else (before - after)

        token = self._token(from_row, from_col, to_row, to_col)
        self.moves.append((from_row, from_col, to_row, to_col, mover))
        self.history.append((token, mover, gain))
        self._log(f"move {token} by {self.player_of(mover).name}")

        self.current_color = opposite(mover)
        winner_color = self._check_game_over()
        if winner_color is not None:
            self._finish(self.player_of(winner_color))
        elif len(self.moves) % SAVE_INTERVAL == 0:
            self.save_progress()
        return True

    def forfeit(self):
        if self.finished:
            return
        loser = self.current_color
        self._log(f"{self.player_of(loser).name} forfeited")
        self._finish(self.player_of(opposite(loser)))

    def _finish(self, winner):
        self.finished = True
        self.winner = winner
        self._log(f"game finished: winner {winner.name}")
        self._ensure_record()
        self.db.finish_game(self.game_id, winner.player_id, int(time.time()),
                            len(self.moves), self.move_sequence())

    def resume_from_record(self, game_id, move_sequence):
        """Restore an unfinished game by replaying its stored move sequence."""
        self.game_id = game_id
        for token in [t for t in (move_sequence or "").split(",") if t]:
            parsed = self._parse_move(token)
            if parsed is None or not self.make_move(*parsed):
                raise ValueError(f"illegal move in record: {token}")

    # ----- user interaction -----------------------------------------------------
    def render_board(self):
        spacing = self.config.get_cell_spacing() if self.config is not None else 1
        return self.board.render(spacing)

    def _status_line(self):
        return (f"第 {len(self.moves) + 1} 手 | 轮到 {self.current_player().name}"
                f"（{COLOR_NAMES[self.current_color]}）| 红 {self.player1.name} 黑 {self.player2.name}")

    def _show_tip(self, output_func):
        result = self.best_tip()
        if result is None:
            output_func("当前没有合法走法。")
            return
        move, score = result
        output_func(f"提示：建议走法 {self._token(*move)}（评估分 {score:+d}，红方视角）")

    def _explain_rejection(self, fr, fc, tr, tc):
        piece = self.board.grid[fr][fc]
        if piece is None:
            return "该位置没有棋子。"
        if piece_color(piece) != self.current_color:
            return "这不是你的棋子。"
        target = self.board.grid[tr][tc]
        if target is not None and piece_color(target) == piece_color(piece):
            return "不能吃掉自己的棋子。"
        return "该走法不符合走棋规则，或会导致己方将帅被照。"

    def play(self, input_func=input, output_func=print):
        """Run the interactive loop. Returns 'finished' or 'suspended'."""
        self._ensure_record()
        output_func("中国象棋对局开始！输入走法（如 b9c7，列 a-i，行 0-9）。"
                    "命令：tip 提示，review 复盘，giveup 认输，exit 暂存退出。")
        while not self.finished:
            output_func(self.render_board())
            output_func(self._status_line())
            if self.board.find_king(self.current_color) is not None and self.is_in_check(self.current_color):
                output_func("警告：你的将帅正被照将！")
            try:
                raw = input_func(f"[{self.current_player().name}] 请输入走法: ").strip()
            except (EOFError, KeyboardInterrupt):
                output_func("\n检测到中断，对局已保存。")
                self.save_progress()
                return "suspended"

            command = raw.lower()
            if command in EXIT_COMMANDS:
                self.save_progress()
                output_func("对局已暂存。")
                return "suspended"
            if command in GIVEUP_COMMANDS:
                self.forfeit()
                break
            if command in TIP_COMMANDS:
                self._show_tip(output_func)
                continue
            if command in REVIEW_COMMANDS:
                lines = self.review_last_moves()
                output_func("\n".join(lines) if lines else "暂无走子记录。")
                continue

            parsed = self._parse_move(raw)
            if parsed is None:
                output_func("走法格式错误，请输入如 b9c7 的格式（列 a-i，行 0-9）。")
                continue
            if not self.make_move(*parsed):
                output_func(self._explain_rejection(*parsed))
                continue

        output_func(self.render_board())
        if self.winner is not None:
            output_func(f"对局结束：{self.winner.name} 获胜！")
        return "finished"
