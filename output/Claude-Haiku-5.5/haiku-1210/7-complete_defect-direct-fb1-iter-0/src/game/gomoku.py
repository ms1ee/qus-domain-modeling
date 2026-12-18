"""Gomoku (five-in-a-row) board, move rules, win detection and battle flow."""

import re
import time

EMPTY = 0
BLACK = 1
WHITE = 2
BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5

_PIECE_ALIASES = {
    1: BLACK,
    2: WHITE,
    "1": BLACK,
    "2": WHITE,
    "B": BLACK,
    "b": BLACK,
    "X": BLACK,
    "x": BLACK,
    "BLACK": BLACK,
    "black": BLACK,
    "Black": BLACK,
    "●": BLACK,
    "W": WHITE,
    "w": WHITE,
    "O": WHITE,
    "o": WHITE,
    "WHITE": WHITE,
    "white": WHITE,
    "White": WHITE,
    "○": WHITE,
}


def _normalize_piece(piece):
    if piece is None or (isinstance(piece, int) and not isinstance(piece, bool) and piece == EMPTY):
        return EMPTY
    if isinstance(piece, str) and piece.strip() == "":
        return EMPTY
    try:
        return _PIECE_ALIASES[piece]
    except (KeyError, TypeError):
        pass
    if isinstance(piece, str):
        try:
            return _PIECE_ALIASES[piece.strip()]
        except KeyError:
            pass
    raise ValueError(f"invalid gomoku piece: {piece!r}")


class GomokuBoard:
    """15x15 board. grid[row][col] holds EMPTY, BLACK or WHITE."""

    STYLE_GAP = {"compact": 1, "standard": 2, "expanded": 3}
    SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of board: ({row}, {col})")
        self.grid[row][col] = _normalize_piece(piece)

    def remove_piece(self, row, col):
        self.place_piece(row, col, EMPTY)

    def clear(self):
        self.grid = [[EMPTY] * self.size for _ in range(self.size)]

    def is_full(self):
        return all(cell != EMPTY for row in self.grid for cell in row)

    def _dfs_line(self, row, col, dr, dc):
        """Depth-first search along one axis.

        Returns (stones, open_ends): the connected same-colour stones containing
        (row, col) on this line and the empty cells adjacent to that run.
        """
        color = self.grid[row][col]
        if color == EMPTY:
            return set(), set()
        stones = {(row, col)}
        open_ends = set()
        stack = [(row, col)]
        while stack:
            r, c = stack.pop()
            for sign in (1, -1):
                nr, nc = r + sign * dr, c + sign * dc
                if not self.in_bounds(nr, nc) or (nr, nc) in stones:
                    continue
                cell = self.grid[nr][nc]
                if cell == color:
                    stones.add((nr, nc))
                    stack.append((nr, nc))
                elif cell == EMPTY:
                    open_ends.add((nr, nc))
        return stones, open_ends

    def count_run(self, row, col, dr, dc):
        stones, _ = self._dfs_line(row, col, dr, dc)
        return len(stones)

    def check_win(self, row, col):
        """True if the stone at (row, col) forms five or more in a row."""
        if not self.in_bounds(row, col) or self.grid[row][col] == EMPTY:
            return False
        return any(self.count_run(row, col, dr, dc) >= WIN_LENGTH for dr, dc in DIRECTIONS)

    def threat_warning(self, row, col):
        """Pre-check for the stone at (row, col): four-in-a-row and open-three warnings."""
        if not self.in_bounds(row, col) or self.grid[row][col] == EMPTY:
            return None
        warning = None
        for dr, dc in DIRECTIONS:
            stones, ends = self._dfs_line(row, col, dr, dc)
            count = len(stones)
            if count >= 4 and ends:
                return "警告：形成四连，请注意防守！"
            if count == 3 and len(ends) >= 2:
                warning = "提示：形成活三，注意对方防守。"
        return warning

    def render(self, style="standard"):
        gap = self.STYLE_GAP.get(style, self.STYLE_GAP["standard"])
        lines = ["    " + "".join(COLUMN_LETTERS[c].ljust(gap) for c in range(self.size)).rstrip()]
        for r in range(self.size):
            cells = "".join(self.SYMBOLS[self.grid[r][c]].ljust(gap) for c in range(self.size))
            lines.append(f"{r + 1:>3} " + cells.rstrip())
        return "\n".join(lines)


class GomokuGame:
    """A two-player gomoku battle. player1 plays black (first), player2 plays white."""

    CACHE_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard()
        self.history = []  # list of (row, col, color)
        self.current_color = BLACK
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.result = None
        self._undo_available = False

    # ------------------------------------------------------------------ helpers
    def player_of(self, color):
        return self.player1 if color == BLACK else self.player2

    @staticmethod
    def _opponent(color):
        return WHITE if color == BLACK else BLACK

    @staticmethod
    def _color_label(color):
        return "黑子(●)" if color == BLACK else "白子(○)"

    @staticmethod
    def _format_position(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _parse_position(self, text):
        """Parse coordinates such as 'A10' into 0-based (row, col). Returns None if invalid."""
        if not isinstance(text, str):
            return None
        cleaned = text.strip().upper().replace(" ", "")
        match = re.fullmatch(r"([A-O])(\d{1,2})", cleaned)
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1))
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) == EMPTY

    def _check_win(self, row, col):
        return self.board.check_win(row, col)

    def _style(self):
        if self.config is not None and hasattr(self.config, "get_board_style"):
            return self.config.get_board_style()
        return "standard"

    def _log_op(self, action, detail=""):
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, action, detail)

    def _move_tokens(self):
        return [self._format_position(r, c) for r, c, _ in self.history]

    def _flush_logs(self):
        """Write the full move cache to the database."""
        if self.game_id is None:
            return
        entries = [(self.player_of(color).player_id, self._format_position(r, c))
                   for r, c, color in self.history]
        self.db.replace_battle_logs(self.game_id, entries)

    def _place(self, row, col, color):
        self.board.place_piece(row, col, color)
        self.history.append((row, col, color))

    # ------------------------------------------------------------------ lifecycle
    def start(self):
        if self.game_id is not None:
            return self.game_id
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            "gomoku", self.player1.player_id, self.player2.player_id, self.start_time
        )
        self._log_op("开始对局", f"{self.player1.name}(黑) vs {self.player2.name}(白)")
        return self.game_id

    def restore(self, game_id, start_time, log_entries):
        """Rebuild the battle from cached logs after an abnormal exit."""
        self.game_id = game_id
        self.start_time = start_time
        self.board = GomokuBoard()
        self.history = []
        self.current_color = BLACK
        for step, _player_id, token in sorted(log_entries, key=lambda e: e[0]):
            pos = self._parse_position(token)
            if pos is None or not self._is_valid_move(*pos):
                raise ValueError(f"第{step}步记录无效: {token}")
            self._place(pos[0], pos[1], self.current_color)
            self.current_color = self._opponent(self.current_color)
        self._undo_available = False
        self._log_op("恢复对局", f"从第{len(self.history)}步恢复")

    def make_move(self, row, col):
        """Place the current colour's stone. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束。"
        if not self.board.in_bounds(row, col):
            return False, "坐标超出棋盘范围，请输入 A1 至 O15 之间的坐标。"
        if not self._is_valid_move(row, col):
            return False, "该位置已有棋子，请重新选择。"

        color = self.current_color
        self._place(row, col, color)
        self._undo_available = True
        token = self._format_position(row, col)
        self._log_op("落子", f"{token} ({self._color_label(color)})")
        warning = self.board.threat_warning(row, col)

        if self._check_win(row, col):
            self._finish(self.player_of(color), "win")
            return True, f"{token} 五连！{self.player_of(color).name} 获胜！"
        if self.board.is_full():
            self._finish(None, "draw")
            return True, "棋盘已满，和棋。"

        self.current_color = self._opponent(color)
        if len(self.history) % self.CACHE_INTERVAL == 0:
            self._flush_logs()
        message = f"{token} 落子成功。"
        if warning:
            message += warning
        return True, message

    def undo(self):
        """Undo only the most recent move. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self._undo_available or not self.history:
            return False, "只能撤销最近一步落子，且只能撤销一次。"
        row, col, color = self.history.pop()
        self.board.remove_piece(row, col)
        self.current_color = color
        self._undo_available = False
        self._flush_logs()
        self._log_op("悔棋", self._format_position(row, col))
        return True, f"已撤销 {self._format_position(row, col)} 的落子。"

    def forfeit(self, color=None):
        """Current player (or given colour) resigns. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束。"
        loser = self.current_color if color is None else color
        winner_color = self._opponent(loser)
        winner = self.player_of(winner_color)
        self._finish(winner, "forfeit")
        return True, f"{self._color_label(loser)} 认输，{winner.name} 获胜。"

    def _finish(self, winner, result):
        if self.finished:
            return
        self.finished = True
        self.winner = winner
        self.result = result
        if self.game_id is not None:
            self._flush_logs()
            self.db.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                int(time.time()),
                len(self.history),
                self._move_tokens(),
                result=result,
            )
            self._log_op("对局结束", result)

    def _suspend(self):
        if self.game_id is not None and not self.finished:
            self._flush_logs()
            self._log_op("暂存退出", f"已走 {len(self.history)} 步")

    # ------------------------------------------------------------------ interaction
    def _show_board(self):
        print(self.board.render(self._style()))

    def play(self):
        """Interactive battle loop. Returns the result string."""
        if self.finished:
            return self.result
        if self.game_id is None:
            self.start()
        print("\n=== 五子棋对局 ===")
        print(f"黑子(●): {self.player1.name}    白子(○): {self.player2.name}")
        print("指令: 坐标落子(如 H8) | u 悔棋 | f 认输 | q 保存并退出")
        try:
            while not self.finished:
                self._show_board()
                color = self.current_color
                try:
                    text = input(f"[{self.player_of(color).name} / {self._color_label(color)}] 请输入: ").strip()
                except EOFError:
                    text = "q"
                lowered = text.lower()
                if lowered in ("q", "quit", "exit"):
                    self._suspend()
                    print("对局已保存，可在“继续对局”中恢复。")
                    return "suspended"
                if lowered == "u":
                    print(self.undo()[1])
                    continue
                if lowered == "f":
                    print(self.forfeit()[1])
                    continue
                pos = self._parse_position(text)
                if pos is None:
                    print("坐标无效，请输入列 A-O 加行号 1-15，例如 A10。")
                    continue
                print(self.make_move(*pos)[1])
        except KeyboardInterrupt:
            self._suspend()
            raise
        self._show_board()
        print(f"对局结束：{self.result}")
        return self.result
