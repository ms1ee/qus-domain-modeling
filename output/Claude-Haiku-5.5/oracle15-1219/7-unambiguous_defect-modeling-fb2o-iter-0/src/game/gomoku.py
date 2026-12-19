"""Gomoku (five in a row) game: board, rules, DFS win detection and battle flow."""

import re
import time

BOARD_SIZE = 15
WIN_LENGTH = 5
BLACK = "B"
WHITE = "W"
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SYMBOLS = {BLACK: "●", WHITE: "○"}
EMPTY_SYMBOL = "+"
SPACING = {"compact": 1, "standard": 2, "expanded": 3}
CACHE_INTERVAL = 5
POSITION_RE = re.compile(r"^([A-O])(\d{1,2})$")

HELP_TEXT = (
    "操作说明:\n"
    "  坐标落子: 列字母 A-O + 行号 1-15，例如 A10 或 H8\n"
    "  U: 悔棋（只能撤销上一手）\n"
    "  Q: 认输\n"
    "  H: 显示帮助"
)


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        sep = " " * SPACING.get(style, SPACING["standard"])
        lines = ["    " + sep.join(COLUMN_LETTERS[:self.size])]
        for r in range(self.size):
            cells = []
            for c in range(self.size):
                piece = self.grid[r][c]
                if piece is None:
                    cells.append(EMPTY_SYMBOL)
                else:
                    cells.append(SYMBOLS.get(piece, str(piece)))
            lines.append("%3d " % (r + 1) + sep.join(cells))
        return "\n".join(lines)


class GomokuGame:
    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard()
        self.moves = []              # list of (row, col, color)
        self.current_color = BLACK
        self.game_id = None
        self.finished = False
        self.winner_id = None
        self.undo_available = False
        self.pending_moves = 0
        self.threat_warning = ""
        self.result_text = ""

    # ----- helpers --------------------------------------------------------

    def _player_of(self, color):
        return self.player1 if color == BLACK else self.player2

    @staticmethod
    def _opponent(color):
        return WHITE if color == BLACK else BLACK

    @staticmethod
    def _to_token(row, col):
        return "%s%d" % (COLUMN_LETTERS[col], row + 1)

    def move_sequence(self):
        return " ".join(self._to_token(r, c) for r, c, _ in self.moves)

    def _log(self, operation, details=""):
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, operation, details)

    def _flush(self):
        """Write the cached move sequence to storage (cache flush)."""
        self.pending_moves = 0
        if self.game_id is not None:
            self.db.save_progress(self.game_id, len(self.moves), self.move_sequence())

    def _parse_position(self, text):
        if not text:
            return None
        match = POSITION_RE.match(text.strip().upper())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1))
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) is None

    def _dfs_line_length(self, row, col, dr, dc, color):
        """Iterative DFS over same-colored stones along one line direction."""
        visited = set()
        stack = [(row, col)]
        while stack:
            r, c = stack.pop()
            if (r, c) in visited:
                continue
            visited.add((r, c))
            for sign in (1, -1):
                nr, nc = r + sign * dr, c + sign * dc
                if (self.board.in_bounds(nr, nc) and (nr, nc) not in visited
                        and self.board.grid[nr][nc] == color):
                    stack.append((nr, nc))
        return len(visited)

    def _check_win(self, row, col):
        color = self.board.get_piece(row, col)
        if color is None:
            return False
        for dr, dc in DIRECTIONS:
            if self._dfs_line_length(row, col, dr, dc, color) >= WIN_LENGTH:
                return True
        return False

    def _threat_hint(self, row, col, color):
        """Pre-check for threatening lines (four in a row) after a move."""
        for dr, dc in DIRECTIONS:
            if self._dfs_line_length(row, col, dr, dc, color) >= WIN_LENGTH - 1:
                return "提示: 己方形成四连威胁，对手必须立即应对！"
        return ""

    # ----- game actions ---------------------------------------------------

    def make_move(self, row, col):
        if self.finished or not self._is_valid_move(row, col):
            return False
        color = self.current_color
        self.board.place_piece(row, col, color)
        self.moves.append((row, col, color))
        self.undo_available = True
        self.pending_moves += 1
        self.current_color = self._opponent(color)
        self.threat_warning = ""
        self._log("MOVE", "%s %s" % (self._player_of(color).name, self._to_token(row, col)))
        if self._check_win(row, col):
            self._finish(color, "五连成功")
        elif self.board.is_full():
            self._finish(None, "棋盘已满，平局")
        else:
            self.threat_warning = self._threat_hint(row, col, color)
        if not self.finished and self.pending_moves >= CACHE_INTERVAL:
            self._flush()
        return True

    def undo(self):
        if self.finished or not self.undo_available or not self.moves:
            return False
        row, col, color = self.moves.pop()
        self.board.place_piece(row, col, None)
        self.current_color = color
        self.undo_available = False
        self.threat_warning = ""
        self._log("UNDO", "撤销 %s" % self._to_token(row, col))
        self._flush()
        return True

    def forfeit(self, color=None):
        if self.finished:
            return
        loser = color if color is not None else self.current_color
        winner = self._opponent(loser)
        self._log("FORFEIT", "%s 认输" % self._player_of(loser).name)
        self._finish(winner, "%s 认输" % self._player_of(loser).name)

    def _finish(self, winner_color, reason):
        self.finished = True
        self.result_text = reason
        winner = self._player_of(winner_color) if winner_color is not None else None
        self.winner_id = winner.player_id if winner is not None else None
        self.pending_moves = 0
        if self.game_id is not None:
            self.db.finish_game(self.game_id, self.winner_id, time.time(),
                                len(self.moves), self.move_sequence())
            self._log("FINISH", reason)

    def load_moves(self, tokens):
        """Replay stored move tokens (used for recovery of unfinished battles)."""
        for token in tokens:
            pos = self._parse_position(token)
            if pos is None or not self.make_move(*pos):
                return False
        return True

    # ----- interactive loop -----------------------------------------------

    def _show(self):
        style = self.config.get_display_style() if self.config else "standard"
        print(self.board.render(style))
        if self.finished:
            print("对局结束: %s" % self.result_text)
        else:
            who = self._player_of(self.current_color)
            side = "黑方(●)" if self.current_color == BLACK else "白方(○)"
            print("当前轮到: %s %s  已落子 %d 手" % (who.name, side, len(self.moves)))
        if self.threat_warning:
            print(self.threat_warning)

    def start(self, resume_game_id=None):
        if resume_game_id is None:
            self.game_id = self.db.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, time.time())
            self._log("START", "%s(黑) vs %s(白)" % (self.player1.name, self.player2.name))
        else:
            self.game_id = resume_game_id
            self._log("RESUME", "从第 %d 手继续" % len(self.moves))
        print(HELP_TEXT)
        try:
            while not self.finished:
                self._show()
                raw = input("请输入坐标(如 H8)/U悔棋/Q认输/H帮助: ").strip()
                cmd = raw.upper()
                if cmd == "Q":
                    self.forfeit()
                    continue
                if cmd == "U":
                    if self.undo():
                        print("已撤销上一手。")
                    else:
                        print("无法悔棋：只能撤销上一手，且需要存在可撤销的落子。")
                    continue
                if cmd == "H":
                    print(HELP_TEXT)
                    continue
                pos = self._parse_position(raw)
                if pos is None:
                    print("坐标格式错误，请输入列字母 A-O 加行号 1-15，例如 A10。")
                    continue
                row, col = pos
                if not self._is_valid_move(row, col):
                    print("该位置已有棋子，请重新选择。")
                    continue
                self.make_move(row, col)
        except (EOFError, KeyboardInterrupt):
            print("\n对局被中断，已保存当前进度，可通过“继续对局”恢复。")
            self._flush()
            self._log("INTERRUPTED", "对局被异常中断")
            return None
        self._show()
        return self.winner_id
