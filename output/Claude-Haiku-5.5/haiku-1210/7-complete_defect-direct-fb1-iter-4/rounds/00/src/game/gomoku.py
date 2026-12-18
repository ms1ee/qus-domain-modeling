"""Gomoku (five-in-a-row) battle module."""

import re
import time

BOARD_SIZE = 15
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
CELL_WIDTH = {"compact": 1, "standard": 2, "expanded": 3}
POSITION_PATTERN = re.compile(r"^([A-Oa-o])(\d{1,2})$")
WIN_LENGTH = 5
SAVE_INTERVAL = 5
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
DIRECTION_NAMES = {
    (0, 1): "横向",
    (1, 0): "纵向",
    (1, 1): "主对角线",
    (1, -1): "副对角线",
}
REASON_TEXT = {
    "five_in_a_row": "五连获胜",
    "forfeit": "认输",
    "draw": "棋盘已满，平局",
}
HELP_TEXT = (
    "命令说明：\n"
    "  坐标：字母(A-O)+数字(1-15)，如 H8\n"
    "  u / 悔棋   撤销上一步（仅可撤销最后一手）\n"
    "  f / 认输   当前玩家认输\n"
    "  s / 存档退出 保存进度并返回主菜单\n"
    "  h / 帮助   显示本说明"
)


class GomokuBoard:
    """15x15 board. grid[row][col] holds None, BLACK or WHITE. Row 0 is the top row."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_empty(self, row, col):
        return self.grid[row][col] is None

    def render(self, style="standard"):
        width = CELL_WIDTH.get(style, 2)
        header = "   " + "".join(label.ljust(width) for label in COLUMN_LABELS[:self.size])
        lines = [header.rstrip()]
        for r in range(self.size):
            cells = "".join(SYMBOLS[self.grid[r][c]].ljust(width) for c in range(self.size))
            lines.append(("%2d " % (r + 1) + cells).rstrip())
        return "\n".join(lines)


class GomokuGame:
    """A two-player Gomoku battle. Constructing the object neither starts nor reads input."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1          # plays BLACK and moves first
        self.player2 = player2          # plays WHITE
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard()
        self.history = []               # list of (row, col, piece)
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.result_reason = None
        self.last_warnings = []
        self._can_undo = False

    # ----- turn helpers -----
    def current_piece(self):
        return BLACK if len(self.history) % 2 == 0 else WHITE

    def _player_for_piece(self, piece):
        return self.player1 if piece == BLACK else self.player2

    def current_player(self):
        return self._player_for_piece(self.current_piece())

    # ----- coordinates -----
    def _parse_position(self, text):
        """Convert text such as 'A10' into 0-based (row, col). Returns None if invalid."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = COLUMN_LABELS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    def _format_position(self, row, col):
        return "%s%d" % (COLUMN_LABELS[col], row + 1)

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not self.board.in_bounds(row, col):
            return False
        return self.board.is_empty(row, col)

    # ----- DFS-based win and threat detection -----
    def _count_stones(self, row, col, dr, dc, piece):
        """Depth-first walk in one direction counting consecutive stones of the same colour."""
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.get_piece(nr, nc) != piece:
            return 0
        return 1 + self._count_stones(nr, nc, dr, dc, piece)

    def _line_info(self, row, col, dr, dc, piece):
        forward = self._count_stones(row, col, dr, dc, piece)
        backward = self._count_stones(row, col, -dr, -dc, piece)
        total = 1 + forward + backward
        end_a = (row + dr * (forward + 1), col + dc * (forward + 1))
        end_b = (row - dr * (backward + 1), col - dc * (backward + 1))
        open_ends = 0
        for r, c in (end_a, end_b):
            if self.board.in_bounds(r, c) and self.board.is_empty(r, c):
                open_ends += 1
        return total, open_ends

    def _check_win(self, row, col):
        """True if the piece at (row, col) completes five or more in a row."""
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            total, _ = self._line_info(row, col, dr, dc, piece)
            if total >= WIN_LENGTH:
                return True
        return False

    def _threat_warnings(self, row, col):
        """Four-in-a-row pre-check (warning) and open-three advance warning."""
        piece = self.board.get_piece(row, col)
        messages = []
        if piece is None:
            return messages
        for dr, dc in DIRECTIONS:
            total, open_ends = self._line_info(row, col, dr, dc, piece)
            name = DIRECTION_NAMES[(dr, dc)]
            if total == 4:
                messages.append("警告：%s已形成四连，对方需立即防守！" % name)
            elif total == 3 and open_ends == 2:
                messages.append("提示：%s形成活三，注意对方可能成四。" % name)
        return messages

    # ----- battle operations -----
    def _log(self, operation, detail=""):
        if self.game_id is not None:
            self.db.add_log(self.game_id, operation, detail)

    def move_sequence(self):
        return ",".join(self._format_position(r, c) for r, c, _ in self.history)

    def _save_progress(self):
        if self.game_id is not None and not self.finished:
            self.db.save_progress(self.game_id, len(self.history), self.move_sequence(),
                                  int(time.time()))

    def start_new(self):
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            "gomoku", self.player1.player_id, self.player2.player_id, self.start_time)
        self._log("start", "%s(黑) vs %s(白)" % (self.player1.name, self.player2.name))

    def resume(self, game_id):
        """Restore an unfinished battle by replaying its cached move sequence."""
        record = self.db.get_game(game_id)
        if (not record or record["game_type"] != "gomoku" or record["status"] != "ongoing"
                or record["player1_id"] != self.player1.player_id
                or record["player2_id"] != self.player2.player_id):
            return False
        tokens = [t for t in record["move_sequence"].split(",") if t]
        self.board = GomokuBoard()
        self.history = []
        self.finished = False
        for token in tokens:
            pos = self._parse_position(token)
            if pos is None or not self._is_valid_move(pos[0], pos[1]):
                return False
            piece = self.current_piece()
            self.board.place_piece(pos[0], pos[1], piece)
            self.history.append((pos[0], pos[1], piece))
            if self._check_win(pos[0], pos[1]):
                return False
        self.game_id = game_id
        self.start_time = record["start_time"]
        self._can_undo = False
        self._log("resume", "从第 %d 手恢复对局" % len(self.history))
        return True

    def make_move(self, row, col):
        """Place the current player's stone. Returns True if the move was accepted."""
        if not self._is_valid_move(row, col):
            return False
        piece = self.current_piece()
        mover = self._player_for_piece(piece)
        self.board.place_piece(row, col, piece)
        self.history.append((row, col, piece))
        self._can_undo = True
        self.last_warnings = []
        self._log("move", "%s 落子 %s" % (mover.name, self._format_position(row, col)))
        if self._check_win(row, col):
            self._finish(mover, "five_in_a_row")
        elif len(self.history) == self.board.size * self.board.size:
            self._finish(None, "draw")
        else:
            self.last_warnings = self._threat_warnings(row, col)
            if len(self.history) % SAVE_INTERVAL == 0:
                self._save_progress()
        return True

    def undo(self):
        """Undo only the last move. Returns False if not possible."""
        if self.finished or not self._can_undo or not self.history:
            return False
        row, col, piece = self.history.pop()
        self.board.place_piece(row, col, None)
        self._can_undo = False
        self._log("undo", "撤销 %s" % self._format_position(row, col))
        self._save_progress()
        return True

    def forfeit(self, player):
        """The given player concedes; the opponent wins."""
        if self.finished:
            return False
        winner = self.player2 if player.player_id == self.player1.player_id else self.player1
        self._log("forfeit", "%s 认输" % player.name)
        self._finish(winner, "forfeit")
        return True

    def _finish(self, winner, reason):
        self.finished = True
        self.winner = winner
        self.result_reason = reason
        end_time = int(time.time())
        if self.game_id is not None:
            winner_id = winner.player_id if winner else None
            self.db.finish_game(self.game_id, winner_id, end_time, len(self.history),
                                self.move_sequence(), reason)
            self._log("finish", "结束原因: %s" % reason)

    # ----- interaction -----
    def _show_status(self):
        print(self.board.render(self.config.get_board_style()))
        piece = self.current_piece()
        symbol = SYMBOLS[piece]
        print("第 %d 手 | 轮到：%s (%s)" % (len(self.history) + 1, self.current_player().name, symbol))

    def _show_result(self):
        self.board and print(self.board.render(self.config.get_board_style()))
        if self.winner is not None:
            print("对局结束！%s 获胜。（%s）" % (self.winner.name,
                                          REASON_TEXT.get(self.result_reason, "")))
        else:
            print("对局结束，平局。（%s）" % REASON_TEXT.get(self.result_reason, ""))

    def _handle_input(self, text):
        cmd = text.strip().lower()
        if cmd in ("u", "undo", "悔棋"):
            if self.undo():
                print("已撤销上一步。")
            else:
                print("当前无法悔棋：只能撤销最后一手，且每手只能撤销一次。")
        elif cmd in ("f", "forfeit", "认输"):
            self.forfeit(self.current_player())
        elif cmd in ("s", "save", "存档退出"):
            return "suspend"
        elif cmd in ("h", "help", "帮助"):
            print(HELP_TEXT)
        else:
            pos = self._parse_position(text)
            if pos is None:
                print("坐标无效：请输入 A1-O15 范围内的坐标，如 H8。")
                return None
            row, col = pos
            if not self.board.is_empty(row, col):
                print("该位置已有棋子，请重新选择。")
                return None
            if not self.make_move(row, col):
                print("落子失败，请重试。")
                return None
            for message in self.last_warnings:
                print(message)
        return None

    def run(self):
        """Interactive battle loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start_new()
        print(HELP_TEXT)
        try:
            while not self.finished:
                self._show_status()
                text = input("[%s] 落子坐标或命令: " % self.current_player().name).strip()
                if not text:
                    continue
                if self._handle_input(text) == "suspend":
                    self._save_progress()
                    print("对局进度已保存，可通过'继续对局'恢复。")
                    return "suspended"
            self._show_result()
            return "finished"
        except (KeyboardInterrupt, EOFError):
            print("\n检测到异常中断，已自动保存对局进度。")
            self._save_progress()
            return "suspended"
        except Exception:
            self._save_progress()
            raise
