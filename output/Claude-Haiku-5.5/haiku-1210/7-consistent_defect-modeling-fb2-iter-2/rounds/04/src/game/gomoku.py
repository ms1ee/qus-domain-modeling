"""Gomoku (five-in-a-row) battle module."""
import re
import time

BOARD_SIZE = 15
WIN_LENGTH = 5
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
EMPTY_SYMBOL = "+"
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○"}
COLOR_NAMES = {BLACK: "黑子", WHITE: "白子"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
FLUSH_INTERVAL = 5
_POSITION_PATTERN = re.compile(r"\s*([A-Oa-o])\s*(\d{1,2})\s*")


def opposite_color(color):
    return WHITE if color == BLACK else BLACK


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.columns

    def place_piece(self, row, col, piece):
        """Place a piece (or clear the cell when piece is None)."""
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        separator = {"compact": " ", "standard": "  ", "expanded": "   "}.get(style, "  ")
        lines = ["   " + separator.join(COLUMN_LETTERS[: self.columns])]
        for r in range(self.rows):
            cells = [PIECE_SYMBOLS.get(self.grid[r][c], EMPTY_SYMBOL) for c in range(self.columns)]
            lines.append(f"{r + 1:>2} " + separator.join(cells))
            if style == "expanded" and r < self.rows - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame:
    game_type = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1          # black
        self.player2 = player2          # white
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard(BOARD_SIZE)
        self.win_threshold = WIN_LENGTH
        self.current_turn = BLACK
        self.status = "ready"
        self.game_id = None
        self.start_time = None
        self.moves = []
        self.winner = None
        self.draw = False
        self.can_undo = False
        self.unsaved_count = 0
        self.operation_log = []
        self.warning = ""

    # ----- helpers -----
    def _player_for_color(self, color):
        return self.player1 if color == BLACK else self.player2

    @staticmethod
    def _token(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _move_sequence(self):
        return " ".join(move["token"] for move in self.moves)

    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into 0-based (row, col), or None if invalid."""
        if not isinstance(text, str):
            return None
        match = _POSITION_PATTERN.fullmatch(text)
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        """A normal move must be inside the board and onto an empty cell (repeated/occupied moves are rejected)."""
        if not self.board.in_bounds(row, col):
            return False
        if self.board.get_piece(row, col) is not None:
            return False
        return True

    def _is_valid_replacement(self, row, col):
        """Explicit replacement: place on an occupied cell holding the opponent's piece."""
        if not self.board.in_bounds(row, col):
            return False
        occupant = self.board.get_piece(row, col)
        return occupant is not None and occupant != self.current_turn

    def _count_direction(self, row, col, dr, dc, piece, visited):
        """DFS that counts consecutive same-colour pieces in one direction."""
        r, c = row + dr, col + dc
        if (not self.board.in_bounds(r, c) or (r, c) in visited
                or self.board.get_piece(r, c) != piece):
            return 0
        visited.add((r, c))
        return 1 + self._count_direction(r, c, dr, dc, piece, visited)

    def _line_length(self, row, col, dr, dc, piece=None):
        piece = piece if piece is not None else self.board.get_piece(row, col)
        if piece is None:
            return 0
        visited = {(row, col)}
        return (1 + self._count_direction(row, col, dr, dc, piece, visited)
                + self._count_direction(row, col, -dr, -dc, piece, visited))

    def _check_win(self, row, col):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        return any(self._line_length(row, col, dr, dc, piece) >= self.win_threshold
                   for dr, dc in DIRECTIONS)

    def _has_open_four(self, row, col):
        """Pre-check: a four-in-a-row with at least one open end (one move from winning)."""
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            if self._line_length(row, col, dr, dc, piece) != self.win_threshold - 1:
                continue
            for sign in (1, -1):
                r, c = row, col
                while (self.board.in_bounds(r + sign * dr, c + sign * dc)
                       and self.board.get_piece(r + sign * dr, c + sign * dc) == piece):
                    r += sign * dr
                    c += sign * dc
                nr, nc = r + sign * dr, c + sign * dc
                if self.board.in_bounds(nr, nc) and self.board.get_piece(nr, nc) is None:
                    return True
        return False

    def _log(self, operation):
        now = time.time()
        self.operation_log.append((now, operation))
        if self.game_id is not None:
            self.db.log_operation(self.game_id, operation, now)

    def _maybe_flush(self):
        if self.unsaved_count >= FLUSH_INTERVAL:
            self.save_progress()

    def save_progress(self):
        """Flush the move sequence to the database (real-time battle logging)."""
        if self.game_id is None or self.status != "in_progress":
            return
        self.db.update_game_progress(self.game_id, len(self.moves), self._move_sequence())
        self.unsaved_count = 0

    def _finish(self):
        if self.game_id is None:
            return
        winner_id = self._player_for_color(self.winner).player_id if self.winner else None
        self.db.finish_game(self.game_id, winner_id, time.time(), len(self.moves),
                            self._move_sequence())
        self.unsaved_count = 0

    def _apply_placement(self, row, col):
        color = self.current_turn
        replaced = self.board.get_piece(row, col)
        self.board.place_piece(row, col, color)
        self.moves.append({"row": row, "col": col, "color": color, "replaced": replaced,
                           "token": self._token(row, col), "timestamp": time.time()})
        self.can_undo = True
        if self._check_win(row, col):
            self.winner = color
            self.status = "finished"
            return "win"
        self.current_turn = opposite_color(color)
        if self.board.is_full():
            self.draw = True
            self.status = "finished"
            return "draw"
        return "continue"

    # ----- lifecycle -----
    def start(self):
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.game_type, self.player1.player_id, self.player2.player_id, self.start_time)
        self.status = "in_progress"

    def resume(self, game_id, move_tokens, start_time=None):
        """Restore an unfinished battle by replaying its recorded moves."""
        self.game_id = game_id
        self.start_time = start_time
        self.status = "in_progress"
        for token in move_tokens:
            pos = self._parse_position(token)
            if pos is None or not (self._is_valid_move(*pos) or self._is_valid_replacement(*pos)):
                break
            outcome = self._apply_placement(*pos)
            if outcome != "continue":
                break
        if self.status == "finished":
            self._finish()

    def place_piece_at(self, row, col, replace=False):
        """Place the current colour's piece. Returns (success, message).
        Occupied cells are rejected unless replace=True, which replaces an opponent piece."""
        if self.status != "in_progress":
            return False, "对局已结束，无法落子。"
        valid = self._is_valid_replacement(row, col) if replace else self._is_valid_move(row, col)
        if not valid:
            return False, "落子无效：坐标超出棋盘、该位置已有棋子或为己方棋子。"
        outcome = self._apply_placement(row, col)
        self.unsaved_count += 1
        last = self.moves[-1]
        message = f"{COLOR_NAMES[last['color']]} 落子于 {last['token']}"
        if outcome == "win":
            self._finish()
            return True, message + f"，{COLOR_NAMES[last['color']]}连成五子，获胜！"
        if outcome == "draw":
            self._finish()
            return True, message + "，棋盘已满，和棋。"
        if self._has_open_four(row, col):
            self.warning = (f"警告：{COLOR_NAMES[last['color']]}已形成四连，"
                            f"{COLOR_NAMES[self.current_turn]}必须立即防守！")
        self._maybe_flush()
        return True, message

    def undo(self):
        """Undo only the last move."""
        if self.status != "in_progress":
            return False, "对局已结束，无法撤销。"
        if not self.can_undo or not self.moves:
            return False, "只能撤销上一步落子。"
        last = self.moves.pop()
        self.board.place_piece(last["row"], last["col"], last["replaced"])
        self.current_turn = last["color"]
        self.can_undo = False
        self._log("undo")
        self.unsaved_count += 1
        self._maybe_flush()
        return True, "已撤销上一步落子。"

    def forfeit(self, color=None):
        """The given colour (default: side to move) forfeits."""
        if self.status != "in_progress":
            return False, "对局已结束。"
        color = color or self.current_turn
        self.winner = opposite_color(color)
        self.status = "finished"
        self._log("forfeit")
        self._finish()
        return True, f"{COLOR_NAMES[color]}认输，{COLOR_NAMES[self.winner]}获胜。"

    def result_text(self):
        if self.winner:
            return f"对局结束：{COLOR_NAMES[self.winner]}（{self._player_for_color(self.winner).name}）获胜！"
        if self.draw:
            return "对局结束：和棋。"
        return "对局已存档，可通过 Continue Battle 继续。"

    # ----- console interaction -----
    def play(self):
        """Interactive loop. Returns 'finished' or 'saved'."""
        style = self.config.board_display_style
        print(f"\n===== 五子棋对局 #{self.game_id} =====")
        print(f"黑子(●): {self.player1.name}    白子(○): {self.player2.name}")
        try:
            while self.status == "in_progress":
                print(self.board.render(style))
                if self.moves:
                    print(f"上一步: {self.moves[-1]['token']}")
                if self.warning:
                    print(self.warning)
                    self.warning = ""
                color = self.current_turn
                raw = input(f"[{COLOR_NAMES[color]} {self._player_for_color(color).name}] "
                            "请输入坐标(如 A10)，u撤销 f认输 q存档退出: ").strip()
                command = raw.lower()
                if command == "q":
                    self.save_progress()
                    print("对局已存档。")
                    return "saved"
                if command == "f":
                    _, message = self.forfeit()
                    print(message)
                    break
                if command == "u":
                    _, message = self.undo()
                    print(message)
                    continue
                pos = self._parse_position(raw)
                if pos is None:
                    print("坐标格式错误，请输入如 A10 的格式（列 A-O，行 1-15）。")
                    continue
                replace = False
                if not self._is_valid_move(*pos) and self._is_valid_replacement(*pos):
                    answer = input("该位置已有对方棋子，是否替换？(y/n): ").strip().lower()
                    if answer != "y":
                        continue
                    replace = True
                ok, message = self.place_piece_at(pos[0], pos[1], replace=replace)
                print(message)
        except (EOFError, KeyboardInterrupt):
            print()
            self.save_progress()
            return "saved"
        print(self.board.render(style))
        print(self.result_text())
        return "finished"
