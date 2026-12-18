"""Chinese chess (xiangqi) battle module."""

import re
import time

RED = "red"
BLACK = "black"
ROWS = 10
COLS = 9
COL_LETTERS = "abcdefghi"
MOVE_PATTERN = re.compile(r"^\s*([a-iA-I])(\d)\s*[-\s]?\s*([a-iA-I])(\d)\s*$")
PROGRESS_INTERVAL = 5
ENDGAME_PIECE_LIMIT = 10
SEARCH_DEPTH = 2
MATE_SCORE = 100000
PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}


def piece_color(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def in_palace(row, col, color):
    if not 3 <= col <= 5:
        return False
    return 7 <= row <= 9 if color == RED else 0 <= row <= 2


def on_own_side(row, color):
    return row >= 5 if color == RED else row <= 4


def has_crossed(row, color):
    return row <= 4 if color == RED else row >= 5


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 is Black's back rank, row 9 is Red's."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def setup_initial(self):
        back = "rheakaehr"
        for col, piece in enumerate(back):
            self.grid[0][col] = piece
            self.grid[9][col] = piece.upper()
        for col in (1, 7):
            self.grid[2][col] = "c"
            self.grid[7][col] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"


class XiangqiGame:
    """Two-player xiangqi game. Red (player1) moves first."""

    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.board.setup_initial()
        self.game_id = None
        self.turn = RED
        self.history = []          # list of (fr, fc, tr, tc)
        self.start_time = None
        self.finished = False
        self.winner = None
        self.result_text = ""
        self.operation_log = []

    # ---------------- state helpers ----------------
    def current_player(self):
        return self.player1 if self.turn == RED else self.player2

    def is_finished(self):
        return self.finished

    def status_text(self):
        if self.finished:
            return self.result_text
        side = "红方" if self.turn == RED else "黑方"
        check = "（被将军）" if self._in_check(self.turn) else ""
        return f"当前回合：{self.current_player().name}（{side}）  已走 {len(self.history)} 步{check}"

    def _display_style(self):
        if self.config_manager is None:
            return "standard"
        style = self.config_manager.get_display_style()
        return style if style in SEPARATORS else "standard"

    def _log(self, text):
        entry = f"[{time.strftime('%H:%M:%S')}] {text}"
        self.operation_log.append(entry)
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, entry)

    @staticmethod
    def _notation(fr, fc, tr, tc):
        return f"{COL_LETTERS[fc]}{fr}{COL_LETTERS[tc]}{tr}"

    def move_sequence_str(self):
        return ",".join(self._notation(*move) for move in self.history)

    # ---------------- persistence ----------------
    def start(self):
        self.start_time = int(time.time())
        if self.db_manager is not None:
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
            )
        self._log(f"对局开始：{self.player1.name}(红) vs {self.player2.name}(黑)")
        return self.game_id

    def save_progress(self):
        if self.db_manager is None or self.game_id is None or self.finished:
            return
        self.db_manager.update_game_progress(self.game_id, len(self.history), self.move_sequence_str())

    def _record_finish(self):
        if self.db_manager is None or self.game_id is None:
            return
        winner_id = self.winner.player_id if self.winner is not None else None
        self.db_manager.finish_game(
            self.game_id, winner_id, int(time.time()), len(self.history), self.move_sequence_str()
        )

    def restore(self, game_id, move_sequence):
        """Rebuild the position from a stored move sequence (used for recovery)."""
        self.game_id = game_id
        for token in (move_sequence or "").split(","):
            token = token.strip()
            if not token:
                continue
            move = self._parse_move(token)
            if move is None or piece_color(self.board.get(move[0], move[1])) != self.turn \
                    or not self._is_valid_move(*move):
                raise ValueError(f"对局记录损坏，无法恢复（非法走法：{token}）")
            self._do_move(*move)
        self._check_game_over()
        if self.finished:
            self._record_finish()

    # ---------------- geometry and rules ----------------
    def _parse_move(self, text):
        match = MOVE_PATTERN.match(text or "")
        if not match:
            return None
        fc = ord(match.group(1).lower()) - ord("a")
        fr = int(match.group(2))
        tc = ord(match.group(3).lower()) - ord("a")
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        count = 0
        if fr == tr:
            step = 1 if tc > fc else -1
            for col in range(fc + step, tc, step):
                if grid[fr][col] is not None:
                    count += 1
        elif fc == tc:
            step = 1 if tr > fr else -1
            for row in range(fr + step, tr, step):
                if grid[row][fc] is not None:
                    count += 1
        return count

    def _geometry_ok(self, fr, fc, tr, tc):
        """Movement rule for the piece at (fr, fc), ignoring self-check."""
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        color = piece_color(piece)
        kind = piece.upper()
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        target = grid[tr][tc]
        if kind == "K":
            return in_palace(tr, tc, color) and adr + adc == 1
        if kind == "A":
            return in_palace(tr, tc, color) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2 or not on_own_side(tr, color):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if adr == 2 and adc == 1:
                leg = (fr + dr // 2, fc)
            elif adr == 1 and adc == 2:
                leg = (fr, fc + dc // 2)
            else:
                return False
            return grid[leg[0]][leg[1]] is None
        if kind == "R":
            return (dr == 0 or dc == 0) and self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(fr, fc, tr, tc)
            return between == 0 if target is None else between == 1
        if kind == "P":
            forward = -1 if color == RED else 1
            if dr == forward and dc == 0:
                return True
            return has_crossed(fr, color) and dr == 0 and adc == 1
        return False

    def _find_king(self, color):
        target = "K" if color == RED else "k"
        for row in range(ROWS):
            for col in range(COLS):
                if self.board.grid[row][col] == target:
                    return row, col
        return None

    def _kings_face(self):
        red = self._find_king(RED)
        black = self._find_king(BLACK)
        if red is None or black is None or red[1] != black[1]:
            return False
        return self._count_between(black[0], black[1], red[0], red[1]) == 0

    def _is_attacked(self, row, col, by_color):
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and piece_color(piece) == by_color \
                        and self._geometry_ok(r, c, row, col):
                    return True
        return False

    def _in_check(self, color):
        if self._kings_face():
            return True
        king = self._find_king(color)
        if king is None:
            return False
        return self._is_attacked(king[0], king[1], opposite(color))

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        piece = self.board.get(from_row, from_col)
        if piece is None:
            return False
        color = piece_color(piece)
        target = self.board.get(to_row, to_col)
        if target is not None and piece_color(target) == color:
            return False
        if not self._geometry_ok(from_row, from_col, to_row, to_col):
            return False
        grid = self.board.grid
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        try:
            return not self._in_check(color)
        finally:
            grid[from_row][from_col] = piece
            grid[to_row][to_col] = target

    def generate_moves(self, color):
        moves = []
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or piece_color(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(r, c, tr, tc):
                            moves.append((r, c, tr, tc))
        return moves

    def _apply_raw(self, fr, fc, tr, tc):
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def _undo_raw(self, fr, fc, tr, tc, captured):
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured

    def _do_move(self, fr, fc, tr, tc):
        self._apply_raw(fr, fc, tr, tc)
        self.history.append((fr, fc, tr, tc))
        self.turn = opposite(self.turn)

    def _check_game_over(self):
        """Side to move with no legal moves (checkmate or stalemate) loses."""
        if self.finished:
            return
        if self.generate_moves(self.turn):
            return
        loser = self.current_player()
        self.finished = True
        self.winner = self.player2 if self.turn == RED else self.player1
        if self._in_check(self.turn):
            self.result_text = f"将死！{loser.name} 无路可走，{self.winner.name} 获胜！"
        else:
            self.result_text = f"困毙（无子可动）！{loser.name} 判负，{self.winner.name} 获胜！"

    # ---------------- evaluation and tips ----------------
    def evaluate(self, root_color):
        score = 0
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None:
                    continue
                color = piece_color(piece)
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P" and has_crossed(r, color):
                    value += 10
                score += value if color == root_color else -value
        return score

    def _minimax(self, depth, color, root_color):
        if depth == 0:
            return self.evaluate(root_color)
        moves = self.generate_moves(color)
        if not moves:
            return -MATE_SCORE if color == root_color else MATE_SCORE
        maximizing = color == root_color
        best = -float("inf") if maximizing else float("inf")
        for fr, fc, tr, tc in moves:
            captured = self._apply_raw(fr, fc, tr, tc)
            score = self._minimax(depth - 1, opposite(color), root_color)
            self._undo_raw(fr, fc, tr, tc, captured)
            best = max(best, score) if maximizing else min(best, score)
        return best

    def is_endgame(self):
        count = 0
        for row in self.board.grid:
            for piece in row:
                if piece is not None and piece.upper() != "K":
                    count += 1
        return count <= ENDGAME_PIECE_LIMIT

    def suggest_move(self):
        """Minimax tip; only available in the endgame phase."""
        if not self.is_endgame():
            return None
        color = self.turn
        best_move = None
        best_score = -float("inf")
        for move in self.generate_moves(color):
            captured = self._apply_raw(*move)
            score = self._minimax(SEARCH_DEPTH - 1, opposite(color), color)
            self._undo_raw(*move, captured)
            if score > best_score:
                best_score = score
                best_move = move
        return best_move

    # ---------------- actions ----------------
    def play(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False, "对局已结束。"
        piece = self.board.get(from_row, from_col) if self.board.in_bounds(from_row, from_col) else None
        if piece is None:
            return False, "起点没有棋子。"
        if piece_color(piece) != self.turn:
            return False, "这不是当前回合方的棋子。"
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False, "走法不合法（请检查棋子规则、是否被将军或帅将照面）。"
        mover = self.current_player()
        notation = self._notation(from_row, from_col, to_row, to_col)
        self._do_move(from_row, from_col, to_row, to_col)
        self._log(f"{mover.name} 走子 {notation}")
        self._check_game_over()
        if self.finished:
            self._record_finish()
            return True, f"{mover.name} 走子 {notation}。{self.result_text}"
        message = f"{mover.name} 走子 {notation}。"
        if self._in_check(self.turn):
            message += " 将军！"
        if len(self.history) % PROGRESS_INTERVAL == 0:
            self.save_progress()
        return True, message

    def forfeit(self, player=None):
        if self.finished:
            return False, "对局已结束。"
        loser = player or self.current_player()
        winner = self.player2 if loser.player_id == self.player1.player_id else self.player1
        self.finished = True
        self.winner = winner
        self.result_text = f"{loser.name} 认输，{winner.name} 获胜！"
        self._log(f"{loser.name} 认输")
        self._record_finish()
        return True, self.result_text

    def hint_text(self):
        if self.finished:
            return "对局已结束。"
        if not self.is_endgame():
            return "提示仅在残局阶段（非将帅棋子不超过 10 枚）提供。"
        move = self.suggest_move()
        if move is None:
            return "当前没有可用提示。"
        return "建议走法：" + self._notation(*move)

    def handle_command(self, text):
        cmd = (text or "").strip()
        low = cmd.lower()
        if low in ("forfeit", "认输"):
            return self.forfeit()
        if low in ("hint", "提示"):
            return True, self.hint_text()
        if low in ("undo", "悔棋"):
            return False, "象棋暂不支持悔棋。"
        move = self._parse_move(cmd)
        if move is None:
            return False, "输入无效：请输入走法如 h9e9（列a-i + 行0-9，起点后接终点），或 hint / forfeit / save。"
        return self.play(*move)

    # ---------------- rendering ----------------
    def render(self):
        style = self._display_style()
        sep = SEPARATORS[style]
        lines = ["   " + sep.join(COL_LETTERS)]
        for r in range(ROWS):
            cells = sep.join(self.board.get(r, c) or "+" for c in range(COLS))
            lines.append(f"{r:>2} {cells}")
            if style == "expanded" and r < ROWS - 1:
                lines.append("")
            if r == 4:
                lines.append("   ~~~~~~ 楚 河 ~~~~~~ 汉 界 ~~~~~~")
        lines.append("红方(大写): K帅 A仕 E相 H马 R车 C炮 P兵")
        lines.append("黑方(小写): k将 a士 e象 h马 r车 c炮 p卒")
        return "\n".join(lines)
