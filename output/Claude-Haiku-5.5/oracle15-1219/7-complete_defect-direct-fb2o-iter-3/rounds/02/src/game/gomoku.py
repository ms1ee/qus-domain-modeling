"""Gomoku (five in a row) battle module."""
import re
import time

EMPTY = 0
BLACK = 1
WHITE = 2
BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
CACHE_INTERVAL = 5
SPACING = {"compact": 1, "standard": 2, "expanded": 3}


class GomokuBoard:
    """A 15x15 board. grid[row][col] holds EMPTY, BLACK or WHITE."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def is_inside(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        self.grid[row][col] = EMPTY if piece is None else piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def dfs_extend(self, row, col, dr, dc, color):
        """Depth-first walk along one direction, counting consecutive stones of `color`."""
        next_row, next_col = row + dr, col + dc
        if not self.is_inside(next_row, next_col) or self.grid[next_row][next_col] != color:
            return 0
        return 1 + self.dfs_extend(next_row, next_col, dr, dc, color)

    def line_length(self, row, col, dr, dc):
        color = self.grid[row][col]
        if color == EMPTY:
            return 0
        return (1 + self.dfs_extend(row, col, dr, dc, color)
                + self.dfs_extend(row, col, -dr, -dc, color))

    def max_line_length(self, row, col):
        return max(self.line_length(row, col, dr, dc) for dr, dc in DIRECTIONS)


class GomokuGame:
    """Two-player gomoku match. Player1 plays black and moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_type = "gomoku"
        self.board = GomokuBoard()
        self.moves = []
        self.current_color = BLACK
        self.game_id = None
        self.start_time = None
        self.winner = None
        self.finished = False
        self._last_move_undoable = False

    # ----- helpers -------------------------------------------------------
    def player_for_color(self, color):
        return self.player1 if color == BLACK else self.player2

    @staticmethod
    def opposite(color):
        return WHITE if color == BLACK else BLACK

    @staticmethod
    def format_sequence(moves):
        return " ".join("%d,%d" % (row, col) for row, col in moves)

    @staticmethod
    def parse_sequence(text):
        result = []
        for token in (text or "").split():
            match = re.fullmatch(r"(\d+),(\d+)", token)
            if match:
                result.append((int(match.group(1)), int(match.group(2))))
        return result

    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' (column letter, row number). Returns (row, col) or None."""
        if text is None:
            return None
        normalized = re.sub(r"\s+", "", text).upper()
        match = re.fullmatch(r"([A-O])(\d{1,2})", normalized)
        if not match:
            return None
        col = ord(match.group(1)) - ord("A")
        row = int(match.group(2)) - 1
        if not self.board.is_inside(row, col):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self.board.is_inside(row, col) and self.board.get_piece(row, col) == EMPTY

    def _check_win(self, row, col):
        if not self.board.is_inside(row, col) or self.board.get_piece(row, col) == EMPTY:
            return False
        return self.board.max_line_length(row, col) >= 5

    def _has_four_threat(self, row, col):
        """Pre-check: a four-in-a-row (one move from five) was created at (row, col)."""
        if not self.board.is_inside(row, col) or self.board.get_piece(row, col) == EMPTY:
            return False
        return self.board.max_line_length(row, col) == 4

    # ----- state changes -------------------------------------------------
    def _make_move(self, row, col):
        self.board.place_piece(row, col, self.current_color)
        self.moves.append((row, col))
        self._last_move_undoable = True
        self.current_color = self.opposite(self.current_color)
        if len(self.moves) % CACHE_INTERVAL == 0:
            self._save_progress()

    def _undo(self):
        if not self.moves or not self._last_move_undoable:
            print("当前无法悔棋（只能撤销上一步）。")
            return
        row, col = self.moves.pop()
        self.board.place_piece(row, col, None)
        self.current_color = self.opposite(self.current_color)
        self._last_move_undoable = False
        self._save_progress()
        if self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, "undo", "%d,%d" % (row, col))
        print("已悔棋。")

    def _save_progress(self):
        if self.game_id is not None:
            self.db_manager.update_game_moves(
                self.game_id, self.format_sequence(self.moves), len(self.moves))

    def _finish(self, winner_color, reason):
        self.finished = True
        self.winner = self.player_for_color(winner_color) if winner_color else None
        if self.game_id is not None:
            winner_id = self.winner.player_id if self.winner else None
            self.db_manager.finish_game(
                self.game_id, winner_id, int(time.time()), len(self.moves),
                self.format_sequence(self.moves), end_reason=reason)
            self.db_manager.add_operation_log(self.game_id, "finish", reason)

    def _forfeit(self):
        self._finish(self.opposite(self.current_color), "forfeit")
        winner_name = self.winner.name if self.winner else "无"
        print("%s 认输，%s 获胜。" % (
            self.player_for_color(self.current_color).name, winner_name))

    def _suspend(self, reason):
        if self.finished:
            return
        self._save_progress()
        if self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, "suspend", reason)
        print("对局已保存，可在『继续对局』中恢复。")

    def _prepare(self, game_id, resume_moves):
        if game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db_manager.create_game_record(
                self.game_type, self.player1.player_id, self.player2.player_id, self.start_time)
            self.db_manager.add_operation_log(self.game_id, "start", "gomoku battle started")
        else:
            self.game_id = game_id
            if self.start_time is None:
                self.start_time = int(time.time())
            self.db_manager.add_operation_log(
                game_id, "resume", "%d moves restored" % len(resume_moves or []))
        for row, col in (resume_moves or []):
            if self._is_valid_move(row, col):
                self._make_move(row, col)
        self._last_move_undoable = False

    # ----- presentation --------------------------------------------------
    def render(self, style="standard"):
        spacing = SPACING.get(style, 2)
        size = self.board.size
        lines = ["    " + "".join(letter.ljust(spacing) for letter in COLUMN_LETTERS[:size]).rstrip()]
        for row in range(size):
            cells = "".join(SYMBOLS[self.board.get_piece(row, col)].ljust(spacing)
                            for col in range(size))
            lines.append(("%3d " % (row + 1) + cells).rstrip())
            if style == "expanded" and row < size - 1:
                lines.append("")
        print("\n".join(lines))

    # ----- main loop -----------------------------------------------------
    def run(self, game_id=None, resume_moves=None):
        self._prepare(game_id, resume_moves)
        style = self.config_manager.get_board_style()
        print("\n===== 五子棋 =====")
        print("黑子(●): %s    白子(○): %s" % (self.player1.name, self.player2.name))
        print("输入坐标落子（如 H8），命令: undo/悔棋  giveup/认输  exit/退出")
        try:
            while not self.finished:
                self.render(style)
                mover = self.current_color
                player = self.player_for_color(mover)
                text = input("[%s %s] 请输入落子坐标 > " % (player.name, SYMBOLS[mover])).strip()
                command = text.lower()
                if command in ("exit", "quit", "退出"):
                    self._suspend("exit")
                    break
                if command in ("undo", "悔棋"):
                    self._undo()
                    continue
                if command in ("giveup", "forfeit", "认输"):
                    self._forfeit()
                    break
                position = self._parse_position(text)
                if position is None:
                    print("坐标格式错误，请输入列字母加行号，例如 H8。")
                    continue
                row, col = position
                if not self._is_valid_move(row, col):
                    print("该位置超出棋盘或已有棋子，请重新输入。")
                    continue
                self._make_move(row, col)
                if self._check_win(row, col):
                    self.render(style)
                    print("恭喜 %s 五连获胜！" % player.name)
                    self._finish(mover, "five in a row")
                    break
                if len(self.moves) == self.board.size * self.board.size:
                    print("棋盘已满，本局和棋。")
                    self._finish(None, "draw")
                    break
                if self._has_four_threat(row, col):
                    opponent = self.player_for_color(self.current_color)
                    print("警告：%s 形成冲四，请注意防守！" % opponent.name)
        except (EOFError, KeyboardInterrupt):
            print()
            self._suspend("interrupted")
        return self.winner
