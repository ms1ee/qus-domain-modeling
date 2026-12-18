"""Gomoku (five in a row) rules, board rendering and command-line battle loop."""

import time

from utils.console import read_input

BOARD_SIZE = 15
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
BLACK = 1
WHITE = 2
PIECE_SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
FLUSH_INTERVAL = 5
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
STYLE_SPACING = {"compact": "", "standard": " ", "expanded": "  "}

GOMOKU_HELP = (
    "命令: 坐标(如 A10, 列A-O 行1-15) | undo 悔棋(仅撤销上一步) | "
    "forfeit 认输 | save 暂存对局 | help 帮助"
)


class GomokuBoard:
    """15x15 board. grid[row][col] holds None, BLACK (1) or WHITE (2)."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        if self.in_bounds(row, col):
            return self.grid[row][col]
        return None

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        spacing = STYLE_SPACING.get(style, " ")
        labels = COLUMN_LABELS[:self.size]
        lines = ["   " + "".join(label + spacing for label in labels).rstrip()]
        for r in range(self.size):
            cells = "".join(
                PIECE_SYMBOLS[self.grid[r][c]] + spacing for c in range(self.size)
            ).rstrip()
            lines.append("%2d %s" % (r + 1, cells))
            if style == "expanded" and r < self.size - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame:
    """A gomoku battle between player1 (black, first) and player2 (white)."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard(BOARD_SIZE)
        self.current_color = BLACK
        self.history = []          # list of (row, col, color)
        self.move_texts = []       # coordinate strings, e.g. "H8"
        self.can_undo = False
        self.operation_log = []
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.winner = None
        self.finished = False
        self.result = ""
        self._pending_flush = 0

    # ----------------------------------------------------------- helpers
    def _player_of(self, color):
        return self.player1 if color == BLACK else self.player2

    @staticmethod
    def _symbol(color):
        return PIECE_SYMBOLS[color]

    @staticmethod
    def _opposite(color):
        return WHITE if color == BLACK else BLACK

    def _coord_text(self, row, col):
        return "%s%d" % (COLUMN_LABELS[col], row + 1)

    def _log(self, message):
        entry = "[%s] %s" % (time.strftime("%H:%M:%S"), message)
        self.operation_log.append(entry)
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, entry)

    def start_record(self):
        """Create the battle record in the database."""
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            "gomoku", self.player1.player_id, self.player2.player_id, self.start_time)
        self._log("对局开始: %s(黑) vs %s(白)" % (self.player1.name, self.player2.name))

    def render_board(self):
        style = self.config.get_board_style() if self.config else "standard"
        return self.board.render(style)

    # ------------------------------------------------------ move handling
    def _parse_position(self, text):
        """Parse 'A10' style coordinates into (row, col), or None if invalid."""
        if not isinstance(text, str):
            return None
        token = text.strip().upper()
        if len(token) < 2 or len(token) > 3:
            return None
        col_char, number = token[0], token[1:]
        if col_char not in COLUMN_LABELS or not number.isdigit():
            return None
        row = int(number) - 1
        col = COLUMN_LABELS.index(col_char)
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not self.board.in_bounds(row, col):
            return False
        return self.board.grid[row][col] is None

    def _dfs_scan(self, row, col, dr, dc, color, count=0):
        """Depth-first walk along one direction counting consecutive stones.

        Returns (count, end_row, end_col) where (end_row, end_col) is the first
        cell that does not belong to the chain.
        """
        r, c = row + dr, col + dc
        if self.board.in_bounds(r, c) and self.board.grid[r][c] == color:
            return self._dfs_scan(r, c, dr, dc, color, count + 1)
        return count, r, c

    def _line_profiles(self, row, col, color):
        """For each of the four directions return (line_length, open_ends)."""
        profiles = []
        for dr, dc in DIRECTIONS:
            forward, fr, fc = self._dfs_scan(row, col, dr, dc, color)
            backward, br, bc = self._dfs_scan(row, col, -dr, -dc, color)
            length = 1 + forward + backward
            open_ends = 0
            if self.board.in_bounds(fr, fc) and self.board.grid[fr][fc] is None:
                open_ends += 1
            if self.board.in_bounds(br, bc) and self.board.grid[br][bc] is None:
                open_ends += 1
            profiles.append((length, open_ends))
        return profiles

    def _check_win(self, row, col):
        color = self.board.get_piece(row, col)
        if color is None:
            return False
        return any(length >= 5 for length, _ in self._line_profiles(row, col, color))

    def _threat_kind(self, row, col, color):
        """Threat pre-check for the stone at (row, col): win/four/open_three/none."""
        profiles = self._line_profiles(row, col, color)
        if any(length >= 5 for length, _ in profiles):
            return "win"
        if any(length == 4 and open_ends >= 1 for length, open_ends in profiles):
            return "four"
        if any(length == 3 and open_ends == 2 for length, open_ends in profiles):
            return "open_three"
        return "none"

    def _place(self, row, col, color):
        self.board.place_piece(row, col, color)
        self.history.append((row, col, color))
        self.move_texts.append(self._coord_text(row, col))

    def make_move(self, text):
        """Try to play a move given as coordinate text. Returns (ok, message)."""
        if self.finished:
            return False, "对局已经结束。"
        pos = self._parse_position(text)
        if pos is None:
            return False, "坐标格式错误，请输入如 A10 的坐标（列A-O，行1-15）。"
        row, col = pos
        if not self._is_valid_move(row, col):
            if self.board.grid[row][col] is not None:
                return False, "该位置已有棋子，请重新选择。"
            return False, "该落子无效。"

        color = self.current_color
        coord = self._coord_text(row, col)
        self._place(row, col, color)
        self.can_undo = True
        self._log("%s(%s)落子 %s" % (self._player_of(color).name, self._symbol(color), coord))
        self._pending_flush += 1

        if self._check_win(row, col):
            self._finish(color, "win")
            return True, "五子连珠，%s获胜！" % self._player_of(color).name
        if self.board.is_full():
            self._finish(None, "draw")
            return True, "棋盘已满，和棋。"

        self.current_color = self._opposite(color)
        if self._pending_flush >= FLUSH_INTERVAL:
            self.flush()
        threat = self._threat_kind(row, col, color)
        message = "落子成功: %s" % coord
        if threat == "four":
            message += "（冲四！）"
        elif threat == "open_three":
            message += "（活三！）"
        return True, message

    def undo(self):
        """Undo only the most recent move, and only once."""
        if self.finished:
            return False, "对局已经结束，无法悔棋。"
        if not self.history:
            return False, "当前没有可以撤销的棋步。"
        if not self.can_undo:
            return False, "只能撤销最后一步，且撤销后不能连续撤销。"
        row, col, color = self.history.pop()
        self.move_texts.pop()
        self.board.place_piece(row, col, None)
        self.current_color = color
        self.can_undo = False
        self._log("撤销上一步 %s" % self._coord_text(row, col))
        self.flush()
        return True, "已撤销上一步。"

    def forfeit(self, color=None):
        """Forfeit the game. Defaults to the player to move."""
        if self.finished:
            return False
        loser = self.current_color if color is None else color
        winner = self._opposite(loser)
        self._log("%s认输" % self._player_of(loser).name)
        self._finish(winner, "forfeit")
        return True

    def _finish(self, winner_color, result):
        self.finished = True
        self.result = result
        self.end_time = int(time.time())
        self.winner = self._player_of(winner_color) if winner_color else None
        self._pending_flush = 0
        if self.game_id is not None:
            winner_id = self.winner.player_id if self.winner else None
            self.db.finish_game(self.game_id, winner_id, self.end_time,
                                len(self.move_texts), self.move_texts, result=result)
        self._log("对局结束: %s" % (self.winner.name if self.winner else "和棋"))

    def flush(self):
        """Cache the move list to the database (every 5 moves and on exit)."""
        self._pending_flush = 0
        if self.game_id is not None:
            self.db.save_moves(self.game_id, self.move_texts)

    def suspend(self):
        self._log("对局暂存")
        self.flush()

    def restore(self, game_id, move_texts):
        """Rebuild the board from recorded moves and attach to an existing record."""
        self.game_id = None
        for text in move_texts:
            ok, _ = self.make_move(text)
            if not ok:
                break
        self.operation_log = []
        self.game_id = game_id
        self._pending_flush = 0
        self._log("对局已恢复，共 %d 步" % len(self.move_texts))
        return True

    # ------------------------------------------------------------ battle loop
    def play(self):
        """Run the interactive loop. Returns the winner Player or None."""
        if self.game_id is None:
            self.start_record()
        print(GOMOKU_HELP)
        while not self.finished:
            print(self.render_board())
            player = self._player_of(self.current_color)
            raw = read_input("[%s(%s)] 请输入落子坐标或命令: "
                             % (player.name, self._symbol(self.current_color)))
            if raw is None:
                self.suspend()
                print("对局已暂存，可在“继续对局”中恢复。")
                return None
            cmd = raw.lower()
            if cmd in ("undo", "悔棋"):
                _, message = self.undo()
                print(message)
            elif cmd in ("forfeit", "resign", "认输"):
                self.forfeit()
                print("已认输。")
            elif cmd in ("save", "暂存", "暂停"):
                self.suspend()
                print("对局已暂存，可在“继续对局”中恢复。")
                return None
            elif cmd in ("help", "帮助"):
                print(GOMOKU_HELP)
            elif cmd == "":
                print("请输入坐标或命令。")
            else:
                _, message = self.make_move(raw)
                print(message)
        print(self.render_board())
        if self.winner:
            print("对局结束，胜者：%s" % self.winner.name)
        else:
            print("对局结束，和棋。")
        return self.winner
