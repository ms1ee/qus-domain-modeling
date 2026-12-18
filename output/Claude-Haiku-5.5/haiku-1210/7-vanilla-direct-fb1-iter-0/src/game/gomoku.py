"""Gomoku (five-in-a-row) battle module."""
import time

BOARD_SIZE = 15
EMPTY = 0
BLACK = 1
WHITE = 2
SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
COL_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
WIN_LENGTH = 5
SAVE_INTERVAL = 5


class GomokuBoard:
    """15x15 board. Cell values: 0 empty, 1 black, 2 white."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = EMPTY if piece is None else piece

    def is_full(self):
        return all(cell != EMPTY for row in self.grid for cell in row)

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        lines = ["    " + sep.join(COL_LETTERS[:self.size])]
        for r in range(self.size):
            cells = sep.join(SYMBOLS[self.grid[r][c]] for c in range(self.size))
            lines.append(f"{r + 1:>3} {cells}")
            if style == "expanded" and r < self.size - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame:
    """Interactive gomoku match between two players (player1 plays black)."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard()
        self.history = []          # list of (row, col, piece)
        self.operation_log = []
        self.game_id = None
        self.start_time = None
        self.current_player = player1
        self.current_piece = BLACK
        self.finished = False
        self.winner = None
        self.undo_allowed = False
        self._suspended = False

    # ----- utilities -----
    def log(self, message):
        self.operation_log.append(f"{time.strftime('%H:%M:%S')} {message}")

    def _style(self):
        if self.config is None:
            return "standard"
        return self.config.get_board_style()

    @staticmethod
    def _position_to_text(row, col):
        return f"{COL_LETTERS[col]}{row + 1}"

    def move_strings(self):
        return [self._position_to_text(r, c) for r, c, _ in self.history]

    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into 0-based (row, col)."""
        if not isinstance(text, str):
            return None
        text = text.strip().upper()
        if len(text) < 2 or len(text) > 3:
            return None
        col_ch = text[0]
        if col_ch not in COL_LETTERS:
            return None
        num_part = text[1:]
        if not num_part.isdigit():
            return None
        num = int(num_part)
        if not (1 <= num <= BOARD_SIZE):
            return None
        return (num - 1, COL_LETTERS.index(col_ch))

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get(row, col) == EMPTY

    # ----- win detection (DFS) -----
    def _dfs_count(self, row, col, dr, dc, piece):
        """Depth-first count of consecutive same-colour pieces in one direction."""
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.get(nr, nc) != piece:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, piece)

    def _line_length(self, row, col, dr, dc):
        piece = self.board.get(row, col)
        return (1 + self._dfs_count(row, col, dr, dc, piece)
                + self._dfs_count(row, col, -dr, -dc, piece))

    def _open_ends(self, row, col, dr, dc):
        """Number of empty cells that terminate the line at both ends."""
        piece = self.board.get(row, col)
        count = 0
        for sign in (1, -1):
            r, c = row + sign * dr, col + sign * dc
            while self.board.in_bounds(r, c) and self.board.get(r, c) == piece:
                r, c = r + sign * dr, c + sign * dc
            if self.board.in_bounds(r, c) and self.board.get(r, c) == EMPTY:
                count += 1
        return count

    def _check_win(self, row, col):
        if self.board.get(row, col) == EMPTY:
            return False
        for dr, dc in DIRECTIONS:
            if self._line_length(row, col, dr, dc) >= WIN_LENGTH:
                return True
        return False

    def _threat_message(self, row, col):
        """Pre-check: four-in-a-row (one move from five) and open three."""
        for dr, dc in DIRECTIONS:
            length = self._line_length(row, col, dr, dc)
            open_ends = self._open_ends(row, col, dr, dc)
            if length == 4 and open_ends >= 1:
                return "四连预警：再落一子即可形成五连，请立即防守！"
            if length == 3 and open_ends == 2:
                return "活三预警：对方可能形成活四，请注意防守。"
        return None

    # ----- state changes -----
    def _place(self, row, col):
        piece = self.current_piece
        self.board.place_piece(row, col, piece)
        self.history.append((row, col, piece))
        return piece

    def _switch_turn(self):
        if self.current_piece == BLACK:
            self.current_piece = WHITE
            self.current_player = self.player2
        else:
            self.current_piece = BLACK
            self.current_player = self.player1

    def _make_move(self, row, col):
        mover = self.current_player
        self._place(row, col)
        self.undo_allowed = True
        self.log(f"{mover.name} 落子 {self._position_to_text(row, col)}")
        if self._check_win(row, col):
            self._finish(mover)
            print(f"\n恭喜 {mover.name} 形成五连，获得胜利！")
            return
        if self.board.is_full():
            self._finish(None)
            print("\n棋盘已满，对局平局。")
            return
        self._switch_turn()
        warning = self._threat_message(row, col)
        if warning:
            print(f"【警告】{warning}")
        if len(self.history) % SAVE_INTERVAL == 0:
            self._save_progress()

    def undo_last_move(self):
        """Undo only the most recent move. Returns True on success."""
        if not self.history or not self.undo_allowed:
            return False
        row, col, piece = self.history.pop()
        self.board.place_piece(row, col, None)
        self.undo_allowed = False
        self.current_piece = piece
        self.current_player = self.player1 if piece == BLACK else self.player2
        self.log(f"悔棋：撤销 {self._position_to_text(row, col)}")
        return True

    def forfeit(self, player=None):
        """Current player (or given player) forfeits; opponent wins."""
        loser = player or self.current_player
        winner = self.player2 if loser is self.player1 else self.player1
        self.log(f"{loser.name} 认输")
        self._finish(winner)
        print(f"\n{loser.name} 认输，{winner.name} 获胜。")

    def restore_from_moves(self, moves):
        """Rebuild the board from saved move strings (data recovery)."""
        for text in moves:
            pos = self._parse_position(text)
            if pos is None or not self._is_valid_move(*pos):
                return False
            self._place(*pos)
            self._switch_turn()
        self.undo_allowed = False
        self.log(f"从存档恢复 {len(moves)} 手")
        return True

    def _finish(self, winner):
        self.finished = True
        self.winner = winner
        if self.game_id is not None:
            self.db.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                int(time.time()),
                len(self.history),
                self.move_strings(),
            )

    def _save_progress(self):
        if self.game_id is not None:
            self.db.save_progress(self.game_id, self.move_strings(), len(self.history))

    # ----- interaction -----
    def _show_status(self):
        print()
        print(self.board.render(self._style()))
        print(f"第 {len(self.history) + 1} 手 | 当前回合: {self.current_player.name} "
              f"({SYMBOLS[self.current_piece]})")

    def handle_command(self, raw):
        text = (raw or "").strip()
        lower = text.lower()
        if not text:
            print("输入不能为空，请输入坐标（如 A10）或命令。")
            return
        if lower in ("quit", "exit", "q", "暂停"):
            self._suspended = True
            return
        if lower == "undo":
            if self.undo_last_move():
                print("已悔棋（仅可撤销上一手）。")
            else:
                print("当前无法悔棋：只能撤销上一手。")
            return
        if lower in ("resign", "forfeit", "认输"):
            self.forfeit()
            return
        pos = self._parse_position(text)
        if pos is None:
            print("坐标格式错误，请输入类似 A10 的坐标（列 A-O，行 1-15）。")
            return
        if not self._is_valid_move(*pos):
            print("该位置已有棋子，无法落子。")
            return
        self._make_move(*pos)

    def play(self, resume=False):
        """Run the interactive battle loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, self.start_time
            )
            self.log("开始对局")
        self._suspended = False
        try:
            while not self.finished and not self._suspended:
                self._show_status()
                raw = input(f"[{self.current_player.name}] 请输入坐标(如 H8)，"
                            f"或 undo/resign/quit: ")
                self.handle_command(raw)
        except (EOFError, KeyboardInterrupt):
            self._suspended = True
            print()
        if self.finished:
            print(self.board.render(self._style()))
            return "finished"
        self._save_progress()
        print("对局已暂存，可通过【继续对局】恢复。")
        return "suspended"
