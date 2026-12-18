"""Gomoku (five-in-a-row) battle module."""

import re
import time

BOARD_SIZE = 15
BLACK_PIECE = "●"
WHITE_PIECE = "○"
EMPTY_SYMBOL = "+"
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
WIN_LENGTH = 5
CACHE_INTERVAL = 5
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
COORD_PATTERN = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")
SPACING = {"compact": "", "standard": " ", "expanded": "  "}

HELP_TEXT = (
    "命令: 坐标(如 H8) 落子 | undo/悔棋 撤销上一步 | forfeit/认输 | "
    "save/退出 保存并返回 | help/帮助"
)


class GomokuBoard:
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
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        sep = SPACING.get(style, " ")
        letters = COLUMN_LETTERS[:self.size]
        lines = ["    " + sep.join(letters)]
        for r in range(self.size):
            cells = [cell if cell else EMPTY_SYMBOL for cell in self.grid[r]]
            lines.append(f"{r + 1:>3} " + sep.join(cells))
        return "\n".join(lines)


class GomokuGame:
    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard(BOARD_SIZE)
        self.game_id = None
        self.moves = []
        self.operation_log = []
        self.start_time = None
        self.winner = None
        self.result = None
        self.is_over = False
        self.status = "ready"
        self.last_message = ""
        self._turn_index = 0  # 0 = player1 (black), 1 = player2 (white)
        self._can_undo = False

    # ----- basic properties ----------------------------------------------
    @property
    def turn_player(self):
        return self.player1 if self._turn_index == 0 else self.player2

    def _current_piece(self):
        return BLACK_PIECE if self._turn_index == 0 else WHITE_PIECE

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get("board_style", "standard")

    def move_sequence(self):
        return " ".join(m["notation"] for m in self.moves)

    # ----- coordinates ---------------------------------------------------
    @staticmethod
    def _parse_position(text):
        """Parse 'A10' style coordinates into 0-based (row, col)."""
        if not isinstance(text, str):
            return None
        match = COORD_PATTERN.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    @staticmethod
    def _notation(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _is_valid_move(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        # Placing your own colour on your own piece is a repeated move.
        # Placing on an opponent piece replaces it and is allowed.
        return self.board.get_piece(row, col) != self._current_piece()

    # ----- victory detection (DFS) ----------------------------------------
    def _dfs_count(self, row, col, dr, dc, piece):
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.get_piece(nr, nc) != piece:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, piece)

    def _line_info(self, row, col, dr, dc):
        piece = self.board.get_piece(row, col)
        forward = self._dfs_count(row, col, dr, dc, piece)
        backward = self._dfs_count(row, col, -dr, -dc, piece)
        length = 1 + forward + backward
        end_a = (row + (forward + 1) * dr, col + (forward + 1) * dc)
        end_b = (row - (backward + 1) * dr, col - (backward + 1) * dc)
        open_ends = sum(1 for r, c in (end_a, end_b)
                        if self.board.in_bounds(r, c) and self.board.get_piece(r, c) is None)
        return length, open_ends

    def _check_win(self, row, col):
        if self.board.get_piece(row, col) is None:
            return False
        for dr, dc in DIRECTIONS:
            length, _ = self._line_info(row, col, dr, dc)
            if length >= WIN_LENGTH:
                return True
        return False

    def _threat_warning(self, row, col):
        """Pre-check for four-in-a-row and open-three advance warnings."""
        for dr, dc in DIRECTIONS:
            length, open_ends = self._line_info(row, col, dr, dc)
            if length == 4 and open_ends >= 1:
                return "四连警告：对手必须立即防守！"
            if length == 3 and open_ends == 2:
                return "活三预警：下一步可能形成四连。"
        return ""

    # ----- moves -----------------------------------------------------------
    def place_move(self, row, col):
        if self.is_over or not self._is_valid_move(row, col):
            return False
        previous = self.board.get_piece(row, col)
        piece = self._current_piece()
        mover_index = self._turn_index
        mover = self.turn_player
        self.board.place_piece(row, col, piece)
        self.moves.append({
            "row": row,
            "col": col,
            "piece": piece,
            "previous": previous,
            "notation": self._notation(row, col),
            "player_index": mover_index,
            "timestamp": time.time(),
        })
        self._can_undo = True
        self.last_message = "替换了对手的棋子。" if previous is not None else ""

        if self._check_win(row, col):
            self._finish(mover, "win")
        elif self.board.is_full():
            self._finish(None, "draw")
        else:
            self._turn_index = 1 - self._turn_index
            warning = self._threat_warning(row, col)
            if warning:
                self.last_message = warning

        if (not self.is_over and self.game_id is not None
                and self.db_manager is not None
                and len(self.moves) % CACHE_INTERVAL == 0):
            self._persist_progress()
        return True

    def undo(self):
        """Undo only the most recent move."""
        if self.is_over or not self._can_undo or not self.moves:
            return False
        last = self.moves.pop()
        self.board.place_piece(last["row"], last["col"], last["previous"])
        self._turn_index = last["player_index"]
        self._can_undo = False
        self.last_message = "已悔棋。"
        self._log("undo", f"undo {last['notation']}")
        return True

    def forfeit(self):
        if self.is_over:
            return False
        loser = self.turn_player
        winner = self.player2 if loser is self.player1 else self.player1
        self._log("forfeit", f"{loser.name} forfeited")
        self._finish(winner, "forfeit")
        return True

    def load_moves(self, notations):
        """Replay a recorded move list (used for resuming an interrupted battle)."""
        for token in notations:
            pos = self._parse_position(token)
            if pos is None or not self.place_move(*pos):
                return False
        return True

    # ----- persistence -----------------------------------------------------
    def _log(self, operation_type, details):
        timestamp = time.time()
        self.operation_log.append({"operation_type": operation_type,
                                   "timestamp": timestamp, "details": details})
        if self.game_id is not None and self.db_manager is not None:
            self.db_manager.add_operation_log(self.game_id, operation_type,
                                              int(timestamp), details)

    def _start_record(self):
        if self.db_manager is None:
            return
        if self.game_id is None:
            self.start_time = time.time()
            self.game_id = self.db_manager.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id,
                int(self.start_time))
        else:
            self.db_manager.set_game_status(self.game_id, "in_progress")

    def _persist_progress(self):
        self.db_manager.update_game_progress(
            self.game_id, len(self.moves), self.move_sequence(), int(time.time()))

    def _finish(self, winner, result):
        self.is_over = True
        self.winner = winner
        self.result = result
        self.status = "finished"
        self._can_undo = False
        winner_name = winner.name if winner else "无"
        self._log("finish", f"result={result}; winner={winner_name}")
        if self.game_id is not None and self.db_manager is not None:
            self.db_manager.finish_game(
                self.game_id, winner.player_id if winner else None,
                int(time.time()), len(self.moves), self.move_sequence())

    def suspend(self):
        """Save an unfinished battle so it can be continued later."""
        if self.is_over:
            return
        self.status = "interrupted"
        self._log("suspend", "battle suspended")
        if self.game_id is not None and self.db_manager is not None:
            self._persist_progress()
            self.db_manager.mark_game_interrupted(self.game_id, int(time.time()))

    # ----- interaction -----------------------------------------------------
    def render_screen(self):
        lines = [f"五子棋  ● 黑方: {self.player1.name}    ○ 白方: {self.player2.name}",
                 self.board.render(self._style())]
        if self.moves:
            last = self.moves[-1]
            mover = self.player1 if last["player_index"] == 0 else self.player2
            lines.append(f"上一手: 第{len(self.moves)}手 {mover.name} {last['notation']}")
        if self.last_message:
            lines.append(f"提示: {self.last_message}")
        return "\n".join(lines)

    def result_text(self):
        if self.result == "draw":
            return "对局结束：棋盘已满，平局。"
        if self.result == "forfeit":
            return f"对局结束：{self.winner.name} 获胜（对手认输）。"
        return f"对局结束：{self.winner.name} 五连获胜！"

    def play(self):
        if self.is_over:
            return self.winner
        self._start_record()
        self.status = "playing"
        print(HELP_TEXT)
        while not self.is_over:
            print(self.render_screen())
            try:
                text = input(f"{self.turn_player.name} ({self._current_piece()}) 请落子: ")
            except EOFError:
                self.suspend()
                return None
            command = text.strip().lower()
            if not command:
                continue
            if command in ("undo", "悔棋"):
                if not self.undo():
                    print("只能撤销最近一步棋，且上一步已撤销或对局已结束。")
            elif command in ("forfeit", "resign", "认输"):
                self.forfeit()
            elif command in ("help", "帮助", "?"):
                print(HELP_TEXT)
            elif command in ("save", "quit", "exit", "退出", "暂停"):
                self.suspend()
                print("对局已保存，可在 Continue Battle 中继续。")
                return None
            else:
                pos = self._parse_position(text)
                if pos is None:
                    print("坐标格式错误！请输入 A1 至 O15 之间的坐标，例如 A10。")
                    continue
                if not self._is_valid_move(*pos):
                    print("该位置已是你的棋子，不能重复落子。")
                    continue
                self.place_move(*pos)
        print(self.render_screen())
        print(self.result_text())
        return self.winner
