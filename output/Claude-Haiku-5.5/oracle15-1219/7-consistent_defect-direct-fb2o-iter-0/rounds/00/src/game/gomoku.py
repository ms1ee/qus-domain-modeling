"""Gomoku (five-in-a-row) battle module on a 15x15 board."""

from __future__ import annotations

import time

BOARD_SIZE = 15
BLACK_PIECE = "B"
WHITE_PIECE = "W"
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
PIECE_SYMBOLS = {None: "+", BLACK_PIECE: "●", WHITE_PIECE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
THREAT_LENGTH = 4      # four in a row: one move from victory
ADVANCE_LENGTH = 3     # three in a row: advanced warning
SAVE_INTERVAL = 5      # cache the battle every 5 moves
HELP_TEXT = (
    "Commands: coordinate such as H8 (column A-O, row 1-15) places a piece; "
    "U = undo last move; F = forfeit; Q = save and quit to lobby; H = help."
)


def to_coordinate(row, col):
    return f"{COLUMN_LETTERS[col]}{row + 1}"


def parse_gomoku_coordinate(text):
    """Parse 'A10' style coordinates into 0-based (row, col). Returns None if invalid."""
    if not text:
        return None
    s = str(text).strip().upper()
    if len(s) < 2:
        return None
    letter = s[0]
    if letter not in COLUMN_LETTERS:
        return None
    digits = s[1:]
    if not digits.isdigit():
        return None
    row = int(digits) - 1
    col = COLUMN_LETTERS.index(letter)
    if not (0 <= row < BOARD_SIZE):
        return None
    return row, col


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def render(self, style="standard"):
        if style == "compact":
            sep, labels = "", False
        elif style == "expanded":
            sep, labels = "   ", True
        else:
            sep, labels = " ", True
        lines = []
        if labels:
            lines.append("    " + sep.join(COLUMN_LETTERS[: self.size]))
        for r in range(self.size):
            cells = [PIECE_SYMBOLS[self.grid[r][c]] for c in range(self.size)]
            prefix = f"{r + 1:>3} " if labels else ""
            lines.append(prefix + sep.join(cells))
        return "\n".join(lines)


class GomokuGame:
    """Gomoku battle. player1 plays Black (first), player2 plays White."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard(BOARD_SIZE)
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

    def current_piece(self):
        return BLACK_PIECE if len(self.moves) % 2 == 0 else WHITE_PIECE

    def current_player(self):
        return self.player1 if self.current_piece() == BLACK_PIECE else self.player2

    def move_sequence(self):
        return ";".join(to_coordinate(m["row"], m["col"]) for m in self.moves)

    # ----- coordinates and rules -----
    def _parse_position(self, text):
        return parse_gomoku_coordinate(text)

    def _is_valid_move(self, row, col):
        """Valid if on the board and not already holding the current player's own piece.
        Placing on an opponent's piece is allowed and replaces it."""
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) != self.current_piece()

    def _dfs_extend(self, row, col, dr, dc, piece):
        """Depth-first walk along one direction counting consecutive same-colour pieces."""
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.get_piece(nr, nc) != piece:
            return 0
        return 1 + self._dfs_extend(nr, nc, dr, dc, piece)

    def _line_length(self, row, col, dr, dc):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return 0
        return 1 + self._dfs_extend(row, col, dr, dc, piece) + self._dfs_extend(row, col, -dr, -dc, piece)

    def _max_line_length(self, row, col):
        return max(self._line_length(row, col, dr, dc) for dr, dc in DIRECTIONS)

    def _check_win(self, row, col):
        """True if the piece at (row, col) completes five (or more) in a row."""
        return self._max_line_length(row, col) >= WIN_LENGTH

    def _check_threat(self, row, col):
        """Pre-check for the piece at (row, col): 'four', 'three' or None."""
        length = self._max_line_length(row, col)
        if length >= WIN_LENGTH:
            return None
        if length == THREAT_LENGTH:
            return "four"
        if length == ADVANCE_LENGTH:
            return "three"
        return None

    # ----- moves -----
    def _apply_move(self, row, col):
        piece = self.current_piece()
        replaced = self.board.get_piece(row, col)
        self.board.place_piece(row, col, piece)
        self.moves.append({"row": row, "col": col, "piece": piece, "replaced": replaced})
        self.can_undo = True
        if self._check_win(row, col):
            self.finished = True
            self.winner = self.player1 if piece == BLACK_PIECE else self.player2
            return "win"
        if len(self.moves) >= self.board.size * self.board.size:
            self.finished = True
            self.winner = None
            return "draw"
        return "ok"

    def make_move(self, row, col):
        if not self._is_valid_move(row, col):
            return "invalid"
        return self._apply_move(row, col)

    def undo(self):
        """Undo only the last move."""
        if not self.can_undo or not self.moves:
            return False
        last = self.moves.pop()
        self.board.place_piece(last["row"], last["col"], last["replaced"])
        self.can_undo = False
        return True

    def forfeit(self):
        loser = self.current_player()
        self.winner = self.player2 if loser is self.player1 else self.player1
        self.finished = True

    def load_moves(self, tokens):
        """Rebuild the board from a saved move list (used when resuming)."""
        for token in tokens:
            pos = self._parse_position(token)
            if pos is None or not self._is_valid_move(*pos):
                raise ValueError(f"invalid saved move: {token}")
            status = self._apply_move(*pos)
            if status in ("win", "draw"):
                break
        self.can_undo = False

    # ----- logging and persistence -----
    def _log(self, message):
        self.operation_log.append(f"{time.strftime('%H:%M:%S')} {message}")
        if self.config_manager is not None:
            self.config_manager.append_log(f"[gomoku game {self.game_id}] {message}")

    def _ensure_record(self):
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db_manager.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, self.start_time
            )

    def _save_progress(self):
        if self.game_id is not None:
            self.db_manager.update_game_progress(self.game_id, self.total_moves, self.move_sequence())

    def _finish_record(self):
        winner_id = self.winner.player_id if self.winner is not None else None
        self.db_manager.finish_game(self.game_id, winner_id, int(time.time()),
                                    self.total_moves, self.move_sequence())

    # ----- interaction -----
    def _threat_message(self, row, col):
        threat = self._check_threat(row, col)
        if threat == "four":
            return "Warning: four in a row! The opponent must block immediately."
        if threat == "three":
            return "Advisory: an open three has been formed."
        return ""

    def handle_input(self, text):
        """Process one command. Returns (action, message)."""
        command = text.strip().lower()
        if command in ("u", "undo"):
            if self.undo():
                self._log("undo last move")
                return "undo", "Last move undone."
            return "invalid", "无法悔棋：只能撤销最后一步，且当前没有可撤销的落子。"
        if command in ("f", "forfeit"):
            mover = self.current_player()
            self.forfeit()
            self._log(f"{mover.name} forfeited")
            return "forfeit", f"{mover.name} forfeited. {self.winner.name} wins!"
        if command in ("q", "quit"):
            return "quit", ""
        if command in ("h", "help"):
            return "help", HELP_TEXT
        pos = self._parse_position(text)
        if pos is None:
            return "invalid", "坐标无效：请输入列字母 A-O 加行号 1-15，例如 H8。"
        row, col = pos
        if not self._is_valid_move(row, col):
            return "invalid", "无效落子：坐标越界或该位置已是己方棋子。"
        player = self.current_player()
        symbol = "●" if self.current_piece() == BLACK_PIECE else "○"
        status = self.make_move(row, col)
        self._log(f"{player.name} {symbol} {to_coordinate(row, col)}")
        if status == "win":
            return "win", f"{player.name} 形成五连珠，获胜！"
        if status == "draw":
            return "draw", "棋盘已满，平局。"
        return "move", self._threat_message(row, col)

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
        print(f"\n=== Gomoku: {self.player1.name} (Black ●) vs {self.player2.name} (White ○) ===")
        print(HELP_TEXT)
        message = ""
        while not self.finished:
            print(self.board.render(style))
            if message:
                print(message)
            current = self.current_player()
            symbol = "●" if self.current_piece() == BLACK_PIECE else "○"
            print(f"Move {self.total_moves + 1}: {current.name} ({symbol}) to play")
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
