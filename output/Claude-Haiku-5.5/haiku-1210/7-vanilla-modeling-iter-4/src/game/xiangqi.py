"""Chinese Chess (Xiangqi) battle module."""

import re
import time

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COLUMN_LETTERS = "ABCDEFGHI"
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
PIECE_CODES = "KAEHRCP"
MATE_SCORE = 100000
STYLE_GAP = {"compact": 1, "standard": 2, "expanded": 3}
PERSIST_INTERVAL = 5
MOVE_PATTERN = re.compile(r"([A-I])(\d)([A-I])(\d)")


def opposite_color(color):
    return BLACK if color == RED else RED


def piece_color(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def in_grid(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


class XiangqiBoard:
    """9x10 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank.
    Uppercase = Red, lowercase = Black. None = empty."""

    def __init__(self):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.initial_setup()

    def initial_setup(self):
        back = "RHEAKAEHR"
        for col, code in enumerate(back):
            self.grid[0][col] = code.lower()
            self.grid[9][col] = code
        for col in (1, 7):
            self.grid[2][col] = "c"
            self.grid[7][col] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def in_bounds(self, row, col):
        return in_grid(row, col)

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError("position out of bounds")
        if piece is not None:
            if not isinstance(piece, str) or len(piece) != 1 or piece.upper() not in PIECE_CODES:
                raise ValueError(f"invalid piece code: {piece!r}")
        self.grid[row][col] = piece

    def find_king(self, color):
        code = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == code:
                    return r, c
        return None

    def render(self, style="standard"):
        gap = STYLE_GAP.get(style, 2)
        lines = ["    " + "".join(COLUMN_LETTERS[c].ljust(gap) for c in range(COLS)).rstrip()]
        for r in range(ROWS):
            cells = "".join((self.grid[r][c] or "+").ljust(gap) for c in range(COLS))
            lines.append(f"{r:>3} {cells}".rstrip())
            if r == 4:
                lines.append("    " + "~" * (COLS * gap) + "  楚河 汉界")
        return "\n".join(lines)


class XiangqiGame:
    """A two-player Chinese Chess battle. Player1 plays Red and moves first."""

    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.turn = RED
        self.history = []   # (fr, fc, tr, tc, moved_piece, captured_piece)
        self.notations = []
        self.can_undo = False
        self.game_id = None
        self.status = "ready"
        self.winner = None
        self._last_flushed = 0

    # ------------------------------------------------------ rule helpers
    @staticmethod
    def _in_palace(row, col, color):
        if not (3 <= col <= 5):
            return False
        return (7 <= row <= 9) if color == RED else (0 <= row <= 2)

    @staticmethod
    def _on_own_side(row, color):
        return row >= 5 if color == RED else row <= 4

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
        return count

    def _is_pseudo_legal(self, fr, fc, tr, tc):
        """Movement rules for one piece, ignoring whether the own king is left in check."""
        if not (in_grid(fr, fc) and in_grid(tr, tc)):
            return False
        if fr == tr and fc == tc:
            return False
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        color = piece_color(piece)
        target = grid[tr][tc]
        if target is not None and piece_color(target) == color:
            return False
        dr = tr - fr
        dc = tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()

        if kind == "K":
            return self._in_palace(tr, tc, color) and adr + adc == 1
        if kind == "A":
            return self._in_palace(tr, tc, color) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if not self._on_own_side(tr, color):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if (adr, adc) not in ((2, 1), (1, 2)):
                return False
            leg_r = fr + (dr // 2 if adr == 2 else 0)
            leg_c = fc + (dc // 2 if adc == 2 else 0)
            return grid[leg_r][leg_c] is None
        if kind == "R":
            if not (dr == 0 or dc == 0):
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if not (dr == 0 or dc == 0):
                return False
            between = self._count_between(fr, fc, tr, tc)
            return between == 0 if target is None else between == 1
        if kind == "P":
            forward = -1 if color == RED else 1
            crossed = fr <= 4 if color == RED else fr >= 5
            if dc == 0 and dr == forward:
                return True
            if crossed and dr == 0 and adc == 1:
                return True
            return False
        return False

    def _is_square_attacked(self, row, col, by_color):
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and piece_color(piece) == by_color:
                    if self._is_pseudo_legal(r, c, row, col):
                        return True
        return False

    def _in_check(self, color):
        king = self.board.find_king(color)
        if king is None:
            return True
        return self._is_square_attacked(king[0], king[1], opposite_color(color))

    def _kings_face(self):
        red_king = self.board.find_king(RED)
        black_king = self.board.find_king(BLACK)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self._count_between(red_king[0], red_king[1], black_king[0], black_king[1]) == 0

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality: piece rules plus own king not in check and kings not facing."""
        if not self._is_pseudo_legal(from_row, from_col, to_row, to_col):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        color = piece_color(piece)
        captured = grid[to_row][to_col]
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        try:
            legal = not self._in_check(color) and not self._kings_face()
        finally:
            grid[from_row][from_col] = piece
            grid[to_row][to_col] = captured
        return legal

    def generate_moves(self, color):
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

    # ---------------------------------------------------- make / unmake
    def _make_move(self, fr, fc, tr, tc):
        grid = self.board.grid
        moved = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = moved
        grid[fr][fc] = None
        return moved, captured

    def _unmake_move(self, fr, fc, tr, tc, moved, captured):
        grid = self.board.grid
        grid[fr][fc] = moved
        grid[tr][tc] = captured

    # ------------------------------------------------------- evaluation
    def _evaluate(self):
        """Material balance from Red's perspective."""
        score = 0
        for row in self.board.grid:
            for piece in row:
                if piece is None:
                    continue
                value = PIECE_VALUES[piece.upper()]
                score += value if piece.isupper() else -value
        return score

    def _minimax(self, depth, side, root):
        """Minimax returning a score from the root side's perspective."""
        if depth == 0:
            score = self._evaluate()
            return score if root == RED else -score
        moves = self.generate_moves(side)
        if not moves:
            return -MATE_SCORE if side == root else MATE_SCORE
        best = None
        for move in moves:
            moved, captured = self._make_move(*move)
            try:
                value = self._minimax(depth - 1, opposite_color(side), root)
            finally:
                self._unmake_move(*move, moved, captured)
            if best is None:
                best = value
            elif side == root:
                best = max(best, value)
            else:
                best = min(best, value)
        return best

    def get_tip(self, depth=2):
        """Suggest the best move for the side to move using minimax (tips only, not AI play)."""
        side = self.turn
        moves = self.generate_moves(side)
        if not moves:
            return None
        best_move = None
        best_value = None
        for move in moves:
            moved, captured = self._make_move(*move)
            try:
                value = self._minimax(depth - 1, opposite_color(side), side)
            finally:
                self._unmake_move(*move, moved, captured)
            if best_value is None or value > best_value:
                best_value = value
                best_move = move
        return self._notation(*best_move) if best_move else None

    # ---------------------------------------------------- move handling
    def _notation(self, fr, fc, tr, tc):
        return f"{COLUMN_LETTERS[fc]}{fr}{COLUMN_LETTERS[tc]}{tr}"

    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        cleaned = re.sub(r"[\s\-,>]+", "", text).upper()
        match = MOVE_PATTERN.fullmatch(cleaned)
        if not match:
            return None
        fc = COLUMN_LETTERS.index(match.group(1))
        fr = int(match.group(2))
        tc = COLUMN_LETTERS.index(match.group(3))
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def _apply_move(self, fr, fc, tr, tc):
        moved, captured = self._make_move(fr, fc, tr, tc)
        self.history.append((fr, fc, tr, tc, moved, captured))
        self.notations.append(self._notation(fr, fc, tr, tc))
        self.turn = opposite_color(piece_color(moved))
        self.can_undo = True

    def _undo_last(self):
        fr, fc, tr, tc, moved, captured = self.history.pop()
        self.notations.pop()
        self._unmake_move(fr, fc, tr, tc, moved, captured)
        self.turn = piece_color(moved)
        self.can_undo = False

    def load_moves(self, notations):
        """Replay saved move strings onto a fresh board (used when continuing a battle)."""
        for text in notations:
            if not text:
                continue
            move = self._parse_move(text)
            if move is None or not self._is_valid_move(*move):
                raise ValueError(f"invalid move in saved record: {text}")
            if piece_color(self.board.grid[move[0]][move[1]]) != self.turn:
                raise ValueError(f"move out of turn in saved record: {text}")
            self._apply_move(*move)
        self.can_undo = False
        self._last_flushed = len(self.history)

    def _sequence(self):
        return ";".join(self.notations)

    def _player_for(self, color):
        return self.player1 if color == RED else self.player2

    def _ensure_record(self):
        if self.game_id is None:
            self.game_id = self.db.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, time.time()
            )

    def _log(self, operation, detail):
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, operation, detail, time.time())

    def _persist_progress(self, force=False):
        if self.game_id is None:
            return
        if force or len(self.history) - self._last_flushed >= PERSIST_INTERVAL:
            self.db.update_game_progress(self.game_id, len(self.history), self._sequence())
            self._last_flushed = len(self.history)

    def _finish(self, winner_color):
        winner = self._player_for(winner_color)
        self.status = "finished"
        self.winner = winner
        self.db.finish_game(
            self.game_id, winner.player_id, time.time(), len(self.history), self._sequence()
        )
        self._log("finish", f"winner={winner.player_id}")

    def _suspend(self):
        self._persist_progress(force=True)
        self.db.suspend_game(self.game_id, len(self.history), self._sequence(), time.time())
        self.status = "suspended"
        self._log("suspend", f"moves={len(self.history)}")

    # ------------------------------------------------------------- output
    def _show_board(self):
        print(self.board.render(self._style()))
        if self.notations:
            print(f"Last move: {self.notations[-1]}")
        side = "红方/Red" if self.turn == RED else "黑方/Black"
        print(f"Moves: {len(self.history)}  Turn: {self._player_for(self.turn).name} ({side})")

    def _style(self):
        if self.config is None:
            return "standard"
        return self.config.get_board_style()

    def _print_help(self):
        print("Move format: column letter + row digit, e.g. B2E2 (columns A-I, rows 0-9)")
        print("Commands: undo | forfeit | tip | save | help")

    # ---------------------------------------------------------------- run
    def run(self):
        """Run the battle loop. Returns 'finished' or 'suspended'."""
        if self.status == "finished":
            return "finished"
        self._ensure_record()
        self.status = "ongoing"
        print(f"\nChinese Chess battle: {self.player1.name} (Red) vs {self.player2.name} (Black)")
        self._print_help()
        while True:
            self._show_board()
            text = input(f"[{self._player_for(self.turn).name}] Enter move: ").strip()
            command = text.lower()
            if command in ("save", "exit", "quit"):
                self._suspend()
                print("Battle saved. You can continue it from 'Continue Battle'.")
                return "suspended"
            if command == "undo":
                if not self.can_undo or not self.history:
                    print("Only the last move can be undone, and not twice in a row.")
                    continue
                undone = self.notations[-1]
                self._undo_last()
                self._log("undo", undone)
                self._persist_progress(force=True)
                print(f"Undid move {undone}.")
                continue
            if command in ("forfeit", "giveup"):
                loser_color = self.turn
                self._log("forfeit", f"{self._player_for(loser_color).player_id} forfeits")
                self._finish(opposite_color(loser_color))
                print(f"{self._player_for(loser_color).name} forfeits. "
                      f"{self.winner.name} wins!")
                return "finished"
            if command == "tip":
                tip = self.get_tip()
                print(f"Suggested move: {tip}" if tip else "No legal move available.")
                continue
            if command in ("help", "?"):
                self._print_help()
                continue

            move = self._parse_move(text)
            if move is None:
                print("输入格式错误：请输入类似 B2E2 的走法（列 A-I，行 0-9）。")
                continue
            fr, fc, tr, tc = move
            piece = self.board.get_piece(fr, fc)
            if piece is None or piece_color(piece) != self.turn:
                print("该位置没有属于你的棋子。")
                continue
            if not self._is_valid_move(fr, fc, tr, tc):
                print("走法不合法：请检查棋子走法、是否被将军或将帅不能照面。")
                continue

            mover = self.turn
            notation = self._notation(fr, fc, tr, tc)
            self._apply_move(fr, fc, tr, tc)
            self._log("move", notation)

            if self._in_check(self.turn):
                print("将军！")
            if not self.has_legal_moves(self.turn):
                self._finish(mover)
                self._show_board()
                if self._in_check(self.turn):
                    print(f"将死！{self._player_for(mover).name} 获胜！")
                else:
                    print(f"困毙（无子可动）！{self._player_for(mover).name} 获胜！")
                return "finished"
            self._persist_progress()
