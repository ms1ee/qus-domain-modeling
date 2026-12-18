"""Gomoku (five-in-a-row) battle module."""

import re
import time

from utils.console import read_input

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
BLACK_SYMBOL = "●"
WHITE_SYMBOL = "○"
EMPTY_SYMBOL = "+"
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
POSITION_PATTERN = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")
PROGRESS_CACHE_INTERVAL = 5
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
CELL_WIDTH = {"compact": 2, "standard": 3, "expanded": 4}
SYMBOL_MAP = {BLACK: BLACK_SYMBOL, WHITE: WHITE_SYMBOL}
SAVE_COMMANDS = ("save", "quit", "exit", "退出", "保存")
FORFEIT_COMMANDS = ("forfeit", "resign", "认输")
UNDO_COMMANDS = ("undo", "悔棋")
LOG_COMMANDS = ("log", "日志")
HELP_COMMANDS = ("help", "帮助", "?")
OUT_OF_BOARD = "OUT"


def normalize_piece(piece):
    """Normalize a piece value to 'B' (black), 'W' (white) or None (empty).

    Accepts None/0/'+' for empty, 1/'B'/'●' for black, 2/'W'/'○' for white.
    """
    if piece is None:
        return None
    if isinstance(piece, int) and not isinstance(piece, bool):
        if piece == 0:
            return None
        if piece == 1:
            return BLACK
        if piece == 2:
            return WHITE
        raise ValueError(f"无效的棋子编码: {piece}")
    text = str(piece).strip().upper()
    if text in ("", "0", "+", "."):
        return None
    if text in ("B", "BLACK", "1", "●"):
        return BLACK
    if text in ("W", "WHITE", "2", "○"):
        return WHITE
    raise ValueError(f"无效的棋子: {piece}")


class GomokuBoard:
    """15x15 board. grid[row][col] is None, 'B' or 'W'; row 0 is the top line."""

    SIZE = BOARD_SIZE

    def __init__(self):
        self.grid = [[None] * self.SIZE for _ in range(self.SIZE)]

    def in_bounds(self, row, col):
        return 0 <= row < self.SIZE and 0 <= col < self.SIZE

    def place_piece(self, row, col, piece):
        """Place a piece (None clears the cell)."""
        if not self.in_bounds(row, col):
            raise ValueError("坐标越界")
        self.grid[row][col] = normalize_piece(piece)

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def clear(self):
        self.grid = [[None] * self.SIZE for _ in range(self.SIZE)]

    def render(self, style="standard"):
        """Return the ASCII representation of the board."""
        width = CELL_WIDTH.get(style, CELL_WIDTH["standard"])
        header = "   " + "".join(COLUMN_LETTERS[c].ljust(width)
                                 for c in range(self.SIZE)).rstrip()
        lines = [header]
        for row in range(self.SIZE):
            cells = "".join(
                SYMBOL_MAP.get(self.grid[row][col], EMPTY_SYMBOL).ljust(width)
                for col in range(self.SIZE)
            ).rstrip()
            lines.append(f"{self.SIZE - row:>2} {cells}")
        return "\n".join(lines)


class GomokuGame:
    """Interactive two-player Gomoku battle.

    player1 plays black (moves first), player2 plays white.
    """

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.players = (player1, player2)
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard()
        self.current_index = 0
        self.move_history = []      # list of (row, col, color_index)
        self.operation_log = []
        self.game_id = None
        self.start_time = None
        self.can_undo = False
        self.finished = False
        self.winner = None

    # ------------------------------------------------------------------
    # Coordinates and validation
    # ------------------------------------------------------------------
    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into 0-based (row, col), or None."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        number = int(match.group(2))
        if not 1 <= number <= BOARD_SIZE:
            return None
        return (BOARD_SIZE - number, col)

    def _coordinate_text(self, row, col):
        return f"{COLUMN_LETTERS[col]}{BOARD_SIZE - row}"

    def _is_valid_move(self, row, col):
        """A move is valid if it is on the board and the cell is empty."""
        if not self.board.in_bounds(row, col):
            return False
        return self.board.grid[row][col] is None

    def _cell_color(self, row, col):
        if not self.board.in_bounds(row, col):
            return OUT_OF_BOARD
        return self.board.grid[row][col]

    # ------------------------------------------------------------------
    # Victory detection (DFS based)
    # ------------------------------------------------------------------
    def _dfs_count(self, row, col, dr, dc, color):
        """Depth-first walk counting consecutive same-colour stones in one direction."""
        next_row, next_col = row + dr, col + dc
        if self._cell_color(next_row, next_col) != color:
            return 0
        return 1 + self._dfs_count(next_row, next_col, dr, dc, color)

    def _line_length(self, row, col, dr, dc):
        color = self.board.grid[row][col]
        return (1 + self._dfs_count(row, col, dr, dc, color)
                + self._dfs_count(row, col, -dr, -dc, color))

    def _check_win(self, row, col):
        """True if the stone at (row, col) forms five or more in a row."""
        if self._cell_color(row, col) in (None, OUT_OF_BOARD):
            return False
        return any(self._line_length(row, col, dr, dc) >= 5 for dr, dc in DIRECTIONS)

    def _is_open_line(self, row, col, dr, dc):
        """True if both ends of the run through (row, col) are empty."""
        color = self.board.grid[row][col]
        end_row, end_col = row + dr, col + dc
        while self._cell_color(end_row, end_col) == color:
            end_row += dr
            end_col += dc
        start_row, start_col = row - dr, col - dc
        while self._cell_color(start_row, start_col) == color:
            start_row -= dr
            start_col -= dc
        return (self._cell_color(end_row, end_col) is None
                and self._cell_color(start_row, start_col) is None)

    def _check_threat_warning(self, row, col):
        """Pre-check lines through the last move: four-in-a-row and open three."""
        warned = False
        for dr, dc in DIRECTIONS:
            length = self._line_length(row, col, dr, dc)
            if length == 4:
                print("警告：出现四连，对方必须立即防守！")
                warned = True
            elif length == 3 and self._is_open_line(row, col, dr, dc):
                print("提示：出现活三，注意对方可能形成活四。")
                warned = True
        return warned

    # ------------------------------------------------------------------
    # Move bookkeeping
    # ------------------------------------------------------------------
    def _apply_move(self, row, col):
        color_index = self.current_index
        piece = BLACK if color_index == 0 else WHITE
        self.board.place_piece(row, col, piece)
        self.move_history.append((row, col, color_index))
        self.current_index = 1 - color_index
        self.can_undo = True
        mover = self.players[color_index]
        self.operation_log.append(
            f"第{len(self.move_history)}手 {mover.name} 落子 {self._coordinate_text(row, col)}"
        )

    def _sequence_text(self):
        return " ".join(self._coordinate_text(r, c) for r, c, _ in self.move_history)

    def _persist_progress(self):
        if self.game_id is not None and self.db_manager is not None:
            self.db_manager.update_game_progress(
                self.game_id, len(self.move_history), self._sequence_text())

    def _persist_progress_if_due(self):
        if len(self.move_history) % PROGRESS_CACHE_INTERVAL == 0:
            self._persist_progress()

    def _undo(self):
        """Undo only the last move, and only once after it was played."""
        if not self.move_history:
            print("当前没有可以悔棋的步骤。")
            return False
        if not self.can_undo:
            print("只能撤销最近一步棋，且撤销后不能再次撤销。")
            return False
        row, col, color_index = self.move_history.pop()
        self.board.place_piece(row, col, None)
        self.current_index = color_index
        self.can_undo = False
        self.operation_log.append(
            f"悔棋: {self.players[color_index].name} 撤回 {self._coordinate_text(row, col)}"
        )
        self._persist_progress()
        print("已悔棋一步。")
        return True

    def _replay(self, moves):
        """Rebuild the board from recorded move tokens (used for recovery)."""
        for token in moves:
            position = self._parse_position(token)
            if position is None:
                continue
            row, col = position
            if self._is_valid_move(row, col):
                self._apply_move(row, col)

    def _finish(self, winner_index):
        """Finalize the battle. winner_index None means a draw."""
        self.finished = True
        self.winner = self.players[winner_index] if winner_index is not None else None
        winner_id = self.winner.player_id if self.winner is not None else None
        self.operation_log.append("对局结束")
        if self.game_id is not None and self.db_manager is not None:
            self.db_manager.finish_game(
                self.game_id,
                winner_id,
                int(time.time()),
                len(self.move_history),
                self._sequence_text(),
            )

    # ------------------------------------------------------------------
    # Interactive loop
    # ------------------------------------------------------------------
    def _display_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    def _print_board(self):
        print(self.board.render(self._display_style()))

    def _print_help(self):
        print("命令说明:")
        print("  坐标落子: 列字母 + 行号，如 H8（列 A-O，行 1-15）")
        print("  undo / 悔棋: 撤销最近一步（仅一次）")
        print("  forfeit / 认输: 认输并结束对局")
        print("  log / 日志: 查看操作日志")
        print("  save / 保存: 保存并返回主菜单（可稍后继续）")
        print("  help / 帮助: 显示本帮助")

    def _print_log(self):
        if not self.operation_log:
            print("暂无操作记录。")
        for entry in self.operation_log:
            print(entry)

    def run(self, resume_moves=None, game_id=None):
        """Run the battle loop.

        resume_moves: optional list of recorded coordinates to replay.
        game_id: existing unfinished battle id to continue; None creates a new record.
        Returns True if the battle finished, False if it was suspended.
        """
        self.start_time = int(time.time())
        if game_id is None:
            self.game_id = self.db_manager.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, self.start_time)
        else:
            self.game_id = game_id
        if resume_moves:
            self._replay(resume_moves)
            print(f"已恢复对局，共 {len(self.move_history)} 手。")

        print(f"\n五子棋对局开始！黑子(●) {self.player1.name} 先行，"
              f"白子(○) {self.player2.name}。")
        print("输入坐标落子（如 H8），输入 help 查看命令。")

        while True:
            self._print_board()
            mover = self.players[self.current_index]
            symbol = BLACK_SYMBOL if self.current_index == 0 else WHITE_SYMBOL
            print(f"轮到 {mover.name}（{symbol}）落子")
            try:
                text = read_input("> ")
            except EOFError:
                text = "save"
            command = text.strip().lower()

            if command in SAVE_COMMANDS:
                self._persist_progress()
                print("对局已保存，可在主菜单选择“继续对局”恢复。")
                return False
            if command in HELP_COMMANDS:
                self._print_help()
                continue
            if command in LOG_COMMANDS:
                self._print_log()
                continue
            if command in UNDO_COMMANDS:
                self._undo()
                continue
            if command in FORFEIT_COMMANDS:
                winner_index = 1 - self.current_index
                print(f"{mover.name} 认输，{self.players[winner_index].name} 获胜！")
                self._finish(winner_index)
                return True

            position = self._parse_position(text)
            if position is None:
                print("坐标格式错误，请输入类似 A10 的坐标（列 A-O，行 1-15）。")
                continue
            row, col = position
            if not self._is_valid_move(row, col):
                print("该位置超出棋盘或已有棋子，请重新选择。")
                continue

            self._apply_move(row, col)
            self._persist_progress_if_due()
            mover_index = self.move_history[-1][2]

            if self._check_win(row, col):
                print(f"恭喜 {self.players[mover_index].name} 五连获胜！")
                self._finish(mover_index)
                return True
            if self.board.is_full():
                print("棋盘已满，对局和棋。")
                self._finish(None)
                return True
            self._check_threat_warning(row, col)
