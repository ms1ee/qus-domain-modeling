"""Gomoku (five-in-a-row) battle module."""
import re
import time

from utils.board_render import render_gomoku

EMPTY = 0
BLACK = 1
WHITE = 2
BOARD_SIZE = 15
WIN_LENGTH = 5
SYNC_INTERVAL = 5
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
_POSITION_RE = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")


def position_label(row, col):
    return "%s%d" % (chr(ord("A") + col), row + 1)


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        if 0 <= row < self.size and 0 <= col < self.size:
            return self.grid[row][col]
        return None

    def reset(self):
        self.grid = [[EMPTY] * self.size for _ in range(self.size)]


class GomokuGame:
    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1          # plays Black, moves first
        self.player2 = player2          # plays White
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard()
        self.current_piece = BLACK
        self.history = []               # (row, col, previous_piece, piece)
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.can_undo = False
        self.operation_log = []

    # ----------------------------------------------------------- bookkeeping
    def _log(self, text):
        self.operation_log.append("[%s] %s" % (time.strftime("%H:%M:%S"), text))

    def _style(self):
        return self.config.get("board_style", "standard") if self.config else "standard"

    def current_player(self):
        return self.player1 if self.current_piece == BLACK else self.player2

    def _opponent_of(self, player):
        return self.player2 if player is self.player1 else self.player1

    def move_sequence(self):
        return " ".join("%d,%d,%d" % (r, c, p) for r, c, _, p in self.history)

    def start(self):
        if self.game_id is None:
            self.start_time = time.time()
            self.game_id = self.db.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, self.start_time
            )
            self._log("对局开始 / Battle started")
        return self.game_id

    def resume(self, game_id, move_sequence):
        """Rebuild the board from a cached move sequence (crash recovery)."""
        self.game_id = game_id
        for token in (move_sequence or "").split():
            parts = token.split(",")
            if len(parts) != 3:
                continue
            try:
                row, col, piece = int(parts[0]), int(parts[1]), int(parts[2])
            except ValueError:
                continue
            if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
                continue
            previous = self.board.get_piece(row, col)
            self.board.place_piece(row, col, piece)
            self.history.append((row, col, previous, piece))
            self.current_piece = WHITE if piece == BLACK else BLACK
        self.can_undo = False
        self._log("对局已从日志恢复 / Battle recovered from log (%d moves)" % len(self.history))

    def sync_progress(self):
        if self.game_id is not None and not self.finished:
            self.db.update_game_progress(self.game_id, len(self.history), self.move_sequence())

    def suspend(self):
        self.sync_progress()
        self._log("对局暂存 / Battle suspended")

    # ------------------------------------------------------------- rules
    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        match = _POSITION_RE.match(text.strip())
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        """A move is valid only on an in-bounds, unoccupied point."""
        if self.finished:
            return False
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return False
        return self.board.grid[row][col] == EMPTY

    def _is_valid_replacement(self, row, col):
        """Explicit replacement: an in-bounds point holding an opponent piece."""
        if self.finished:
            return False
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return False
        cell = self.board.grid[row][col]
        return cell != EMPTY and cell != self.current_piece

    def _dfs_count(self, row, col, dr, dc, piece):
        """Depth-first walk counting consecutive pieces of `piece` in one direction."""
        nr, nc = row + dr, col + dc
        if not (0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE):
            return 0
        if self.board.grid[nr][nc] != piece:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, piece)

    def _line_length(self, row, col, dr, dc, piece):
        return 1 + self._dfs_count(row, col, dr, dc, piece) + self._dfs_count(row, col, -dr, -dc, piece)

    def _max_line(self, row, col):
        piece = self.board.grid[row][col]
        if piece == EMPTY:
            return 0
        return max(self._line_length(row, col, dr, dc, piece) for dr, dc in DIRECTIONS)

    def _check_win(self, row, col):
        return self._max_line(row, col) >= WIN_LENGTH

    def _threat_message(self, row, col):
        length = self._max_line(row, col)
        if length >= WIN_LENGTH - 1:
            return "⚠ 四连预警 / Four-in-a-row warning: one more move wins!"
        if length == 3:
            return "提示 / Note: three in a row formed."
        return ""

    def _finish(self, winner):
        self.finished = True
        self.winner = winner
        if self.game_id is not None:
            self.db.finish_game(
                self.game_id,
                winner.player_id if winner else None,
                time.time(),
                len(self.history),
                self.move_sequence(),
            )
        self._log("对局结束 / Battle finished, winner: %s" % (winner.name if winner else "none"))

    # ---------------------------------------------------------- actions
    def play_move(self, row, col, replace=False):
        """Place the current side's piece. Returns (success, message).

        Occupied points are rejected unless replace=True, in which case an
        opponent piece on the point is replaced.
        """
        if self.finished:
            return False, "对局已结束 / The game is over."
        if self.game_id is None:
            self.start()
        if replace:
            valid = self._is_valid_replacement(row, col)
        else:
            valid = self._is_valid_move(row, col)
        if not valid:
            return False, "非法落子：坐标越界、重复落子或该位置已有棋子 / Invalid move."
        piece = self.current_piece
        mover = self.current_player()
        previous = self.board.get_piece(row, col)
        self.board.place_piece(row, col, piece)
        self.history.append((row, col, previous, piece))
        self.can_undo = True
        label = position_label(row, col)
        self._log("%s 落子 %s / %s plays %s" % (mover.name, label, mover.name, label))

        if self._check_win(row, col):
            self._finish(mover)
            return True, "%s 五连获胜！/ %s wins with five in a row!" % (mover.name, mover.name)

        self.current_piece = WHITE if piece == BLACK else BLACK
        message = "%s 落子于 %s" % (mover.name, label)
        warning = self._threat_message(row, col)
        if warning:
            message += "\n" + warning
        if len(self.history) % SYNC_INTERVAL == 0:
            self.sync_progress()
        return True, message

    def undo(self):
        """Undo the last move only."""
        if self.finished:
            return False, "对局已结束，无法撤销 / Cannot undo after the game ended."
        if not self.history:
            return False, "没有可撤销的落子 / Nothing to undo."
        if not self.can_undo:
            return False, "只能撤销最后一步 / Only the last move can be undone."
        row, col, previous, piece = self.history.pop()
        self.board.place_piece(row, col, previous)
        self.current_piece = piece
        self.can_undo = False
        self._log("撤销 %s / Undo %s" % (position_label(row, col), position_label(row, col)))
        self.sync_progress()
        return True, "已撤销最后一步 / Last move undone."

    def forfeit(self, player=None):
        """Forfeit the game. Defaults to the player to move."""
        if self.finished:
            return False, "对局已结束 / The game is over."
        if self.game_id is None:
            self.start()
        loser = player or self.current_player()
        winner = self._opponent_of(loser)
        self._log("%s 认输 / %s forfeits" % (loser.name, loser.name))
        self._finish(winner)
        return True, "%s 认输，%s 获胜 / %s forfeits, %s wins." % (
            loser.name, winner.name, loser.name, winner.name)

    # ------------------------------------------------------------ UI loop
    def _show_status(self):
        mark = "●" if self.current_piece == BLACK else "○"
        print("当前落子: %s (%s)  已下 %d 手" % (self.current_player().name, mark, len(self.history)))
        for entry in self.operation_log[-3:]:
            print("  " + entry)

    def run(self):
        """Interactive battle loop. Returns the winner Player, or None if suspended."""
        self.start()
        print("输入坐标落子(如 H8)，命令: replace H8(替换对方棋子) / undo(撤销) / forfeit(认输) / save(暂存退出)")
        while not self.finished:
            print(render_gomoku(self.board.grid, self._style()))
            self._show_status()
            try:
                text = input("> ").strip()
            except (EOFError, KeyboardInterrupt):
                self.suspend()
                print("\n对局已暂存 / Battle saved.")
                return None
            command = text.lower()
            if command in ("save", "quit", "exit", "q"):
                self.suspend()
                print("对局已保存，可在'继续对局'中恢复。")
                return None
            if command in ("undo", "u"):
                _, message = self.undo()
            elif command in ("forfeit", "resign"):
                try:
                    confirm = input("确认认输? (y/n): ").strip().lower()
                except (EOFError, KeyboardInterrupt):
                    confirm = "n"
                if confirm == "y":
                    _, message = self.forfeit()
                else:
                    message = "已取消认输。"
            elif command.startswith("replace "):
                position = self._parse_position(text[8:])
                if position is None:
                    message = "坐标格式错误，请输入如 replace H8。"
                else:
                    _, message = self.play_move(*position, replace=True)
            else:
                position = self._parse_position(text)
                if position is None:
                    message = "坐标格式错误，请输入如 H8 的坐标 (A-O, 1-15)。"
                else:
                    _, message = self.play_move(*position)
            print(message)
        print(render_gomoku(self.board.grid, self._style()))
        print("对局结束，胜者: %s" % (self.winner.name if self.winner else "无"))
        return self.winner
