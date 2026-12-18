"""Gomoku (five-in-a-row) rule engine and battle loop."""
import time

from data.cache import BattleCache

BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
PIECE_SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
MAX_SCAN_DEPTH = 5
CELL_WIDTH = {"compact": 2, "standard": 3, "expanded": 4}


def parse_coordinate(text):
    """Parse a coordinate such as 'A10' into a 0-based (row, col) tuple, or None."""
    if not isinstance(text, str):
        return None
    text = text.strip().upper()
    if len(text) < 2 or len(text) > 3:
        return None
    col_char = text[0]
    if col_char not in COLUMN_LETTERS:
        return None
    number = text[1:]
    if not number.isdigit():
        return None
    row_number = int(number)
    if not 1 <= row_number <= BOARD_SIZE:
        return None
    return (row_number - 1, COLUMN_LETTERS.index(col_char))


def format_coordinate(row, col):
    return f"{COLUMN_LETTERS[col]}{row + 1}"


class GomokuBoard:
    def __init__(self, style="standard"):
        self.size = BOARD_SIZE
        self.style = style
        self.grid = [[None] * BOARD_SIZE for _ in range(BOARD_SIZE)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def render(self):
        width = CELL_WIDTH.get(self.style, 3)
        lines = ["    " + "".join(c.center(width) for c in COLUMN_LETTERS)]
        for r in range(self.size):
            cells = "".join(PIECE_SYMBOLS[self.grid[r][c]].center(width) for c in range(self.size))
            lines.append(f"{r + 1:>3} {cells}")
        return "\n".join(lines)


class GomokuGame:
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        style = config_manager.board_display_style if config_manager else "standard"
        self.board = GomokuBoard(style)
        self.moves = []
        self.current_color = BLACK
        self.last_move = None
        self.winner_color = None
        self.is_draw = False
        self.winner = None
        self.game_id = None
        self.cache = None
        self.status = "in_progress"

    # ---------------- helpers ----------------
    def _player_of(self, color):
        return self.player1 if color == BLACK else self.player2

    def move_sequence(self):
        return ",".join(m["coord"] for m in self.moves)

    def _log(self, operation, details):
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.log_operation(self.game_id, operation, time.time(), details)

    # ---------------- rules ----------------
    def _parse_position(self, text):
        return parse_coordinate(text)

    def _is_valid_move(self, row, col, allow_replace=False):
        """A move is invalid if out of bounds, after the game ended, or on an occupied cell.

        With allow_replace=True (used for in-game play), a cell holding an opponent's
        piece may be placed over (replacement); a cell holding one's own piece is rejected.
        """
        if self.winner_color is not None or self.is_draw:
            return False
        if not self.board.in_bounds(row, col):
            return False
        occupant = self.board.grid[row][col]
        if occupant is None:
            return True
        if allow_replace and occupant != self.current_color:
            return True
        return False

    def _arm(self, row, col, dr, dc, color, depth=0):
        """DFS: count consecutive same-colored stones from (row, col) in one direction."""
        nr, nc = row + dr, col + dc
        if depth >= MAX_SCAN_DEPTH or not self.board.in_bounds(nr, nc):
            return 0
        if self.board.grid[nr][nc] != color:
            return 0
        return 1 + self._arm(nr, nc, dr, dc, color, depth + 1)

    def _line_segments(self, row, col):
        """Return [(length, open_ends)] for the four line directions through (row, col)."""
        color = self.board.grid[row][col]
        segments = []
        if color is None:
            return segments
        for dr, dc in DIRECTIONS:
            fwd = self._arm(row, col, dr, dc, color)
            bwd = self._arm(row, col, -dr, -dc, color)
            length = 1 + fwd + bwd
            open_ends = 0
            for step in (fwd + 1, -(bwd + 1)):
                r, c = row + step * dr, col + step * dc
                if self.board.in_bounds(r, c) and self.board.grid[r][c] is None:
                    open_ends += 1
            segments.append((length, open_ends))
        return segments

    def _check_win(self, row, col):
        return any(length >= WIN_LENGTH for length, _ in self._line_segments(row, col))

    def _check_four_warning(self, row, col):
        """Advanced warning: an open four that threatens to become five next move."""
        return any(length == 4 and open_ends > 0 for length, open_ends in self._line_segments(row, col))

    def _apply_move(self, row, col):
        color = self.current_color
        previous = self.board.grid[row][col]
        self.board.place_piece(row, col, color)
        move = {"row": row, "col": col, "color": color, "prev": previous,
                "coord": format_coordinate(row, col)}
        self.moves.append(move)
        self.last_move = move
        if self._check_win(row, col):
            self.winner_color = color
        else:
            self.current_color = WHITE if color == BLACK else BLACK
        return move

    def _undo(self):
        if self.last_move is None:
            return False
        move = self.last_move
        self.board.place_piece(move["row"], move["col"], move["prev"])
        self.moves.pop()
        self.current_color = move["color"]
        self.last_move = None
        return True

    def _replay(self, coordinates):
        for text in coordinates:
            pos = parse_coordinate(text)
            if pos is None or not self._is_valid_move(*pos, allow_replace=True):
                raise ValueError(f"无法恢复的落子记录: {text}")
            self._apply_move(*pos)

    # ---------------- battle loop ----------------
    def run(self, game_id=None, resume_moves=None):
        """Run the battle. Returns the winner Player, or None for a draw or suspended game."""
        if game_id is None:
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, time.time())
            self._log("start", f"新对局开始: {self.player1.name} vs {self.player2.name}")
        else:
            self.game_id = game_id
            self._log("resume", "恢复对局")
        if resume_moves:
            try:
                self._replay(resume_moves)
            except ValueError as exc:
                print(str(exc))
                self.status = "suspended"
                return None
        self.cache = BattleCache(self.db_manager, self.game_id, flush_interval=5,
                                 next_move_number=len(self.moves) + 1)
        print("\n===== 五子棋对战 =====")
        print(f"黑子(●): {self.player1.name}    白子(○): {self.player2.name}")
        try:
            outcome = self._game_loop()
        except (KeyboardInterrupt, EOFError):
            outcome = "suspended"
        self.cache.flush()
        if outcome == "suspended":
            self.status = "suspended"
            self._log("suspend", f"对局保存于第 {len(self.moves)} 手")
            return None
        if self.winner_color is not None:
            self.winner = self._player_of(self.winner_color)
            self.status = "finished"
            winner_id = self.winner.player_id
        else:
            self.status = "draw"
            winner_id = None
        self.db_manager.finish_game(self.game_id, winner_id, time.time(),
                                    len(self.moves), self.move_sequence())
        return self.winner

    def _print_state(self):
        print()
        print(self.board.render())
        mover = self._player_of(self.current_color)
        symbol = PIECE_SYMBOLS[self.current_color]
        print(f"第 {len(self.moves) + 1} 手 | 当前执子: {mover.name} ({symbol})")

    def _game_loop(self):
        while True:
            if self.winner_color is not None:
                return "finished"
            if len(self.moves) >= BOARD_SIZE * BOARD_SIZE:
                self.is_draw = True
                print("棋盘已满，对局和棋。")
                return "finished"
            self._print_state()
            text = input("请输入落子坐标(如 A10)，指令: u=悔棋 f=认输 x=保存退出: ").strip()
            command = text.lower()
            if command == "x":
                return "suspended"
            if command == "u":
                self._handle_undo()
                continue
            if command == "f":
                self._handle_forfeit()
                continue
            pos = self._parse_position(text)
            if pos is None:
                print("坐标格式错误，请输入列字母加行号，例如 H8。")
                continue
            if not self._is_valid_move(*pos, allow_replace=True):
                print("该位置无法落子（超出棋盘或已是己方棋子）。")
                continue
            move = self._apply_move(*pos)
            self.cache.add_move(len(self.moves), move["coord"], time.time())
            if self.winner_color is not None:
                print(f"五连珠！{self._player_of(self.winner_color).name} 获胜！")
            elif self._check_four_warning(move["row"], move["col"]):
                mover = self._player_of(move["color"])
                print(f"警告：{mover.name} 形成活四，对手需立即防守！")

    def _handle_undo(self):
        if self.last_move is None:
            print("只能悔棋上一步，当前无可悔棋步。")
            return
        number = len(self.moves)
        if self._undo():
            self.cache.remove_last(number)
            self._log("undo", f"悔棋第 {number} 手")
            print("已悔棋。")

    def _handle_forfeit(self):
        forfeiting = self.current_color
        self.winner_color = WHITE if forfeiting == BLACK else BLACK
        self._log("forfeit", f"{self._player_of(forfeiting).name} 认输")
        print(f"{self._player_of(forfeiting).name} 认输。")
