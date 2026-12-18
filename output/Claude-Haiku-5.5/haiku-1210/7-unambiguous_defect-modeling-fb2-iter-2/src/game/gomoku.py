"""Gomoku (five-in-a-row) battle module."""

import time

from game.notation import (
    GOMOKU_COLUMNS,
    GOMOKU_SIZE,
    format_gomoku_position,
    parse_gomoku_position,
)

BLACK = "B"
WHITE = "W"
WIN_LENGTH = 5
PERSIST_INTERVAL = 5
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SYMBOLS = {BLACK: "●", WHITE: "○", None: "+"}
CELL_WIDTH = {"compact": 1, "standard": 2, "expanded": 3}
PIECE_ALIASES = {"B": BLACK, "●": BLACK, "BLACK": BLACK, "W": WHITE, "○": WHITE, "WHITE": WHITE}
COLOR_NAMES = {BLACK: "黑方", WHITE: "白方"}
PAUSE_COMMANDS = ("save", "pause", "quit", "exit")
UNDO_COMMANDS = ("undo",)
FORFEIT_COMMANDS = ("forfeit", "resign", "giveup")
HELP_TEXT = (
    "输入落子坐标（列字母+行号，如 H8）即可落子；\n"
    "undo 撤销上一步；forfeit 认输；save 保存并暂停；help 显示帮助。"
)


class GomokuBoard:
    """15x15 board. grid[row][col] holds BLACK, WHITE or None."""

    def __init__(self, size=GOMOKU_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        """Place a piece ('B'/'●' black, 'W'/'○' white); None clears the cell."""
        if not self.in_bounds(row, col):
            raise ValueError(f"position ({row}, {col}) is outside the board")
        if piece is None:
            self.grid[row][col] = None
            return
        key = piece.upper() if isinstance(piece, str) else None
        color = PIECE_ALIASES.get(key)
        if color is None:
            raise ValueError(f"unknown piece: {piece!r}")
        self.grid[row][col] = color

    def render(self, style="standard"):
        width = CELL_WIDTH.get(style, CELL_WIDTH["standard"])
        header = "".join(GOMOKU_COLUMNS[c].ljust(width) for c in range(self.size))
        lines = ["   " + header.rstrip()]
        for row in range(self.size - 1, -1, -1):
            cells = "".join(SYMBOLS[self.grid[row][c]].ljust(width) for c in range(self.size))
            lines.append(f"{row + 1:>2} {cells}".rstrip())
            if style == "expanded" and row > 0:
                lines.append("")
        return "\n".join(lines)


class GomokuGame:
    """A two-player Gomoku match. player1 plays Black (first), player2 plays White."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard(GOMOKU_SIZE)
        self.history = []  # list of (row, col, color)
        self.current_color = BLACK
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self._can_undo = False

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _other(color):
        return WHITE if color == BLACK else BLACK

    def player_for_color(self, color):
        return self.player1 if color == BLACK else self.player2

    def _current_player(self):
        return self.player_for_color(self.current_color)

    def _parse_position(self, text):
        return parse_gomoku_position(text)

    def _is_valid_move(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        return self.board.grid[row][col] is None

    def _log(self, operation_type, detail):
        if self.game_id is not None:
            self.db_manager.log_operation(self.game_id, operation_type, detail)

    def move_sequence(self):
        return " ".join(format_gomoku_position(r, c) for r, c, _ in self.history)

    def _serialize_board(self):
        return "".join(
            (cell or ".")
            for row in self.board.grid
            for cell in row
        )

    # ------------------------------------------------------------------ win detection (DFS)
    def _dfs_run(self, row, col, dr, dc, color, depth=0):
        """Depth-first walk along one direction counting consecutive stones of `color`."""
        next_row, next_col = row + dr, col + dc
        if depth >= GOMOKU_SIZE or not self.board.in_bounds(next_row, next_col):
            return 0
        if self.board.grid[next_row][next_col] != color:
            return 0
        return 1 + self._dfs_run(next_row, next_col, dr, dc, color, depth + 1)

    def _check_win(self, row, col):
        color = self.board.grid[row][col]
        if color is None:
            return False
        for dr, dc in DIRECTIONS:
            length = 1 + self._dfs_run(row, col, dr, dc, color) + self._dfs_run(row, col, -dr, -dc, color)
            if length >= WIN_LENGTH:
                return True
        return False

    def _has_adjacent_stone(self, row, col):
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                r, c = row + dr, col + dc
                if self.board.in_bounds(r, c) and self.board.grid[r][c] is not None:
                    return True
        return False

    def find_winning_points(self, color):
        """Pre-check: empty cells where placing `color` would complete five in a row."""
        points = []
        for row in range(self.board.size):
            for col in range(self.board.size):
                if self.board.grid[row][col] is not None or not self._has_adjacent_stone(row, col):
                    continue
                self.board.grid[row][col] = color
                try:
                    if self._check_win(row, col):
                        points.append((row, col))
                finally:
                    self.board.grid[row][col] = None
        return points

    # ------------------------------------------------------------------ persistence
    def start_record(self):
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            "gomoku", self.player1.player_id, self.player2.player_id, self.start_time
        )
        self._log("start", "对局开始")

    def load_from_record(self, game_id, move_notations):
        """Restore a battle from its cached move list (data recovery)."""
        self.game_id = game_id
        self.board = GomokuBoard(GOMOKU_SIZE)
        self.history = []
        self.current_color = BLACK
        self.finished = False
        self.winner = None
        for text in move_notations:
            position = parse_gomoku_position(text)
            if position is None or not self._is_valid_move(*position):
                raise ValueError(f"invalid move in record: {text}")
            row, col = position
            self.board.place_piece(row, col, self.current_color)
            self.history.append((row, col, self.current_color))
            self.current_color = self._other(self.current_color)
        self._can_undo = False
        self._log("recover", f"从缓存恢复，共 {len(self.history)} 步")
        return True

    def _persist(self, force=False):
        if self.game_id is None:
            return
        if force or len(self.history) % PERSIST_INTERVAL == 0:
            self.db_manager.cache_game_progress(
                self.game_id, self.move_sequence(), len(self.history), self._serialize_board()
            )

    def _finish(self, winner):
        self.finished = True
        self.winner = winner
        if self.game_id is not None:
            winner_id = winner.player_id if winner else None
            self.db_manager.finish_game(
                self.game_id, winner_id, time.time(), len(self.history), self.move_sequence()
            )
            detail = f"胜者: {winner.name}" if winner else "平局"
            self._log("finish", detail)

    # ------------------------------------------------------------------ actions
    def make_move(self, row, col):
        """Place the current player's stone. Returns True if the move was accepted."""
        if self.finished or not self._is_valid_move(row, col):
            return False
        color = self.current_color
        self.board.place_piece(row, col, color)
        self.history.append((row, col, color))
        self._can_undo = True
        if self._check_win(row, col):
            self._finish(self.player_for_color(color))
        elif len(self.history) >= self.board.size * self.board.size:
            self._finish(None)
        else:
            self.current_color = self._other(color)
        self._persist()
        return True

    def undo(self):
        """Undo only the last move."""
        if self.finished or not self.history or not self._can_undo:
            return False
        row, col, color = self.history.pop()
        self.board.place_piece(row, col, None)
        self.current_color = color
        self._can_undo = False
        self._log("undo", f"撤销 {format_gomoku_position(row, col)}")
        self._persist(force=True)
        return True

    def forfeit(self, player):
        """The given player resigns; the opponent wins."""
        if self.finished:
            return False
        winner = self.player2 if player.player_id == self.player1.player_id else self.player1
        self._log("forfeit", f"{player.name} 认输")
        self._finish(winner)
        self._persist(force=True)
        return True

    # ------------------------------------------------------------------ interaction
    def _show_board(self):
        style = self.config_manager.get_display_style()
        print(self.board.render(style))
        if not self.finished:
            print(f"当前回合: {COLOR_NAMES[self.current_color]} - {self._current_player().name}")

    def _show_threat_warning(self):
        points = self.find_winning_points(self.current_color)
        if points:
            cells = ", ".join(format_gomoku_position(r, c) for r, c in points[:5])
            print(f"提示：{self._current_player().name} 存在制胜点: {cells}")

    def run(self):
        """Interactive battle loop. Returns True when finished, False when paused."""
        if self.game_id is None:
            self.start_record()
        print("五子棋对局开始！输入 help 查看帮助。")
        while not self.finished:
            self._show_board()
            raw = input("请输入坐标 / undo悔棋 / forfeit认输 / save暂停 / help帮助: ").strip()
            command = raw.lower()
            if not raw:
                print("输入不能为空，请重新输入。")
                continue
            if command in PAUSE_COMMANDS:
                self._persist(force=True)
                print("对局已保存，可通过【继续对局】恢复。")
                return False
            if command in ("help", "h", "?"):
                print(HELP_TEXT)
                continue
            if command in UNDO_COMMANDS:
                if not self.undo():
                    print("无法悔棋：只能撤销上一步，且当前无可撤销的落子。")
                continue
            if command in FORFEIT_COMMANDS:
                answer = input("确认认输吗？(y/n): ").strip().lower()
                if answer == "y":
                    self.forfeit(self._current_player())
                continue
            position = self._parse_position(raw)
            if position is None:
                print("输入格式错误，请使用 列字母+行号 的格式，例如 H8。")
                continue
            row, col = position
            if not self._is_valid_move(row, col):
                print("该位置超出棋盘或已有棋子，请重新选择。")
                continue
            self.make_move(row, col)
            if not self.finished:
                self._show_threat_warning()
        self._show_board()
        if self.winner is not None:
            print(f"对局结束！{self.winner.name} 获胜。")
        else:
            print("对局结束！平局。")
        return True
