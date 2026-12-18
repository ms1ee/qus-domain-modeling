"""Gomoku (five-in-a-row) rule engine and battle loop."""

import re
import time

BOARD_SIZE = 15
BLACK = "●"
WHITE = "○"
EMPTY_CELL = "+"
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
FOUR_LENGTH = 4
CACHE_INTERVAL = 5
SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "   "}
_POSITION_PATTERN = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")


def parse_position(text):
    """Parse a coordinate such as 'A10' into a 0-based (row, col), or None."""
    if not isinstance(text, str):
        return None
    match = _POSITION_PATTERN.match(text.strip())
    if not match:
        return None
    col = COLUMN_LETTERS.index(match.group(1).upper())
    row = int(match.group(2)) - 1
    if not (0 <= row < BOARD_SIZE):
        return None
    return row, col


def format_position(row, col):
    return "%s%d" % (COLUMN_LETTERS[col], row + 1)


def in_bounds(row, col):
    return 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE


class GomokuBoard:
    """15x15 board. grid[row][col] is None for empty, else '●' or '○'."""

    def __init__(self):
        self.size = BOARD_SIZE
        self.grid = [[None] * BOARD_SIZE for _ in range(BOARD_SIZE)]

    def place_piece(self, row, col, piece):
        if not in_bounds(row, col):
            raise ValueError("position out of bounds")
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        if not in_bounds(row, col):
            return None
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, SEPARATORS["standard"])
        lines = ["   " + sep.join(COLUMN_LETTERS)]
        for row in range(BOARD_SIZE):
            cells = [cell if cell is not None else EMPTY_CELL for cell in self.grid[row]]
            lines.append("%2d " % (row + 1) + sep.join(cells))
            if style == "expanded" and row < BOARD_SIZE - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame:
    """A gomoku battle. player1 plays black (●), player2 plays white (○)."""

    HELP_TEXT = (
        "命令说明: 直接输入坐标(如 A10)落子; undo 撤销上一步; forfeit 认输;\n"
        "          log 查看操作日志; help 帮助; exit 暂存退出(可稍后继续)"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard()
        self.game_id = None
        self.history = []          # list of (row, col, previous_piece, piece)
        self.current_piece = BLACK
        self.operation_log = []
        self.start_time = None
        self.finished = False
        self.winner = None
        self.result = None

    # ----- basic helpers --------------------------------------------------

    def _player_for(self, piece):
        return self.player1 if piece == BLACK else self.player2

    def current_player(self):
        return self._player_for(self.current_piece)

    def _switch_turn(self):
        self.current_piece = WHITE if self.current_piece == BLACK else BLACK

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def _log(self, message):
        self.operation_log.append("[%s] %s" % (time.strftime("%H:%M:%S"), message))

    def _parse_position(self, text):
        return parse_position(text)

    def _is_valid_move(self, row, col):
        """Bounds check; the cell must not already hold the current player's piece.

        Placing on an opponent's piece is allowed and replaces it.
        """
        if not in_bounds(row, col):
            return False
        return self.board.grid[row][col] != self.current_piece

    # ----- victory detection ---------------------------------------------

    def _dfs_count(self, row, col, d_row, d_col, piece):
        next_row, next_col = row + d_row, col + d_col
        if not in_bounds(next_row, next_col):
            return 0
        if self.board.grid[next_row][next_col] != piece:
            return 0
        return 1 + self._dfs_count(next_row, next_col, d_row, d_col, piece)

    def _line_length(self, row, col, d_row, d_col, piece):
        return (1 + self._dfs_count(row, col, d_row, d_col, piece)
                + self._dfs_count(row, col, -d_row, -d_col, piece))

    def _check_win(self, row, col):
        """True if the piece at (row, col) forms five or more in a row (DFS)."""
        if not in_bounds(row, col):
            return False
        piece = self.board.grid[row][col]
        if piece is None:
            return False
        return any(self._line_length(row, col, d_row, d_col, piece) >= WIN_LENGTH
                   for d_row, d_col in DIRECTIONS)

    def _has_open_end(self, row, col, d_row, d_col, piece):
        for sign in (1, -1):
            r, c = row, col
            while in_bounds(r + sign * d_row, c + sign * d_col) and \
                    self.board.grid[r + sign * d_row][c + sign * d_col] == piece:
                r += sign * d_row
                c += sign * d_col
            end_r, end_c = r + sign * d_row, c + sign * d_col
            if in_bounds(end_r, end_c) and self.board.grid[end_r][end_c] is None:
                return True
        return False

    def _has_four_threat(self, row, col):
        """Pre-check: a four-in-a-row with at least one open end (advance warning)."""
        piece = self.board.grid[row][col]
        if piece is None:
            return False
        for d_row, d_col in DIRECTIONS:
            if self._line_length(row, col, d_row, d_col, piece) == FOUR_LENGTH and \
                    self._has_open_end(row, col, d_row, d_col, piece):
                return True
        return False

    # ----- move bookkeeping ----------------------------------------------

    def _place(self, row, col):
        previous = self.board.grid[row][col]
        piece = self.current_piece
        self.board.place_piece(row, col, piece)
        self.history.append((row, col, previous, piece))

    def undo_last_move(self):
        if not self.history:
            return False
        row, col, previous, piece = self.history.pop()
        self.board.place_piece(row, col, previous)
        self.current_piece = piece
        return True

    def move_sequence_text(self):
        return " ".join(format_position(r, c) for r, c, _, _ in self.history)

    def restore_from_sequence(self, game_id, move_sequence):
        """Rebuild the board from a cached move sequence. Returns the move count."""
        self.game_id = game_id
        self.history = []
        self.board = GomokuBoard()
        self.current_piece = BLACK
        for token in (move_sequence or "").split():
            pos = parse_position(token)
            if pos is None or not self._is_valid_move(pos[0], pos[1]):
                continue
            self._place(pos[0], pos[1])
            self._switch_turn()
        self._log("从缓存恢复对局，已有 %d 手" % len(self.history))
        return len(self.history)

    # ----- persistence ----------------------------------------------------

    def _save_progress(self):
        if self.game_id is not None:
            self.db_manager.update_game_progress(
                self.game_id, len(self.history), self.move_sequence_text())

    def _finish(self, winner_player, result):
        self.db_manager.finish_game(
            self.game_id,
            winner_player.player_id if winner_player is not None else None,
            int(time.time()),
            len(self.history),
            self.move_sequence_text(),
            result=result,
        )
        self.finished = True
        self.winner = winner_player
        self.result = result

    # ----- display --------------------------------------------------------

    def _show_board(self):
        print()
        print(self.board.render(self._style()))
        print("黑子(●): %s    白子(○): %s" % (self.player1.name, self.player2.name))
        print("当前回合: %s (%s)    已下 %d 手" % (
            self.current_player().name, self.current_piece, len(self.history)))

    # ----- main loop ------------------------------------------------------

    def run(self):
        """Run the interactive battle. Returns 'finished' or 'suspended'."""
        if self.finished:
            return "finished"
        if self.start_time is None:
            self.start_time = int(time.time())
        if self.game_id is None:
            self.game_id = self.db_manager.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, self.start_time)
            self._save_progress()
            self._log("对局开始 (编号 %s)" % self.game_id)
        else:
            self._log("对局继续 (编号 %s)" % self.game_id)
        print(self.HELP_TEXT)

        while True:
            self._show_board()
            try:
                raw = input("[%s] 请输入坐标或命令: " % self.current_player().name).strip()
            except (EOFError, KeyboardInterrupt):
                print()
                self._save_progress()
                print("对局已暂存，可通过“继续对局”恢复。")
                return "suspended"

            if not raw:
                continue
            command = raw.lower()

            if command in ("exit", "quit", "menu", "save"):
                self._save_progress()
                self._log("对局暂存退出")
                print("对局已暂存，可通过“继续对局”恢复。")
                return "suspended"

            if command in ("forfeit", "giveup", "resign"):
                loser = self.current_player()
                winner = self._player_for(WHITE if self.current_piece == BLACK else BLACK)
                self._log("%s 认输" % loser.name)
                self._finish(winner, "forfeit")
                print("%s 认输，%s 获胜！" % (loser.name, winner.name))
                return "finished"

            if command == "undo":
                if self.undo_last_move():
                    self._log("撤销上一步")
                    self._save_progress()
                    print("已撤销上一步。")
                else:
                    print("当前没有可撤销的步骤。")
                continue

            if command == "log":
                print("---- 操作日志 ----")
                for entry in self.operation_log:
                    print(entry)
                print("------------------")
                continue

            if command == "help":
                print(self.HELP_TEXT)
                continue

            pos = parse_position(raw)
            if pos is None:
                print("坐标格式错误，请使用如 A10 的格式（列 A-O，行 1-15）。")
                continue
            row, col = pos
            if not self._is_valid_move(row, col):
                print("该位置不可落子（超出棋盘或已是当前玩家的棋子）。")
                continue

            mover = self.current_player()
            replaced = self.board.grid[row][col]
            self._place(row, col)
            message = "%s 落子 %s" % (mover.name, format_position(row, col))
            if replaced is not None:
                message += "（替换了对方棋子）"
            self._log(message)

            if self._check_win(row, col):
                self._log("%s 五连获胜" % mover.name)
                self._show_board()
                self._finish(mover, "win")
                print("恭喜 %s 获胜！" % mover.name)
                return "finished"

            if len(self.history) % CACHE_INTERVAL == 0:
                self._save_progress()

            if self.board.is_full():
                self._finish(None, "draw")
                print("棋盘已满，双方平局。")
                return "finished"

            self._switch_turn()
            if self._has_four_threat(row, col):
                print("警告：%s 已形成四连且存在空位，对方请立即防守！" % mover.name)
