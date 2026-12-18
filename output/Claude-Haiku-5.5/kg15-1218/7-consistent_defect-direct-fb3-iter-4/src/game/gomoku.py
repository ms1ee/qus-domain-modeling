"""Gomoku (five-in-a-row) battle module."""
import re
import time

BLACK = "B"
WHITE = "W"
BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
SYMBOLS = {BLACK: "●", WHITE: "○", None: "+"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
DIRECTION_NAMES = {(0, 1): "横向", (1, 0): "纵向", (1, 1): "主对角线", (1, -1): "副对角线"}
CACHE_INTERVAL = 5
STYLE_SPACING = {"compact": 1, "standard": 2, "expanded": 3}
COORD_PATTERN = re.compile(r"\s*([A-Oa-o])\s*(\d{1,2})\s*")
_PIECE_ALIASES = {"B": BLACK, "b": BLACK, "●": BLACK, "W": WHITE, "w": WHITE, "○": WHITE, None: None}


def normalize_piece(piece):
    if piece is None:
        return None
    if piece in _PIECE_ALIASES:
        return _PIECE_ALIASES[piece]
    raise ValueError(f"unknown piece: {piece!r}")


def other_color(color):
    return WHITE if color == BLACK else BLACK


class GomokuBoard:
    """15x15 board; cells hold None, BLACK or WHITE."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece (overwrites any existing piece); None clears the cell."""
        if not self.in_bounds(row, col):
            raise ValueError("position out of board")
        self.grid[row][col] = normalize_piece(piece)

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        width = STYLE_SPACING.get(style, 2)
        header = "   " + "".join(COLUMN_LETTERS[c].ljust(width) for c in range(self.size))
        lines = [header.rstrip()]
        for r in range(self.size):
            cells = "".join(SYMBOLS[self.grid[r][c]].ljust(width) for c in range(self.size))
            lines.append(f"{r + 1:>2} " + cells.rstrip())
            if style == "expanded" and r < self.size - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame:
    """Gomoku match between two players. Constructing it does not start or read input."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard()
        self.colors = {BLACK: player1, WHITE: player2}
        self.current = BLACK
        self.move_history = []
        self.operation_log = []
        self.threat_warnings = []
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.finished = False
        self.winner = None
        self._undo_available = False

    # ------------------------------------------------------------ utilities
    def current_player(self):
        return self.colors[self.current]

    @staticmethod
    def _format_position(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _log(self, text):
        self.operation_log.append(f"[{time.strftime('%H:%M:%S')}] {text}")

    def _move_tokens(self):
        return [self._format_position(m["row"], m["col"]) for m in self.move_history]

    def _parse_position(self, text):
        """Parse coordinates such as 'A10' into 0-based (row, col); None if invalid."""
        if not isinstance(text, str):
            return None
        match = COORD_PATTERN.fullmatch(text)
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not self.board.in_bounds(row, col):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        """Boundary check; a cell already holding the current player's own piece is a repeat."""
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get(row, col) != self.current

    # ------------------------------------------------- DFS win/threat detection
    def _dfs_run(self, row, col, dr, dc, piece):
        """Length of the contiguous same-piece run through (row, col) along (dr, dc)."""
        visited = set()
        stack = [(row, col)]
        count = 0
        while stack:
            r, c = stack.pop()
            if (r, c) in visited or not self.board.in_bounds(r, c) or self.board.get(r, c) != piece:
                continue
            visited.add((r, c))
            count += 1
            stack.append((r + dr, c + dc))
            stack.append((r - dr, c - dc))
        return count

    def _longest_run(self, row, col):
        piece = self.board.get(row, col)
        return max(self._dfs_run(row, col, dr, dc, piece) for dr, dc in DIRECTIONS)

    def _check_win(self, row, col):
        """True if the piece at (row, col) completes five or more in a row."""
        if self.board.get(row, col) is None:
            return False
        return self._longest_run(row, col) >= 5

    def _count_open_ends(self, row, col, dr, dc, piece):
        open_ends = 0
        for sign in (1, -1):
            r, c = row, col
            while (self.board.in_bounds(r + sign * dr, c + sign * dc)
                   and self.board.get(r + sign * dr, c + sign * dc) == piece):
                r += sign * dr
                c += sign * dc
            nr, nc = r + sign * dr, c + sign * dc
            if self.board.in_bounds(nr, nc) and self.board.get(nr, nc) is None:
                open_ends += 1
        return open_ends

    def _analyze_threats(self, row, col):
        """Pre-check after a move: four-in-a-row warnings and open-three advisories."""
        piece = self.board.get(row, col)
        if piece is None:
            return []
        warnings = []
        for dr, dc in DIRECTIONS:
            run = self._dfs_run(row, col, dr, dc, piece)
            open_ends = self._count_open_ends(row, col, dr, dc, piece)
            name = DIRECTION_NAMES[(dr, dc)]
            if run == 4 and open_ends >= 1:
                warnings.append(f"警告：{name}形成四连，对手需立即封堵！")
            elif run == 3 and open_ends == 2:
                warnings.append(f"提示：{name}形成活三，注意防守。")
        return warnings

    # ------------------------------------------------------------ operations
    def start_game(self):
        """Create the battle record (once) and persist the first snapshot."""
        if self.game_id is None and self.db is not None:
            self.start_time = time.time()
            self.game_id = self.db.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, self.start_time)
            self._log("对局开始")
        self.save_progress()

    def make_move(self, row, col):
        if self.finished:
            return False, "对局已结束。"
        if not self._is_valid_move(row, col):
            return False, "非法落子：坐标越界或该位置已是你自己的棋子。"
        color = self.current
        previous = self.board.get(row, col)
        self.board.place_piece(row, col, color)
        self.move_history.append({"row": row, "col": col, "color": color, "previous": previous})
        self._undo_available = True
        coord = self._format_position(row, col)
        self._log(f"{self.colors[color].name}({SYMBOLS[color]}) 落子 {coord}")
        self.threat_warnings = self._analyze_threats(row, col)
        if self._check_win(row, col):
            self._finish(color)
        elif self.board.is_full():
            self._finish(None)
        else:
            self.current = other_color(color)
        if len(self.move_history) % CACHE_INTERVAL == 0:
            self.save_progress()
        return True, f"落子成功：{coord}"

    def undo(self):
        """Undo only the most recent move."""
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self._undo_available or not self.move_history:
            return False, "只能撤销上一步棋。"
        last = self.move_history.pop()
        self.board.place_piece(last["row"], last["col"], last["previous"])
        self.current = last["color"]
        self._undo_available = False
        self.threat_warnings = []
        coord = self._format_position(last["row"], last["col"])
        self._log(f"悔棋：撤销 {coord}")
        return True, f"已悔棋，撤销 {coord}。"

    def forfeit(self, color=None):
        if self.finished:
            return False, "对局已结束。"
        loser = color or self.current
        winner = other_color(loser)
        self._log(f"{self.colors[loser].name} 认输")
        self._finish(winner)
        return True, f"{self.colors[loser].name} 认输，{self.colors[winner].name} 获胜。"

    def _finish(self, winner_color):
        self.finished = True
        self.end_time = time.time()
        self.winner = self.colors[winner_color] if winner_color else None
        if self.db is not None and self.game_id is not None:
            winner_id = self.winner.player_id if self.winner else None
            self.db.finish_game(self.game_id, winner_id, self.end_time,
                                len(self.move_history), self._move_tokens())

    # ----------------------------------------------------------- persistence
    def save_progress(self):
        if self.finished or self.db is None or self.game_id is None:
            return
        self.db.save_snapshot(self.game_id, self.to_state())

    def to_state(self):
        return {
            "game_type": "gomoku",
            "grid": [row[:] for row in self.board.grid],
            "current": self.current,
            "history": [dict(move) for move in self.move_history],
            "undo_available": self._undo_available,
            "operation_log": self.operation_log[-200:],
            "start_time": self.start_time,
        }

    @classmethod
    def from_state(cls, state, player1, player2, db_manager, config_manager, game_id=None):
        game = cls(player1, player2, db_manager, config_manager)
        game.board.grid = [[normalize_piece(cell) for cell in row] for row in state["grid"]]
        game.current = state.get("current", BLACK)
        game.move_history = [dict(move) for move in state.get("history", [])]
        game._undo_available = bool(state.get("undo_available", False))
        game.operation_log = list(state.get("operation_log", []))
        game.start_time = state.get("start_time")
        game.game_id = game_id
        return game

    # ---------------------------------------------------------- interaction
    def _show(self):
        style = self.config.get_display_style() if self.config else "standard"
        print(self.board.render(style))
        for warning in self.threat_warnings:
            print(warning)

    def _print_result(self):
        if self.winner is not None:
            print(f"对局结束，{self.winner.name} 获胜！")
        else:
            print("对局结束，平局。")

    def run(self):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        self.start_game()
        print("\n========== 五子棋对战 ==========")
        print(f"黑子(●): {self.player1.name}    白子(○): {self.player2.name}")
        print("命令: 悔棋(undo) | 认输(forfeit) | 存档(save) | 退出(exit)")
        while not self.finished:
            self._show()
            print(f"当前落子: {self.current_player().name} ({SYMBOLS[self.current]})")
            try:
                text = input("请输入坐标(如 A10)或命令: ").strip()
            except (EOFError, KeyboardInterrupt):
                self.save_progress()
                print("\n对局已自动保存，可稍后通过『继续对局』恢复。")
                return "suspended"
            command = text.lower()
            if command in ("save", "存档", "exit", "退出"):
                self.save_progress()
                print("对局已保存，可通过『继续对局』恢复。")
                return "suspended"
            if command in ("undo", "悔棋"):
                print(self.undo()[1])
                continue
            if command in ("forfeit", "认输"):
                print(self.forfeit()[1])
                continue
            position = self._parse_position(text)
            if position is None:
                print("坐标格式错误，请输入如 A10 的坐标（列A-O，行1-15）。")
                continue
            print(self.make_move(*position)[1])
        self._show()
        self._print_result()
        return "finished"
