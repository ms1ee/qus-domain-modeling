"""Gomoku (five-in-a-row) battle module."""

import re
import time

BOARD_SIZE = 15
WIN_LENGTH = 5
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
EMPTY_SYMBOL = "+"
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○"}
COLOR_NAMES = {BLACK: "黑方(●)", WHITE: "白方(○)"}
REASON_TEXT = {
    "five_in_a_row": "五连获胜",
    "forfeit": "认输",
    "draw": "棋盘已满，平局",
}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
FLUSH_INTERVAL = 5
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
POSITION_PATTERN = re.compile(r"^\s*([A-Oa-o])\s*(\d{1,2})\s*$")
SAVE_COMMANDS = ("s", "save", "q", "quit", "exit")
UNDO_COMMANDS = ("u", "undo")
FORFEIT_COMMANDS = ("f", "forfeit", "resign")
HELP_COMMANDS = ("h", "help", "?")
LOG_COMMANDS = ("log",)


def opposite(color):
    return WHITE if color == BLACK else BLACK


class GomokuBoard:
    """15x15 board; grid[row][col] holds BLACK, WHITE or None (empty)."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        show_labels = style != "compact"
        lines = []
        if show_labels:
            lines.append("   " + sep.join(COLUMN_LABELS[:self.size]))
        for r in range(self.size):
            cells = sep.join(
                PIECE_SYMBOLS.get(self.grid[r][c], EMPTY_SYMBOL) for c in range(self.size)
            )
            prefix = f"{r + 1:>2} " if show_labels else ""
            lines.append(prefix + cells)
            if style == "expanded" and r < self.size - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame:
    """Two-player gomoku match. Constructing the object does not start or read input."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1          # plays black, moves first
        self.player2 = player2          # plays white
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard()
        self.history = []               # list of (row, col, color)
        self.current_color = BLACK
        self.game_id = None
        self.start_time = None
        self.operation_log = []
        self.winner = None
        self.finished = False
        self.result_reason = None
        self._last_undoable = False

    # ----- basic helpers -----
    def player_for_color(self, color):
        return self.player1 if color == BLACK else self.player2

    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into 0-based (row, col); None when invalid."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text)
        if not match:
            return None
        col = COLUMN_LABELS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    def _token(self, row, col):
        return f"{COLUMN_LABELS[col]}{row + 1}"

    def move_sequence_text(self):
        return " ".join(self._token(r, c) for r, c, _ in self.history)

    def _count_direction(self, row, col, dr, dc, color):
        """Depth-first search counting consecutive same-colour stones in one direction."""
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc):
            return 0
        if self.board.get_piece(nr, nc) != color:
            return 0
        return 1 + self._count_direction(nr, nc, dr, dc, color)

    def _line_length(self, row, col):
        color = self.board.get_piece(row, col)
        if color is None:
            return 0
        best = 1
        for dr, dc in DIRECTIONS:
            length = (1 + self._count_direction(row, col, dr, dc, color)
                      + self._count_direction(row, col, -dr, -dc, color))
            best = max(best, length)
        return best

    def _check_win(self, row, col):
        return self._line_length(row, col) >= WIN_LENGTH

    def _threat_message(self, row, col):
        length = self._line_length(row, col)
        if length == 4:
            return "警告: 形成四连，对方需立即防守！"
        if length == 3:
            return "提示: 形成三连，注意防范活三或冲四。"
        return ""

    # ----- state management -----
    def _log(self, action, detail=""):
        entry = f"{time.strftime('%H:%M:%S')} {action} {detail}".rstrip()
        self.operation_log.append(entry)
        if self.game_id is not None:
            self.db.add_log(self.game_id, action, detail)

    def flush_progress(self):
        if self.game_id is not None:
            self.db.save_progress(self.game_id, len(self.history), self.move_sequence_text())

    def _ensure_record(self):
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, self.start_time
            )
            self._log("start", f"{self.player1.name} vs {self.player2.name}")
        self.config.set_unfinished_game("gomoku", self.game_id)
        self.flush_progress()

    def load_state(self, game_id, start_time, tokens):
        """Rebuild the board from a stored move list (used by data recovery)."""
        self.game_id = game_id
        self.start_time = start_time
        self.board = GomokuBoard()
        self.history = []
        color = BLACK
        for token in tokens:
            pos = self._parse_position(token)
            if pos is None or not self._is_valid_move(*pos):
                raise ValueError(f"invalid stored move: {token}")
            self.board.place_piece(pos[0], pos[1], color)
            self.history.append((pos[0], pos[1], color))
            color = opposite(color)
        self.current_color = color
        self._last_undoable = False

    # ----- game actions -----
    def make_move(self, row, col):
        """Place the current colour's stone. Returns (accepted, message)."""
        if self.finished:
            return False, "对局已结束。"
        if not self.board.in_bounds(row, col):
            return False, "坐标超出棋盘范围，请输入 A1 至 O15 之间的坐标。"
        if not self._is_valid_move(row, col):
            return False, "该位置已有棋子，请重新选择。"
        color = self.current_color
        self.board.place_piece(row, col, color)
        self.history.append((row, col, color))
        self._last_undoable = True
        self._log("move", self._token(row, col))
        if self._check_win(row, col):
            self._finish(color, "five_in_a_row")
            return True, f"{self.player_for_color(color).name} 五连获胜！"
        if self.board.is_full():
            self._finish(None, "draw")
            return True, "棋盘已满，平局。"
        self.current_color = opposite(color)
        if len(self.history) % FLUSH_INTERVAL == 0:
            self.flush_progress()
        return True, self._threat_message(row, col)

    def undo_last(self):
        """Undo only the last move (one level)."""
        if self.finished or not self._last_undoable or not self.history:
            return False
        row, col, color = self.history.pop()
        self.board.place_piece(row, col, None)
        self.current_color = color
        self._last_undoable = False
        self._log("undo", self._token(row, col))
        return True

    def forfeit(self, color):
        if self.finished:
            return False
        self._log("forfeit", COLOR_NAMES[color])
        self._finish(opposite(color), "forfeit")
        return True

    def _finish(self, winner_color, reason):
        self.finished = True
        self.result_reason = reason
        self.winner = self.player_for_color(winner_color) if winner_color else None
        self._log("finish", reason)
        if self.game_id is not None:
            winner_id = self.winner.player_id if self.winner else None
            self.db.finish_game(
                self.game_id, winner_id, int(time.time()), len(self.history),
                self.move_sequence_text(), reason,
            )
        self.config.clear_unfinished_game()

    def suspend(self):
        self.flush_progress()
        self._log("suspend", f"{len(self.history)} moves")
        print("对局已保存，可通过「继续对局」恢复。")

    # ----- interactive loop -----
    def _print_help(self):
        print("命令: 坐标(如 H8)落子 | u 悔棋(仅可撤销上一步) | f 认输 | "
              "s 保存并退出 | log 操作日志 | h 帮助")

    def _print_result(self):
        if self.winner is not None:
            print(f"对局结束：{self.winner.name} 获胜（{REASON_TEXT.get(self.result_reason, '')}）")
        else:
            print(f"对局结束：{REASON_TEXT.get(self.result_reason, '平局')}")

    def play(self):
        """Run the interactive match. Returns 'finished' or 'suspended'."""
        self._ensure_record()
        self._print_help()
        while not self.finished:
            print()
            print(self.board.render(self.config.get_board_style()))
            player = self.player_for_color(self.current_color)
            print(f"当前落子: {player.name} {COLOR_NAMES[self.current_color]}")
            try:
                raw = input("请输入坐标(如 H8)或命令: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                raw = "s"
            command = raw.lower()
            if command in SAVE_COMMANDS:
                self.suspend()
                return "suspended"
            if command in HELP_COMMANDS:
                self._print_help()
                continue
            if command in LOG_COMMANDS:
                for entry in self.operation_log[-30:]:
                    print(entry)
                continue
            if command in UNDO_COMMANDS:
                if self.undo_last():
                    print("已悔棋。")
                else:
                    print("当前无法悔棋：只能撤销上一步。")
                continue
            if command in FORFEIT_COMMANDS:
                confirm = input("确认认输? (y/n): ").strip().lower()
                if confirm == "y":
                    self.forfeit(self.current_color)
                continue
            pos = self._parse_position(raw)
            if pos is None:
                print("坐标格式错误，请输入列字母加行号，例如 H8（列 A-O，行 1-15）。")
                continue
            ok, message = self.make_move(*pos)
            if not ok:
                print(message)
            elif message:
                print(message)
        self._print_result()
        return "finished"


COLOR_NAMES_TEXT = COLOR_NAMES
