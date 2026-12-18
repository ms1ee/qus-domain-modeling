"""Gomoku (five-in-a-row) rule engine on a 15x15 board."""
import re
import time

BOARD_SIZE = 15
EMPTY = 0
BLACK = 1
WHITE = 2
WIN_LENGTH = 5
CACHE_INTERVAL = 5
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
_POSITION_RE = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")


def _board_style(config_manager):
    style = getattr(config_manager, "board_style", None) if config_manager is not None else None
    return style if style in SEPARATORS else "standard"


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place piece (BLACK/WHITE) at 0-based (row, col); EMPTY clears the cell."""
        self.grid[row][col] = piece

    def is_empty(self, row, col):
        return self.in_bounds(row, col) and self.grid[row][col] == EMPTY

    def is_full(self):
        return all(cell != EMPTY for line in self.grid for cell in line)

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        letters = COLUMN_LETTERS[:self.size]
        lines = ["   " + sep.join(letters)]
        for r in range(self.size):
            cells = sep.join(SYMBOLS[self.grid[r][c]] for c in range(self.size))
            lines.append("%2d %s" % (r + 1, cells))
        return "\n".join(lines)


class GomokuGame:
    """A two-player Gomoku match. Constructing it does not start it."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard()
        self.piece_of = {player1.player_id: BLACK, player2.player_id: WHITE}
        self.current_player = player1
        self.moves = []  # list of (row, col, piece, player_id)
        self.game_id = None
        self.start_time = None
        self.winner = None
        self.finished = False
        self.operation_log = []
        self._unsaved = 0
        self._can_undo = False
        self._replaying = False

    # ----- lifecycle ---------------------------------------------------------
    def start(self):
        self.start_time = int(time.time())
        self.game_id = self.db_manager.create_game_record(
            "gomoku", self.player1.player_id, self.player2.player_id, self.start_time)
        self._log("start", "对局开始")
        return self.game_id

    def resume(self, game_id, start_time, move_sequence):
        """Restore an unfinished game by replaying its stored moves."""
        self.game_id = game_id
        self.start_time = start_time
        self._replaying = True
        ok = True
        for token in (move_sequence or "").split():
            success, _ = self.make_move(token)
            if not success:
                ok = False
                break
        self._replaying = False
        self._unsaved = 0
        return ok

    def save_progress(self):
        self._flush(force=True)

    # ----- coordinates and checks -------------------------------------------
    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        match = _POSITION_RE.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return (row, col)

    @staticmethod
    def _coord(row, col):
        return "%s%d" % (COLUMN_LETTERS[col], row + 1)

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        return self.board.is_empty(row, col)

    def _dfs_count(self, row, col, dr, dc, piece):
        """Depth-first walk along one direction counting consecutive same-colour stones."""
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.get(nr, nc) != piece:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, piece)

    def _check_win(self, row, col):
        piece = self.board.get(row, col)
        if piece == EMPTY:
            return False
        for dr, dc in DIRECTIONS:
            total = 1 + self._dfs_count(row, col, dr, dc, piece) \
                + self._dfs_count(row, col, -dr, -dc, piece)
            if total >= WIN_LENGTH:
                return True
        return False

    def find_winning_points(self, piece):
        """Threat pre-check: empty cells where `piece` would complete five in a row."""
        points = []
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                if self.board.is_empty(r, c):
                    self.board.place_piece(r, c, piece)
                    if self._check_win(r, c):
                        points.append((r, c))
                    self.board.place_piece(r, c, EMPTY)
        return points

    # ----- actions -----------------------------------------------------------
    def _player_by_id(self, player_id):
        return self.player1 if player_id == self.player1.player_id else self.player2

    def _apply_move(self, row, col):
        piece = self.piece_of[self.current_player.player_id]
        mover = self.current_player
        self.board.place_piece(row, col, piece)
        self.moves.append((row, col, piece, mover.player_id))
        self._can_undo = True
        self._unsaved += 1
        if self._check_win(row, col):
            self._finish(mover)
        elif self.board.is_full():
            self._finish(None)
        else:
            self.current_player = self.player2 if mover is self.player1 else self.player1
        self._maybe_flush()

    def make_move(self, text):
        if self.finished:
            return False, "对局已结束，无法继续落子。"
        pos = self._parse_position(text)
        if pos is None:
            return False, "坐标格式错误，请输入列字母A-O加行号1-15，例如 H8。"
        row, col = pos
        if not self._is_valid_move(row, col):
            return False, "该位置不可落子（已有棋子或超出棋盘）。"
        mover = self.current_player
        self._apply_move(row, col)
        coord = self._coord(row, col)
        if self.finished:
            if self.winner is None:
                return True, "%s 落子于 %s，棋盘已满，平局。" % (mover.name, coord)
            return True, "%s 落子于 %s，五子连珠，%s 获胜！" % (mover.name, coord, mover.name)
        msg = "%s 落子于 %s。" % (mover.name, coord)
        threats = self.find_winning_points(self.piece_of[self.current_player.player_id])
        if threats:
            msg += " 警告：%s 有 %d 个必胜点需要防守！" % (self.current_player.name, len(threats))
        return True, msg

    def undo(self):
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self.moves:
            return False, "当前没有可以悔棋的步骤。"
        if not self._can_undo:
            return False, "只能悔棋上一步。"
        row, col, _, player_id = self.moves.pop()
        self.board.place_piece(row, col, EMPTY)
        self.current_player = self._player_by_id(player_id)
        self._can_undo = False
        self._unsaved += 1
        self._log("undo", "撤销 %s" % self._coord(row, col))
        self._flush(force=True)
        return True, "已悔棋，撤销 %s。" % self._coord(row, col)

    def forfeit(self, player):
        if self.finished:
            return False, "对局已结束。"
        winner = self.player2 if player is self.player1 else self.player1
        self._log("forfeit", "%s 认输" % player.name)
        self._finish(winner)
        return True, "%s 认输，%s 获胜。" % (player.name, winner.name)

    def move_sequence_text(self):
        return " ".join(self._coord(r, c) for r, c, _, _ in self.moves)

    def render(self):
        return self.board.render(_board_style(self.config_manager))

    # ----- persistence -------------------------------------------------------
    def _log(self, action, detail):
        stamp = time.strftime("%H:%M:%S")
        self.operation_log.append("[%s] %s: %s" % (stamp, action, detail))
        if self.game_id is not None and self.db_manager is not None:
            self.db_manager.append_log(self.game_id, action, detail)

    def _maybe_flush(self):
        if not self._replaying and self._unsaved >= CACHE_INTERVAL:
            self._flush()

    def _flush(self, force=False):
        if self.game_id is None or self.db_manager is None:
            return
        if self._unsaved == 0 and not force:
            return
        self.db_manager.update_game_progress(
            self.game_id, len(self.moves), self.move_sequence_text(), int(time.time()))
        self._unsaved = 0

    def _finish(self, winner):
        if self.finished:
            return
        self.finished = True
        self.winner = winner
        if winner is None:
            self._log("finish", "平局")
        else:
            self._log("finish", "%s 获胜" % winner.name)
        if self.game_id is not None and self.db_manager is not None:
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner else None,
                int(time.time()),
                len(self.moves),
                self.move_sequence_text(),
            )
        self._unsaved = 0
