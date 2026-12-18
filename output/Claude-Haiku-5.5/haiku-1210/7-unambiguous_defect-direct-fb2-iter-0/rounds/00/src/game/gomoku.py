"""Gomoku (five in a row) battle module."""

from __future__ import annotations

import time

BOARD_SIZE = 15
EMPTY = 0
BLACK = 1
WHITE = 2
PIECE_SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
AUTOSAVE_INTERVAL = 5
GAME_TYPE = "gomoku"


class GomokuBoard:
    """15x15 board. grid[row][col]; row 0 is the top line (displayed as 1)."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell != EMPTY for line in self.grid for cell in line)

    def render(self, style="standard"):
        """Return the board as text. style: compact / standard / expanded."""
        if style == "compact":
            separator = " "
            show_labels = False
        elif style == "expanded":
            separator = "  "
            show_labels = True
        else:
            separator = " "
            show_labels = True
        lines = []
        if show_labels:
            lines.append("   " + separator.join(COLUMN_LETTERS[: self.size]))
        for row in range(self.size):
            cells = separator.join(PIECE_SYMBOLS[self.grid[row][col]] for col in range(self.size))
            if show_labels:
                lines.append(f"{row + 1:>2} {cells}")
            else:
                lines.append(cells)
        return "\n".join(lines)


class GomokuGame:
    """One gomoku battle between two players. Player1 plays black and moves first."""

    GAME_TYPE = GAME_TYPE

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard()
        self.current_color = BLACK
        self.move_history = []  # list of (row, col, color)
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
    # Basic helpers
    # ------------------------------------------------------------------
    def _log(self, text):
        self.operation_log.append(f"[{time.strftime('%H:%M:%S')}] {text}")

    @staticmethod
    def _notation(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _player_of(self, color):
        return self.player1 if color == BLACK else self.player2

    @staticmethod
    def _opponent(color):
        return WHITE if color == BLACK else BLACK

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def move_sequence_text(self):
        """Return the move history as space separated notation, e.g. 'H8 G9'."""
        return " ".join(self._notation(row, col) for row, col, _ in self.move_history)

    def _parse_position(self, text):
        """Parse 'A10' style coordinates into a 0-based (row, col), or None."""
        if not isinstance(text, str):
            return None
        cleaned = text.strip().upper().replace(" ", "")
        if len(cleaned) < 2 or len(cleaned) > 3:
            return None
        letter = cleaned[0]
        if letter not in COLUMN_LETTERS:
            return None
        number = cleaned[1:]
        if not number.isdigit():
            return None
        row_number = int(number)
        if not 1 <= row_number <= BOARD_SIZE:
            return None
        return row_number - 1, COLUMN_LETTERS.index(letter)

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) == EMPTY

    # ------------------------------------------------------------------
    # DFS-based line detection
    # ------------------------------------------------------------------
    def _dfs_run(self, row, col, dr, dc, color):
        """Depth-first walk along one direction, counting connected stones of color."""
        count = 0
        visited = set()
        stack = [(row + dr, col + dc)]
        while stack:
            r, c = stack.pop()
            if (r, c) in visited or not self.board.in_bounds(r, c):
                continue
            visited.add((r, c))
            if self.board.get_piece(r, c) != color:
                continue
            count += 1
            stack.append((r + dr, c + dc))
        return count

    def _line_length(self, row, col, dr, dc, color):
        """Length of the connected line through (row, col) along (dr, dc)."""
        return 1 + self._dfs_run(row, col, dr, dc, color) + self._dfs_run(row, col, -dr, -dc, color)

    def _check_win(self, row, col):
        """True if the piece at (row, col) forms five or more in a row."""
        color = self.board.get_piece(row, col)
        if color == EMPTY:
            return False
        for dr, dc in DIRECTIONS:
            if self._line_length(row, col, dr, dc, color) >= WIN_LENGTH:
                return True
        return False

    def _has_four(self, color):
        """Threat pre-check: does color currently hold a four-in-a-row line?"""
        for row in range(self.board.size):
            for col in range(self.board.size):
                if self.board.get_piece(row, col) != color:
                    continue
                for dr, dc in DIRECTIONS:
                    if self._line_length(row, col, dr, dc, color) >= WIN_LENGTH - 1:
                        return True
        return False

    # ------------------------------------------------------------------
    # Moves
    # ------------------------------------------------------------------
    def make_move(self, row, col):
        """Place the current player's piece. Returns True when the move is accepted."""
        if not self._is_valid_move(row, col):
            return False
        color = self.current_color
        self.board.place_piece(row, col, color)
        self.move_history.append((row, col, color))
        self._undo_available = True
        self._log(f"{self._player_of(color).name} 落子 {self._notation(row, col)}")
        if self._check_win(row, col):
            self._finish(self._player_of(color), f"{self._player_of(color).name} 五连获胜")
        elif self.board.is_full():
            self._finish(None, "棋盘已满，和棋")
        else:
            self.current_color = self._opponent(color)
            self._after_move_recorded()
        return True

    def undo(self):
        """Undo only the last move. Returns True on success."""
        if self.finished or not self._undo_available or not self.move_history:
            return False
        row, col, color = self.move_history.pop()
        self.board.place_piece(row, col, EMPTY)
        self.current_color = color
        self._undo_available = False
        self._log(f"悔棋: 撤销 {self._player_of(color).name} 的 {self._notation(row, col)}")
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
        winner = self._player_of(self._opponent(color))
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
                position = self._parse_position(token)
                if position is None or not self.make_move(*position):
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
        print(f"\n===== 五子棋: {self.player1.name}(黑 ●) vs {self.player2.name}(白 ○) =====")
        print("坐标格式: 列字母A-O + 行号1-15，例如 H8")
        print("命令: undo/悔棋(撤销上一步)  forfeit/认输  quit/退出(保存并返回)")
        try:
            while not self.finished:
                self._render()
                mover = self._player_of(self.current_color)
                raw = input(f"[{mover.name}] 请落子: ")
                command = raw.strip().lower()
                if command in ("quit", "exit", "退出"):
                    print("对局已保存，返回主菜单。")
                    break
                if command in ("undo", "悔棋"):
                    if self.undo():
                        print("已悔棋（仅可撤销上一步）。")
                    else:
                        print("当前无法悔棋：只能撤销上一步，且需已有落子。")
                    continue
                if command in ("forfeit", "认输", "resign"):
                    self.forfeit()
                    continue
                position = self._parse_position(raw)
                if position is None:
                    print("输入错误：坐标格式应为 字母+数字，例如 H8（列 A-O，行 1-15）。")
                    continue
                row, col = position
                if not self._is_valid_move(row, col):
                    print("该位置不可落子：超出棋盘或已有棋子。")
                    continue
                self.make_move(row, col)
                if not self.finished and self.move_history:
                    last_color = self.move_history[-1][2]
                    if self._has_four(last_color):
                        print(f"警告：{self._player_of(last_color).name} 已形成四连，请注意防守！")
        except (EOFError, KeyboardInterrupt):
            print("\n检测到中断，对局已保存。")
        finally:
            if not self.finished:
                self.save_progress()
        if self.finished:
            self._render()
            print(f"对局结束：{self.result_reason}")
        return self.finished
