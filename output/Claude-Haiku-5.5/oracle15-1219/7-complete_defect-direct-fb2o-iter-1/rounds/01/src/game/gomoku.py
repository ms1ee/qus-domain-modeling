"""Gomoku (five-in-a-row) battle module."""
import re
import time

from ui.renderer import render_gomoku

BOARD_SIZE = 15
EMPTY = 0
BLACK = 1
WHITE = 2
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
FLUSH_INTERVAL = 5
POSITION_PATTERN = re.compile(r"\s*([A-Oa-o])\s*(\d{1,2})\s*")


class GomokuBoard:
    """15x15 board. Cell values: 0 empty, 1 black, 2 white."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = EMPTY if not piece else piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_inside(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_full(self):
        return all(cell != EMPTY for row in self.grid for cell in row)


class GomokuGame:
    """A two-player Gomoku battle. Player1 plays black and moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard()
        self.game_id = None
        self.start_time = None
        self.move_history = []  # list of (row, col, color)
        self.current_color = BLACK
        self.finished = False
        self.winner_id = None
        self.operation_log = []
        self.last_warning = None
        self._undo_available = False
        self._replaying = False

    # ----- helpers -----
    def _player_of(self, color):
        return self.player1 if color == BLACK else self.player2

    def _opponent_of(self, color):
        return WHITE if color == BLACK else BLACK

    def _notation(self, row, col):
        return f"{chr(ord('A') + col)}{row + 1}"

    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into 0-based (row, col); None if invalid."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.fullmatch(text)
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not self.board.is_inside(row, col):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not self.board.is_inside(row, col):
            return False
        return self.board.get_piece(row, col) == EMPTY

    def _dfs_line(self, row, col, dr, dc, color):
        """DFS along one direction. Returns (run length, first cell that breaks the run)."""
        next_row, next_col = row + dr, col + dc
        if not self.board.is_inside(next_row, next_col) or self.board.get_piece(next_row, next_col) != color:
            return 0, (next_row, next_col)
        length, end = self._dfs_line(next_row, next_col, dr, dc, color)
        return length + 1, end

    def _check_win(self, row, col):
        color = self.board.get_piece(row, col)
        if color == EMPTY:
            return False
        for dr, dc in DIRECTIONS:
            forward, _ = self._dfs_line(row, col, dr, dc, color)
            backward, _ = self._dfs_line(row, col, -dr, -dc, color)
            if 1 + forward + backward >= 5:
                return True
        return False

    def _threat_warning(self, row, col):
        """Pre-check lines through the last move: four-in-a-row threat or open three."""
        color = self.board.get_piece(row, col)
        name = self._player_of(color).name
        level = 0
        for dr, dc in DIRECTIONS:
            forward, f_end = self._dfs_line(row, col, dr, dc, color)
            backward, b_end = self._dfs_line(row, col, -dr, -dc, color)
            total = 1 + forward + backward
            if total >= 5:
                continue
            open_ends = sum(
                1 for r, c in (f_end, b_end)
                if self.board.is_inside(r, c) and self.board.get_piece(r, c) == EMPTY
            )
            if total == 4:
                level = max(level, 4)
            elif total == 3 and open_ends == 2:
                level = max(level, 3)
        if level == 4:
            return f"警告：{name} 已形成四连，对方需立即防守！"
        if level == 3:
            return f"提示：{name} 形成活三，注意防范。"
        return None

    def _flush_moves(self):
        if self.game_id is None:
            return
        self.db_manager.save_move_cache(
            self.game_id,
            [self._notation(r, c) for r, c, _ in self.move_history],
        )

    def _finish(self, winner_id):
        if self.finished:
            return
        self._flush_moves()
        self.finished = True
        self.winner_id = winner_id
        if self.game_id is not None:
            sequence = " ".join(self._notation(r, c) for r, c, _ in self.move_history)
            self.db_manager.finish_game(
                self.game_id, winner_id, time.time(), len(self.move_history), sequence
            )
            if self.config_manager is not None and self.config_manager.get_unfinished_game_id() == self.game_id:
                self.config_manager.set_unfinished_game_id(None)

    # ----- lifecycle -----
    def start(self):
        """Create the battle record in the database."""
        if self.game_id is not None:
            return self.game_id
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            "gomoku", self.player1.player_id, self.player2.player_id, self.start_time
        )
        if self.config_manager is not None:
            self.config_manager.set_unfinished_game_id(self.game_id)
        return self.game_id

    def replay_moves(self, notations):
        """Re-apply recorded moves (used for recovery) without writing to the database."""
        self._replaying = True
        try:
            for notation in notations:
                position = self._parse_position(notation)
                if position is None:
                    raise ValueError(f"无效的历史走法: {notation}")
                self.apply_move(*position)
        finally:
            self._replaying = False

    # ----- actions -----
    def apply_move(self, row, col):
        """Place the current player's piece. Returns 'win', 'draw' or 'continue'."""
        if not self._is_valid_move(row, col):
            raise ValueError("该位置超出棋盘或已有棋子，请重新输入")
        color = self.current_color
        self.board.place_piece(row, col, color)
        self.move_history.append((row, col, color))
        self.operation_log.append(f"{self._player_of(color).name} 落子 {self._notation(row, col)}")
        self._undo_available = True
        self.last_warning = None

        if self._check_win(row, col):
            self._finish(self._player_of(color).player_id)
            return "win"
        if self.board.is_full():
            self._finish(None)
            return "draw"

        self.current_color = self._opponent_of(color)
        if not self._replaying and len(self.move_history) % FLUSH_INTERVAL == 0:
            self._flush_moves()
        self.last_warning = self._threat_warning(row, col)
        return "continue"

    def undo(self):
        """Undo only the last move."""
        if self.finished or not self.move_history or not self._undo_available:
            return False
        row, col, color = self.move_history.pop()
        self.board.place_piece(row, col, EMPTY)
        self.current_color = color
        self._undo_available = False
        self.last_warning = None
        self.operation_log.append(f"{self._player_of(color).name} 悔棋 {self._notation(row, col)}")
        if not self._replaying:
            self._flush_moves()
        return True

    def forfeit(self):
        """Current player forfeits; the opponent wins."""
        loser = self._player_of(self.current_color)
        winner = self._player_of(self._opponent_of(self.current_color))
        self.operation_log.append(f"{loser.name} 认输")
        self._finish(winner.player_id)
        return winner

    # ----- interaction -----
    def play(self, input_func=input, output_func=print):
        """Run the interactive loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start()
        style = self.config_manager.get_display_style() if self.config_manager else "standard"
        while not self.finished:
            output_func(render_gomoku(self.board.grid, style))
            player = self._player_of(self.current_color)
            symbol = "●" if self.current_color == BLACK else "○"
            output_func(f"当前回合: {player.name} ({symbol})")
            if self.last_warning:
                output_func(self.last_warning)
            try:
                raw = input_func("请输入落子坐标(如 H8)，或输入 undo 悔棋 / forfeit 认输 / quit 保存退出: ")
            except EOFError:
                raw = "quit"
            raw = (raw or "").strip()
            lowered = raw.lower()
            if lowered in ("quit", "exit"):
                self._flush_moves()
                return "suspended"
            if lowered == "undo":
                output_func("已撤销上一步。" if self.undo() else "当前无法悔棋（只能撤销上一步）。")
                continue
            if lowered == "forfeit":
                winner = self.forfeit()
                output_func(f"{player.name} 认输，{winner.name} 获胜！")
                continue
            position = self._parse_position(raw)
            if position is None:
                output_func("坐标格式错误或超出棋盘范围，请输入如 H8 的坐标。")
                continue
            try:
                status = self.apply_move(*position)
            except ValueError as error:
                output_func(str(error))
                continue
            if status == "win":
                output_func(f"恭喜 {player.name} 五连获胜！")
            elif status == "draw":
                output_func("棋盘已满，本局和棋。")
        output_func(render_gomoku(self.board.grid, style))
        return "finished"
