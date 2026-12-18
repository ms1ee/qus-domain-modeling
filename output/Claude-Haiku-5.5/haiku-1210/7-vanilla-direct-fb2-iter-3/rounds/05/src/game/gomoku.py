"""Gomoku (five-in-a-row) battle module on a 15x15 board."""
import re
import time

BOARD_SIZE = 15
BLACK = 1
WHITE = 2
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○"}
EMPTY_SYMBOL = "+"
MOVE_PATTERN = re.compile(r"^\s*([A-Oa-o])\s*(\d{1,2})\s*$")
WIN_LENGTH = 5
SAVE_INTERVAL = 5
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
HELP_TEXT = (
    "命令: 坐标(如 H8) 落子 | undo/悔棋 撤销上一步 | forfeit/认输 | save/保存退出 | help/帮助"
)


class GomokuBoard:
    """15x15 board. grid[row][col] holds BLACK, WHITE or None (empty)."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        if 0 <= row < self.size and 0 <= col < self.size:
            return self.grid[row][col]
        return None

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        width = {"compact": 1, "standard": 2, "expanded": 3}.get(style, 2)
        lines = [" " * 3 + "".join(COLUMN_LABELS[c].center(width) for c in range(self.size))]
        for r in range(self.size):
            cells = []
            for c in range(self.size):
                symbol = PIECE_SYMBOLS.get(self.grid[r][c], EMPTY_SYMBOL)
                cells.append(symbol.center(width))
            lines.append(f"{r + 1:>2} " + "".join(cells))
        return "\n".join(lines)


class GomokuGame:
    """A gomoku battle between two players. Black (player1) moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard()
        self.move_history = []  # list of (row, col, color)
        self.current_color = BLACK
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.finished = False
        self.winner = None
        self.result_reason = None
        self.can_undo = False
        self.operation_log = []

    # ----- basic helpers -----
    @property
    def current_player(self):
        return self._player_by_color(self.current_color)

    def _player_by_color(self, color):
        return self.player1 if color == BLACK else self.player2

    def _opponent(self, player):
        return self.player2 if player is self.player1 else self.player1

    def _board_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def _log(self, text):
        ts = int(time.time())
        self.operation_log.append(f"{ts} {text}")
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, text, ts)

    def _ensure_record(self):
        """Create the battle record in the database if it does not exist yet."""
        if self.game_id is None and self.db_manager is not None:
            self.start_time = int(time.time())
            self.game_id = self.db_manager.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, self.start_time)
            self._log("对局开始")

    def _parse_position(self, text):
        """Parse 'A10' style coordinates into 0-based (row, col); None if invalid."""
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.match(text)
        if not match:
            return None
        col = COLUMN_LABELS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    @staticmethod
    def _in_bounds(row, col):
        return 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE

    def _is_valid_move(self, row, col):
        if not self._in_bounds(row, col):
            return False
        return self.board.grid[row][col] is None

    def _move_sequence(self):
        return " ".join(f"{COLUMN_LABELS[c]}{r + 1}" for r, c, _ in self.move_history)

    # ----- victory detection (DFS) -----
    def _dfs_run(self, row, col, dr, dc, color):
        """Depth-first walk counting consecutive same-colour stones in one direction."""
        nr, nc = row + dr, col + dc
        if self._in_bounds(nr, nc) and self.board.grid[nr][nc] == color:
            return 1 + self._dfs_run(nr, nc, dr, dc, color)
        return 0

    def _line_length(self, row, col):
        color = self.board.grid[row][col]
        best = 0
        for dr, dc in DIRECTIONS:
            length = 1 + self._dfs_run(row, col, dr, dc, color) + self._dfs_run(row, col, -dr, -dc, color)
            best = max(best, length)
        return best

    def _check_win(self, row, col):
        """True if the piece at (row, col) forms five or more in a row."""
        if self.board.grid[row][col] is None:
            return False
        return self._line_length(row, col) >= WIN_LENGTH

    def _analyze_threats(self, row, col):
        """Pre-check lines through (row, col): warn about fours and open threes."""
        color = self.board.grid[row][col]
        messages = []
        if color is None:
            return messages
        for dr, dc in DIRECTIONS:
            fwd = self._dfs_run(row, col, dr, dc, color)
            back = self._dfs_run(row, col, -dr, -dc, color)
            length = 1 + fwd + back
            end_a = (row + dr * (fwd + 1), col + dc * (fwd + 1))
            end_b = (row - dr * (back + 1), col - dc * (back + 1))
            open_ends = sum(1 for r, c in (end_a, end_b)
                            if self._in_bounds(r, c) and self.board.grid[r][c] is None)
            if length == WIN_LENGTH - 1 and open_ends > 0:
                if open_ends == 2:
                    messages.append("警告：形成活四，下一手即可五连！")
                else:
                    messages.append("警告：形成冲四，请立即防守！")
            elif length == WIN_LENGTH - 2 and open_ends == 2:
                messages.append("提示：形成活三，注意防守。")
        return messages

    # ----- move application -----
    def _apply_move(self, row, col):
        color = self.current_color
        self.board.place_piece(row, col, color)
        self.move_history.append((row, col, color))
        self.can_undo = True
        self.current_color = WHITE if color == BLACK else BLACK
        return color

    def replay(self, moves):
        """Replay a list (or space-separated string) of move tokens without prompting."""
        if isinstance(moves, str):
            moves = moves.split()
        for token in moves:
            pos = self._parse_position(token)
            if pos is None or not self._is_valid_move(*pos):
                raise ValueError(f"无效的历史走法: {token}")
            color = self._apply_move(*pos)
            if self._check_win(*pos):
                self._finish(self._player_by_color(color), "五连获胜")
                return

    def undo(self):
        """Undo only the last move. Returns True on success."""
        if not self.can_undo or not self.move_history:
            return False
        row, col, color = self.move_history.pop()
        self.board.place_piece(row, col, None)
        self.current_color = color
        self.can_undo = False
        self._log(f"悔棋 {COLUMN_LABELS[col]}{row + 1}")
        return True

    def forfeit(self):
        loser = self.current_player
        winner = self._opponent(loser)
        self._log(f"{loser.name} 认输")
        self._finish(winner, "认输")

    def _finish(self, winner, reason):
        self._ensure_record()
        self.finished = True
        self.winner = winner
        self.result_reason = reason
        self.end_time = int(time.time())
        if self.db_manager is not None and self.game_id is not None:
            winner_id = winner.player_id if winner is not None else None
            self.db_manager.finish_game(self.game_id, winner_id, self.end_time,
                                        len(self.move_history), self._move_sequence(),
                                        result_reason=reason)
        if winner is None:
            print(f"对局结束：{reason}。")
        else:
            print(f"对局结束：{winner.name} 获胜（{reason}）。")

    def save_progress(self):
        if self.db_manager is None or self.game_id is None or self.finished:
            return
        self.db_manager.save_progress(self.game_id, len(self.move_history), self._move_sequence())

    def suspend(self):
        """Persist the current state so the battle can be resumed later."""
        self._ensure_record()
        self.save_progress()

    # ----- lifecycle -----
    def start(self):
        """Create the battle record (if new) and start the interactive loop."""
        self._ensure_record()
        self.play()

    def play(self):
        self._ensure_record()
        try:
            while not self.finished:
                self._show_board()
                player = self.current_player
                side = "黑方●" if self.current_color == BLACK else "白方○"
                text = input(f"[{side}] {player.name} 请落子(如 H8)，或输入 help 查看命令: ").strip()
                lowered = text.lower()
                if lowered in ("help", "帮助"):
                    print(HELP_TEXT)
                elif lowered in ("undo", "悔棋"):
                    if self.undo():
                        print("已撤销上一步。")
                    else:
                        print("当前无法悔棋（只能撤销上一步，且仅一次）。")
                elif lowered in ("forfeit", "认输"):
                    self.forfeit()
                elif lowered in ("save", "保存退出"):
                    self.suspend()
                    print("对局已保存，可在“继续对局”中恢复。")
                    return
                else:
                    self._handle_move_text(text)
        except (EOFError, KeyboardInterrupt):
            print("\n对局已中断，进度已保存。")
            self.suspend()

    def _handle_move_text(self, text):
        pos = self._parse_position(text)
        if pos is None:
            print("坐标格式错误，请输入列字母 A-O 加行号 1-15，例如 H8。")
            return
        if not self._is_valid_move(*pos):
            print("该位置不可落子（已有棋子或超出边界）。")
            return
        self._make_move(*pos)

    def _make_move(self, row, col):
        self._ensure_record()
        player = self.current_player
        token = f"{COLUMN_LABELS[col]}{row + 1}"
        self._apply_move(row, col)
        self._log(f"{player.name} 落子 {token}")
        if self._check_win(row, col):
            self._finish(player, "五连获胜")
            return
        for message in self._analyze_threats(row, col):
            print(message)
        if self.board.is_full():
            self._finish(None, "棋盘已满，平局")
            return
        if len(self.move_history) % SAVE_INTERVAL == 0:
            self.save_progress()

    def _show_board(self):
        last = ""
        if self.move_history:
            r, c, _ = self.move_history[-1]
            last = f"  上一步: {COLUMN_LABELS[c]}{r + 1}"
        print(self.board.render(self._board_style()))
        print(f"第 {len(self.move_history) + 1} 手{last}")
