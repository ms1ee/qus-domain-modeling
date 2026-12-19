"""Gomoku (five-in-a-row) battle module."""
from __future__ import annotations

import re
import time

from utils.logger import record_operation

BOARD_SIZE = 15
BLACK = 1
WHITE = 2
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
WIN_LENGTH = 5
THREAT_LENGTH = 4
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○"}
EMPTY_SYMBOL = "+"
SAVE_INTERVAL = 5
POSITION_PATTERN = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")
EXIT_COMMANDS = ("exit", "quit", "q", "退出", "save")
UNDO_COMMANDS = ("undo", "u", "悔棋")
FORFEIT_COMMANDS = ("giveup", "forfeit", "resign", "认输")


class GomokuBoard:
    """15x15 board. grid[row][col] is BLACK, WHITE or None (empty)."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        """Place a piece; None, 0 or '' clears the cell."""
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of board: {row}, {col}")
        self.grid[row][col] = piece if piece not in (None, 0, "") else None

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_empty(self, row, col):
        return self.grid[row][col] is None

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, spacing=1):
        sep = " " * spacing
        lines = ["   " + sep.join(COLUMN_LETTERS[:self.size])]
        for r in range(self.size):
            cells = [PIECE_SYMBOLS.get(self.grid[r][c], EMPTY_SYMBOL) for c in range(self.size)]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
        return "\n".join(lines)


class GomokuGame:
    """A Gomoku match between player1 (Black, first) and player2 (White)."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard()
        self.moves = []  # list of (row, col, color)
        self.current_color = BLACK
        self.game_id = None
        self.start_time = None
        self.last_move = None
        self.last_warnings = []
        self.operation_log = []
        self.winner = None
        self.finished = False
        self.draw = False

    # ----- basic helpers -----------------------------------------------------
    def player_of(self, color):
        return self.player1 if color == BLACK else self.player2

    def current_player(self):
        return self.player_of(self.current_color)

    @staticmethod
    def _opposite(color):
        return WHITE if color == BLACK else BLACK

    def _log_path(self):
        return getattr(self.config, "operation_log_path", None)

    def _log(self, message):
        line = record_operation(f"gomoku game={self.game_id} {message}", self._log_path())
        self.operation_log.append(line)

    def _token(self, row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def move_sequence(self):
        return ",".join(self._token(r, c) for r, c, _ in self.moves)

    def _ensure_record(self):
        if self.game_id is None and self.db is not None:
            self.start_time = int(time.time())
            self.game_id = self.db.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, self.start_time)

    def save_progress(self):
        """Flush the current state to the database (cache of every few moves)."""
        if self.db is None or self.finished:
            return
        self._ensure_record()
        self.db.update_progress(self.game_id, len(self.moves), self.move_sequence())

    # ----- coordinate and rule checks ----------------------------------------
    def _parse_position(self, text):
        """Parse 'A10' (column letter A-O, row number 1-15) into (row, col), or None."""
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

    def _is_valid_move(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        return self.board.is_empty(row, col)

    def _dfs_count(self, row, col, dr, dc, color):
        """Depth-first walk from (row, col) in one direction counting same-colour stones."""
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.grid[nr][nc] != color:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, color)

    def _line_length(self, row, col, dr, dc):
        color = self.board.grid[row][col]
        return (1 + self._dfs_count(row, col, dr, dc, color)
                + self._dfs_count(row, col, -dr, -dc, color))

    def _max_line(self, row, col):
        if self.board.grid[row][col] is None:
            return 0
        return max(self._line_length(row, col, dr, dc) for dr, dc in DIRECTIONS)

    def _check_win(self, row, col):
        """True if the stone at (row, col) completes five or more in a row."""
        return self._max_line(row, col) >= WIN_LENGTH

    def _threat_warnings(self, row, col):
        """DFS pre-check of lines formed by the stone just placed."""
        warnings = []
        for dr, dc in DIRECTIONS:
            length = self._line_length(row, col, dr, dc)
            if THREAT_LENGTH <= length < WIN_LENGTH:
                warnings.append(f"提示：该子形成{length}连，对手需立即防守！")
        return warnings

    # ----- state changes ------------------------------------------------------
    def make_move(self, row, col):
        """Place the current player's stone. Returns False if the move is illegal."""
        if self.finished or not self._is_valid_move(row, col):
            return False
        color = self.current_color
        self.board.place_piece(row, col, color)
        self.moves.append((row, col, color))
        self.last_move = (row, col, color)
        self._log(f"move {self._token(row, col)} by {self.player_of(color).name}")
        self.last_warnings = self._threat_warnings(row, col)

        if self._check_win(row, col):
            self._finish(self.player_of(color))
        elif self.board.is_full():
            self._finish(None)
        else:
            self.current_color = self._opposite(color)
            if len(self.moves) % SAVE_INTERVAL == 0:
                self.save_progress()
        return True

    def undo(self):
        """Undo only the last move. Returns False if no undo is possible."""
        if self.finished or self.last_move is None:
            return False
        row, col, color = self.last_move
        self.board.place_piece(row, col, None)
        self.moves.pop()
        self.current_color = color
        self.last_move = None
        self.last_warnings = []
        self._log(f"undo {self._token(row, col)}")
        self.save_progress()
        return True

    def forfeit(self):
        """The current player gives up; the opponent wins."""
        if self.finished:
            return
        loser = self.current_player()
        self._log(f"{loser.name} forfeited")
        self._finish(self.player_of(self._opposite(self.current_color)))

    def _finish(self, winner):
        self.finished = True
        self.winner = winner
        self.draw = winner is None
        self._log("game finished: " + ("draw" if self.draw else f"winner {winner.name}"))
        self._ensure_record()
        self.db.finish_game(self.game_id, winner.player_id if winner else None,
                            int(time.time()), len(self.moves), self.move_sequence())

    def resume_from_record(self, game_id, move_sequence):
        """Restore an unfinished game by replaying its stored move sequence."""
        self.game_id = game_id
        for token in [t for t in (move_sequence or "").split(",") if t]:
            pos = self._parse_position(token)
            if pos is None or not self.make_move(*pos):
                raise ValueError(f"illegal move in record: {token}")

    # ----- user interaction ---------------------------------------------------
    def render_board(self):
        spacing = self.config.get_cell_spacing() if self.config is not None else 1
        return self.board.render(spacing)

    def _status_line(self):
        player = self.current_player()
        symbol = PIECE_SYMBOLS[self.current_color]
        return (f"第 {len(self.moves) + 1} 手 | 轮到 {player.name}（{symbol}）| "
                f"黑 {self.player1.name}● 白 {self.player2.name}○")

    def _announce_result(self, output_func):
        if self.winner is None:
            output_func("对局结束：平局。")
        else:
            output_func(f"对局结束：{self.winner.name} 获胜！")

    def play(self, input_func=input, output_func=print):
        """Run the interactive loop. Returns 'finished' or 'suspended'."""
        self._ensure_record()
        output_func("五子棋对局开始！输入坐标（如 H8）落子。命令：undo 悔棋，giveup 认输，exit 暂存退出。")
        while not self.finished:
            output_func(self.render_board())
            output_func(self._status_line())
            try:
                raw = input_func(f"[{self.current_player().name}] 请输入落子坐标: ").strip()
            except (EOFError, KeyboardInterrupt):
                output_func("\n检测到中断，对局已保存。")
                self.save_progress()
                return "suspended"

            command = raw.lower()
            if command in EXIT_COMMANDS:
                self.save_progress()
                output_func("对局已暂存。")
                return "suspended"
            if command in UNDO_COMMANDS:
                if self.undo():
                    output_func("已悔棋（仅可撤销最后一步）。")
                else:
                    output_func("当前无法悔棋。")
                continue
            if command in FORFEIT_COMMANDS:
                self.forfeit()
                break

            pos = self._parse_position(raw)
            if pos is None:
                output_func("坐标格式错误，请输入如 H8 的格式（字母A-O，数字1-15）。")
                continue
            if not self._is_valid_move(*pos):
                output_func("该位置已有棋子，请重新选择。")
                continue
            self.make_move(*pos)
            for warning in self.last_warnings:
                output_func(warning)

        output_func(self.render_board())
        self._announce_result(output_func)
        return "finished"
