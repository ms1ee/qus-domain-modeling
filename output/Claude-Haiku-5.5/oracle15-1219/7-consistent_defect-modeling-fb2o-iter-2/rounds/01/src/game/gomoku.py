"""Gomoku (five-in-a-row) battle module."""

import re
import time

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
EMPTY_SYMBOL = "+"
BLACK_SYMBOL = "●"
WHITE_SYMBOL = "○"
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((1, 0), (0, 1), (1, 1), (1, -1))
FLUSH_INTERVAL = 5
POSITION_PATTERN = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
COLOR_NAMES = {BLACK: "黑棋", WHITE: "白棋"}
HELP_TEXT = (
    "命令: 输入坐标(如 A10) 落子; undo 悔棋(仅上一步); "
    "forfeit 认输; quit 保存并返回; help 帮助"
)


def normalize_color(piece):
    """Map external piece representations to internal 'B'/'W' (or None)."""
    if piece is None:
        return None
    if isinstance(piece, str):
        value = piece.strip()
        if value in ("B", "b", "●", "X", "x", "BLACK", "black", "Black"):
            return BLACK
        if value in ("W", "w", "○", "O", "o", "WHITE", "white", "White"):
            return WHITE
        if value == "":
            return None
    raise ValueError(f"无效棋子: {piece!r}")


class GomokuBoard:
    """15x15 board. grid[row][col] holds 'B', 'W' or None."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError("坐标越界")
        self.grid[row][col] = normalize_color(piece)

    def _symbol(self, cell):
        if cell == BLACK:
            return BLACK_SYMBOL
        if cell == WHITE:
            return WHITE_SYMBOL
        return EMPTY_SYMBOL

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        header = "    " + sep.join(COLUMN_LETTERS[: self.columns])
        lines = [header]
        for row in range(self.rows):
            cells = sep.join(self._symbol(self.grid[row][col]) for col in range(self.columns))
            lines.append(f"{row + 1:>3} {cells}")
        return "\n".join(lines)


class GomokuGame:
    """A Gomoku match between two players (player1 plays black first)."""

    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard(BOARD_SIZE)
        self.colors = {player1.player_id: BLACK, player2.player_id: WHITE}
        self.current_player = player1
        self.moves = []
        self.game_id = None
        self.finished = False
        self.winner = None
        self.operation_log = []
        self.last_message = ""
        self._last_move_undoable = False

    # ------------------------------------------------------------------ #
    # Basic state helpers
    # ------------------------------------------------------------------ #
    @property
    def current_color(self):
        return self.colors[self.current_player.player_id]

    def _other_player(self, player):
        return self.player2 if player.player_id == self.player1.player_id else self.player1

    def _player_by_id(self, player_id):
        for player in (self.player1, self.player2):
            if player.player_id == player_id:
                return player
        return None

    def _display_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    def start(self):
        if self.game_id is None:
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, time.time()
            )
        return self.game_id

    def format_position(self, row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def move_sequence(self):
        return " ".join(move["coordinate"] for move in self.moves)

    def _log(self, operation_type, description):
        timestamp = time.time()
        self.operation_log.append(
            {"operation_type": operation_type, "description": description, "timestamp": timestamp}
        )
        if self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, operation_type, description, timestamp)

    # ------------------------------------------------------------------ #
    # Coordinate and validity checks
    # ------------------------------------------------------------------ #
    def _parse_position(self, text):
        """Parse 'A10' style text into 0-based (row, col); None if invalid."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col, color=None):
        """In bounds, and the same-colour piece is not already there.

        Placing an opponent's piece position is allowed: the new piece replaces it.
        """
        if color is None:
            color = self.current_color
        if not self.board.in_bounds(row, col):
            return False
        return self.board.grid[row][col] != color

    # ------------------------------------------------------------------ #
    # Victory detection (DFS)
    # ------------------------------------------------------------------ #
    def _dfs_count(self, row, col, dr, dc, color):
        """Count consecutive same-colour pieces from (row, col) in direction (dr, dc)."""
        next_row, next_col = row + dr, col + dc
        if not self.board.in_bounds(next_row, next_col):
            return 0
        if self.board.grid[next_row][next_col] != color:
            return 0
        return 1 + self._dfs_count(next_row, next_col, dr, dc, color)

    def _check_win(self, row, col):
        color = self.board.grid[row][col]
        if color is None:
            return False
        for dr, dc in DIRECTIONS:
            total = (
                1
                + self._dfs_count(row, col, dr, dc, color)
                + self._dfs_count(row, col, -dr, -dc, color)
            )
            if total >= 5:
                return True
        return False

    def _four_warning(self, row, col):
        """True when the piece at (row, col) completes an exact four with an open end."""
        color = self.board.grid[row][col]
        if color is None:
            return False
        for dr, dc in DIRECTIONS:
            forward = self._dfs_count(row, col, dr, dc, color)
            backward = self._dfs_count(row, col, -dr, -dc, color)
            if 1 + forward + backward != 4:
                continue
            ends = (
                (row + dr * (forward + 1), col + dc * (forward + 1)),
                (row - dr * (backward + 1), col - dc * (backward + 1)),
            )
            for end_row, end_col in ends:
                if self.board.in_bounds(end_row, end_col) and self.board.grid[end_row][end_col] is None:
                    return True
        return False

    # ------------------------------------------------------------------ #
    # Moves
    # ------------------------------------------------------------------ #
    def _apply_move(self, row, col, player):
        color = self.colors[player.player_id]
        previous = self.board.grid[row][col]
        self.board.place_piece(row, col, color)
        move = {
            "number": len(self.moves) + 1,
            "row": row,
            "col": col,
            "color": color,
            "player_id": player.player_id,
            "coordinate": self.format_position(row, col),
            "previous": previous,
            "timestamp": time.time(),
        }
        self.moves.append(move)
        return move

    def make_move(self, row, col):
        """Place the current player's piece. Returns True if the move was accepted."""
        if self.finished or not self._is_valid_move(row, col):
            return False
        self.start()
        mover = self.current_player
        move = self._apply_move(row, col, mover)
        self._last_move_undoable = True
        self._log("move", f"{mover.name} 落子 {move['coordinate']}")
        if len(self.moves) % FLUSH_INTERVAL == 0:
            self.flush_moves()
        if self._check_win(row, col):
            self._finish(mover)
            return True
        if self._four_warning(row, col):
            self.last_message = "警告: 已形成四连，对方需及时堵截!"
        self.current_player = self._other_player(mover)
        return True

    def undo(self):
        """Undo only the last move. Returns True on success."""
        if self.finished or not self._last_move_undoable or not self.moves:
            return False
        move = self.moves.pop()
        self.board.grid[move["row"]][move["col"]] = move["previous"]
        self.current_player = self._player_by_id(move["player_id"])
        self._last_move_undoable = False
        self._log("undo", f"悔棋: 撤销 {move['coordinate']}")
        self.flush_moves()
        return True

    def forfeit(self, player=None):
        if self.finished:
            return False
        self.start()
        loser = player or self.current_player
        self._log("forfeit", f"{loser.name} 认输")
        self._finish(self._other_player(loser))
        return True

    def _finish(self, winner):
        self.finished = True
        self.winner = winner
        self.start()
        self.flush_moves()
        self.db_manager.finish_game(
            self.game_id,
            winner.player_id if winner is not None else None,
            time.time(),
            len(self.moves),
            self.move_sequence(),
        )
        self._log("finish", f"对局结束，胜者: {winner.name if winner else '无'}")

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def flush_moves(self):
        """Write the cached move list to the database."""
        if self.game_id is None:
            return
        rows = [
            {
                "move_number": m["number"],
                "player_id": m["player_id"],
                "color": m["color"],
                "coordinate": m["coordinate"],
                "timestamp": m["timestamp"],
            }
            for m in self.moves
        ]
        self.db_manager.save_moves(self.game_id, rows)

    def resume(self, game_id, saved_rows):
        """Restore an unfinished game from stored move rows."""
        self.game_id = game_id
        self.board = GomokuBoard(BOARD_SIZE)
        self.moves = []
        self.finished = False
        self.winner = None
        self.current_player = self.player1
        for row in sorted(saved_rows, key=lambda r: r["move_number"]):
            position = self._parse_position(row["coordinate"])
            if position is None:
                raise ValueError(f"无效的历史坐标: {row['coordinate']}")
            player = self._player_by_id(row["player_id"])
            if player is None:
                raise ValueError("对局玩家不存在")
            r, c = position
            if not self._is_valid_move(r, c, self.colors[player.player_id]):
                raise ValueError(f"历史走法不合法: {row['coordinate']}")
            self._apply_move(r, c, player)
            self.current_player = self._other_player(player)
        self._last_move_undoable = bool(self.moves)
        self._log("resume", "恢复未完成对局")

    # ------------------------------------------------------------------ #
    # Interaction
    # ------------------------------------------------------------------ #
    def show(self):
        print(self.board.render(self._display_style()))
        print(
            f"第 {len(self.moves) + 1} 手 | 当前走子: {self.current_player.name} "
            f"({COLOR_NAMES[self.current_color]})"
        )
        if self.last_message:
            print(self.last_message)
            self.last_message = ""

    def _show_result(self):
        if self.winner is not None:
            print(f"对局结束! 胜者: {self.winner.name}")
        else:
            print("对局结束，无胜者。")

    def run(self):
        """Interactive loop. Returns the winner Player, or None if suspended."""
        self.start()
        while not self.finished:
            self.show()
            try:
                text = input("请输入坐标或命令 [undo/forfeit/help/quit]: ").strip()
            except EOFError:
                text = "quit"
            command = text.lower()
            if command in ("quit", "exit", "q", "save"):
                self.flush_moves()
                self._log("suspend", "对局暂停，已保存进度")
                print("对局已保存，可通过“继续对局”恢复。")
                return None
            if command in ("undo", "u"):
                if not self.undo():
                    print("无法悔棋：只能撤销上一步。")
            elif command in ("forfeit", "resign", "giveup"):
                self.forfeit()
            elif command in ("help", "h", "?"):
                print(HELP_TEXT)
            else:
                position = self._parse_position(text)
                if position is None:
                    print("坐标格式错误，请输入列字母加行号，例如 A10。")
                    continue
                if not self.make_move(*position):
                    print("落子无效: 该位置已有同色棋子，或坐标越界。")
        self._show_result()
        return self.winner
