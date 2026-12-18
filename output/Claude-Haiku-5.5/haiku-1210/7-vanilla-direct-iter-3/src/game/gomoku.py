"""Gomoku (five-in-a-row) battle module."""

import re
import time

EMPTY = 0
BLACK = 1
WHITE = 2
BOARD_SIZE = 15
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
POSITION_PATTERN = re.compile(r"^\s*([A-Oa-o])\s*(\d{1,2})\s*$")
PROGRESS_INTERVAL = 5
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}


class GomokuBoard:
    """15x15 board. Cells hold EMPTY, BLACK or WHITE; grid[row][col]."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = EMPTY if piece is None else piece

    def is_full(self):
        return all(cell != EMPTY for line in self.grid for cell in line)


class GomokuGame:
    """Two-player gomoku game. Black (player1) moves first."""

    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard()
        self.game_id = None
        self.current_piece = BLACK
        self.history = []          # list of (row, col, piece)
        self.last_move = None      # (row, col, piece) of the most recent move
        self.start_time = None
        self.finished = False
        self.winner = None
        self.result_text = ""
        self.operation_log = []

    # ---------------- state helpers ----------------
    @property
    def total_moves(self):
        return len(self.history)

    def is_finished(self):
        return self.finished

    def current_player(self):
        return self.player1 if self.current_piece == BLACK else self.player2

    def status_text(self):
        if self.finished:
            return self.result_text
        side = "黑子●" if self.current_piece == BLACK else "白子○"
        return f"当前回合：{self.current_player().name}（{side}）  已走 {self.total_moves} 步"

    def _display_style(self):
        if self.config_manager is None:
            return "standard"
        style = self.config_manager.get_display_style()
        return style if style in SEPARATORS else "standard"

    def _log(self, text):
        entry = f"[{time.strftime('%H:%M:%S')}] {text}"
        self.operation_log.append(entry)
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, entry)

    @staticmethod
    def _format_position(row, col):
        return f"{chr(ord('A') + col)}{row + 1}"

    def move_sequence_str(self):
        return ",".join(self._format_position(r, c) for r, c, _ in self.history)

    # ---------------- persistence ----------------
    def start(self):
        self.start_time = int(time.time())
        if self.db_manager is not None:
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
            )
        self._log(f"对局开始：{self.player1.name}(黑●) vs {self.player2.name}(白○)")
        return self.game_id

    def save_progress(self):
        if self.db_manager is None or self.game_id is None or self.finished:
            return
        self.db_manager.update_game_progress(self.game_id, self.total_moves, self.move_sequence_str())

    def _record_finish(self):
        if self.db_manager is None or self.game_id is None:
            return
        winner_id = self.winner.player_id if self.winner is not None else None
        self.db_manager.finish_game(
            self.game_id, winner_id, int(time.time()), self.total_moves, self.move_sequence_str()
        )

    def restore(self, game_id, move_sequence):
        """Rebuild the board from a stored move sequence (used for recovery)."""
        self.game_id = game_id
        for token in (move_sequence or "").split(","):
            token = token.strip()
            if not token:
                continue
            pos = self._parse_position(token)
            if pos is None or not self._is_valid_move(*pos):
                raise ValueError(f"对局记录损坏，无法恢复（非法走法：{token}）")
            self._commit_move(*pos)
        if self.finished:
            self._record_finish()

    # ---------------- rules ----------------
    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text)
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get(row, col) == EMPTY

    def _dfs_count(self, row, col, dr, dc, color):
        """Depth-first search over connected same-colour stones along one line axis."""
        visited = {(row, col)}
        stack = [(row, col)]
        count = 0
        while stack:
            r, c = stack.pop()
            count += 1
            for sign in (1, -1):
                nr, nc = r + sign * dr, c + sign * dc
                if (nr, nc) in visited or not self.board.in_bounds(nr, nc):
                    continue
                if self.board.get(nr, nc) != color:
                    continue
                visited.add((nr, nc))
                stack.append((nr, nc))
        return count

    def _check_win(self, row, col):
        color = self.board.get(row, col)
        if color == EMPTY:
            return False
        for dr, dc in DIRECTIONS:
            if self._dfs_count(row, col, dr, dc, color) >= 5:
                return True
        return False

    def _is_open_three(self, row, col, dr, dc, color):
        r, c = row, col
        while self.board.in_bounds(r - dr, c - dc) and self.board.get(r - dr, c - dc) == color:
            r, c = r - dr, c - dc
        before = (r - dr, c - dc)
        r, c = row, col
        while self.board.in_bounds(r + dr, c + dc) and self.board.get(r + dr, c + dc) == color:
            r, c = r + dr, c + dc
        after = (r + dr, c + dc)
        if not self.board.in_bounds(*before) or not self.board.in_bounds(*after):
            return False
        return self.board.get(*before) == EMPTY and self.board.get(*after) == EMPTY

    def threat_warnings(self, row, col):
        """Return warnings for the stone at (row, col): four-in-a-row and open three."""
        color = self.board.get(row, col)
        warnings = []
        if color == EMPTY:
            return warnings
        for dr, dc in DIRECTIONS:
            length = self._dfs_count(row, col, dr, dc, color)
            if length >= 5:
                continue
            if length == 4:
                warnings.append("四连预警：该方向再落一子即可五连")
            elif length == 3 and self._is_open_three(row, col, dr, dc, color):
                warnings.append("活三预警：该方向两端开放，存在形成活四的威胁")
        return warnings

    def _commit_move(self, row, col):
        piece = self.current_piece
        self.board.place_piece(row, col, piece)
        self.history.append((row, col, piece))
        self.last_move = (row, col, piece)
        mover = self.current_player()
        if self._check_win(row, col):
            self.finished = True
            self.winner = mover
            self.result_text = f"{mover.name} 五连获胜！"
        elif self.board.is_full():
            self.finished = True
            self.winner = None
            self.result_text = "棋盘已满，双方平局。"
        else:
            self.current_piece = WHITE if piece == BLACK else BLACK

    # ---------------- actions ----------------
    def play(self, row, col):
        if self.finished:
            return False, "对局已结束。"
        if not self._is_valid_move(row, col):
            if self.board.in_bounds(row, col) and self.board.get(row, col) != EMPTY:
                return False, "该位置已有棋子，请重新选择。"
            return False, "落子位置无效，请输入如 H8 的坐标（A-O，1-15）。"
        mover = self.current_player()
        pos = self._format_position(row, col)
        self._commit_move(row, col)
        self._log(f"{mover.name} 落子 {pos}")
        if self.finished:
            self._record_finish()
            return True, f"{mover.name} 落子 {pos}。{self.result_text}"
        message = f"{mover.name} 落子 {pos}。"
        warnings = self.threat_warnings(row, col)
        if warnings:
            message += " " + "；".join(warnings)
        if self.total_moves % PROGRESS_INTERVAL == 0:
            self.save_progress()
        return True, message

    def undo(self):
        """Undo only the most recent move."""
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if self.last_move is None:
            return False, "当前没有可以悔棋的步骤（仅支持悔棋一步）。"
        row, col, piece = self.last_move
        self.board.place_piece(row, col, EMPTY)
        self.history.pop()
        self.last_move = None
        self.current_piece = piece
        pos = self._format_position(row, col)
        self._log(f"悔棋：撤销 {pos}")
        self.save_progress()
        return True, f"已撤销 {pos}。"

    def forfeit(self, player=None):
        if self.finished:
            return False, "对局已结束。"
        loser = player or self.current_player()
        winner = self.player2 if loser.player_id == self.player1.player_id else self.player1
        self.finished = True
        self.winner = winner
        self.result_text = f"{loser.name} 认输，{winner.name} 获胜！"
        self._log(f"{loser.name} 认输")
        self._record_finish()
        return True, self.result_text

    def handle_command(self, text):
        cmd = (text or "").strip()
        low = cmd.lower()
        if low in ("undo", "悔棋"):
            return self.undo()
        if low in ("forfeit", "认输"):
            return self.forfeit()
        pos = self._parse_position(cmd)
        if pos is None:
            return False, "输入无效：请输入坐标(如 H8)、undo(悔棋)、forfeit(认输)或 save(保存退出)。"
        return self.play(*pos)

    # ---------------- rendering ----------------
    def render(self):
        style = self._display_style()
        sep = SEPARATORS[style]
        lines = []
        letters = sep.join(chr(ord("A") + c) for c in range(BOARD_SIZE))
        lines.append("   " + letters)
        for r in range(BOARD_SIZE):
            cells = sep.join(SYMBOLS[self.board.get(r, c)] for c in range(BOARD_SIZE))
            lines.append(f"{r + 1:>2} {cells}")
            if style == "expanded" and r < BOARD_SIZE - 1:
                lines.append("")
        return "\n".join(lines)
