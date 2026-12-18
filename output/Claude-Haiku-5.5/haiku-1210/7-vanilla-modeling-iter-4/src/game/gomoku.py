"""Gomoku (five-in-a-row) battle module."""

import re
import time

BLACK = "B"
WHITE = "W"
BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
PERSIST_INTERVAL = 5
STYLE_GAP = {"compact": 1, "standard": 2, "expanded": 3}
POSITION_PATTERN = re.compile(r"([A-O])(\d{1,2})")


def opposite(piece):
    return WHITE if piece == BLACK else BLACK


class GomokuBoard:
    """15x15 Gomoku board. grid[row][col] holds None, BLACK or WHITE."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError("position out of bounds")
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        gap = STYLE_GAP.get(style, 2)
        header = "    " + "".join(COLUMN_LETTERS[c].ljust(gap) for c in range(self.size))
        lines = [header.rstrip()]
        for r in range(self.size):
            cells = "".join(SYMBOLS[self.grid[r][c]].ljust(gap) for c in range(self.size))
            lines.append(f"{r + 1:>3} {cells}".rstrip())
        return "\n".join(lines)


class GomokuGame:
    """A two-player Gomoku battle. Player1 plays black and moves first."""

    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard(BOARD_SIZE)
        self.current_piece = BLACK
        self.history = []          # list of (row, col, piece)
        self.notations = []        # list of coordinate strings like "H8"
        self.can_undo = False
        self.game_id = None
        self.status = "ready"
        self.winner = None
        self._last_flushed = 0

    # ----------------------------------------------------------- helpers
    def _player_for(self, piece):
        return self.player1 if piece == BLACK else self.player2

    def _current_player(self):
        return self._player_for(self.current_piece)

    def _style(self):
        if self.config is None:
            return "standard"
        return self.config.get_board_style()

    def _notation(self, row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _parse_position(self, text):
        """Parse coordinate such as 'A10' into 0-based (row, col); None if invalid."""
        if not isinstance(text, str):
            return None
        cleaned = text.strip().upper().replace(" ", "")
        match = POSITION_PATTERN.fullmatch(cleaned)
        if not match:
            return None
        col = ord(match.group(1)) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    def _dfs(self, row, col, dr, dc, color, visited):
        """Depth-first walk along one direction counting consecutive same-colour stones."""
        if not self.board.in_bounds(row, col):
            return 0
        if (row, col) in visited or self.board.get_piece(row, col) != color:
            return 0
        visited.add((row, col))
        return 1 + self._dfs(row + dr, col + dc, dr, dc, color, visited)

    def _line_length(self, row, col, dr, dc):
        color = self.board.get_piece(row, col)
        if color is None:
            return 0
        visited = set()
        forward = self._dfs(row, col, dr, dc, color, visited)
        backward = self._dfs(row - dr, col - dc, -dr, -dc, color, visited)
        return forward + backward

    def _open_ends(self, row, col, dr, dc, color):
        ends = 0
        r, c = row, col
        while self.board.in_bounds(r, c) and self.board.get_piece(r, c) == color:
            r, c = r + dr, c + dc
        if self.board.in_bounds(r, c) and self.board.get_piece(r, c) is None:
            ends += 1
        r, c = row, col
        while self.board.in_bounds(r, c) and self.board.get_piece(r, c) == color:
            r, c = r - dr, c - dc
        if self.board.in_bounds(r, c) and self.board.get_piece(r, c) is None:
            ends += 1
        return ends

    def _check_win(self, row, col):
        """True if the stone at (row, col) forms five or more in a row."""
        if self.board.get_piece(row, col) is None:
            return False
        return any(self._line_length(row, col, dr, dc) >= 5 for dr, dc in DIRECTIONS)

    def _check_threat(self, row, col):
        """Return 'four' for a four-in-a-row, 'open three' for an open three, or None."""
        color = self.board.get_piece(row, col)
        if color is None:
            return None
        warning = None
        for dr, dc in DIRECTIONS:
            length = self._line_length(row, col, dr, dc)
            if length >= 4:
                return "four"
            if length == 3 and self._open_ends(row, col, dr, dc, color) == 2:
                warning = "open three"
        return warning

    def _apply_move(self, row, col):
        piece = self.current_piece
        self.board.place_piece(row, col, piece)
        self.history.append((row, col, piece))
        self.notations.append(self._notation(row, col))
        self.current_piece = opposite(piece)
        self.can_undo = True
        return piece

    def _undo_last(self):
        row, col, piece = self.history.pop()
        self.notations.pop()
        self.board.place_piece(row, col, None)
        self.current_piece = piece
        self.can_undo = False

    def _sequence(self):
        return ";".join(self.notations)

    def _ensure_record(self):
        if self.game_id is None:
            self.game_id = self.db.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, time.time()
            )

    def _log(self, operation, detail):
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, operation, detail, time.time())

    def _persist_progress(self, force=False):
        """Cache progress to the database every PERSIST_INTERVAL moves."""
        if self.game_id is None:
            return
        if force or len(self.history) - self._last_flushed >= PERSIST_INTERVAL:
            self.db.update_game_progress(self.game_id, len(self.history), self._sequence())
            self._last_flushed = len(self.history)

    def _finish(self, winner):
        self.status = "finished"
        self.winner = winner
        self.db.finish_game(
            self.game_id,
            winner.player_id if winner else None,
            time.time(),
            len(self.history),
            self._sequence(),
        )
        self._log("finish", f"winner={winner.player_id if winner else 'draw'}")

    def _suspend(self):
        self._persist_progress(force=True)
        self.db.suspend_game(self.game_id, len(self.history), self._sequence(), time.time())
        self.status = "suspended"
        self._log("suspend", f"moves={len(self.history)}")

    def load_moves(self, notations):
        """Replay saved coordinate strings onto an empty board (used when continuing a battle)."""
        for text in notations:
            if not text:
                continue
            position = self._parse_position(text)
            if position is None or not self._is_valid_move(*position):
                raise ValueError(f"invalid move in saved record: {text}")
            self._apply_move(*position)
        self.can_undo = False
        self._last_flushed = len(self.history)

    # ------------------------------------------------------------- output
    def _show_board(self):
        print(self.board.render(self._style()))
        if self.notations:
            print(f"Last move: {self.notations[-1]}")
        print(f"Moves: {len(self.history)}  Turn: {self._current_player().name} "
              f"({'●' if self.current_piece == BLACK else '○'})")

    def _print_help(self):
        print("Commands: <coordinate> e.g. H8 | undo | forfeit | save | help")

    # ---------------------------------------------------------------- run
    def run(self):
        """Run the battle loop. Returns 'finished' or 'suspended'."""
        if self.status == "finished":
            return "finished"
        self._ensure_record()
        self.status = "ongoing"
        print(f"\nGomoku battle: {self.player1.name} (●, black) vs {self.player2.name} (○, white)")
        self._print_help()
        while True:
            self._show_board()
            text = input(f"[{self._current_player().name}] Enter move: ").strip()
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
                loser = self._current_player()
                winner = self._player_for(opposite(self.current_piece))
                self._log("forfeit", f"{loser.player_id} forfeits")
                self._finish(winner)
                print(f"{loser.name} forfeits. {winner.name} wins!")
                return "finished"
            if command in ("help", "?"):
                self._print_help()
                continue

            position = self._parse_position(text)
            if position is None:
                print("输入格式错误：请使用字母+数字坐标，例如 H8。")
                continue
            row, col = position
            if not self._is_valid_move(row, col):
                print("该位置已有棋子或超出范围，请重新选择。")
                continue

            mover = self.current_piece
            notation = self._notation(row, col)
            self._apply_move(row, col)
            self._log("move", notation)

            if self._check_win(row, col):
                self._finish(self._player_for(mover))
                self._show_board()
                print(f"五连！{self._player_for(mover).name} 获胜！")
                return "finished"
            if self.board.is_full():
                self._finish(None)
                print("棋盘已满，平局。")
                return "finished"

            threat = self._check_threat(row, col)
            if threat == "four":
                print("警告：形成四连，对手须立即防守！")
            elif threat == "open three":
                print("提示：形成活三，注意防守。")
            self._persist_progress()
