"""Gomoku (five-in-a-row) battle module."""

import time

from data.battle_cache import BattleCache
from utils.config import DEFAULT_BOARD_STYLE

BOARD_SIZE = 15
WIN_LENGTH = 5
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
EMPTY_SYMBOL = "+"
BLACK = "B"
WHITE = "W"
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○"}
COLOR_NAMES = {BLACK: "黑方", WHITE: "白方"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
DIRECTION_NAMES = {(0, 1): "横向", (1, 0): "纵向", (1, 1): "主对角线", (1, -1): "副对角线"}
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.columns

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place ``piece`` ('B', 'W') at 0-based (row, col); None clears the cell."""
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of board: ({row}, {col})")
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style=DEFAULT_BOARD_STYLE):
        sep = STYLE_SEPARATORS.get(style, STYLE_SEPARATORS[DEFAULT_BOARD_STYLE])
        lines = ["   " + "".join(letter + sep for letter in COLUMN_LETTERS[: self.columns])]
        lines[0] = lines[0].rstrip()
        for r in range(self.rows):
            cells = []
            for c in range(self.columns):
                piece = self.grid[r][c]
                cells.append(EMPTY_SYMBOL if piece is None else PIECE_SYMBOLS[piece])
            lines.append((f"{r + 1:>2} " + "".join(cell + sep for cell in cells)).rstrip())
            if style == "expanded":
                lines.append("")
        return "\n".join(lines)


class GomokuGame:
    """Two-player Gomoku. Player1 plays black, player2 plays white."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard(BOARD_SIZE)
        self.moves = []              # list of (row, col, color)
        self.operation_log = []      # list of (timestamp, operation, details)
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.cache = None
        self.finished = False
        self.winner = None
        self.forfeited = False
        self.winning_line_length = 0
        self.undo_available = False
        self.warnings = []
        self.suspended = False
        self._closed = False

    # ------------------------------------------------------------------
    # Basic state
    # ------------------------------------------------------------------
    def _style(self):
        if self.config_manager is None:
            return DEFAULT_BOARD_STYLE
        return self.config_manager.get_board_style()

    def _persisting(self):
        return self.db_manager is not None and self.game_id is not None and self.cache is not None

    def current_color(self):
        return BLACK if len(self.moves) % 2 == 0 else WHITE

    def current_player(self):
        return self.player1 if self.current_color() == BLACK else self.player2

    def move_notations(self):
        return [self._format_position(row, col) for row, col, _ in self.moves]

    @staticmethod
    def _format_position(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _log(self, operation, details):
        timestamp = time.time()
        self.operation_log.append((timestamp, operation, details))
        if self._persisting():
            self.db_manager.add_operation_log(self.game_id, operation, details)

    # ------------------------------------------------------------------
    # Coordinate handling
    # ------------------------------------------------------------------
    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into 0-based (row, col), or None."""
        if not isinstance(text, str):
            return None
        cleaned = text.strip().upper()
        if len(cleaned) < 2 or len(cleaned) > 3:
            return None
        column_char = cleaned[0]
        if column_char not in COLUMN_LETTERS:
            return None
        number_part = cleaned[1:]
        if not number_part.isdigit():
            return None
        number = int(number_part)
        if not 1 <= number <= BOARD_SIZE:
            return None
        return number - 1, COLUMN_LETTERS.index(column_char)

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get(row, col) is None

    # ------------------------------------------------------------------
    # Victory determination (DFS based)
    # ------------------------------------------------------------------
    def _dfs_count(self, row, col, dr, dc, color):
        """Count consecutive ``color`` stones from (row, col) in one direction."""
        next_row, next_col = row + dr, col + dc
        if not self.board.in_bounds(next_row, next_col):
            return 0
        if self.board.get(next_row, next_col) != color:
            return 0
        return 1 + self._dfs_count(next_row, next_col, dr, dc, color)

    def _line_info(self, row, col, dr, dc, color):
        """Return (line length through the stone, number of open ends)."""
        forward = self._dfs_count(row, col, dr, dc, color)
        backward = self._dfs_count(row, col, -dr, -dc, color)
        opens = 0
        for step in (forward + 1, -(backward + 1)):
            r, c = row + step * dr, col + step * dc
            if self.board.in_bounds(r, c) and self.board.get(r, c) is None:
                opens += 1
        return 1 + forward + backward, opens

    def _check_win(self, row, col):
        color = self.board.get(row, col)
        if color is None:
            return False
        for dr, dc in DIRECTIONS:
            length, _ = self._line_info(row, col, dr, dc, color)
            if length >= WIN_LENGTH:
                self.winning_line_length = max(self.winning_line_length, length)
                return True
        return False

    def _check_threats(self, row, col):
        """Pre-check warnings: open four (one move from five) and open three."""
        color = self.board.get(row, col)
        messages = []
        if color is None:
            return messages
        for dr, dc in DIRECTIONS:
            length, opens = self._line_info(row, col, dr, dc, color)
            name = DIRECTION_NAMES[(dr, dc)]
            if length == WIN_LENGTH - 1 and opens >= 1:
                messages.append(f"【{COLOR_NAMES[color]}】{name}形成四连，可能一手成五，请注意防守！")
            elif length == 3 and opens == 2:
                messages.append(f"【{COLOR_NAMES[color]}】{name}形成活三，再下两手可能形成活四")
        return messages

    # ------------------------------------------------------------------
    # Moves
    # ------------------------------------------------------------------
    def _apply_move(self, row, col):
        """Change in-memory state only (no database access)."""
        if not self._is_valid_move(row, col):
            return False
        color = self.current_color()
        mover = self.current_player()
        self.board.place_piece(row, col, color)
        self.moves.append((row, col, color))
        self.undo_available = True
        self.warnings = []
        if self._check_win(row, col):
            self.finished = True
            self.winner = mover
            self.end_time = time.time()
            return True
        if self.board.is_full():
            self.finished = True
            self.winner = None
            self.end_time = time.time()
            return True
        self.warnings = self._check_threats(row, col)
        return True

    def make_move(self, row, col):
        if not self._apply_move(row, col):
            return False
        if self._persisting():
            self.cache.add_move(self.move_notations())
        if self.finished:
            self._record_end()
        return True

    def undo(self):
        """Undo only the last move, and only once until a new move is made."""
        if self.finished or not self.moves or not self.undo_available:
            return False
        row, col, _ = self.moves.pop()
        self.board.place_piece(row, col, None)
        self.undo_available = False
        self.warnings = []
        self._log("undo", f"撤销 {self._format_position(row, col)}")
        if self._persisting():
            self.cache.flush(self.move_notations())
        return True

    def forfeit(self):
        if self.finished:
            return False
        loser = self.current_player()
        self.winner = self.player2 if loser is self.player1 else self.player1
        self.forfeited = True
        self.finished = True
        self.end_time = time.time()
        self._log("forfeit", f"{loser.name} 认输")
        self._record_end()
        return True

    def replay(self, notations):
        """Re-apply stored moves (used when resuming an unfinished battle)."""
        for text in notations:
            position = self._parse_position(text)
            if position is None or not self._apply_move(*position):
                raise ValueError(f"非法走法记录: {text}")
        return len(self.moves)

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def attach_record(self, game_id, start_time=None):
        self.game_id = game_id
        self.start_time = start_time or time.time()
        if self.db_manager is not None:
            self.cache = BattleCache(self.db_manager, game_id)

    def create_record(self):
        if self.db_manager is None or self.game_id is not None:
            return
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            "gomoku", self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.cache = BattleCache(self.db_manager, self.game_id)
        self._log("start", f"{self.player1.name}(黑) vs {self.player2.name}(白)")

    def _record_end(self):
        if self._closed or not self._persisting():
            return
        notations = self.move_notations()
        if self.end_time is None:
            self.end_time = time.time()
        self.cache.flush(notations)
        winner_id = self.winner.player_id if self.winner else None
        self.db_manager.finish_game(self.game_id, winner_id, self.end_time, len(notations), notations)
        self._closed = True

    def suspend(self):
        """Save the current state so the battle can be continued later."""
        self.suspended = True
        if self._persisting() and not self.finished:
            self._log("suspend", f"第 {len(self.moves)} 手后保存退出")
            self.cache.flush(self.move_notations())

    # ------------------------------------------------------------------
    # Interaction
    # ------------------------------------------------------------------
    @staticmethod
    def _print_help():
        print("命令: 坐标(如 H8) | undo 悔棋(仅上一手) | forfeit 认输 | quit 保存并返回 | help 帮助")

    def _print_result(self):
        if self.winner is not None:
            color = BLACK if self.winner is self.player1 else WHITE
            suffix = "（对方认输）" if self.forfeited else "！"
            print(f"对局结束：{self.winner.name}（{COLOR_NAMES[color]}）获胜{suffix}")
        else:
            print("对局结束：和棋（棋盘已满）")

    def run(self):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.create_record()
        if self.finished:
            self._record_end()
            self._print_result()
            return "finished"
        print("\n===== 五子棋对局 =====")
        self._print_help()
        while not self.finished:
            print()
            print(self.board.render(self._style()))
            player = self.current_player()
            color = self.current_color()
            print(f"第 {len(self.moves) + 1} 手 | 轮到 {player.name}（{COLOR_NAMES[color]} {PIECE_SYMBOLS[color]}）")
            try:
                raw = input("请输入落子坐标或命令: ")
            except (EOFError, KeyboardInterrupt):
                print()
                self.suspend()
                return "suspended"
            command = raw.strip().lower()
            if not command:
                continue
            if command == "help":
                self._print_help()
                continue
            if command in ("quit", "exit", "save"):
                self.suspend()
                print("对局已保存，返回主菜单。")
                return "suspended"
            if command == "undo":
                if self.undo():
                    print("已撤销上一手。")
                else:
                    print("无法悔棋：只能撤销上一手，且必须是紧接着的一手。")
                continue
            if command in ("forfeit", "resign"):
                self.forfeit()
                continue
            position = self._parse_position(raw)
            if position is None:
                print("坐标格式错误，请使用列字母加行号，例如 H8。")
                continue
            row, col = position
            if not self.board.in_bounds(row, col):
                print("坐标越界，请重新输入。")
                continue
            if self.board.get(row, col) is not None:
                print("该位置已有棋子，请重新选择。")
                continue
            if not self.make_move(row, col):
                print("落子失败，请重新输入。")
                continue
            for warning in self.warnings:
                print(warning)
        print(self.board.render(self._style()))
        self._print_result()
        return "finished"
