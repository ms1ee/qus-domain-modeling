"""Gomoku (five-in-a-row) battle module on a 15x15 board."""

import re
import time

BLACK = "B"
WHITE = "W"
SYMBOLS = {BLACK: "●", WHITE: "○", None: "+"}
BOARD_SIZE = 15
WIN_LENGTH = 5
MAX_MOVES = BOARD_SIZE * BOARD_SIZE
CHECKPOINT_INTERVAL = 5
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
_POSITION_PATTERN = re.compile(r"^\s*([A-Oa-o])\s*(\d{1,2})\s*$")


def normalize_piece(piece):
    """Normalize piece input to BLACK ('B'), WHITE ('W') or None (empty)."""
    if piece is None:
        return None
    if isinstance(piece, int) and not isinstance(piece, bool):
        mapping = {1: BLACK, 2: WHITE}
        if piece in mapping:
            return mapping[piece]
    elif isinstance(piece, str):
        token = piece.strip().upper()
        if token in ("B", "●"):
            return BLACK
        if token in ("W", "○"):
            return WHITE
    raise ValueError(f"invalid gomoku piece: {piece!r}")


class GomokuBoard:
    """15x15 grid; grid[row][col] is BLACK, WHITE or None. Row 0 is the top row."""

    SIZE = BOARD_SIZE

    def __init__(self):
        self.size = BOARD_SIZE
        self.grid = [[None] * BOARD_SIZE for _ in range(BOARD_SIZE)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of board: ({row}, {col})")
        self.grid[row][col] = normalize_piece(piece)

    def is_full(self):
        return all(self.grid[r][c] is not None for r in range(self.size) for c in range(self.size))

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        lines = ["   " + "".join(chr(ord("A") + c) + sep for c in range(self.size))]
        for r in range(self.size):
            cells = "".join(SYMBOLS[self.grid[r][c]] + sep for c in range(self.size))
            lines.append(f"{r + 1:>2} " + cells)
        return "\n".join(lines)


class GomokuGame:
    """A two-player Gomoku match. Player1 plays black and moves first."""

    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard()
        self.history = []
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.operation_log = []
        self._can_undo = False

    # ------------------------------------------------------------------ state helpers
    @property
    def total_moves(self):
        return len(self.history)

    def current_color(self):
        return BLACK if len(self.history) % 2 == 0 else WHITE

    @staticmethod
    def opponent_color(color):
        return WHITE if color == BLACK else BLACK

    def player_for_color(self, color):
        return self.player1 if color == BLACK else self.player2

    def current_player(self):
        return self.player_for_color(self.current_color())

    @staticmethod
    def position_label(row, col):
        return f"{chr(ord('A') + col)}{row + 1}"

    def move_sequence_text(self):
        return ",".join(self.position_label(h["row"], h["col"]) for h in self.history)

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into a 0-based (row, col); None if malformed."""
        if not isinstance(text, str):
            return None
        match = _POSITION_PATTERN.match(text)
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        """Bounds check and repeat check. Placing over an opponent piece is a legal replacement."""
        if self.finished:
            return False
        if not self.board.in_bounds(row, col):
            return False
        existing = self.board.get(row, col)
        if existing is not None and existing == self.current_color():
            return False
        return True

    def _dfs_count(self, row, col, dr, dc, color, depth):
        """Depth-first walk counting consecutive same-colour stones in one direction."""
        if depth > WIN_LENGTH:
            return 0
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.get(nr, nc) != color:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, color, depth + 1)

    def _line_length(self, row, col):
        """Longest consecutive line through (row, col) over the four directions."""
        color = self.board.get(row, col)
        if color is None:
            return 0
        best = 0
        for dr, dc in DIRECTIONS:
            length = 1 + self._dfs_count(row, col, dr, dc, color, 1) \
                + self._dfs_count(row, col, -dr, -dc, color, 1)
            best = max(best, length)
        return best

    def _check_win(self, row, col):
        """True when the piece at (row, col) completes five (or more) in a row."""
        return self._line_length(row, col) >= WIN_LENGTH

    def _immediate_threats(self, color):
        """Empty cells where `color` would immediately make five (advanced warning)."""
        threats = []
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                if self.board.get(r, c) is not None:
                    continue
                self.board.place_piece(r, c, color)
                if self._check_win(r, c):
                    threats.append(self.position_label(r, c))
                self.board.place_piece(r, c, None)
        return threats

    # ------------------------------------------------------------------ move handling
    def start(self):
        if self.game_id is None:
            self.start_time = time.time()
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
            )
        return self.game_id

    def _apply_move(self, row, col):
        color = self.current_color()
        previous = self.board.get(row, col)
        self.board.place_piece(row, col, color)
        self.history.append({"row": row, "col": col, "color": color, "previous": previous})
        return color

    def make_move(self, row, col):
        """Place the current player's piece. Returns (success, message)."""
        if self.finished:
            return False, "对局已经结束。"
        if not self._is_valid_move(row, col):
            if not self.board.in_bounds(row, col):
                return False, "坐标超出棋盘范围（列 A-O，行 1-15）。"
            return False, "该位置已有己方棋子，不能重复落子。"
        self.start()
        mover = self.current_player()
        color = self._apply_move(row, col)
        self._can_undo = True
        label = self.position_label(row, col)
        self.operation_log.append(f"第{len(self.history)}手 {mover.name} 落子 {label}")
        message = f"{mover.name}({SYMBOLS[color]}) 落子 {label}。"

        if self._check_win(row, col):
            self._finish(mover)
            return True, message + f" 五连成立，{mover.name} 获胜！"

        if self._line_length(row, col) == 4:
            opponent = self.opponent_color(color)
            threats = self._immediate_threats(opponent)
            message += " 警告：形成冲四！"
            if threats:
                message += f" 对方可在 {', '.join(threats)} 一手成五，请立即防守。"

        if len(self.history) >= MAX_MOVES or self.board.is_full():
            self._finish(None)
            return True, message + " 棋盘已满，和棋。"

        self._checkpoint()
        return True, message

    def undo(self):
        """Undo only the most recent move. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self._can_undo or not self.history:
            return False, "只能撤销上一手棋。"
        entry = self.history.pop()
        self.board.place_piece(entry["row"], entry["col"], entry["previous"])
        self._can_undo = False
        label = self.position_label(entry["row"], entry["col"])
        self.operation_log.append(f"悔棋：撤销 {label}")
        self._checkpoint(force=True)
        return True, f"已撤销上一手 {label}。"

    def forfeit(self, player=None):
        """Forfeit the match (default: current player). The opponent wins."""
        if self.finished:
            return None
        loser = player or self.current_player()
        winner = self.player2 if loser.player_id == self.player1.player_id else self.player1
        self.operation_log.append(f"{loser.name} 认输")
        self._finish(winner)
        return winner

    def _finish(self, winner):
        self.finished = True
        self.winner = winner
        self.start()
        self.db_manager.finish_game(
            self.game_id,
            winner.player_id if winner is not None else None,
            time.time(),
            len(self.history),
            self.move_sequence_text(),
        )

    def _checkpoint(self, force=False):
        """Cache progress to the database every five moves (or immediately when forced)."""
        if self.game_id is None:
            return
        if force or (self.history and len(self.history) % CHECKPOINT_INTERVAL == 0):
            self.db_manager.update_game_progress(
                self.game_id, len(self.history), self.move_sequence_text()
            )

    def restore(self, game_id, sequence_text, start_time=None):
        """Recover an unfinished game by replaying its stored move sequence. Returns moves restored."""
        self.game_id = game_id
        self.start_time = start_time if start_time is not None else time.time()
        restored = 0
        for token in [t for t in (sequence_text or "").split(",") if t.strip()]:
            position = self._parse_position(token)
            if position is None or not self._is_valid_move(*position):
                break
            row, col = position
            color = self._apply_move(row, col)
            restored += 1
            if self._check_win(row, col):
                self._finish(self.player_for_color(color))
                break
        self._can_undo = False
        return restored

    # ------------------------------------------------------------------ interaction
    def show(self):
        print(self.board.render(self._style()))
        last = self.history[-1] if self.history else None
        last_text = f"上一手: {self.position_label(last['row'], last['col'])}" if last else "上一手: 无"
        color = self.current_color()
        print(f"第 {len(self.history) + 1} 手 | 当前: {self.current_player().name}({SYMBOLS[color]}) | {last_text}")

    def run(self):
        """Interactive loop. Returns the winner Player (None for draw or a suspended game)."""
        self.start()
        print("五子棋对局开始。指令: 坐标(如 H8) | undo 悔棋 | forfeit 认输 | save 保存退出")
        while not self.finished:
            self.show()
            try:
                text = input(f"{self.current_player().name} 落子> ").strip()
            except EOFError:
                text = "save"
            if not text:
                continue
            command = text.lower()
            if command in ("save", "quit", "exit"):
                self._checkpoint(force=True)
                print("对局已保存，可通过【继续对局】恢复。")
                return None
            if command == "undo":
                print(self.undo()[1])
                continue
            if command == "forfeit":
                self.forfeit()
                print("已认输。")
                break
            position = self._parse_position(text)
            if position is None:
                print("坐标格式错误，请输入类似 A10 的坐标（列 A-O，行 1-15）。")
                continue
            _, message = self.make_move(*position)
            print(message)
        self.show()
        return self.winner
