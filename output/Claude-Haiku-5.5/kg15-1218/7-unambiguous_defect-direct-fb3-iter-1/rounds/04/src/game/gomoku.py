"""Gomoku (five-in-a-row) battle module."""

import re

from game.recorder import BattleRecorder

BOARD_SIZE = 15
WIN_LENGTH = 5
BLACK = 1
WHITE = 2
EMPTY_SYMBOL = "+"
STONE_SYMBOLS = {BLACK: "●", WHITE: "○"}
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
POSITION_PATTERN = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
PIECE_ALIASES = {
    1: BLACK, "B": BLACK, "b": BLACK, "X": BLACK, "x": BLACK, "●": BLACK, "black": BLACK,
    2: WHITE, "W": WHITE, "w": WHITE, "O": WHITE, "o": WHITE, "○": WHITE, "white": WHITE,
}


def normalize_piece(piece):
    if piece is None:
        return None
    if piece in PIECE_ALIASES:
        return PIECE_ALIASES[piece]
    raise ValueError(f"invalid gomoku piece: {piece!r}")


def format_position(row, col):
    return f"{COLUMN_LETTERS[col]}{row + 1}"


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of board: {row}, {col}")
        self.grid[row][col] = normalize_piece(piece)

    def is_empty(self, row, col):
        return self.in_bounds(row, col) and self.grid[row][col] is None

    def _dfs(self, row, col, dr, dc, color, depth):
        """Depth-first walk along one direction counting consecutive stones of `color`."""
        if depth >= self.size or not self.in_bounds(row, col):
            return 0
        if self.grid[row][col] != color:
            return 0
        return 1 + self._dfs(row + dr, col + dc, dr, dc, color, depth + 1)

    def line_length(self, row, col, dr, dc):
        color = self.grid[row][col]
        if color is None:
            return 0
        forward = self._dfs(row + dr, col + dc, dr, dc, color, 0)
        backward = self._dfs(row - dr, col - dc, -dr, -dc, color, 0)
        return 1 + forward + backward

    def max_line_length(self, row, col):
        return max(self.line_length(row, col, dr, dc) for dr, dc in DIRECTIONS)

    def render(self, style="standard"):
        separator = "   " if style == "expanded" else " "
        lines = []
        if style != "compact":
            lines.append("   " + separator.join(COLUMN_LETTERS[:self.size]))
        for row in range(self.size):
            cells = [STONE_SYMBOLS.get(self.grid[row][col], EMPTY_SYMBOL)
                     for col in range(self.size)]
            lines.append(f"{row + 1:>2} " + separator.join(cells))
            if style == "expanded" and row < self.size - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame:
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard(BOARD_SIZE)
        self.moves = []              # list of (row, col, color)
        self.current_color = BLACK   # player1 plays black (first)
        self.recorder = None
        self.finished = False
        self.winner = None
        self.result_type = None
        self._undo_available = False

    # ----- helpers -----
    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def _player_for(self, color):
        if color == BLACK:
            return self.player1
        if color == WHITE:
            return self.player2
        return None

    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) is None

    def _check_win(self, row, col):
        if self.board.get_piece(row, col) is None:
            return False
        for dr, dc in DIRECTIONS:
            if self.board.line_length(row, col, dr, dc) >= WIN_LENGTH:
                return True
        return False

    def _place(self, row, col):
        """Pure state change. Returns 'win', 'draw' or 'continue'."""
        color = self.current_color
        self.board.place_piece(row, col, color)
        self.moves.append((row, col, color))
        if self._check_win(row, col):
            return "win"
        if len(self.moves) == BOARD_SIZE * BOARD_SIZE:
            return "draw"
        self.current_color = WHITE if color == BLACK else BLACK
        return "continue"

    def _finish(self, winner_color, result_type):
        self.finished = True
        self.winner = self._player_for(winner_color)
        self.result_type = result_type
        if self.recorder is not None:
            winner_id = self.winner.player_id if self.winner else None
            self.recorder.finish(winner_id, result_type)

    # ----- public operations -----
    def begin_recording(self, start_time=None):
        self.recorder = BattleRecorder(self.db_manager, self.GAME_TYPE,
                                       self.player1.player_id, self.player2.player_id)
        self.recorder.start(start_time)

    def place_move(self, row, col):
        if self.finished or not self._is_valid_move(row, col):
            return False
        text = format_position(row, col)
        outcome = self._place(row, col)
        if self.recorder is not None:
            self.recorder.record_move(text)
        self._undo_available = True
        if outcome == "win":
            self._finish(self.moves[-1][2], "win")
        elif outcome == "draw":
            self._finish(None, "draw")
        return True

    def apply_move_text(self, text):
        pos = self._parse_position(text)
        if pos is None:
            return False
        return self.place_move(*pos)

    def undo(self):
        """Only the last move may be undone."""
        if self.finished or not self._undo_available or not self.moves:
            return False
        row, col, color = self.moves.pop()
        self.board.place_piece(row, col, None)
        self.current_color = color
        self._undo_available = False
        if self.recorder is not None:
            undone = self.recorder.remove_last_move()
            self.recorder.log("悔棋", str(undone))
        return True

    def forfeit(self):
        if self.finished:
            return False
        loser_color = self.current_color
        winner_color = WHITE if loser_color == BLACK else BLACK
        if self.recorder is not None:
            self.recorder.log("认输", self._player_for(loser_color).name)
        self._finish(winner_color, "forfeit")
        return True

    def load(self, move_texts, game_id):
        """Replay a stored battle and attach a recorder to the existing game record."""
        for text in move_texts:
            pos = self._parse_position(text)
            if pos is None or not self._is_valid_move(*pos):
                raise ValueError(f"invalid stored move: {text}")
            if self._place(*pos) != "continue":
                raise ValueError("stored battle already finished")
        self._undo_available = False
        self.recorder = BattleRecorder(self.db_manager, self.GAME_TYPE,
                                       self.player1.player_id, self.player2.player_id)
        self.recorder.attach(game_id, move_texts)

    def suspend(self):
        if self.recorder is not None and not self.finished:
            self.recorder.suspend()

    def show(self):
        print(self.board.render(self._style()))

    def _result_message(self):
        if self.result_type == "draw":
            return "对局平局。"
        if self.result_type == "forfeit":
            return f"对方认输，{self.winner.name} 获胜！"
        return f"五连珠！{self.winner.name} 获胜！"

    def run(self):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        if self.recorder is None:
            self.begin_recording()
        print(f"\n===== 五子棋对局 =====  ● {self.player1.name}  vs  ○ {self.player2.name}")
        print("输入坐标落子(如 H8)；u=悔棋  f=认输  s=暂存退出")
        while not self.finished:
            self.show()
            player = self._player_for(self.current_color)
            symbol = STONE_SYMBOLS[self.current_color]
            print(f"轮到 {symbol} {player.name} 落子")
            raw = input("> ").strip()
            lower = raw.lower()
            if lower in ("s", "save"):
                self.suspend()
                print("对局已暂存，可在【继续对局】中恢复。")
                return "suspended"
            if lower in ("u", "undo"):
                if self.undo():
                    print("已悔棋。")
                else:
                    print("无法悔棋：只允许撤销上一步。")
                continue
            if lower in ("f", "forfeit"):
                confirm = input("确认认输？(y/n): ").strip().lower()
                if confirm == "y":
                    self.forfeit()
                continue
            pos = self._parse_position(raw)
            if pos is None:
                print("坐标格式错误，请输入列字母+行号，例如 H8。")
                continue
            if not self._is_valid_move(*pos):
                print("该位置不可落子（已有棋子或超出棋盘）。")
                continue
            self.place_move(*pos)
            if not self.finished:
                last_row, last_col, _ = self.moves[-1]
                longest = self.board.max_line_length(last_row, last_col)
                if longest >= 4:
                    print("提示：形成冲四/活四威胁，请注意防守！")
        self.show()
        print(self._result_message())
        return "finished"
