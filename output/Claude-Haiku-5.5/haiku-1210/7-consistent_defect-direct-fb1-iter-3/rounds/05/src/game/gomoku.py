"""Gomoku (five-in-a-row): board, rules, DFS win detection and game flow."""

import time

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
WIN_LENGTH = 5
COL_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
CACHE_INTERVAL = 5
RESULT_TEXT = {"five": "五子连珠", "forfeit": "认输", "draw": "平局"}
HELP_TEXT = "坐标格式如 H8（列 A-O，行 1-15）；命令：悔棋/undo，认输/forfeit，退出/quit，帮助/help"


class GomokuBoard:
    """15x15 board. grid[row][col] holds BLACK, WHITE or None."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError("position out of range")
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        lines = ["    " + sep.join(COL_LETTERS[:self.size])]
        for r in range(self.size):
            cells = [SYMBOLS.get(self.grid[r][c], "?") for c in range(self.size)]
            lines.append("%3d " % (r + 1) + sep.join(cells))
        return "\n".join(lines)


class GomokuGame:
    """A Gomoku match between player1 (black, first) and player2 (white)."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard()
        self.history = []  # entries: (row, col, previous_piece, piece)
        self.operation_log = []
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.result = ""
        self.last_warning = ""
        self._can_undo = False

    # ----- turn helpers ---------------------------------------------------

    @property
    def move_count(self):
        return len(self.history)

    def current_piece(self):
        return BLACK if len(self.history) % 2 == 0 else WHITE

    def current_player(self):
        return self.player1 if self.current_piece() == BLACK else self.player2

    def _player_for_piece(self, piece):
        return self.player1 if piece == BLACK else self.player2

    # ----- input and validation ------------------------------------------

    def _parse_position(self, text):
        """Parse 'A10' style coordinates into 0-based (row, col); None if invalid."""
        if not isinstance(text, str):
            return None
        cleaned = text.strip().upper().replace(" ", "")
        if len(cleaned) < 2 or len(cleaned) > 3:
            return None
        column_char = cleaned[0]
        if column_char not in COL_LETTERS:
            return None
        number_text = cleaned[1:]
        if not number_text.isdigit():
            return None
        row_number = int(number_text)
        if not 1 <= row_number <= BOARD_SIZE:
            return None
        return (row_number - 1, COL_LETTERS.index(column_char))

    def _is_valid_move(self, row, col):
        """A legal empty-cell placement: in bounds and unoccupied."""
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) is None

    def _can_place(self, row, col):
        """Placement allowed for the player to move: in bounds and not already their own piece.

        Placing on an opponent's piece replaces it.
        """
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) != self.current_piece()

    # ----- win detection (DFS) -------------------------------------------

    def _dfs_count(self, row, col, d_row, d_col, piece):
        """Count consecutive same-colour pieces from (row, col) in one direction."""
        next_row, next_col = row + d_row, col + d_col
        if self.board.get_piece(next_row, next_col) != piece:
            return 0
        return 1 + self._dfs_count(next_row, next_col, d_row, d_col, piece)

    def _line_length(self, row, col, d_row, d_col, piece):
        return (1 + self._dfs_count(row, col, d_row, d_col, piece)
                + self._dfs_count(row, col, -d_row, -d_col, piece))

    def _threat_length(self, row, col):
        """Longest line through (row, col) over the four directions."""
        piece = self.board.get_piece(row, col)
        if piece is None:
            return 0
        return max(self._line_length(row, col, dr, dc, piece) for dr, dc in DIRECTIONS)

    def _check_win(self, row, col):
        return self._threat_length(row, col) >= WIN_LENGTH

    # ----- moves ----------------------------------------------------------

    def _apply_move(self, row, col):
        piece = self.current_piece()
        previous = self.board.get_piece(row, col)
        self.board.place_piece(row, col, piece)
        self.history.append((row, col, previous, piece))
        return piece

    def make_move(self, row, col):
        """Place the current player's piece. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束。"
        if not self._can_place(row, col):
            return False, "无效落子：坐标越界或该位置已有己方棋子。"
        self._ensure_record()
        piece = self._apply_move(row, col)
        self._can_undo = True
        mover = self._player_for_piece(piece)
        coord = "%s%d" % (COL_LETTERS[col], row + 1)
        self.operation_log.append("%s 落子 %s" % (mover.name, coord))

        if self._check_win(row, col):
            self._finish(mover, "five")
            self._maybe_cache(force=True)
            return True, "%s 在 %s 形成五连，获胜！" % (mover.name, coord)
        if self.board.is_full():
            self._finish(None, "draw")
            return True, "棋盘已满，平局。"

        threat = self._threat_length(row, col)
        if threat >= 4:
            self.last_warning = "【警告】形成四连，下一步可能五连，请注意防守！"
        elif threat == 3:
            self.last_warning = "【提示】形成三连。"
        self._maybe_cache()
        return True, "%s 在 %s 落子成功。" % (mover.name, coord)

    def undo(self):
        """Undo only the most recent move."""
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self._can_undo or not self.history:
            return False, "只能撤销最近一步落子。"
        row, col, previous, _ = self.history.pop()
        self.board.place_piece(row, col, previous)
        self._can_undo = False
        self.operation_log.append("撤销上一步")
        self._maybe_cache(force=True)
        return True, "已撤销上一步。"

    def forfeit(self, player=None):
        """The given player (default: the player to move) resigns."""
        if self.finished:
            return False, "对局已结束。"
        loser = player or self.current_player()
        winner = self.player2 if loser is self.player1 else self.player1
        self.operation_log.append("%s 认输" % loser.name)
        self._finish(winner, "forfeit")
        return True, "%s 认输，%s 获胜。" % (loser.name, winner.name)

    # ----- persistence ----------------------------------------------------

    def move_sequence_text(self):
        return ";".join("%d,%d" % (row, col) for row, col, _, _ in self.history)

    def _ensure_record(self):
        if self.game_id is None and self.db_manager is not None:
            self.start_time = time.time()
            self.game_id = self.db_manager.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, self.start_time
            )

    def _maybe_cache(self, force=False):
        if self.game_id is None or self.db_manager is None or not self.history:
            return
        if force or len(self.history) % CACHE_INTERVAL == 0:
            self.db_manager.cache_moves(
                self.game_id, self.move_sequence_text(), len(self.history), time.time()
            )

    def save_progress(self):
        """Flush the current move list to the database."""
        self._maybe_cache(force=True)

    def _finish(self, winner, result):
        self.finished = True
        self.winner = winner
        self.result = result
        if self.game_id is not None and self.db_manager is not None:
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                time.time(),
                len(self.history),
                self.move_sequence_text(),
                result=result,
            )

    @classmethod
    def from_record(cls, record, player1, player2, db_manager, config_manager):
        """Rebuild an unfinished game from a database record by replaying its moves."""
        game = cls(player1, player2, db_manager, config_manager)
        game.game_id = record["game_id"]
        game.start_time = record.get("start_time")
        for token in (record.get("move_sequence") or "").split(";"):
            if not token:
                continue
            try:
                row_text, col_text = token.split(",")
                row, col = int(row_text), int(col_text)
            except ValueError:
                continue
            if game._can_place(row, col):
                game._apply_move(row, col)
        game._can_undo = False
        return game

    # ----- interaction ----------------------------------------------------

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get("board_style", "standard")

    def summary(self):
        if self.winner is not None:
            outcome = "胜者：%s" % self.winner.name
        else:
            outcome = "结果：平局"
        return "对局结束（%s）。%s，共 %d 手。" % (
            RESULT_TEXT.get(self.result, self.result), outcome, len(self.history))

    def play(self, input_func=input, output_func=print):
        """Run the interactive loop. Returns True if finished, False if suspended."""
        style = self._style()
        output_func("五子棋对局开始！黑子(●)先手，白子(○)后手。")
        output_func(HELP_TEXT)
        while not self.finished:
            output_func(self.board.render(style))
            player = self.current_player()
            symbol = SYMBOLS[self.current_piece()]
            output_func("第 %d 手 | 轮到 %s（%s）" % (len(self.history) + 1, player.name, symbol))
            try:
                raw = input_func("> ")
            except (EOFError, KeyboardInterrupt):
                raw = "quit"
            command = (raw or "").strip().lower()
            if command in ("quit", "退出", "exit"):
                self.save_progress()
                output_func("对局已暂停并保存，可在【继续对局】中恢复。")
                return False
            if command in ("undo", "悔棋"):
                output_func(self.undo()[1])
                continue
            if command in ("forfeit", "认输"):
                output_func(self.forfeit()[1])
                continue
            if command in ("help", "帮助"):
                output_func(HELP_TEXT)
                continue
            position = self._parse_position(raw)
            if position is None:
                output_func("坐标格式错误，请输入如 H8 的坐标。")
                continue
            ok, message = self.make_move(*position)
            output_func(message)
            if ok and self.last_warning:
                output_func(self.last_warning)
            self.last_warning = ""
        output_func(self.board.render(style))
        output_func(self.summary())
        return True
