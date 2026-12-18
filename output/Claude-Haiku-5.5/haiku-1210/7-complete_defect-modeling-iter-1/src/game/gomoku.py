"""Gomoku (five-in-a-row) battle module with DFS-based win detection."""

import re
import time

COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
PIECE_SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
POSITION_PATTERN = re.compile(r"^([A-Oa-o])(\d{1,2})$")
SPACING = {"compact": "", "standard": " ", "expanded": "  "}
WIN_LENGTH = 5


class GomokuBoard:
    """15x15 Gomoku board. grid[row][col] holds 'B', 'W', or None."""

    def __init__(self, size=BOARD_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def in_bounds(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.columns

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        sep = SPACING.get(style, " ")
        lines = ["   " + sep.join(COLUMN_LETTERS[c] for c in range(self.columns))]
        for r in range(self.rows):
            cells = [PIECE_SYMBOLS[self.grid[r][c]] for c in range(self.columns)]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
        return "\n".join(lines)


class GomokuGame:
    """Two-player Gomoku match. Player1 plays black and moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard(BOARD_SIZE)
        self.moves = []              # list of (row, col, color)
        self.current_color = BLACK
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.result = None           # "win" | "draw" | "forfeit" | None
        self.winner = None
        self.last_undo_allowed = False

    # ------------------------------------------------------------------
    # Coordinates and validation
    # ------------------------------------------------------------------
    def _parse_position(self, text):
        """Parse 'A10' into 0-based (row, col). Returns None if invalid or out of bounds."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not self.board.in_bounds(row, col):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    @staticmethod
    def _coord_text(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    # ------------------------------------------------------------------
    # DFS win detection and warnings
    # ------------------------------------------------------------------
    def _dfs_count(self, row, col, dr, dc, color):
        """Count consecutive same-color stones from (row, col) in one direction (DFS)."""
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.get_piece(nr, nc) != color:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, color)

    def _line_length(self, row, col, dr, dc):
        color = self.board.get_piece(row, col)
        if color is None:
            return 0
        return (1 + self._dfs_count(row, col, dr, dc, color)
                + self._dfs_count(row, col, -dr, -dc, color))

    def _check_win(self, row, col):
        """True if the stone at (row, col) forms five or more in a row."""
        return any(self._line_length(row, col, dr, dc) >= WIN_LENGTH for dr, dc in DIRECTIONS)

    def _max_line_length(self, row, col):
        return max(self._line_length(row, col, dr, dc) for dr, dc in DIRECTIONS)

    def _has_open_three(self, row, col):
        """True if the stone forms an open three (both ends free) in some direction."""
        color = self.board.get_piece(row, col)
        if color is None:
            return False
        for dr, dc in DIRECTIONS:
            fwd = self._dfs_count(row, col, dr, dc, color)
            back = self._dfs_count(row, col, -dr, -dc, color)
            if fwd + back + 1 != 3:
                continue
            end_r, end_c = row + dr * (fwd + 1), col + dc * (fwd + 1)
            start_r, start_c = row - dr * (back + 1), col - dc * (back + 1)
            if (self.board.in_bounds(end_r, end_c) and self.board.in_bounds(start_r, start_c)
                    and self.board.get_piece(end_r, end_c) is None
                    and self.board.get_piece(start_r, start_c) is None):
                return True
        return False

    # ------------------------------------------------------------------
    # Moves
    # ------------------------------------------------------------------
    def _player_of(self, color):
        return self.player1 if color == BLACK else self.player2

    def play_move(self, row, col):
        """Place the current color's stone. Returns True on success."""
        if self.finished or not self._is_valid_move(row, col):
            return False
        color = self.current_color
        self.board.place_piece(row, col, color)
        self.moves.append((row, col, color))
        self.last_undo_allowed = True
        self.current_color = WHITE if color == BLACK else BLACK
        if self._check_win(row, col):
            self.finished = True
            self.result = "win"
            self.winner = self._player_of(color)
        elif self.board.is_full():
            self.finished = True
            self.result = "draw"
            self.winner = None
        return True

    def undo(self):
        """Undo only the last move. Returns True on success."""
        if self.finished or not self.last_undo_allowed or not self.moves:
            return False
        row, col, color = self.moves.pop()
        self.board.place_piece(row, col, None)
        self.current_color = color
        self.last_undo_allowed = False
        return True

    def move_sequence(self):
        return " ".join(self._coord_text(r, c) for r, c, _ in self.moves)

    def restore_from_sequence(self, sequence):
        """Replay stored moves (used by continue-battle recovery)."""
        for token in (sequence.split() if sequence else []):
            position = self._parse_position(token)
            if position is None or not self.play_move(*position):
                raise ValueError(f"无法恢复走法: {token}")
        self.last_undo_allowed = False

    # ------------------------------------------------------------------
    # Persistence and logging
    # ------------------------------------------------------------------
    def start(self):
        self.start_time = int(time.time())
        self.game_id = self.db_manager.create_game_record(
            "gomoku", self.player1.player_id, self.player2.player_id, self.start_time)
        self._log("start", f"五子棋对局开始: {self.player1.name} vs {self.player2.name}")

    def _log(self, operation, description):
        if self.game_id is not None:
            self.db_manager.log_operation(self.game_id, operation, description)

    def _save_progress(self):
        if self.game_id is not None:
            self.db_manager.update_progress(self.game_id, len(self.moves), self.move_sequence())

    def _persist_result(self):
        winner_id = self.winner.player_id if self.winner else None
        end_time = int(time.time())
        total = len(self.moves)
        sequence = self.move_sequence()
        if self.result == "forfeit":
            self.db_manager.abandon_game(self.game_id, winner_id, end_time, total, sequence)
        else:
            self.db_manager.finish_game(self.game_id, winner_id, end_time, total, sequence)
        self._log("finish", f"结果: {self.result}, 胜者: {self.winner.name if self.winner else '无'}")

    # ------------------------------------------------------------------
    # Interaction
    # ------------------------------------------------------------------
    def _show(self):
        style = self.config_manager.get_display_style() if self.config_manager else "standard"
        print(self.board.render(style))
        symbol = PIECE_SYMBOLS[self.current_color]
        mover = self._player_of(self.current_color)
        print(f"当前落子: {mover.name} ({symbol})  已走步数: {len(self.moves)}")

    def run(self):
        """Run the interactive match loop. Returns 'win', 'draw', 'forfeit', or 'suspended'."""
        if self.game_id is None:
            self.start()
        if self.finished:
            return self.result
        print("五子棋对局开始！输入坐标如 H8 落子，u=悔棋，q=认输，s=暂存退出。")
        try:
            while not self.finished:
                self._show()
                text = input("请输入落子坐标: ").strip()
                command = text.lower()
                if command == "s":
                    self._save_progress()
                    self._log("suspend", "对局暂存退出")
                    return "suspended"
                if command == "q":
                    loser = self._player_of(self.current_color)
                    self.finished = True
                    self.result = "forfeit"
                    self.winner = self.player2 if loser is self.player1 else self.player1
                    self._log("forfeit", f"{loser.name} 认输")
                    break
                if command == "u":
                    if self.undo():
                        self._log("undo", "悔棋一步")
                        self._save_progress()
                        print("已悔棋。")
                    else:
                        print("当前无法悔棋（仅可撤销上一步）。")
                    continue
                position = self._parse_position(text)
                if position is None:
                    print("坐标格式错误或超出棋盘范围，请输入如 H8 的坐标（A-O，1-15）。")
                    continue
                if not self._is_valid_move(*position):
                    print("该位置已有棋子，请重新选择。")
                    continue
                row, col = position
                self.play_move(row, col)
                self._log("move", f"落子 {self._coord_text(row, col)}")
                if self.finished:
                    break
                length = self._max_line_length(row, col)
                if length >= 4:
                    print("【四连警告】对方可能即将形成五连，请注意防守！")
                elif self._has_open_three(row, col):
                    print("【三连提示】已形成活三，可考虑进一步进攻。")
                if len(self.moves) % 5 == 0:
                    self._save_progress()
        except (EOFError, KeyboardInterrupt):
            self._save_progress()
            raise
        self._persist_result()
        self._save_progress()
        self._show()
        if self.result == "draw":
            print("棋盘已满，对局平局。")
        elif self.winner is not None:
            print(f"对局结束，胜者: {self.winner.name}")
        return self.result
