"""Chinese Chess (Xiangqi) battle module on a 9x10 board."""

from __future__ import annotations

import time

ROWS = 10
COLS = 9
FILE_LETTERS = "abcdefghi"
RED_PALACE_ROWS = (7, 9)
BLACK_PALACE_ROWS = (0, 2)
PALACE_COLS = (3, 5)
ORTHOGONAL = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIAGONAL = ((1, 1), (1, -1), (-1, 1), (-1, -1))
HORSE_STEPS = ((-2, -1), (-2, 1), (2, -1), (2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2))
INFINITY = 10 ** 9
MATE_SCORE = 100000
SEARCH_DEPTH = 2
# Tips (minimax) are only offered during the last 10 moves of a 100-move reference horizon.
TIP_START_MOVE = 90
SAVE_INTERVAL = 5
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"}
HELP_TEXT = (
    "Commands: move as 'b2 e2' or 'b2e2' (file a-i, row 0-9; row 0 = Black's back rank); "
    "U = undo last move; F = forfeit; T = tip (last 10 moves only); "
    "Q = save and quit to lobby; H = help."
)


def is_red(piece):
    return piece is not None and piece.isupper()


def to_xiangqi_coordinate(row, col):
    return f"{FILE_LETTERS[col]}{row}"


def parse_xiangqi_move(text):
    """Parse 'b2e2' / 'b2 e2' into (from_row, from_col, to_row, to_col), or None."""
    if not text:
        return None
    s = "".join(ch for ch in str(text).lower() if ch not in " -")
    if len(s) != 4:
        return None
    if s[0] not in FILE_LETTERS or s[2] not in FILE_LETTERS:
        return None
    if not (s[1].isdigit() and s[3].isdigit()):
        return None
    from_row, to_row = int(s[1]), int(s[3])
    if from_row >= ROWS or to_row >= ROWS:
        return None
    return from_row, FILE_LETTERS.index(s[0]), to_row, FILE_LETTERS.index(s[2])


class XiangqiBoard:
    """Board state and movement rule engine. grid[row][col]; None = empty."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        back_rank = "RHEAKAEHR"
        for col, piece in enumerate(back_rank):
            self.grid[9][col] = piece
            self.grid[0][col] = piece.lower()
        self.grid[7][1] = self.grid[7][7] = "C"
        self.grid[2][1] = self.grid[2][7] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    @staticmethod
    def in_bounds(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def in_palace(self, red, row, col):
        rows = RED_PALACE_ROWS if red else BLACK_PALACE_ROWS
        return rows[0] <= row <= rows[1] and PALACE_COLS[0] <= col <= PALACE_COLS[1]

    @staticmethod
    def crossed_river(red, row):
        return row <= 4 if red else row >= 5

    def find_king(self, red):
        target = "K" if red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return r, c
        return None

    def kings_face(self):
        """True if the two generals face each other on an open file."""
        red_king = self.find_king(True)
        black_king = self.find_king(False)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        col = red_king[1]
        low, high = sorted((red_king[0], black_king[0]))
        for r in range(low + 1, high):
            if self.grid[r][col] is not None:
                return False
        return True

    def pseudo_moves(self, row, col):
        """Destinations allowed by the piece's own movement pattern (ignores self-check)."""
        piece = self.grid[row][col]
        if piece is None:
            return []
        red = is_red(piece)
        kind = piece.upper()
        moves = []

        def can_land(r, c):
            if not self.in_bounds(r, c):
                return False
            target = self.grid[r][c]
            return target is None or is_red(target) != red

        if kind == "K":
            for dr, dc in ORTHOGONAL:
                r, c = row + dr, col + dc
                if self.in_palace(red, r, c) and can_land(r, c):
                    moves.append((r, c))
        elif kind == "A":
            for dr, dc in DIAGONAL:
                r, c = row + dr, col + dc
                if self.in_palace(red, r, c) and can_land(r, c):
                    moves.append((r, c))
        elif kind == "E":
            for dr, dc in DIAGONAL:
                r, c = row + 2 * dr, col + 2 * dc
                if not can_land(r, c):
                    continue
                if self.grid[row + dr][col + dc] is not None:  # blocked eye
                    continue
                if (red and r < 5) or (not red and r > 4):  # cannot cross the river
                    continue
                moves.append((r, c))
        elif kind == "H":
            for dr, dc in HORSE_STEPS:
                r, c = row + dr, col + dc
                if not can_land(r, c):
                    continue
                if abs(dr) == 2:
                    leg = (row + dr // 2, col)
                else:
                    leg = (row, col + dc // 2)
                if self.grid[leg[0]][leg[1]] is not None:  # blocked leg
                    continue
                moves.append((r, c))
        elif kind == "R":
            for dr, dc in ORTHOGONAL:
                r, c = row + dr, col + dc
                while self.in_bounds(r, c):
                    target = self.grid[r][c]
                    if target is None:
                        moves.append((r, c))
                    else:
                        if is_red(target) != red:
                            moves.append((r, c))
                        break
                    r += dr
                    c += dc
        elif kind == "C":
            for dr, dc in ORTHOGONAL:
                r, c = row + dr, col + dc
                screen = False
                while self.in_bounds(r, c):
                    target = self.grid[r][c]
                    if not screen:
                        if target is None:
                            moves.append((r, c))
                        else:
                            screen = True
                    elif target is not None:
                        if is_red(target) != red:
                            moves.append((r, c))
                        break
                    r += dr
                    c += dc
        elif kind == "P":
            forward = -1 if red else 1
            r, c = row + forward, col
            if can_land(r, c):
                moves.append((r, c))
            if self.crossed_river(red, row):
                for dc in (1, -1):
                    r, c = row, col + dc
                    if can_land(r, c):
                        moves.append((r, c))
        return moves

    def is_attacked(self, row, col, by_red):
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is not None and is_red(piece) == by_red:
                    if (row, col) in self.pseudo_moves(r, c):
                        return True
        return False

    def in_check(self, red):
        king = self.find_king(red)
        if king is None:
            return False
        return self.is_attacked(king[0], king[1], not red)

    def apply_move(self, fr, fc, tr, tc):
        """Move without legality checks. Returns the captured piece (or None)."""
        piece = self.grid[fr][fc]
        captured = self.grid[tr][tc]
        self.grid[tr][tc] = piece
        self.grid[fr][fc] = None
        return captured

    def undo_move(self, fr, fc, tr, tc, captured):
        piece = self.grid[tr][tc]
        self.grid[fr][fc] = piece
        self.grid[tr][tc] = captured

    def is_legal_move(self, fr, fc, tr, tc):
        if not (self.in_bounds(fr, fc) and self.in_bounds(tr, tc)):
            return False
        piece = self.grid[fr][fc]
        if piece is None or (tr, tc) not in self.pseudo_moves(fr, fc):
            return False
        red = is_red(piece)
        captured = self.apply_move(fr, fc, tr, tc)
        try:
            legal = not self.in_check(red) and not self.kings_face()
        finally:
            self.undo_move(fr, fc, tr, tc, captured)
        return legal

    def legal_moves(self, red):
        moves = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None or is_red(piece) != red:
                    continue
                for tr, tc in self.pseudo_moves(r, c):
                    if self.is_legal_move(r, c, tr, tc):
                        moves.append((r, c, tr, tc))
        return moves

    def has_legal_move(self, red):
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None or is_red(piece) != red:
                    continue
                for tr, tc in self.pseudo_moves(r, c):
                    if self.is_legal_move(r, c, tr, tc):
                        return True
        return False

    # ----- evaluation and minimax (tips only) -----
    def evaluate(self):
        """Material score from Red's perspective, with a small bonus for crossed soldiers."""
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None:
                    continue
                red = is_red(piece)
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P" and self.crossed_river(red, r):
                    value += 10
                score += value if red else -value
        return score

    def _search(self, depth, red_turn, alpha, beta):
        if depth == 0:
            return self.evaluate()
        moves = self.legal_moves(red_turn)
        if not moves:
            return -MATE_SCORE if red_turn else MATE_SCORE
        if red_turn:
            value = -INFINITY
            for fr, fc, tr, tc in moves:
                captured = self.apply_move(fr, fc, tr, tc)
                value = max(value, self._search(depth - 1, False, alpha, beta))
                self.undo_move(fr, fc, tr, tc, captured)
                alpha = max(alpha, value)
                if alpha >= beta:
                    break
            return value
        value = INFINITY
        for fr, fc, tr, tc in moves:
            captured = self.apply_move(fr, fc, tr, tc)
            value = min(value, self._search(depth - 1, True, alpha, beta))
            self.undo_move(fr, fc, tr, tc, captured)
            beta = min(beta, value)
            if alpha >= beta:
                break
        return value

    def best_move(self, red, depth=SEARCH_DEPTH):
        """Minimax search for the side to move. Returns ((fr, fc, tr, tc), score) or None."""
        moves = self.legal_moves(red)
        if not moves:
            return None
        best = None
        best_score = -INFINITY if red else INFINITY
        for fr, fc, tr, tc in moves:
            captured = self.apply_move(fr, fc, tr, tc)
            score = self._search(depth - 1, not red, -INFINITY, INFINITY)
            self.undo_move(fr, fc, tr, tc, captured)
            if (red and score > best_score) or (not red and score < best_score):
                best_score = score
                best = (fr, fc, tr, tc)
        return best, best_score

    def render(self, style="standard"):
        if style == "compact":
            sep, labels = "", False
        elif style == "expanded":
            sep, labels = "   ", True
        else:
            sep, labels = " ", True
        lines = []
        if labels:
            lines.append("   " + sep.join(FILE_LETTERS))
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None:
                    cells.append("+")
                elif is_red(piece):
                    cells.append(RED_NAMES[piece.upper()])
                else:
                    cells.append(BLACK_NAMES[piece.upper()])
            prefix = f"{r:>2} " if labels else ""
            lines.append(prefix + sep.join(cells))
            if r == 4:
                lines.append("        楚 河        汉 界")
        return "\n".join(lines)


class XiangqiGame:
    """Chinese Chess battle. player1 plays Red (moves first), player2 plays Black."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.moves = []
        self.game_id = None
        self.start_time = None
        self.operation_log = []
        self.finished = False
        self.winner = None
        self.can_undo = False

    # ----- state -----
    @property
    def total_moves(self):
        return len(self.moves)

    def current_red(self):
        return len(self.moves) % 2 == 0

    def current_player(self):
        return self.player1 if self.current_red() else self.player2

    def move_sequence(self):
        return ";".join(m["token"] for m in self.moves)

    # ----- rules -----
    def _parse_move(self, text):
        return parse_xiangqi_move(text)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Legal for the side to move: own piece, movement pattern, no self-check, no facing generals."""
        piece = self.board.get_piece(from_row, from_col) if self.board.in_bounds(from_row, from_col) else None
        if piece is None or is_red(piece) != self.current_red():
            return False
        return self.board.is_legal_move(from_row, from_col, to_row, to_col)

    # ----- moves -----
    def make_move(self, from_row, from_col, to_row, to_col):
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return "invalid"
        mover_red = self.current_red()
        token = (f"{to_xiangqi_coordinate(from_row, from_col)}"
                 f"{to_xiangqi_coordinate(to_row, to_col)}")
        captured = self.board.apply_move(from_row, from_col, to_row, to_col)
        self.moves.append({"token": token, "fr": from_row, "fc": from_col,
                           "tr": to_row, "tc": to_col, "captured": captured})
        self.can_undo = True
        opponent_red = not mover_red
        if not self.board.has_legal_move(opponent_red):
            self.finished = True
            self.winner = self.player1 if mover_red else self.player2
            return "win"
        if self.board.in_check(opponent_red):
            return "check"
        return "ok"

    def undo(self):
        """Undo only the last move."""
        if not self.can_undo or not self.moves:
            return False
        last = self.moves.pop()
        self.board.undo_move(last["fr"], last["fc"], last["tr"], last["tc"], last["captured"])
        self.can_undo = False
        return True

    def forfeit(self):
        loser = self.current_player()
        self.winner = self.player2 if loser is self.player1 else self.player1
        self.finished = True

    def load_moves(self, tokens):
        for token in tokens:
            parsed = self._parse_move(token)
            if parsed is None or not self._is_valid_move(*parsed):
                raise ValueError(f"invalid saved move: {token}")
            status = self.make_move(*parsed)
            if status == "win":
                break
        self.can_undo = False

    def tip_available(self):
        return not self.finished and self.total_moves >= TIP_START_MOVE

    def get_tip(self):
        """Minimax suggestion, available only in the final 10 moves window."""
        if not self.tip_available():
            return None
        result = self.board.best_move(self.current_red())
        if result is None:
            return None
        (fr, fc, tr, tc), _score = result
        return f"{to_xiangqi_coordinate(fr, fc)}{to_xiangqi_coordinate(tr, tc)}"

    # ----- logging and persistence -----
    def _log(self, message):
        self.operation_log.append(f"{time.strftime('%H:%M:%S')} {message}")
        if self.config_manager is not None:
            self.config_manager.append_log(f"[xiangqi game {self.game_id}] {message}")

    def _ensure_record(self):
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db_manager.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time
            )

    def _save_progress(self):
        if self.game_id is not None:
            self.db_manager.update_game_progress(self.game_id, self.total_moves, self.move_sequence())

    def _finish_record(self):
        winner_id = self.winner.player_id if self.winner is not None else None
        self.db_manager.finish_game(self.game_id, winner_id, int(time.time()),
                                    self.total_moves, self.move_sequence())

    # ----- interaction -----
    def handle_input(self, text):
        """Process one command. Returns (action, message)."""
        command = text.strip().lower()
        if command in ("u", "undo"):
            if self.undo():
                self._log("undo last move")
                return "undo", "Last move undone."
            return "invalid", "无法悔棋：只能撤销最后一步，且当前没有可撤销的走法。"
        if command in ("f", "forfeit"):
            mover = self.current_player()
            self.forfeit()
            self._log(f"{mover.name} forfeited")
            return "forfeit", f"{mover.name} forfeited. {self.winner.name} wins!"
        if command in ("q", "quit"):
            return "quit", ""
        if command in ("h", "help"):
            return "help", HELP_TEXT
        if command in ("t", "tip"):
            if not self.tip_available():
                return "invalid", "提示仅在对局最后 10 步内可用。"
            tip = self.get_tip()
            return "help", f"Suggested move: {tip}" if tip else "No suggestion available."
        parsed = self._parse_move(text)
        if parsed is None:
            return "invalid", "走法格式错误：请输入如 b2e2 或 b2 e2（列 a-i，行 0-9）。"
        if not self._is_valid_move(*parsed):
            return "invalid", "非法走法：请检查棋子归属、走法规则、是否送将或将帅照面。"
        mover = self.current_player()
        self._log(f"{mover.name} {self.moves and '' or ''}{self._parse_move(text) and text.strip().lower().replace(' ', '')}")
        status = self.make_move(*parsed)
        if status == "win":
            return "win", f"{mover.name} 获胜！（对方无合法走法）"
        if status == "check":
            return "move", "将军！"
        return "move", ""

    def _read_line(self):
        try:
            return input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            return "q"

    def play(self):
        """Run the interactive battle loop. Returns 'finished' or 'saved'."""
        self._ensure_record()
        style = self.config_manager.get_board_style() if self.config_manager else "standard"
        print(f"\n=== Chinese Chess: {self.player1.name} (Red) vs {self.player2.name} (Black) ===")
        print(HELP_TEXT)
        message = ""
        while not self.finished:
            print(self.board.render(style))
            if message:
                print(message)
            current = self.current_player()
            side = "Red" if self.current_red() else "Black"
            print(f"Move {self.total_moves + 1}: {current.name} ({side}) to move")
            action, message = self.handle_input(self._read_line())
            if action == "quit":
                self._save_progress()
                print("Battle saved. You can resume it from 'Continue Battle'.")
                return "saved"
            if action in ("move", "undo") and (action == "undo" or self.total_moves % SAVE_INTERVAL == 0):
                self._save_progress()
        print(self.board.render(style))
        if message:
            print(message)
        self._finish_record()
        return "finished"
