"""Gomoku (five in a row) battle module with DFS-based win and threat checks."""

import re
import time

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
SYMBOLS = {BLACK: "●", WHITE: "○"}
EMPTY_SYMBOL = "+"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
FLUSH_INTERVAL = 5
CELL_WIDTH = {"compact": 1, "standard": 2, "expanded": 4}
COORD_PATTERN = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")


def coordinate_to_text(row, col):
    """Convert a 0-based (row, col) into the display coordinate such as 'H8'."""
    return "%s%d" % (chr(ord("A") + col), row + 1)


def parse_coordinate_text(text):
    """Parse a coordinate such as 'A10' into a 0-based (row, col), or None."""
    if not isinstance(text, str):
        return None
    match = COORD_PATTERN.match(text.strip())
    if match is None:
        return None
    col = ord(match.group(1).upper()) - ord("A")
    row = int(match.group(2)) - 1
    if 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE:
        return (row, col)
    return None


class GomokuBoard:
    """15x15 board storing 'B' / 'W' stones or None."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def _dfs(self, row, col, dr, dc, color):
        """Depth-first walk counting consecutive stones of the same colour."""
        if not self.in_bounds(row, col) or self.grid[row][col] != color:
            return 0
        return 1 + self._dfs(row + dr, col + dc, dr, dc, color)

    def count_direction(self, row, col, dr, dc, color):
        return self._dfs(row + dr, col + dc, dr, dc, color)

    def _is_empty_end(self, row, col):
        return self.in_bounds(row, col) and self.grid[row][col] is None

    def longest_line(self, row, col, color):
        best = 1
        for dr, dc in DIRECTIONS:
            forward = self.count_direction(row, col, dr, dc, color)
            backward = self.count_direction(row, col, -dr, -dc, color)
            best = max(best, 1 + forward + backward)
        return best

    def threat_level(self, row, col, color):
        """Return (length, open_ends) of the strongest line through (row, col)."""
        best_length, best_open = 1, 0
        for dr, dc in DIRECTIONS:
            forward = self.count_direction(row, col, dr, dc, color)
            backward = self.count_direction(row, col, -dr, -dc, color)
            length = 1 + forward + backward
            open_ends = 0
            if self._is_empty_end(row + dr * (forward + 1), col + dc * (forward + 1)):
                open_ends += 1
            if self._is_empty_end(row - dr * (backward + 1), col - dc * (backward + 1)):
                open_ends += 1
            if (length, open_ends) > (best_length, best_open):
                best_length, best_open = length, open_ends
        return best_length, best_open


class GomokuGame:
    """A two-player gomoku match. Black is player1, White is player2."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard()
        self.moves = []
        self.current_color = BLACK
        self.last_move = None
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.is_draw = False
        self.operation_log = []

    # ------------------------------------------------------------------
    # basic helpers
    # ------------------------------------------------------------------
    def player_of(self, color):
        return self.player1 if color == BLACK else self.player2

    def current_player(self):
        return self.player_of(self.current_color)

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_display_style()

    def _parse_position(self, text):
        return parse_coordinate_text(text)

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) is None

    def _check_win(self, row, col):
        color = self.board.get_piece(row, col)
        if color is None:
            return False
        return self.board.longest_line(row, col, color) >= WIN_LENGTH

    def move_sequence_text(self):
        return " ".join(coordinate_to_text(r, c) for r, c, _ in self.moves)

    def board_state_text(self):
        return "/".join(
            "".join(cell or "." for cell in line) for line in self.board.grid
        )

    def _log(self, level, message):
        stamp = time.strftime("%H:%M:%S")
        self.operation_log.append("[%s] %s: %s" % (stamp, level, message))
        if self.game_id is not None:
            self.db_manager.add_log(self.game_id, level, message, int(time.time()))

    def _flush(self):
        if self.game_id is None:
            return
        sequence = self.move_sequence_text()
        self.db_manager.update_game_progress(self.game_id, len(self.moves), sequence)
        self.db_manager.add_snapshot(
            self.game_id, len(self.moves), self.board_state_text(), int(time.time())
        )

    # ------------------------------------------------------------------
    # lifecycle
    # ------------------------------------------------------------------
    def start(self):
        self.start_time = int(time.time())
        self.game_id = self.db_manager.create_game_record(
            "gomoku", self.player1.player_id, self.player2.player_id, self.start_time
        )
        self._log("INFO", "对局开始: %s(黑) vs %s(白)" % (self.player1.name, self.player2.name))

    def resume(self, game_id, move_tokens, start_time=None):
        """Restore an unfinished game by replaying its stored move sequence."""
        self.game_id = game_id
        self.start_time = start_time if start_time is not None else int(time.time())
        for token in move_tokens:
            pos = parse_coordinate_text(token)
            if pos is None or not self._is_valid_move(*pos):
                raise ValueError("无法恢复走法: %s" % token)
            self._place(*pos)
        self.last_move = None
        self._flush()
        self._log("INFO", "对局从异常中恢复，已重放 %d 手" % len(self.moves))

    def suspend(self):
        """Persist the current state so the battle can be continued later."""
        if self.finished or self.game_id is None:
            return
        self._flush()
        self._log("WARN", "对局暂存，等待恢复")

    def _place(self, row, col):
        color = self.current_color
        self.board.place_piece(row, col, color)
        self.moves.append((row, col, color))
        self.last_move = (row, col)
        self.current_color = WHITE if color == BLACK else BLACK

    def make_move(self, row, col):
        """Place a stone. Returns 'invalid', 'ok', 'win' or 'draw'."""
        if not self._is_valid_move(row, col):
            return "invalid"
        self._place(row, col)
        if len(self.moves) % FLUSH_INTERVAL == 0:
            self._flush()
        self._log("INFO", "落子 %s" % coordinate_to_text(row, col))
        if self._check_win(row, col):
            self._finish(self.player_of(self.board.get_piece(row, col)), False, "五连获胜")
            return "win"
        if self.board.is_full():
            self._finish(None, True, "棋盘已满")
            return "draw"
        return "ok"

    def undo(self):
        """Undo only the last move."""
        if self.finished or self.last_move is None:
            return False
        row, col = self.last_move
        color = self.board.get_piece(row, col)
        self.board.place_piece(row, col, None)
        self.moves.pop()
        self.current_color = color
        self.last_move = None
        self._log("INFO", "悔棋: 撤回 %s" % coordinate_to_text(row, col))
        self._flush()
        return True

    def forfeit(self):
        if self.finished:
            return False
        loser = self.current_player()
        self._log("INFO", "%s 认输" % loser.name)
        winner_color = WHITE if self.current_color == BLACK else BLACK
        self._finish(self.player_of(winner_color), False, "认输")
        return True

    def _finish(self, winner, draw, reason):
        self.finished = True
        self.winner = winner
        self.is_draw = draw
        if self.game_id is not None:
            winner_id = winner.player_id if winner else None
            self.db_manager.finish_game(
                self.game_id, winner_id, int(time.time()), len(self.moves),
                self.move_sequence_text(),
            )
            self._log("INFO", "对局结束: %s" % reason)

    # ------------------------------------------------------------------
    # display
    # ------------------------------------------------------------------
    def render(self, style=None):
        style = style or self._style()
        width = CELL_WIDTH.get(style, 2)
        header = "    " + "".join(chr(ord("A") + c).ljust(width) for c in range(BOARD_SIZE))
        lines = [header.rstrip()]
        for r in range(BOARD_SIZE):
            cells = []
            for c in range(BOARD_SIZE):
                piece = self.board.get_piece(r, c)
                symbol = SYMBOLS[piece] if piece else EMPTY_SYMBOL
                cells.append(symbol.ljust(width))
            lines.append("%3d " % (r + 1) + "".join(cells).rstrip())
        return "\n".join(lines)

    def display(self):
        print()
        print(self.render())
        print("黑棋(●): %s    白棋(○): %s" % (self.player1.name, self.player2.name))
        if not self.finished:
            print(
                "当前轮到: %s (%s)  已下 %d 手"
                % (self.current_player().name, SYMBOLS[self.current_color], len(self.moves))
            )
        if self.last_move is not None:
            print("上一步: %s" % coordinate_to_text(*self.last_move))

    def _show_threat(self, row, col):
        color = self.board.get_piece(row, col)
        length, open_ends = self.board.threat_level(row, col, color)
        name = self.player_of(color).name
        if length >= 4:
            print("威胁提示: %s 形成 %d 连 (%s)，对方必须立即防守！"
                  % (name, length, "活四" if open_ends == 2 else "冲四"))
        elif length == 3 and open_ends == 2:
            print("威胁提示: %s 形成活三，请注意防守。" % name)

    # ------------------------------------------------------------------
    # interaction loop
    # ------------------------------------------------------------------
    def run(self):
        if self.game_id is None:
            self.start()
        while not self.finished:
            self.display()
            player = self.current_player()
            symbol = SYMBOLS[self.current_color]
            text = input(
                "[%s(%s)] 请输入落子坐标(如 H8)，或 undo(悔棋) / forfeit(认输) / save(保存退出): "
                % (player.name, symbol)
            ).strip()
            command = text.lower()
            if command in ("save", "quit", "exit", "q"):
                self.suspend()
                print("对局已保存，可在【继续对局】中恢复。")
                return "suspended"
            if command in ("undo", "悔棋"):
                if self.undo():
                    print("已悔棋。")
                else:
                    print("当前无法悔棋：只能撤销上一步，且当前没有可撤销的落子。")
                continue
            if command in ("forfeit", "resign", "认输"):
                self.forfeit()
                continue
            pos = self._parse_position(text)
            if pos is None:
                print("输入格式错误：请使用“列字母+行号”格式，例如 H8（列 A-O，行 1-15）。")
                continue
            if not self._is_valid_move(*pos):
                print("该位置超出棋盘或已有棋子，请重新选择。")
                continue
            result = self.make_move(*pos)
            if result == "ok":
                self._show_threat(*pos)
        self.display()
        if self.winner is not None:
            print("对局结束：%s 获胜！" % self.winner.name)
        elif self.is_draw:
            print("对局结束：平局。")
        return "finished"
