"""Chinese chess (xiangqi) battle module."""

import re
import time

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COL_LABELS = "ABCDEFGHI"
PIECE_SYMBOLS = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MATE_SCORE = 100000
FLUSH_INTERVAL = 5
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
MOVE_PATTERN = re.compile(r"^\s*([A-Ia-i])\s*(\d)\s*-?\s*([A-Ia-i])\s*(\d)\s*$")
REASON_TEXT = {
    "checkmate": "将死",
    "stalemate": "无子可动",
    "forfeit": "认输",
}
SAVE_COMMANDS = ("s", "save", "q", "quit", "exit")
UNDO_COMMANDS = ("u", "undo")
FORFEIT_COMMANDS = ("f", "forfeit", "resign")
HELP_COMMANDS = ("h", "help", "?")
TIP_COMMANDS = ("t", "tip")
LOG_COMMANDS = ("log",)


def color_of(piece):
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial_layout()

    def setup_initial_layout(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        back = "RHEAKAEHR"
        for c, piece in enumerate(back):
            self.grid[9][c] = piece
            self.grid[0][c] = piece.lower()
        for c in (1, 7):
            self.grid[2][c] = "c"
            self.grid[7][c] = "C"
        for c in (0, 2, 4, 6, 8):
            self.grid[3][c] = "p"
            self.grid[6][c] = "P"

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def find_king(self, color):
        target = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return r, c
        return None

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        show_labels = style != "compact"
        lines = []
        if show_labels:
            lines.append("   " + sep.join(COL_LABELS))
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                cells.append("+" if piece is None else PIECE_SYMBOLS[piece])
            prefix = f"{r:>2} " if show_labels else ""
            lines.append(prefix + sep.join(cells))
            if r == 4:
                lines.append("   " + "    楚 河" + "          汉 界")
            if style == "expanded" and r < ROWS - 1 and r != 4:
                lines.append("")
        return "\n".join(lines)


class XiangqiGame:
    """Two-player xiangqi match. Constructing the object does not start or read input."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1          # Red, moves first
        self.player2 = player2          # Black
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.history = []               # (fr, fc, tr, tc, piece, captured)
        self.current_color = RED
        self.game_id = None
        self.start_time = None
        self.operation_log = []
        self.winner = None
        self.finished = False
        self.result_reason = None
        self._last_undoable = False

    # ----- helpers -----
    def player_for_color(self, color):
        return self.player1 if color == RED else self.player2

    @staticmethod
    def _in_bounds(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    @staticmethod
    def _in_palace(color, row, col):
        if not (3 <= col <= 5):
            return False
        if color == RED:
            return 7 <= row <= 9
        return 0 <= row <= 2

    @staticmethod
    def _on_own_side(color, row):
        if color == RED:
            return row >= 5
        return row <= 4

    def _pieces_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        count = 0
        if fr == tr:
            step = 1 if tc > fc else -1
            for c in range(fc + step, tc, step):
                if grid[fr][c] is not None:
                    count += 1
        else:
            step = 1 if tr > fr else -1
            for r in range(fr + step, tr, step):
                if grid[r][fc] is not None:
                    count += 1
        return count

    def _piece_can_move(self, piece, fr, fc, tr, tc):
        """Movement geometry of the 7 piece types (no check-safety test)."""
        if not (self._in_bounds(fr, fc) and self._in_bounds(tr, tc)):
            return False
        if (fr, fc) == (tr, tc):
            return False
        grid = self.board.grid
        color = color_of(piece)
        kind = piece.upper()
        dr = tr - fr
        dc = tc - fc
        adr = abs(dr)
        adc = abs(dc)
        if kind == "K":
            return self._in_palace(color, tr, tc) and adr + adc == 1
        if kind == "A":
            return self._in_palace(color, tr, tc) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if not self._on_own_side(color, tr):
                return False
            eye_r, eye_c = fr + dr // 2, fc + dc // 2
            return grid[eye_r][eye_c] is None
        if kind == "H":
            if (adr, adc) == (2, 1):
                leg = (fr + dr // 2, fc)
            elif (adr, adc) == (1, 2):
                leg = (fr, fc + dc // 2)
            else:
                return False
            return grid[leg[0]][leg[1]] is None
        if kind == "R":
            if fr != tr and fc != tc:
                return False
            return self._pieces_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if fr != tr and fc != tc:
                return False
            between = self._pieces_between(fr, fc, tr, tc)
            if grid[tr][tc] is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if color == RED else 1
            crossed = fr <= 4 if color == RED else fr >= 5
            if dr == forward and dc == 0:
                return True
            if crossed and dr == 0 and adc == 1:
                return True
            return False
        return False

    def _kings_face(self):
        red_king = self.board.find_king(RED)
        black_king = self.board.find_king(BLACK)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        col = red_king[1]
        lo, hi = sorted((red_king[0], black_king[0]))
        for r in range(lo + 1, hi):
            if self.board.grid[r][col] is not None:
                return False
        return True

    def _in_check(self, color):
        king = self.board.find_king(color)
        if king is None:
            # No king on the board means there is nothing to attack.
            return False
        kr, kc = king
        grid = self.board.grid
        enemy = opposite(color)
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or color_of(piece) != enemy or piece.upper() == "K":
                    continue
                if self._piece_can_move(piece, r, c, kr, kc):
                    return True
        return False

    def _raw_move(self, fr, fc, tr, tc):
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def _raw_undo(self, fr, fc, tr, tc, piece, captured):
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured

    def _is_pseudo_legal(self, fr, fc, tr, tc):
        if not (self._in_bounds(fr, fc) and self._in_bounds(tr, tc)):
            return False
        piece = self.board.grid[fr][fc]
        if piece is None:
            return False
        target = self.board.grid[tr][tc]
        if target is not None and color_of(target) == color_of(piece):
            return False
        return self._piece_can_move(piece, fr, fc, tr, tc)

    def _leaves_king_safe(self, fr, fc, tr, tc):
        piece = self.board.grid[fr][fc]
        color = color_of(piece)
        captured = self._raw_move(fr, fc, tr, tc)
        try:
            safe = not self._in_check(color) and not self._kings_face()
        finally:
            self._raw_undo(fr, fc, tr, tc, piece, captured)
        return safe

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality check: piece rules plus no self-check and no flying generals."""
        return (self._is_pseudo_legal(from_row, from_col, to_row, to_col)
                and self._leaves_king_safe(from_row, from_col, to_row, to_col))

    def _generate_moves(self, color):
        moves = []
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or color_of(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def _has_legal_moves(self, color):
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or color_of(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            return True
        return False

    def _token(self, fr, fc, tr, tc):
        return f"{COL_LABELS[fc]}{fr}-{COL_LABELS[tc]}{tr}"

    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.match(text)
        if not match:
            return None
        fc = COL_LABELS.index(match.group(1).upper())
        fr = int(match.group(2))
        tc = COL_LABELS.index(match.group(3).upper())
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def move_sequence_text(self):
        return " ".join(self._token(fr, fc, tr, tc) for fr, fc, tr, tc, _, _ in self.history)

    # ----- evaluation and tips (minimax, only used for hints) -----
    def _evaluate(self, root):
        score = 0
        for row in self.board.grid:
            for piece in row:
                if piece is None:
                    continue
                value = PIECE_VALUES[piece.upper()]
                score += value if color_of(piece) == root else -value
        return score

    def _minimax(self, to_move, depth, root):
        if depth == 0:
            return self._evaluate(root)
        moves = self._generate_moves(to_move)
        if not moves:
            return -MATE_SCORE if to_move == root else MATE_SCORE
        maximizing = to_move == root
        best = -MATE_SCORE * 10 if maximizing else MATE_SCORE * 10
        for fr, fc, tr, tc in moves:
            piece = self.board.grid[fr][fc]
            captured = self._raw_move(fr, fc, tr, tc)
            try:
                value = self._minimax(opposite(to_move), depth - 1, root)
            finally:
                self._raw_undo(fr, fc, tr, tc, piece, captured)
            if maximizing:
                best = max(best, value)
            else:
                best = min(best, value)
        return best

    def get_hint(self, depth=2):
        """Return (move_token, score) for the best move found by minimax, or None."""
        color = self.current_color
        moves = self._generate_moves(color)
        if not moves:
            return None
        best_move = None
        best_score = None
        for fr, fc, tr, tc in moves:
            piece = self.board.grid[fr][fc]
            captured = self._raw_move(fr, fc, tr, tc)
            try:
                score = self._minimax(opposite(color), depth - 1, color)
            finally:
                self._raw_undo(fr, fc, tr, tc, piece, captured)
            if best_score is None or score > best_score:
                best_score = score
                best_move = (fr, fc, tr, tc)
        return self._token(*best_move), best_score

    # ----- state management -----
    def _log(self, action, detail=""):
        entry = f"{time.strftime('%H:%M:%S')} {action} {detail}".rstrip()
        self.operation_log.append(entry)
        if self.game_id is not None:
            self.db.add_log(self.game_id, action, detail)

    def flush_progress(self):
        if self.game_id is not None:
            self.db.save_progress(self.game_id, len(self.history), self.move_sequence_text())

    def _ensure_record(self):
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time
            )
            self._log("start", f"{self.player1.name} vs {self.player2.name}")
        self.config.set_unfinished_game("xiangqi", self.game_id)
        self.flush_progress()

    def load_state(self, game_id, start_time, tokens):
        """Rebuild the position from a stored move list (used by data recovery)."""
        self.game_id = game_id
        self.start_time = start_time
        self.board = XiangqiBoard()
        self.history = []
        self.current_color = RED
        for token in tokens:
            move = self._parse_move(token)
            if move is None:
                raise ValueError(f"invalid stored move: {token}")
            fr, fc, tr, tc = move
            if not self._is_valid_move(fr, fc, tr, tc):
                raise ValueError(f"illegal stored move: {token}")
            piece = self.board.grid[fr][fc]
            captured = self._raw_move(fr, fc, tr, tc)
            self.history.append((fr, fc, tr, tc, piece, captured))
            self.current_color = opposite(self.current_color)
        self._last_undoable = False

    # ----- game actions -----
    def make_move(self, from_row, from_col, to_row, to_col):
        """Apply a move for the side to move. Returns (accepted, message)."""
        if self.finished:
            return False, "对局已结束。"
        if not (self._in_bounds(from_row, from_col) and self._in_bounds(to_row, to_col)):
            return False, "坐标超出棋盘范围。"
        piece = self.board.grid[from_row][from_col]
        if piece is None or color_of(piece) != self.current_color:
            return False, "起点没有当前行棋方的棋子。"
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False, "走法不符合象棋规则，或会导致己方被将军。"
        captured = self._raw_move(from_row, from_col, to_row, to_col)
        self.history.append((from_row, from_col, to_row, to_col, piece, captured))
        self._last_undoable = True
        self._log("move", self._token(from_row, from_col, to_row, to_col))
        mover = self.current_color
        self.current_color = opposite(mover)
        if not self._has_legal_moves(self.current_color):
            if self._in_check(self.current_color):
                self._finish(mover, "checkmate")
                return True, f"将死！{self.player_for_color(mover).name} 获胜。"
            self._finish(mover, "stalemate")
            return True, "对方无子可动，判定获胜。"
        if len(self.history) % FLUSH_INTERVAL == 0:
            self.flush_progress()
        if self._in_check(self.current_color):
            return True, "将军！"
        return True, ""

    def undo_last(self):
        """Undo only the last move (one level)."""
        if self.finished or not self._last_undoable or not self.history:
            return False
        fr, fc, tr, tc, piece, captured = self.history.pop()
        self._raw_undo(fr, fc, tr, tc, piece, captured)
        self.current_color = color_of(piece)
        self._last_undoable = False
        self._log("undo", self._token(fr, fc, tr, tc))
        return True

    def forfeit(self, color):
        if self.finished:
            return False
        self._log("forfeit", "红方" if color == RED else "黑方")
        self._finish(opposite(color), "forfeit")
        return True

    def _finish(self, winner_color, reason):
        self.finished = True
        self.result_reason = reason
        self.winner = self.player_for_color(winner_color) if winner_color else None
        self._log("finish", reason)
        if self.game_id is not None:
            winner_id = self.winner.player_id if self.winner else None
            self.db.finish_game(
                self.game_id, winner_id, int(time.time()), len(self.history),
                self.move_sequence_text(), reason,
            )
        self.config.clear_unfinished_game()

    def suspend(self):
        self.flush_progress()
        self._log("suspend", f"{len(self.history)} moves")
        print("对局已保存，可通过「继续对局」恢复。")

    # ----- interactive loop -----
    def _print_help(self):
        print("走法格式: 起点+终点，如 B2-B4 或 B2 B4（列 A-I，行 0-9，行 0 为黑方底线）")
        print("命令: u 悔棋(仅可撤销上一步) | f 认输 | t 提示(minimax) | "
              "s 保存并退出 | log 操作日志 | h 帮助")

    def _print_result(self):
        if self.winner is not None:
            print(f"对局结束：{self.winner.name} 获胜（{REASON_TEXT.get(self.result_reason, '')}）")
        else:
            print("对局结束。")

    def play(self):
        """Run the interactive match. Returns 'finished' or 'suspended'."""
        self._ensure_record()
        self._print_help()
        while not self.finished:
            print()
            print(self.board.render(self.config.get_board_style()))
            player = self.player_for_color(self.current_color)
            side = "红方" if self.current_color == RED else "黑方"
            print(f"当前行棋: {player.name} ({side})")
            if self._in_check(self.current_color):
                print("(当前处于被将军状态)")
            try:
                raw = input("请输入走法(如 B2-B4)或命令: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                raw = "s"
            command = raw.lower()
            if command in SAVE_COMMANDS:
                self.suspend()
                return "suspended"
            if command in HELP_COMMANDS:
                self._print_help()
                continue
            if command in LOG_COMMANDS:
                for entry in self.operation_log[-30:]:
                    print(entry)
                continue
            if command in UNDO_COMMANDS:
                if self.undo_last():
                    print("已悔棋。")
                else:
                    print("当前无法悔棋：只能撤销上一步。")
                continue
            if command in FORFEIT_COMMANDS:
                confirm = input("确认认输? (y/n): ").strip().lower()
                if confirm == "y":
                    self.forfeit(self.current_color)
                continue
            if command in TIP_COMMANDS:
                hint = self.get_hint()
                if hint is None:
                    print("当前没有可用走法。")
                else:
                    print(f"提示走法: {hint[0]} (minimax 评估值 {hint[1]})")
                continue
            move = self._parse_move(raw)
            if move is None:
                print("走法格式错误，请输入如 B2-B4 的格式。")
                continue
            ok, message = self.make_move(*move)
            if not ok:
                print(message)
            elif message:
                print(message)
        self._print_result()
        return "finished"
