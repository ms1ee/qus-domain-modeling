"""Gomoku (five-in-a-row) battle module."""
import re
import time

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
PIECE_SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
FLUSH_INTERVAL = 5
SPACING = {"compact": 0, "standard": 1, "expanded": 2}

HELP_TEXT = (
    "命令: 坐标落子(如 H8)  u=悔棋(仅上一步)  f=认输  s=暂存并返回菜单  h=帮助"
)


def _read_input(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        return "s"


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        if not (0 <= row < self.size and 0 <= col < self.size):
            raise ValueError("position out of board")
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render(self, style="standard"):
        gap = " " * SPACING.get(style, 1)
        header = "   " + "".join(label + gap for label in COLUMN_LABELS[:self.columns]).rstrip()
        lines = [header]
        for r in range(self.rows):
            cells = "".join(PIECE_SYMBOLS[self.grid[r][c]] + gap for c in range(self.columns)).rstrip()
            lines.append("%2d %s" % (r + 1, cells))
        return "\n".join(lines)


class GomokuGame:
    game_type = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1          # black side, moves first
        self.player2 = player2          # white side
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard(BOARD_SIZE)
        self.moves = []                 # list of (row, col, piece)
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.undo_available = False
        self.unflushed = 0
        self.last_warning = None
        self.operation_log = []
        self._record_finished = False

    # ---------- basic helpers ----------
    def current_piece(self):
        return BLACK if len(self.moves) % 2 == 0 else WHITE

    def _owner(self, piece):
        return self.player1 if piece == BLACK else self.player2

    def current_player(self):
        return self._owner(self.current_piece())

    @staticmethod
    def _label(row, col):
        return "%s%d" % (COLUMN_LABELS[col], row + 1)

    def move_sequence(self):
        return " ".join(self._label(r, c) for r, c, _ in self.moves)

    def _in_board(self, row, col):
        return 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE

    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        match = re.fullmatch(r"\s*([A-Oa-o])\s*(\d{1,2})\s*", text)
        if not match:
            return None
        col = COLUMN_LABELS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not self._in_board(row, col):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        return self._in_board(row, col) and self.board.grid[row][col] is None

    # ---------- victory detection (DFS) ----------
    def _dfs_count(self, row, col, dr, dc, piece):
        r, c = row + dr, col + dc
        if not self._in_board(r, c) or self.board.grid[r][c] != piece:
            return 0
        return 1 + self._dfs_count(r, c, dr, dc, piece)

    def _check_win(self, row, col):
        piece = self.board.grid[row][col]
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            length = 1 + self._dfs_count(row, col, dr, dc, piece) \
                + self._dfs_count(row, col, -dr, -dc, piece)
            if length >= 5:
                return True
        return False

    def _open_end(self, row, col, dr, dc, piece):
        r, c = row + dr, col + dc
        while self._in_board(r, c) and self.board.grid[r][c] == piece:
            r += dr
            c += dc
        return self._in_board(r, c) and self.board.grid[r][c] is None

    def _threat_message(self, row, col):
        piece = self.board.grid[row][col]
        advanced = None
        for dr, dc in DIRECTIONS:
            length = 1 + self._dfs_count(row, col, dr, dc, piece) \
                + self._dfs_count(row, col, -dr, -dc, piece)
            open_ends = int(self._open_end(row, col, dr, dc, piece)) \
                + int(self._open_end(row, col, -dr, -dc, piece))
            if length >= 4 and open_ends > 0:
                return "警告：形成四连，对方须立即防守！"
            if length == 3 and open_ends == 2:
                advanced = "提示：形成活三，留意后续三步内成五的威胁。"
        return advanced

    # ---------- move operations ----------
    def apply_move(self, row, col):
        if not self._is_valid_move(row, col):
            return False
        self._ensure_record()
        piece = self.current_piece()
        self.board.place_piece(row, col, piece)
        self.moves.append((row, col, piece))
        self.undo_available = True
        self.unflushed += 1
        if self._check_win(row, col):
            self.finished = True
            self.winner = self._owner(piece)
            self.last_warning = None
            self._finish()
        else:
            self.last_warning = self._threat_message(row, col)
        return True

    def undo_last_move(self):
        if self.finished or not self.undo_available or not self.moves:
            return False
        row, col, _ = self.moves.pop()
        self.board.place_piece(row, col, None)
        self.undo_available = False
        self.unflushed += 1
        return True

    def resume(self, game_id, tokens):
        """Restore a stored battle from its move tokens. Returns number of moves restored."""
        self.game_id = game_id
        restored = 0
        for token in tokens:
            position = self._parse_position(token)
            if position is None or not self.apply_move(*position):
                break
            restored += 1
        self.unflushed = 0
        return restored

    # ---------- persistence and logging ----------
    def _ensure_record(self):
        """Create the battle record on the first accepted move (once)."""
        if self.game_id is None:
            self.start_time = time.time()
            self.game_id = self.db.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, self.start_time)
            self._log("start", "%s(黑) vs %s(白)" % (self.player1.name, self.player2.name))

    def _log(self, operation, details):
        self.operation_log.append((time.time(), operation, details))
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, operation, details, time.time())

    def _flush(self):
        if self.game_id is not None:
            self.db.update_progress(self.game_id, len(self.moves), self.move_sequence())
        self.unflushed = 0

    def _finish(self):
        if self._record_finished:
            return
        self._record_finished = True
        winner_id = self.winner.player_id if self.winner else None
        if self.game_id is not None:
            self.db.finish_game(self.game_id, winner_id, time.time(),
                                len(self.moves), self.move_sequence())
        self._log("finish", "胜者: %s" % (self.winner.name if self.winner else "和局"))

    def _forfeit(self):
        loser_piece = self.current_piece()
        self.winner = self._owner(WHITE if loser_piece == BLACK else BLACK)
        self.finished = True
        self._log("forfeit", "%s 认输" % self.current_player().name)

    def _suspend(self):
        self._flush()
        self._log("suspend", "对局暂存退出")

    def _show(self):
        style = self.config.get_display_style() if self.config else "standard"
        print(self.board.render(style))

    # ---------- interactive loop ----------
    def run(self):
        """Run the interactive battle. Returns the winner Player, or None if suspended/draw."""
        if self.game_id is None:
            self._ensure_record()
        else:
            self._log("resume", "从第%d手恢复对局" % len(self.moves))
        self._flush()
        print(HELP_TEXT)

        while not self.finished:
            self._show()
            if self.last_warning:
                print(self.last_warning)
                self.last_warning = None
            side_text = "黑方●" if self.current_piece() == BLACK else "白方○"
            raw = _read_input("[%s] %s 落子 > " % (side_text, self.current_player().name))
            cmd = raw.lower()
            if cmd == "s":
                self._suspend()
                print("对局已暂存，可通过【继续对局】恢复。")
                return None
            if cmd == "f":
                self._forfeit()
                break
            if cmd == "u":
                if self.undo_last_move():
                    self._log("undo", "悔棋一步")
                    print("已悔棋。")
                else:
                    print("只能悔棋上一步（且仅一次）。")
                continue
            if cmd == "h":
                print(HELP_TEXT)
                continue
            position = self._parse_position(raw)
            if position is None:
                print("输入格式错误，请使用如 H8 的坐标格式（列A-O，行1-15）。")
                continue
            if not self._is_valid_move(*position):
                print("无效落子：位置超出棋盘或已有棋子。")
                continue
            self.apply_move(*position)
            self._log("move", self._label(*position))
            if self.finished:
                break
            if self.unflushed >= FLUSH_INTERVAL:
                self._flush()

        self._show()
        self._finish()
        if self.winner:
            print("对局结束，胜者: %s" % self.winner.name)
        return self.winner
