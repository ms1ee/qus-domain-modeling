"""Chinese chess (xiangqi) battle module."""

from __future__ import annotations

import time

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COLUMN_LETTERS = "abcdefghi"
GAME_TYPE = "xiangqi"
AUTOSAVE_INTERVAL = 5
MATE_SCORE = 10 ** 6
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"}
RIVER_LABEL = "楚 河  ~~~~~~  汉 界"


def piece_color(piece):
    """Return RED, BLACK, or None for an empty cell."""
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def piece_name(piece):
    names = RED_NAMES if piece.isupper() else BLACK_NAMES
    return names[piece.upper()]


def in_palace(row, col, color):
    if not (3 <= col <= 5):
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def on_own_side(row, color):
    """True when row lies on color's half of the board (across the Chu River)."""
    if color == RED:
        return row >= 5
    return row <= 4


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank.
    Uppercase codes are Red, lowercase codes are Black; None is an empty cell."""

    ROWS = ROWS
    COLS = COLS

    def __init__(self, empty=False):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if not empty:
            self.setup_initial_position()

    def setup_initial_position(self):
        back_rank = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for col, piece in enumerate(back_rank):
            self.place_piece(9, col, piece)
            self.place_piece(0, col, piece.lower())
        self.place_piece(7, 1, "C")
        self.place_piece(7, 7, "C")
        self.place_piece(2, 1, "c")
        self.place_piece(2, 7, "c")
        for col in (0, 2, 4, 6, 8):
            self.place_piece(6, col, "P")
            self.place_piece(3, col, "p")

    @staticmethod
    def in_bounds(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def place_piece(self, row, col, piece):
        """Place a piece code, or clear the cell when piece is None."""
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def find_king(self, color):
        target = "K" if color == RED else "k"
        for row in range(ROWS):
            for col in range(COLS):
                if self.grid[row][col] == target:
                    return row, col
        return None

    def render(self, style="standard"):
        """Return the board as text. style: compact / standard / expanded."""
        if style == "compact":
            unit, ascii_mode, labels, blank_lines = 2, True, False, False
        elif style == "expanded":
            unit, ascii_mode, labels, blank_lines = 4, False, True, True
        else:
            unit, ascii_mode, labels, blank_lines = 3, False, True, False
        lines = []
        if labels:
            lines.append("   " + "".join(f"{ch:<{unit}}" for ch in COLUMN_LETTERS))
        for row in range(ROWS):
            cells = []
            for col in range(COLS):
                piece = self.grid[row][col]
                if ascii_mode:
                    text = piece if piece else "."
                    width = 1
                else:
                    text = piece_name(piece) if piece else "．"
                    width = 2
                cells.append(text + " " * (unit - width))
            prefix = f"{row:>2} " if labels else ""
            lines.append(prefix + "".join(cells).rstrip())
            if blank_lines and row < ROWS - 1:
                lines.append("")
            if row == 4:
                lines.append(("   " + RIVER_LABEL) if labels else RIVER_LABEL)
        return "\n".join(lines)


class XiangqiGame:
    """One xiangqi battle. Player1 plays Red and moves first; player2 plays Black."""

    GAME_TYPE = GAME_TYPE

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.current_color = RED
        self.move_history = []  # (fr, fc, tr, tc, moved_piece, captured_piece)
        self.evaluation_history = []  # material balance from Red's view after each move
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.result_reason = ""
        self.operation_log = []
        self._unsaved_moves = 0
        self._undo_available = False
        self._replaying = False

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _log(self, text):
        self.operation_log.append(f"[{time.strftime('%H:%M:%S')}] {text}")

    @staticmethod
    def _square_notation(row, col):
        return f"{COLUMN_LETTERS[col]}{row}"

    def _move_notation(self, fr, fc, tr, tc):
        return self._square_notation(fr, fc) + self._square_notation(tr, tc)

    def _player_of(self, color):
        return self.player1 if color == RED else self.player2

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def move_sequence_text(self):
        """Return the move history as space separated notation, e.g. 'h2e2 b9c7'."""
        return " ".join(
            self._move_notation(fr, fc, tr, tc) for fr, fc, tr, tc, _, _ in self.move_history
        )

    @staticmethod
    def _parse_square(text):
        if len(text) != 2:
            return None
        letter, digit = text[0], text[1]
        if letter not in COLUMN_LETTERS or not digit.isdigit():
            return None
        row = int(digit)
        if row >= ROWS:
            return None
        return row, COLUMN_LETTERS.index(letter)

    def _parse_move(self, text):
        """Parse 'b2e2', 'b2 e2' or 'b2-e2' into (fr, fc, tr, tc), or None."""
        if not isinstance(text, str):
            return None
        cleaned = text.strip().lower().replace(" ", "").replace("-", "")
        if len(cleaned) != 4:
            return None
        start = self._parse_square(cleaned[:2])
        end = self._parse_square(cleaned[2:])
        if start is None or end is None:
            return None
        return start[0], start[1], end[0], end[1]

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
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

    def kings_face(self):
        """True when both generals stand on the same file with nothing between."""
        red_king = self.board.find_king(RED)
        black_king = self.board.find_king(BLACK)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        col = red_king[1]
        low, high = sorted((red_king[0], black_king[0]))
        for row in range(low + 1, high):
            if self.board.grid[row][col] is not None:
                return False
        return True

    # ------------------------------------------------------------------
    # Movement rules
    # ------------------------------------------------------------------
    def _is_pseudo_legal(self, from_row, from_col, to_row, to_col):
        """Piece movement rules only (no check on own king)."""
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        target = grid[to_row][to_col]
        color = piece_color(piece)
        if target is not None and piece_color(target) == color:
            return False
        dr = to_row - from_row
        dc = to_col - from_col
        adr = abs(dr)
        adc = abs(dc)
        kind = piece.upper()

        if kind == "K":
            return in_palace(to_row, to_col, color) and adr + adc == 1
        if kind == "A":
            return in_palace(to_row, to_col, color) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if not on_own_side(to_row, color):
                return False
            return grid[from_row + dr // 2][from_col + dc // 2] is None
        if kind == "H":
            if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
                return False
            if adr == 2:
                leg_row, leg_col = from_row + dr // 2, from_col
            else:
                leg_row, leg_col = from_row, from_col + dc // 2
            return grid[leg_row][leg_col] is None
        if kind == "R":
            if dr != 0 and dc != 0:
                return False
            return self._count_between(from_row, from_col, to_row, to_col) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(from_row, from_col, to_row, to_col)
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if color == RED else 1
            if dc == 0 and dr == forward:
                return True
            crossed = from_row <= 4 if color == RED else from_row >= 5
            return crossed and adr == 0 and adc == 1
        return False

    def _move_leaves_in_check(self, from_row, from_col, to_row, to_col, color):
        grid = self.board.grid
        moving = grid[from_row][from_col]
        captured = grid[to_row][to_col]
        grid[to_row][to_col] = moving
        grid[from_row][from_col] = None
        try:
            return self.is_in_check(color)
        finally:
            grid[from_row][from_col] = moving
            grid[to_row][to_col] = captured

    def is_in_check(self, color):
        """True when color's general is attacked (including generals facing each other)."""
        king = self.board.find_king(color)
        if king is None:
            return False
        if self.kings_face():
            return True
        kr, kc = king
        grid = self.board.grid
        for row in range(ROWS):
            for col in range(COLS):
                piece = grid[row][col]
                if piece is None or piece_color(piece) == color:
                    continue
                if self._is_pseudo_legal(row, col, kr, kc):
                    return True
        return False

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality check: movement rules plus not leaving own general in check."""
        if not self._is_pseudo_legal(from_row, from_col, to_row, to_col):
            return False
        color = piece_color(self.board.grid[from_row][from_col])
        return not self._move_leaves_in_check(from_row, from_col, to_row, to_col, color)

    def _generate_legal_moves(self, color):
        moves = []
        grid = self.board.grid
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

    def _has_legal_move(self, color):
        return bool(self._generate_legal_moves(color))

    # ------------------------------------------------------------------
    # Evaluation and minimax (used only for tips and recent-move review)
    # ------------------------------------------------------------------
    def _evaluate(self, perspective):
        """Material evaluation with a small river-crossing bonus for soldiers."""
        score = 0
        for row in range(ROWS):
            for col in range(COLS):
                piece = self.board.grid[row][col]
                if piece is None:
                    continue
                value = PIECE_VALUES[piece.upper()]
                color = piece_color(piece)
                if piece.upper() == "P" and on_own_side(row, opposite(color)):
                    value += 20
                score += value if color == RED else -value
        return score if perspective == RED else -score

    def _apply_raw(self, move):
        fr, fc, tr, tc = move
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def _undo_raw(self, move, captured):
        fr, fc, tr, tc = move
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured

    def _minimax(self, depth, to_move, root):
        moves = self._generate_legal_moves(to_move)
        if not moves:
            return -MATE_SCORE if to_move == root else MATE_SCORE
        if depth == 0:
            return self._evaluate(root)
        maximizing = to_move == root
        best = float("-inf") if maximizing else float("inf")
        for move in moves:
            captured = self._apply_raw(move)
            score = self._minimax(depth - 1, opposite(to_move), root)
            self._undo_raw(move, captured)
            if maximizing:
                best = max(best, score)
            else:
                best = min(best, score)
        return best

    def get_tip(self, depth=2):
        """Suggest the best move for the side to move using minimax.

        Returns ((fr, fc, tr, tc), score) or None when no move exists.
        """
        if self.finished:
            return None
        root = self.current_color
        best_move = None
        best_score = float("-inf")
        for move in self._generate_legal_moves(root):
            captured = self._apply_raw(move)
            score = self._minimax(depth - 1, opposite(root), root)
            self._undo_raw(move, captured)
            if score > best_score:
                best_score = score
                best_move = move
        if best_move is None:
            return None
        return best_move, best_score

    def review_recent_moves(self, count=10):
        """Return [(move notation, material balance from Red's view)] for the last moves."""
        start = max(0, len(self.move_history) - count)
        review = []
        for index in range(start, len(self.move_history)):
            fr, fc, tr, tc, _, _ = self.move_history[index]
            review.append((self._move_notation(fr, fc, tr, tc), self.evaluation_history[index]))
        return review

    # ------------------------------------------------------------------
    # Moves
    # ------------------------------------------------------------------
    def make_move(self, from_row, from_col, to_row, to_col):
        """Execute a legal move for the side to move. Returns True when accepted."""
        if self.finished:
            return False
        piece = self.board.get_piece(from_row, from_col)
        if piece is None or piece_color(piece) != self.current_color:
            return False
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        mover = self.current_color
        captured = self.board.get_piece(to_row, to_col)
        self.board.place_piece(to_row, to_col, piece)
        self.board.place_piece(from_row, from_col, None)
        self.move_history.append((from_row, from_col, to_row, to_col, piece, captured))
        self.evaluation_history.append(self._evaluate(RED))
        self._undo_available = True
        self.current_color = opposite(mover)
        notation = self._move_notation(from_row, from_col, to_row, to_col)
        self._log(f"{self._player_of(mover).name} 走子 {notation}")
        if captured is not None:
            self._log(f"吃掉 {piece_name(captured)}")
        if not self._has_legal_move(self.current_color):
            if self.is_in_check(self.current_color):
                reason = f"将死，{self._player_of(mover).name} 获胜"
            else:
                reason = f"困毙（无子可动），{self._player_of(mover).name} 获胜"
            self._finish(self._player_of(mover), reason)
        else:
            if self.is_in_check(self.current_color):
                self._log("将军！")
            self._after_move_recorded()
        return True

    def undo(self):
        """Undo only the last move. Returns True on success."""
        if self.finished or not self._undo_available or not self.move_history:
            return False
        fr, fc, tr, tc, piece, captured = self.move_history.pop()
        self.evaluation_history.pop()
        self.board.place_piece(fr, fc, piece)
        self.board.place_piece(tr, tc, captured)
        self.current_color = piece_color(piece)
        self._undo_available = False
        self._log(f"悔棋: 撤销 {self._move_notation(fr, fc, tr, tc)}")
        if not self._replaying:
            self.save_progress()
        return True

    def forfeit(self, color=None):
        """The given side (default: side to move) resigns. Returns True on success."""
        if self.finished:
            return False
        if color is None:
            color = self.current_color
        loser = self._player_of(color)
        winner = self._player_of(opposite(color))
        self._finish(winner, f"{loser.name} 认输，{winner.name} 获胜")
        return True

    def _after_move_recorded(self):
        if self._replaying or self.game_id is None:
            return
        self._unsaved_moves += 1
        if self._unsaved_moves >= AUTOSAVE_INTERVAL:
            self.save_progress()

    def _finish(self, winner, reason):
        self.finished = True
        self.winner = winner
        self.result_reason = reason
        self._log(f"对局结束：{reason}")
        if self.game_id is not None and not self._replaying:
            winner_id = winner.player_id if winner is not None else None
            self.db_manager.finish_game(
                self.game_id,
                winner_id,
                int(time.time()),
                len(self.move_history),
                self.move_sequence_text(),
            )

    # ------------------------------------------------------------------
    # Persistence and recovery
    # ------------------------------------------------------------------
    def _create_record(self):
        self.start_time = int(time.time())
        self.game_id = self.db_manager.create_game_record(
            GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )

    def save_progress(self):
        """Cache the current move sequence in the database."""
        if self.game_id is None or self.finished:
            return
        self.db_manager.update_game_progress(
            self.game_id, len(self.move_history), self.move_sequence_text()
        )
        self._unsaved_moves = 0

    def restore_from_record(self, record):
        """Rebuild an unfinished game from a database record by replaying moves."""
        self.game_id = record["game_id"]
        self.start_time = record.get("start_time")
        tokens = record.get("move_sequence", "").split()
        self._replaying = True
        try:
            for token in tokens:
                move = self._parse_move(token)
                if move is None or not self.make_move(*move):
                    raise ValueError(f"无效走法: {token}")
        finally:
            self._replaying = False
        self._unsaved_moves = 0
        self._undo_available = bool(self.move_history)
        self._log("已从存档恢复对局")

    # ------------------------------------------------------------------
    # Interaction loop
    # ------------------------------------------------------------------
    def _render(self):
        print(self.board.render(self._style()))

    def start(self):
        """Run the interactive battle loop. Returns True when the game has finished."""
        if self.game_id is None:
            self._create_record()
        print(f"\n===== 中国象棋: {self.player1.name}(红) vs {self.player2.name}(黑) =====")
        print("走子格式: 起点+终点，例如 b2 e2（列 a-i，行 0-9，行0为黑方底线）")
        print("命令: undo/悔棋  tip/提示  review/回顾  forfeit/认输  quit/退出(保存并返回)")
        try:
            while not self.finished:
                self._render()
                mover = self._player_of(self.current_color)
                side = "红" if self.current_color == RED else "黑"
                raw = input(f"[{mover.name}({side})] 请走子: ")
                command = raw.strip().lower()
                if command in ("quit", "exit", "退出"):
                    print("对局已保存，返回主菜单。")
                    break
                if command in ("undo", "悔棋"):
                    if self.undo():
                        print("已悔棋（仅可撤销上一步）。")
                    else:
                        print("当前无法悔棋：只能撤销上一步，且需已有走子。")
                    continue
                if command in ("forfeit", "认输", "resign"):
                    self.forfeit()
                    continue
                if command in ("tip", "提示"):
                    tip = self.get_tip()
                    if tip is None:
                        print("当前没有可用提示。")
                    else:
                        (fr, fc, tr, tc), score = tip
                        print(f"提示走法: {self._move_notation(fr, fc, tr, tc)} (评估 {score:.0f})")
                    continue
                if command in ("review", "回顾"):
                    review = self.review_recent_moves()
                    if not review:
                        print("暂无走子记录。")
                    for notation, balance in review:
                        print(f"  {notation}  子力差(红方视角): {balance:+d}")
                    continue
                move = self._parse_move(raw)
                if move is None:
                    print("输入错误：走子格式应为 起点+终点，例如 b2 e2（列 a-i，行 0-9）。")
                    continue
                if not self.make_move(*move):
                    print("非法走法：该棋子无法这样走，或会使己方将帅陷入危险。")
                    continue
                if self.finished:
                    break
                if self.is_in_check(self.current_color):
                    print("将军！")
        except (EOFError, KeyboardInterrupt):
            print("\n检测到中断，对局已保存。")
        finally:
            if not self.finished:
                self.save_progress()
        if self.finished:
            self._render()
            print(f"对局结束：{self.result_reason}")
        return self.finished
