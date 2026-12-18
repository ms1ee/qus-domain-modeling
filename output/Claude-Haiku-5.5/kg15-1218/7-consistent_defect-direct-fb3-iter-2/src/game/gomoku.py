"""Gomoku (five-in-a-row) battle module with DFS-based win detection."""

import re
import time

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
SYMBOLS = {BLACK: "●", WHITE: "○", None: "+"}
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
POSITION_PATTERN = re.compile(r"([A-O])(\d{1,2})")
DEFAULT_CACHE_INTERVAL = 5

HELP_TEXT = """命令说明：
  坐标落子：如 A10（列 A-O，行 1-15）
  替换落子：如 *A10（覆盖已有棋子）
  undo     ：悔棋（仅可撤销最后一步）
  forfeit  ：当前走子方认输
  save     ：暂存对局并返回大厅
  help     ：显示帮助"""


def _opposite(color):
    return WHITE if color == BLACK else BLACK


class GomokuBoard:
    """15x15 board. grid[row][col] holds BLACK, WHITE or None."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get(self, row, col):
        return self.grid[row][col] if self.in_bounds(row, col) else None

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def clear(self):
        self.grid = [[None] * self.size for _ in range(self.size)]

    def render(self, style="standard"):
        separator = STYLE_SEPARATORS.get(style, " ")
        width = 1 + len(separator)
        lines = ["   " + "".join(COLUMN_LETTERS[c].ljust(width) for c in range(self.size))]
        for r in range(self.size):
            cells = "".join(SYMBOLS[self.grid[r][c]].ljust(width) for c in range(self.size))
            lines.append(f"{r + 1:>2} {cells}".rstrip())
            if style == "expanded":
                lines.append("")
        return "\n".join(lines).rstrip()


class GomokuGame:
    """Two-player gomoku. player1 plays BLACK (●) and moves first."""

    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard(BOARD_SIZE)
        self.history = []
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.operation_log = []
        self._undo_used = False
        self._last_warnings = []

    # ----- record handling -----
    def attach_record(self, game_id):
        """Bind this game to an existing unfinished database record."""
        self.game_id = game_id

    def start_record(self):
        if self.game_id is None and self.db is not None:
            now = time.time()
            self.game_id = self.db.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, now
            )
            self.start_time = now

    def save_progress(self):
        if self.game_id is not None and self.db is not None:
            self.db.save_moves(self.game_id, self.move_tokens())

    def move_tokens(self):
        return [entry["token"] for entry in self.history]

    def replay(self, tokens):
        """Re-apply a stored move list (used when continuing a battle)."""
        for token in tokens:
            text = "*" + token[:-1] if token.endswith("*") else token
            ok, message = self.make_move(text)
            if not ok:
                raise ValueError(f"对局记录无法恢复 ({token}): {message}")

    # ----- players and turns -----
    def current_color(self):
        return BLACK if len(self.history) % 2 == 0 else WHITE

    def current_player(self):
        return self.player_for_color(self.current_color())

    def player_for_color(self, color):
        return self.player1 if color == BLACK else self.player2

    def _log(self, text):
        self.operation_log.append(f"[{time.strftime('%H:%M:%S')}] {text}")

    def _cache_interval(self):
        if self.config is None:
            return DEFAULT_CACHE_INTERVAL
        return self.config.cache_interval

    # ----- coordinate and validity checks -----
    def _parse_position(self, text):
        """Parse 'A10' into 0-based (row, col). Returns None when invalid."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.fullmatch(text.strip().upper())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1))
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        """Bounds check and non-repeated (empty cell) check."""
        if self.finished:
            return False
        return self.board.in_bounds(row, col) and self.board.grid[row][col] is None

    # ----- win detection (DFS) and warnings -----
    def _dfs_count(self, row, col, dr, dc, color):
        """Count consecutive same-colour pieces from (row, col) in direction (dr, dc)."""
        r, c = row + dr, col + dc
        if not self.board.in_bounds(r, c) or self.board.grid[r][c] != color:
            return 0
        return 1 + self._dfs_count(r, c, dr, dc, color)

    def _check_win(self, row, col):
        color = self.board.get(row, col)
        if color is None:
            return False
        for dr, dc in DIRECTIONS:
            total = 1 + self._dfs_count(row, col, dr, dc, color) \
                + self._dfs_count(row, col, -dr, -dc, color)
            if total >= 5:
                return True
        return False

    def _open_cell(self, row, col):
        return self.board.in_bounds(row, col) and self.board.grid[row][col] is None

    def _warnings(self, row, col):
        """Four-in-a-row pre-check (one move from five) and open-three hints."""
        color = self.board.grid[row][col]
        messages = []
        for dr, dc in DIRECTIONS:
            ahead = self._dfs_count(row, col, dr, dc, color)
            behind = self._dfs_count(row, col, -dr, -dc, color)
            run = ahead + behind + 1
            if run == 4:
                messages.append(
                    f"四连警告：{self.player_for_color(color).name} 在该方向再落一子即可五连！"
                )
            elif run == 3:
                end_a = (row + dr * (ahead + 1), col + dc * (ahead + 1))
                end_b = (row - dr * (behind + 1), col - dc * (behind + 1))
                if self._open_cell(*end_a) and self._open_cell(*end_b):
                    messages.append("活三提示：该方向两端开放，注意防守。")
        return messages

    # ----- actions -----
    def make_move(self, text):
        """Process a placement. Returns (accepted, message)."""
        if self.finished:
            return False, "对局已结束。"
        raw = str(text).strip()
        replace = raw.startswith("*")
        if replace:
            raw = raw[1:].strip()
        pos = self._parse_position(raw)
        if pos is None:
            return False, "坐标无效：请输入列 A-O 加行号 1-15，例如 A10。"
        row, col = pos
        if not replace and not self._is_valid_move(row, col):
            return False, "该位置已有棋子。如需替换请输入 *坐标，例如 *A10。"

        color = self.current_color()
        previous = self.board.grid[row][col]
        self.board.place_piece(row, col, color)
        token = COLUMN_LETTERS[col] + str(row + 1) + ("*" if previous is not None else "")
        self.history.append({
            "token": token, "row": row, "col": col,
            "color": color, "replaced": previous,
        })
        self._undo_used = False
        mover = self.player_for_color(color)
        self._log(f"{mover.name} 落子 {token}")
        messages = [f"{mover.name} 落子 {token}"]

        if self._check_win(row, col):
            self._finish(mover)
            messages.append(f"五连成功！{mover.name} 获胜。")
            return True, "\n".join(messages)

        messages.extend(self._warnings(row, col))
        if self.game_id is not None and len(self.history) % self._cache_interval() == 0:
            self.save_progress()
        return True, "\n".join(messages)

    def undo(self):
        """Undo the last move only."""
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self.history:
            return False, "当前没有可撤销的棋子。"
        if self._undo_used:
            return False, "只能撤销最后一步棋。"
        last = self.history.pop()
        self.board.place_piece(last["row"], last["col"], last["replaced"])
        self._undo_used = True
        self._log(f"悔棋 撤销 {last['token']}")
        self.save_progress()
        return True, f"已撤销 {last['token']}。"

    def forfeit(self):
        if self.finished:
            return False, "对局已结束。"
        loser = self.current_color()
        winner = self.player_for_color(_opposite(loser))
        self._log(f"{self.player_for_color(loser).name} 认输")
        self._finish(winner)
        return True, f"{self.player_for_color(loser).name} 认输，{winner.name} 获胜。"

    def _finish(self, winner):
        self.finished = True
        self.winner = winner
        self._log(f"对局结束，胜者：{winner.name}")
        if self.game_id is not None and self.db is not None:
            self.db.finish_game(
                self.game_id, winner.player_id, time.time(),
                len(self.history), self.move_tokens(),
            )

    # ----- interaction -----
    def show_board(self):
        style = self.config.board_style if self.config is not None else "standard"
        print(self.board.render(style))
        if self.history:
            last = self.history[-1]["token"]
        else:
            last = "-"
        print(f"第 {len(self.history)} 手  上一手: {last}  "
              f"●{self.player1.name}  ○{self.player2.name}")

    def play(self):
        """Interactive loop. Returns the winner Player, or None when suspended."""
        self.start_record()
        print(HELP_TEXT)
        try:
            while not self.finished:
                self.show_board()
                color = self.current_color()
                player = self.player_for_color(color)
                command = input(f"[{SYMBOLS[color]}] {player.name} 请落子: ").strip()
                if not command:
                    continue
                lowered = command.lower()
                if lowered == "help":
                    print(HELP_TEXT)
                elif lowered == "undo":
                    _, message = self.undo()
                    print(message)
                elif lowered == "forfeit":
                    _, message = self.forfeit()
                    print(message)
                elif lowered in ("save", "quit", "exit"):
                    self.save_progress()
                    print("对局已暂存，可在“继续对局”中恢复。")
                    return None
                else:
                    _, message = self.make_move(command)
                    print(message)
        except (EOFError, KeyboardInterrupt):
            print("\n检测到中断，对局已暂存，可在“继续对局”中恢复。")
            self.save_progress()
            return None
        self.show_board()
        return self.winner
