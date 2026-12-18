"""Gomoku (five-in-a-row) battle module."""

import re
import time

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
EMPTY_SYMBOL = "+"
STONE_SYMBOLS = {BLACK: "●", WHITE: "○"}
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
THREAT_LENGTH = 4
SAVE_INTERVAL = 5
POSITION_PATTERN = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")
UNDO_COMMANDS = ("悔棋", "undo")
FORFEIT_COMMANDS = ("认输", "forfeit", "resign")
SAVE_COMMANDS = ("存档", "存档退出", "save", "exit")
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}


def other_color(color):
    return WHITE if color == BLACK else BLACK


class GomokuBoard:
    """15x15 board. grid[row][col] holds BLACK, WHITE or None."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place piece (None clears the cell). Returns the previous content."""
        if not self.in_bounds(row, col):
            raise ValueError("position out of bounds")
        previous = self.grid[row][col]
        self.grid[row][col] = piece
        return previous

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        gap = style == "expanded"
        lines = ["    " + sep.join(COLUMN_LETTERS[:self.size])]
        for r in range(self.size):
            cells = []
            for c in range(self.size):
                piece = self.grid[r][c]
                cells.append(STONE_SYMBOLS[piece] if piece else EMPTY_SYMBOL)
            lines.append(f"{r + 1:>3} " + sep.join(cells))
            if gap and r != self.size - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame:
    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1          # black stones, moves first
        self.player2 = player2          # white stones
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard(BOARD_SIZE)
        self.current_color = BLACK
        self.moves = []                 # list of (row, col, color, text)
        self.operation_log = []
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.result_reason = ""
        self._last_move = None          # (row, col, previous_piece, color)

    # ------------------------------------------------------------ utilities
    def _log(self, message):
        self.operation_log.append(f"{time.strftime('%H:%M:%S')} {message}")

    def _player_for_color(self, color):
        return self.player1 if color == BLACK else self.player2

    def current_player(self):
        return self._player_for_color(self.current_color)

    def move_sequence(self):
        return ";".join(m[3] for m in self.moves)

    @staticmethod
    def _coord_text(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not self.board.in_bounds(row, col):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        """A move is valid only on an in-bounds, empty, non-repeated position."""
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) is None

    def _is_valid_replacement(self, row, col):
        """An occupied position may be overwritten only by replacing an opponent's stone."""
        if not self.board.in_bounds(row, col):
            return False
        piece = self.board.get_piece(row, col)
        return piece is not None and piece != self.current_color

    def _line_length(self, row, col, dr, dc):
        """Size of the same-colour run through (row, col) along one direction, via DFS."""
        color = self.board.get_piece(row, col)
        if color is None:
            return 0
        visited = {(row, col)}
        stack = [(row, col)]
        while stack:
            r, c = stack.pop()
            for sign in (1, -1):
                nr, nc = r + sign * dr, c + sign * dc
                if (self.board.in_bounds(nr, nc) and (nr, nc) not in visited
                        and self.board.get_piece(nr, nc) == color):
                    visited.add((nr, nc))
                    stack.append((nr, nc))
        return len(visited)

    def _max_line_length(self, row, col):
        return max(self._line_length(row, col, dr, dc) for dr, dc in DIRECTIONS)

    def _check_win(self, row, col):
        return self._max_line_length(row, col) >= WIN_LENGTH

    def _check_threat(self, row, col):
        """True when a four-in-a-row (one move from five) has been formed."""
        length = self._max_line_length(row, col)
        return THREAT_LENGTH <= length < WIN_LENGTH

    # ------------------------------------------------------------- actions
    def place_stone(self, row, col):
        color = self.current_color
        previous = self.board.place_piece(row, col, color)
        self.moves.append((row, col, color, self._coord_text(row, col)))
        self._last_move = (row, col, previous, color)
        self.current_color = other_color(color)
        self._log(f"{'黑' if color == BLACK else '白'}方落子 {self._coord_text(row, col)}")
        return previous

    def undo_last_move(self):
        if self._last_move is None or not self.moves:
            return False
        row, col, previous, color = self._last_move
        self.board.place_piece(row, col, previous)
        self.moves.pop()
        self.current_color = color
        self._last_move = None
        self._log("悔棋（撤销最后一步）")
        return True

    def forfeit(self):
        self._finish(other_color(self.current_color), "认输")

    def replay(self, move_texts):
        """Rebuild the board from stored move texts without writing to the database."""
        self.board = GomokuBoard(BOARD_SIZE)
        self.current_color = BLACK
        self.moves = []
        self._last_move = None
        for text in move_texts:
            pos = self._parse_position(text)
            if pos is None or not (self._is_valid_move(*pos) or self._is_valid_replacement(*pos)):
                raise ValueError(f"invalid move in record: {text}")
            self.place_stone(*pos)
        self._last_move = None
        self._log("对局恢复")

    def _ensure_record(self):
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db_manager.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, self.start_time)
        self.flush()

    def flush(self):
        if self.game_id is not None:
            self.db_manager.update_game_progress(
                self.game_id, len(self.moves), self.move_sequence())

    def suspend(self):
        self.flush()
        self._log("对局暂存退出")

    def _finish(self, winner_color, reason):
        self.finished = True
        self.winner = self._player_for_color(winner_color) if winner_color else None
        self.result_reason = reason
        self._log(f"对局结束: {reason}")
        if self.game_id is None:
            self._ensure_record()
        self.db_manager.finish_game(
            self.game_id,
            self.winner.player_id if self.winner else None,
            int(time.time()),
            len(self.moves),
            self.move_sequence(),
            reason)

    def result_summary(self):
        if not self.finished:
            return "对局未结束"
        if self.winner is None:
            return f"平局（{self.result_reason}）"
        return f"{self.winner.name} 获胜（{self.result_reason}）"

    # ----------------------------------------------------------------- loop
    def _show_board(self):
        style = self.config_manager.get_board_style()
        print()
        print(self.board.render(style))
        print(f"步数: {len(self.moves)}")

    def run(self):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        self._ensure_record()
        try:
            while not self.finished:
                self._show_board()
                mover = self.current_player()
                print(f"轮到 {mover.name} 落子 ({STONE_SYMBOLS[self.current_color]})")
                raw = input("请输入坐标(如 H8)，或 悔棋 / 认输 / 存档: ").strip()
                command = raw.lower()
                if command in UNDO_COMMANDS:
                    if self.undo_last_move():
                        print("已悔棋。")
                    else:
                        print("当前无法悔棋（仅可撤销最后一步）。")
                    continue
                if command in FORFEIT_COMMANDS:
                    self.forfeit()
                    break
                if command in SAVE_COMMANDS:
                    self.suspend()
                    return "suspended"
                pos = self._parse_position(raw)
                if pos is None:
                    print("坐标格式错误，请输入如 H8 的坐标（列A-O，行1-15）。")
                    continue
                row, col = pos
                replacing = False
                if self._is_valid_move(row, col):
                    pass
                elif self._is_valid_replacement(row, col):
                    replacing = True
                else:
                    print("该位置不可落子（越界或与当前执子相同的重复落子）。")
                    continue
                mover_color = self.current_color
                self.place_stone(row, col)
                if replacing:
                    print("已替换对方棋子。")
                if self._check_win(row, col):
                    self._finish(mover_color, "五连获胜")
                    break
                if self._check_threat(row, col):
                    print("警告：已形成四连，对方需立即防守！")
                if self.board.is_full():
                    self._finish(None, "棋盘已满")
                    break
                if len(self.moves) % SAVE_INTERVAL == 0:
                    self.flush()
        except (KeyboardInterrupt, EOFError):
            self.suspend()
            return "suspended"
        return "finished"
