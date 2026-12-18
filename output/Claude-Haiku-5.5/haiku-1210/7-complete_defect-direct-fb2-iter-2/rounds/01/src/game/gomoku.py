"""Gomoku (five-in-a-row) battle module."""

import re
import time

EMPTY = 0
BLACK = 1
WHITE = 2
BOARD_SIZE = 15
WIN_LENGTH = 5
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
CACHE_INTERVAL = 5
_POSITION_RE = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")

_EMPTY_ALIASES = {None, 0, "", ".", "+", "-", "E", "e", "EMPTY", "empty"}
_BLACK_ALIASES = {1, "1", "B", "b", "X", "x", "●", "BLACK", "black", "Black"}
_WHITE_ALIASES = {2, "2", "W", "w", "O", "o", "○", "WHITE", "white", "White"}


def normalize_piece(piece):
    """Maps the accepted piece representations to EMPTY / BLACK / WHITE."""
    if piece in _EMPTY_ALIASES:
        return EMPTY
    if piece in _BLACK_ALIASES:
        return BLACK
    if piece in _WHITE_ALIASES:
        return WHITE
    raise ValueError(f"invalid piece: {piece!r}")


def to_label(row, col):
    """0-based (row, col) -> label such as 'H8'."""
    return f"{COLUMN_LETTERS[col]}{row + 1}"


def parse_label(text):
    """Label such as 'A10' -> 0-based (row, col); None when invalid/out of bounds."""
    if not isinstance(text, str):
        return None
    match = _POSITION_RE.match(text.strip())
    if not match:
        return None
    col = ord(match.group(1).upper()) - ord("A")
    row = int(match.group(2)) - 1
    if 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE:
        return row, col
    return None


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        """piece: BLACK(1), WHITE(2), or None/EMPTY(0) to clear.

        Common alternative representations (e.g. 'B'/'W', 'X'/'O', '●'/'○')
        are normalised to the internal codes.
        """
        if not self.in_bounds(row, col):
            raise ValueError(f"position out of bounds: {row}, {col}")
        self.grid[row][col] = normalize_piece(piece)

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell != EMPTY for row in self.grid for cell in row)

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COLUMN_LETTERS[:self.size])]
        for r in range(self.size):
            cells = sep.join(SYMBOLS[v] for v in self.grid[r])
            lines.append(f"{r + 1:>2} {cells}")
        return "\n".join(lines)


class GomokuGame:
    """A two-player gomoku match. Player1 plays black and moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard()
        self.game_id = None
        self.start_time = None
        self.moves = []      # list of (row, col, color)
        self.labels = []     # list of move labels such as 'H8'
        self.finished = False
        self.winner = None
        self.can_undo = False

    # ----- basic helpers --------------------------------------------------
    def current_color(self):
        return BLACK if len(self.moves) % 2 == 0 else WHITE

    def _player_of(self, color):
        return self.player1 if color == BLACK else self.player2

    def current_player(self):
        return self._player_of(self.current_color())

    @staticmethod
    def _parse_position(text):
        return parse_label(text)

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) == EMPTY

    # ----- DFS win detection ----------------------------------------------
    def _dfs_count(self, row, col, dr, dc, color, steps=WIN_LENGTH - 1):
        """Counts consecutive same-colour stones from (row, col) in one direction."""
        if steps == 0:
            return 0
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.get_piece(nr, nc) != color:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, color, steps - 1)

    def _line_length(self, row, col, dr, dc, color):
        return 1 + self._dfs_count(row, col, dr, dc, color) + \
            self._dfs_count(row, col, -dr, -dc, color)

    def _check_win(self, row, col):
        color = self.board.get_piece(row, col)
        if color == EMPTY:
            return False
        return any(self._line_length(row, col, dr, dc, color) >= WIN_LENGTH
                   for dr, dc in DIRECTIONS)

    def _threat_warning(self, row, col):
        color = self.board.get_piece(row, col)
        longest = max(self._line_length(row, col, dr, dc, color) for dr, dc in DIRECTIONS)
        if longest >= WIN_LENGTH - 1:
            return "警告：出现四连（冲四），对方需立即防守！"
        if longest == WIN_LENGTH - 2:
            return "提示：出现三连，请注意防守。"
        return None

    # ----- match lifecycle ------------------------------------------------
    def start_new(self):
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            "gomoku", self.player1.player_id, self.player2.player_id, self.start_time)
        self.db.log_operation(self.game_id, "start",
                              f"{self.player1.name} vs {self.player2.name}")

    def resume(self, game_id, labels, start_time=None):
        """Restores an unfinished battle by replaying its recorded moves."""
        self.game_id = game_id
        self.start_time = start_time or int(time.time())
        for label in labels:
            pos = parse_label(label)
            if pos is None or not self._is_valid_move(*pos):
                raise ValueError(f"corrupted move record: {label}")
            self._apply(*pos)
        self.can_undo = False
        self.db.log_operation(game_id, "resume", f"{len(labels)} moves restored",
                              step=len(labels))

    def _apply(self, row, col):
        color = self.current_color()
        self.board.place_piece(row, col, color)
        self.moves.append((row, col, color))
        self.labels.append(to_label(row, col))
        return color

    def make_move(self, row, col):
        color = self._apply(row, col)
        self.can_undo = True
        self.db.log_operation(self.game_id, "move", self.labels[-1], step=len(self.labels))
        if self._check_win(row, col):
            self._finish(self._player_of(color), "five_in_a_row")
            return
        if self.board.is_full():
            self._finish(None, "draw")
            return
        warning = self._threat_warning(row, col)
        if warning:
            print(warning)
        if len(self.labels) % CACHE_INTERVAL == 0:
            self._save_cache()

    def undo(self):
        """Undo only the last move."""
        if not self.moves:
            print("当前没有可悔的棋。")
            return False
        if not self.can_undo:
            print("只能悔棋一步，且只能撤销最近一手。")
            return False
        row, col, _ = self.moves.pop()
        label = self.labels.pop()
        self.board.place_piece(row, col, None)
        self.can_undo = False
        self.db.log_operation(self.game_id, "undo", label, step=len(self.labels))
        print(f"已悔棋：撤销 {label}")
        return True

    def forfeit(self):
        winner = self._player_of(WHITE if self.current_color() == BLACK else BLACK)
        self.db.log_operation(self.game_id, "forfeit", self.current_player().name,
                              step=len(self.labels))
        self._finish(winner, "forfeit")

    def _finish(self, winner_player, reason):
        self.finished = True
        self.winner = winner_player
        winner_id = winner_player.player_id if winner_player else None
        self.db.finish_game(self.game_id, winner_id, int(time.time()),
                            len(self.labels), self.labels, reason)
        self.db.log_operation(self.game_id, "finish", reason, step=len(self.labels))

    def _save_cache(self):
        if self.game_id is not None:
            self.db.save_cache(self.game_id, self.labels)

    # ----- interaction ----------------------------------------------------
    def _show_board(self):
        style = self.config.get_board_style() if self.config else "standard"
        print(self.board.render(style))
        if self.labels:
            print(f"上一手：{self.labels[-1]}  总步数：{len(self.labels)}")

    def _handle_input(self, text):
        lower = text.lower()
        if lower in ("save", "存档", "s"):
            self._save_cache()
            print("对局已存档，可在【继续对局】中恢复。")
            return "suspend"
        if lower in ("undo", "悔棋"):
            self.undo()
            return None
        if lower in ("forfeit", "resign", "认输"):
            self.forfeit()
            return None
        pos = self._parse_position(text)
        if pos is None:
            print("坐标无效：请输入列字母A-O加行号1-15，例如 H8。")
            return None
        if not self._is_valid_move(*pos):
            print("该位置不可落子（已有棋子或对局已结束）。")
            return None
        self.make_move(*pos)
        return None

    def play(self):
        """Runs the interactive loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start_new()
        try:
            while not self.finished:
                self._show_board()
                color_name = "黑方(●)" if self.current_color() == BLACK else "白方(○)"
                text = input(f"{color_name} {self.current_player().name} 落子(如 H8)，"
                             f"输入 悔棋/undo、认输/forfeit、存档/save: ").strip()
                if self._handle_input(text) == "suspend":
                    return "suspended"
        except (EOFError, KeyboardInterrupt):
            self._save_cache()
            raise
        if self.winner is None:
            print("对局结束：平局。")
        else:
            print(f"对局结束！胜者：{self.winner.name}")
        return "finished"
