"""Gomoku (five-in-a-row) battle module."""

import re
import time

BOARD_SIZE = 15
EMPTY = 0
BLACK = 1
WHITE = 2
PIECE_SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
SAVE_INTERVAL = 5
SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
_POSITION_PATTERN = re.compile(r"^\s*([A-Oa-o])\s*(\d{1,2})\s*$")


def parse_gomoku_position(text):
    """Parse a coordinate such as 'A10' or 'h8' into 0-based (row, col).
    Returns None for malformed or out-of-board coordinates."""
    if not isinstance(text, str):
        return None
    match = _POSITION_PATTERN.match(text)
    if not match:
        return None
    col = COLUMN_LETTERS.index(match.group(1).upper())
    row = int(match.group(2)) - 1
    if not (0 <= row < BOARD_SIZE):
        return None
    return (row, col)


def format_gomoku_position(row, col):
    return f"{COLUMN_LETTERS[col]}{row + 1}"


class GomokuBoard:
    """15x15 board. grid[row][col]: 0 empty, 1 black, 2 white. Row 0 is the top row."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError(f"coordinate out of board: ({row}, {col})")
        self.grid[row][col] = EMPTY if piece is None else piece

    def get_piece(self, row, col):
        return self.grid[row][col] if self.in_bounds(row, col) else None

    def clear(self):
        self.grid = [[EMPTY] * self.size for _ in range(self.size)]

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        letters = COLUMN_LETTERS[:self.size]
        lines = ["   " + sep.join(letters)]
        for r in range(self.size):
            cells = [PIECE_SYMBOLS[self.grid[r][c]] for c in range(self.size)]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
            if style == "expanded" and r < self.size - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame:
    """Two-player gomoku game. Black (player1) moves first."""

    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard()
        self.moves = []              # list of (row, col, color)
        self.game_id = None
        self.current_color = BLACK
        self.finished = False
        self.winner = None
        self.result_type = None
        self.suspended = False
        self.start_time = None
        self.operation_log = []
        self._undo_available = False

    # ------------------------------------------------------------------
    # Basic helpers
    # ------------------------------------------------------------------
    def player_of_color(self, color):
        return self.player1 if color == BLACK else self.player2

    def current_player(self):
        return self.player_of_color(self.current_color)

    @staticmethod
    def _opposite(color):
        return WHITE if color == BLACK else BLACK

    def _parse_position(self, text):
        return parse_gomoku_position(text)

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not self.board.in_bounds(row, col):
            return False
        return self.board.grid[row][col] == EMPTY

    def _reset_board(self):
        self.board.clear()
        self.moves = []
        self.current_color = BLACK
        self.finished = False
        self.winner = None
        self.result_type = None
        self._undo_available = False

    def to_sequence(self):
        return ";".join(format_gomoku_position(r, c) for r, c, _ in self.moves)

    def _log(self, action, detail=""):
        self.operation_log.append((int(time.time()), action, detail))
        if self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, action, detail)

    # ------------------------------------------------------------------
    # Victory detection (DFS)
    # ------------------------------------------------------------------
    def _dfs_walk(self, row, col, dr, dc, color, depth=0):
        """Depth-first walk along (dr, dc) over stones of `color`.
        Returns (count, end_row, end_col) where (end_row, end_col) is the first cell
        that is not part of the run."""
        r, c = row + dr, col + dc
        if depth >= BOARD_SIZE or not self.board.in_bounds(r, c) \
                or self.board.grid[r][c] != color:
            return 0, r, c
        count, er, ec = self._dfs_walk(r, c, dr, dc, color, depth + 1)
        return count + 1, er, ec

    def _line_info(self, row, col, dr, dc, color):
        """Return (run length through (row, col), number of open ends)."""
        fwd, fr, fc = self._dfs_walk(row, col, dr, dc, color)
        back, br, bc = self._dfs_walk(row, col, -dr, -dc, color)
        length = 1 + fwd + back
        open_ends = 0
        if self.board.in_bounds(fr, fc) and self.board.grid[fr][fc] == EMPTY:
            open_ends += 1
        if self.board.in_bounds(br, bc) and self.board.grid[br][bc] == EMPTY:
            open_ends += 1
        return length, open_ends

    def _check_win(self, row, col):
        color = self.board.get_piece(row, col)
        if color in (None, EMPTY):
            return False
        return any(self._line_info(row, col, dr, dc, color)[0] >= WIN_LENGTH
                   for dr, dc in DIRECTIONS)

    def _threat_warning(self, row, col):
        """Pre-check after a move: warn about four-in-a-row (highest priority)
        and open three (3-move advanced warning)."""
        color = self.board.get_piece(row, col)
        if color in (None, EMPTY):
            return None
        advance = None
        for dr, dc in DIRECTIONS:
            length, opens = self._line_info(row, col, dr, dc, color)
            if length >= WIN_LENGTH:
                return None
            if length == 4 and opens >= 1:
                return "四连警告：对方下一手可能形成五连，请立即防守！"
            if length == 3 and opens == 2:
                advance = "活三警告：请注意防守！"
        return advance

    # ------------------------------------------------------------------
    # Moves
    # ------------------------------------------------------------------
    def make_move(self, row, col):
        """Place the current side's piece. Returns True if the move was accepted."""
        if not self._is_valid_move(row, col):
            return False
        color = self.current_color
        self.board.place_piece(row, col, color)
        self.moves.append((row, col, color))
        self._undo_available = True
        if self._check_win(row, col):
            self.finished = True
            self.winner = self.player_of_color(color)
            self.result_type = "win"
        elif len(self.moves) == BOARD_SIZE * BOARD_SIZE:
            self.finished = True
            self.result_type = "draw"
        else:
            self.current_color = self._opposite(color)
        return True

    def undo_last(self):
        """Undo only the last move. Returns True on success."""
        if self.finished or not self.moves or not self._undo_available:
            return False
        row, col, color = self.moves.pop()
        self.board.place_piece(row, col, None)
        self.current_color = color
        self._undo_available = False
        return True

    def forfeit(self, color=None):
        """The side `color` (default: side to move) gives up."""
        if self.finished:
            return
        color = self.current_color if color is None else color
        self.finished = True
        self.winner = self.player_of_color(self._opposite(color))
        self.result_type = "forfeit"

    def replay(self, move_sequence):
        """Rebuild the board from a stored move sequence."""
        self._reset_board()
        for token in (move_sequence or "").split(";"):
            if not token.strip():
                continue
            pos = self._parse_position(token)
            if pos is None or not self.make_move(*pos):
                raise ValueError(f"invalid move in history: {token}")

    def restore(self, game_id, move_sequence):
        """Attach to an existing (unfinished) game record and replay its moves."""
        self.game_id = game_id
        self.replay(move_sequence)
        self._log("恢复对局", f"已恢复 {len(self.moves)} 手")

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def _persist(self, force=False):
        if self.game_id is None:
            return
        if force or len(self.moves) % SAVE_INTERVAL == 0:
            self.db_manager.update_progress(self.game_id, len(self.moves), self.to_sequence())

    def _finish_record(self):
        if self.game_id is None:
            return
        winner_id = self.winner.player_id if self.winner else None
        self.db_manager.finish_game(
            self.game_id, winner_id, int(time.time()), len(self.moves),
            self.to_sequence(), result_type=self.result_type,
        )
        self._log("对局结束", self.result_type or "")

    # ------------------------------------------------------------------
    # Interactive loop
    # ------------------------------------------------------------------
    def _show_status(self, style):
        print()
        print(self.board.render(style))
        player = self.current_player()
        symbol = PIECE_SYMBOLS[self.current_color]
        print(f"第 {len(self.moves) + 1} 手 - 轮到 {player.name} ({symbol})")

    def run(self):
        """Run the interactive game. Returns the winner Player, None if draw,
        or None with self.suspended=True if the game was saved and paused."""
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id,
                self.start_time,
            )
            self._log("开始对局", f"{self.player1.name}(●) vs {self.player2.name}(○)")
        style = self.config_manager.get_board_style()
        print("输入坐标落子(如 H8)；命令: 悔棋 / 认输 / 保存退出")
        try:
            while not self.finished:
                self._show_status(style)
                text = input("请输入落子坐标或命令: ").strip()
                cmd = text.lower()
                if cmd in ("悔棋", "undo", "u"):
                    if self.undo_last():
                        self._log("悔棋", "撤销上一手")
                        self._persist(force=True)
                        print("已悔棋。")
                    else:
                        print("当前无法悔棋（只能撤销上一手）。")
                    continue
                if cmd in ("认输", "forfeit"):
                    self.forfeit()
                    self._log("认输", self.current_player().name)
                    break
                if cmd in ("保存退出", "保存", "save", "q", "quit"):
                    self._persist(force=True)
                    self._log("保存退出", f"{len(self.moves)} 手")
                    self.suspended = True
                    print("对局已保存，可通过'继续对局'恢复。")
                    return None
                pos = self._parse_position(text)
                if pos is None:
                    print("坐标格式错误，请输入类似 H8 的坐标（列 A-O，行 1-15）。")
                    continue
                if not self._is_valid_move(*pos):
                    print("该位置无效（超出棋盘或已有棋子）。")
                    continue
                self.make_move(*pos)
                self._log("落子", format_gomoku_position(*pos))
                self._persist()
                if not self.finished:
                    warning = self._threat_warning(*pos)
                    if warning:
                        print(f"[提示] {warning}")
        except (EOFError, KeyboardInterrupt):
            print("\n输入中断，对局已自动保存。")
            self._persist(force=True)
            self.suspended = True
            return None

        self._finish_record()
        if self.winner:
            print(f"对局结束！恭喜 {self.winner.name} 获胜！")
        else:
            print("对局结束，平局。")
        print(self.board.render(style))
        return self.winner
