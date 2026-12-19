"""Gomoku (five-in-a-row) battle module."""

import logging
import re
import time

BOARD_SIZE = 15
WIN_LENGTH = 5
PERSIST_INTERVAL = 5
EMPTY_CELL = "+"
BLACK_STONE = "●"
WHITE_STONE = "○"
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
STONE_ALIASES = {
    "B": BLACK_STONE, "X": BLACK_STONE, BLACK_STONE: BLACK_STONE,
    "W": WHITE_STONE, "O": WHITE_STONE, WHITE_STONE: WHITE_STONE,
}
LINE_DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
_POSITION_RE = re.compile(r"^([A-Oa-o])(\d{1,2})$")
HELP_TEXT = (
    "命令 / Commands: 坐标如 H8 落子 | U 悔棋(撤销上一步) | "
    "F 认输 | Q 暂停并保存 | H 帮助"
)
logger = logging.getLogger("gomoku")


class GomokuBoard:
    """15x15 Gomoku board. grid[row][col] holds a stone or None."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a stone ('●'/'○' or aliases B/W); None clears the cell."""
        if not self.in_bounds(row, col):
            raise ValueError("position outside the board")
        if piece is None:
            self.grid[row][col] = None
            return
        if piece not in STONE_ALIASES:
            raise ValueError(f"unknown stone: {piece!r}")
        self.grid[row][col] = STONE_ALIASES[piece]

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        cell_width = {"compact": 1, "expanded": 3}.get(style, 2)
        columns = COLUMN_LETTERS[:self.size]
        lines = ["   " + "".join(letter.ljust(cell_width) for letter in columns)]
        for r in range(self.size):
            cells = "".join(
                (self.grid[r][c] or EMPTY_CELL).ljust(cell_width) for c in range(self.size)
            )
            lines.append(f"{r + 1:>2} {cells}".rstrip())
        return "\n".join(lines)


class GomokuGame:
    """Two-player Gomoku match with DFS-based win and threat detection."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1          # plays black stones (first)
        self.player2 = player2          # plays white stones
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard(BOARD_SIZE)
        self.moves = []                 # list of (row, col, stone)
        self.game_id = None
        self.start_time = None
        self.current_stone = BLACK_STONE
        self.winner = None
        self.finished = False
        self.can_undo = False
        self.operation_log = []

    # ----- basic helpers -----
    def _player_for(self, stone):
        return self.player1 if stone == BLACK_STONE else self.player2

    @staticmethod
    def _other_stone(stone):
        return WHITE_STONE if stone == BLACK_STONE else BLACK_STONE

    @staticmethod
    def _move_text(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def move_sequence_text(self):
        return " ".join(self._move_text(r, c) for r, c, _ in self.moves)

    def _record_operation(self, text):
        self.operation_log.append(f"{time.strftime('%H:%M:%S')} {text}")
        logger.info("game=%s %s", self.game_id, text)

    def _ensure_record(self):
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, self.start_time
            )

    def persist(self):
        """Cache the current move sequence to the database."""
        if self.game_id is None or self.finished:
            return
        self.db.save_progress(self.game_id, self.move_sequence_text(), len(self.moves))

    def _finish(self, winner_player):
        self.finished = True
        self.winner = winner_player
        self.can_undo = False
        self._ensure_record()
        winner_id = winner_player.player_id if winner_player else None
        self.db.finish_game(self.game_id, winner_id, int(time.time()),
                            len(self.moves), self.move_sequence_text())

    def render_board(self):
        style = self.config.get_board_style() if self.config is not None else "standard"
        return self.board.render(style)

    # ----- coordinate and validity checks -----
    def _parse_position(self, text):
        """Parse 'A10' style coordinates into 0-based (row, col); None if invalid."""
        if not isinstance(text, str):
            return None
        match = _POSITION_RE.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not 0 <= row < BOARD_SIZE:
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) is None

    # ----- DFS line detection -----
    def _dfs_line(self, row, col, dr, dc, stone, visited=None):
        """Depth-first walk along the line (dr, dc) counting connected stones."""
        if visited is None:
            visited = set()
        visited.add((row, col))
        total = 1
        for sign in (1, -1):
            nr, nc = row + sign * dr, col + sign * dc
            if (self.board.in_bounds(nr, nc) and (nr, nc) not in visited
                    and self.board.get_piece(nr, nc) == stone):
                total += self._dfs_line(nr, nc, dr, dc, stone, visited)
        return total

    def _check_win(self, row, col):
        stone = self.board.get_piece(row, col)
        if stone is None:
            return False
        for dr, dc in LINE_DIRECTIONS:
            if self._dfs_line(row, col, dr, dc, stone) >= WIN_LENGTH:
                return True
        return False

    def scan_threats(self, stone):
        """Pre-check threatening lines of `stone`: returns [(length, open_ends)]."""
        threats = []
        for r in range(self.board.size):
            for c in range(self.board.size):
                if self.board.get_piece(r, c) != stone:
                    continue
                for dr, dc in LINE_DIRECTIONS:
                    pr, pc = r - dr, c - dc
                    if self.board.in_bounds(pr, pc) and self.board.get_piece(pr, pc) == stone:
                        continue  # not the start of a run
                    length = self._dfs_line(r, c, dr, dc, stone)
                    if length < 3:
                        continue
                    open_ends = 0
                    for er, ec in ((r - dr, c - dc), (r + length * dr, c + length * dc)):
                        if self.board.in_bounds(er, ec) and self.board.get_piece(er, ec) is None:
                            open_ends += 1
                    threats.append((length, open_ends))
        return threats

    def describe_threats(self, stone):
        threats = self.scan_threats(stone)
        name = self._player_for(stone).name
        if any(length >= 4 and open_ends >= 1 for length, open_ends in threats):
            return f"警告：{name} 形成冲四/活四威胁，请注意防守！"
        if any(length == 3 and open_ends == 2 for length, open_ends in threats):
            return f"注意：{name} 存在活三威胁。"
        return None

    # ----- moves -----
    def _apply_move(self, row, col):
        stone = self.current_stone
        self.board.place_piece(row, col, stone)
        self.moves.append((row, col, stone))
        self.can_undo = True
        self._record_operation(f"{self._player_for(stone).name} {stone} {self._move_text(row, col)}")
        if self._check_win(row, col):
            self._finish(self._player_for(stone))
        elif self.board.is_full():
            self._finish(None)
        else:
            self.current_stone = self._other_stone(stone)

    def play_move(self, row, col):
        if not self._is_valid_move(row, col):
            return False
        self._ensure_record()
        self._apply_move(row, col)
        if not self.finished and len(self.moves) % PERSIST_INTERVAL == 0:
            self.persist()
        return True

    def undo(self):
        """Undo only the last move."""
        if self.finished or not self.can_undo or not self.moves:
            return False
        row, col, stone = self.moves.pop()
        self.board.place_piece(row, col, None)
        self.current_stone = stone
        self.can_undo = False
        self._record_operation(f"undo {self._move_text(row, col)}")
        self.persist()
        return True

    def forfeit(self, stone=None):
        if self.finished:
            return False
        loser = stone or self.current_stone
        winner = self._player_for(self._other_stone(loser))
        self._record_operation(f"{self._player_for(loser).name} forfeits")
        self._finish(winner)
        return True

    def resume(self, game_id):
        """Restore an unfinished battle by replaying its stored move sequence."""
        record = self.db.get_game(game_id)
        if record is None or record["status"] != "ongoing":
            raise ValueError("该对局不存在或已结束")
        if record["game_type"] != "gomoku":
            raise ValueError("对局类型不匹配")
        self.game_id = record["game_id"]
        self.start_time = record["start_time"]
        for token in (record["move_sequence"] or "").split():
            position = self._parse_position(token)
            if position is None or not self._is_valid_move(*position):
                raise ValueError(f"存档走法无效: {token}")
            self._apply_move(*position)
        self.can_undo = False
        return self

    # ----- interaction -----
    def _result_text(self):
        if self.winner is None:
            return "对局结束：平局。"
        return f"对局结束，胜者：{self.winner.name}"

    def _handle_input(self, raw):
        upper = raw.upper()
        if upper in ("Q", "QUIT"):
            return "quit"
        if upper in ("U", "UNDO"):
            if self.undo():
                print("已悔棋（撤销上一步）。")
            else:
                print("当前无法悔棋：只能撤销最后一步。")
            return None
        if upper in ("F", "FORFEIT", "RESIGN"):
            answer = input("确认认输? (y/n): ").strip().lower()
            if answer == "y":
                self.forfeit()
            return None
        if upper in ("H", "HELP"):
            print(HELP_TEXT)
            return None
        position = self._parse_position(raw)
        if position is None:
            print("坐标格式错误，请输入如 A10 的坐标（列 A-O，行 1-15）。")
            return None
        row, col = position
        if self.board.get_piece(row, col) is not None:
            print("该位置已有棋子，请重新选择。")
            return None
        if not self.play_move(row, col):
            print("落子失败，请重试。")
            return None
        if not self.finished:
            warning = self.describe_threats(self._other_stone(self.current_stone))
            if warning:
                print(warning)
        return None

    def run(self):
        """Interactive game loop. Returns the winning Player, or None."""
        self._ensure_record()
        print(f"\n===== 五子棋 Gomoku =====")
        print(f"黑子●: {self.player1.name}    白子○: {self.player2.name}")
        print(HELP_TEXT)
        try:
            while not self.finished:
                print(self.render_board())
                stone = self.current_stone
                raw = input(f"[{self._player_for(stone).name} {stone}] 请输入坐标: ").strip()
                if self._handle_input(raw) == "quit":
                    print("对局已暂停并保存，可通过'继续对局'恢复。")
                    break
        finally:
            if not self.finished:
                self.persist()
        if self.finished:
            print(self.render_board())
            print(self._result_text())
        return self.winner
