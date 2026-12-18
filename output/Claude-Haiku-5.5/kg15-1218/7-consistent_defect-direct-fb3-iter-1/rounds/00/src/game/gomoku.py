"""Gomoku (five-in-a-row) battle module on a 15x15 board."""
import re
import time

BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
WIN_LENGTH = 5
FLUSH_INTERVAL = 5
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
BLACK = "B"
WHITE = "W"
SYMBOLS = {BLACK: "●", WHITE: "○", None: "+"}
SPACING = {"compact": 1, "standard": 2, "expanded": 3}
POSITION_PATTERN = re.compile(r"\s*([A-Oa-o])\s*(\d{1,2})\s*")


def coord_to_text(row, col):
    return f"{COLUMN_LETTERS[col]}{row + 1}"


class GomokuBoard:
    SIZE = BOARD_SIZE

    def __init__(self):
        self.size = self.SIZE
        self.grid = [[None] * self.SIZE for _ in range(self.SIZE)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        gap = SPACING.get(style, 2)
        pad = " " * (gap - 1)
        lines = ["    " + "".join(letter + pad for letter in COLUMN_LETTERS).rstrip()]
        for r in range(self.size):
            cells = "".join(SYMBOLS[self.grid[r][c]] + pad for c in range(self.size))
            lines.append(f"{r + 1:>3} " + cells.rstrip())
        return "\n".join(lines)


class GomokuGame:
    """Constructing the game does not start it or read input. Call play() to start."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.players = (player1, player2)
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard()
        self.game_id = None
        self.history = []  # dicts: row, col, previous, player_index
        self.current_index = 0  # 0 = black (player1), 1 = white (player2)
        self.winner = None
        self.finished = False
        self.operation_log = []

    # ---- basic state -----------------------------------------------------
    def current_piece(self):
        return BLACK if self.current_index == 0 else WHITE

    def current_player(self):
        return self.players[self.current_index]

    def move_count(self):
        return len(self.history)

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    @staticmethod
    def _inside(row, col):
        return 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE

    # ---- coordinates and validation -------------------------------------
    def _parse_position(self, text):
        """Parse 'A10' style text into 0-based (row, col). Returns None when invalid."""
        if not isinstance(text, str):
            return None
        m = POSITION_PATTERN.fullmatch(text)
        if not m:
            return None
        col = COLUMN_LETTERS.index(m.group(1).upper())
        row = int(m.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        """Valid when inside the board and the cell does not already hold the current player's piece.

        Occupied cells holding an opponent piece may be overwritten (replacement).
        """
        if not self._inside(row, col):
            return False
        return self.board.grid[row][col] != self.current_piece()

    # ---- win detection (DFS) --------------------------------------------
    def _dfs_run(self, row, col, dr, dc, piece):
        """Count consecutive same-colour stones from (row, col) in one direction (DFS, excluding start)."""
        nr, nc = row + dr, col + dc
        if not self._inside(nr, nc) or self.board.grid[nr][nc] != piece:
            return 0
        return 1 + self._dfs_run(nr, nc, dr, dc, piece)

    def _run_length(self, row, col, dr, dc, piece):
        return 1 + self._dfs_run(row, col, dr, dc, piece) + self._dfs_run(row, col, -dr, -dc, piece)

    def _check_win(self, row, col):
        piece = self.board.grid[row][col]
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            if self._run_length(row, col, dr, dc, piece) >= WIN_LENGTH:
                return True
        return False

    def _open_ends(self, row, col, dr, dc, piece):
        ends = 0
        for sign in (1, -1):
            r, c = row, col
            while self._inside(r + sign * dr, c + sign * dc) and \
                    self.board.grid[r + sign * dr][c + sign * dc] == piece:
                r += sign * dr
                c += sign * dc
            nr, nc = r + sign * dr, c + sign * dc
            if self._inside(nr, nc) and self.board.grid[nr][nc] is None:
                ends += 1
        return ends

    def _detect_threats(self, row, col, piece):
        """Pre-check warnings: four-in-a-row (imminent five) and open three (advanced warning)."""
        messages = []
        for dr, dc in DIRECTIONS:
            run = self._run_length(row, col, dr, dc, piece)
            if run == 4 and self._open_ends(row, col, dr, dc, piece) >= 1:
                messages.append("警告：出现冲四（四连），下一手可能形成五连！")
            elif run == 3 and self._open_ends(row, col, dr, dc, piece) == 2:
                messages.append("注意：出现活三，可能发展为活四。")
        return messages

    # ---- moves -----------------------------------------------------------
    def make_move(self, row, col):
        """Place the current player's piece. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束，无法继续落子。"
        if not self._is_valid_move(row, col):
            return False, "非法落子：坐标超出棋盘，或该位置已是你自己的棋子（重复落子）。"
        mover = self.current_index
        piece = self.current_piece()
        previous = self.board.grid[row][col]
        self.board.place_piece(row, col, piece)
        self.history.append({"row": row, "col": col, "previous": previous, "player_index": mover})
        self.current_index = 1 - mover

        text = coord_to_text(row, col)
        name = self.players[mover].name
        messages = [f"{name} 落子 {text}"]
        if previous is not None:
            messages.append("（替换了对方棋子）")
        messages.extend(self._detect_threats(row, col, piece))
        self._log(f"{name} 落子 {text}")

        if self._check_win(row, col):
            self._finish(mover, f"{name} 形成五连，获得胜利！")
        elif self.board.is_full():
            self._finish(None, "棋盘已满，和棋。")
        else:
            self._maybe_flush()
        return True, "\n".join(messages)

    def undo(self):
        """Undo only the last move. Returns (success, message)."""
        if self.finished or not self.history:
            return False, "没有可以撤销的落子。"
        last = self.history.pop()
        self.board.place_piece(last["row"], last["col"], last["previous"])
        self.current_index = last["player_index"]
        text = coord_to_text(last["row"], last["col"])
        self._log(f"撤销落子 {text}")
        self._save_moves()
        return True, f"已撤销 {text} 的落子。"

    def forfeit(self, player_index=None):
        """Current player (or given index) forfeits. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束。"
        index = self.current_index if player_index is None else player_index
        loser = self.players[index].name
        winner_index = 1 - index
        self._finish(winner_index, f"{loser} 认输，{self.players[winner_index].name} 获胜。")
        return True, f"{loser} 认输。"

    # ---- persistence -----------------------------------------------------
    def _move_entries(self):
        return [(self.players[h["player_index"]].player_id, coord_to_text(h["row"], h["col"]))
                for h in self.history]

    def _sequence_text(self):
        return " ".join(text for _, text in self._move_entries())

    def _save_moves(self):
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.save_moves(self.game_id, self._move_entries())

    def _maybe_flush(self):
        if not self.finished and len(self.history) % FLUSH_INTERVAL == 0:
            self._save_moves()

    def _log(self, message):
        self.operation_log.append((time.time(), message))
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.add_log(self.game_id, message)

    def _finish(self, winner_index, reason):
        self.finished = True
        self.winner = self.players[winner_index] if winner_index is not None else None
        self._log(reason)
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.save_moves(self.game_id, self._move_entries())
            self.db_manager.finish_game(
                self.game_id,
                self.winner.player_id if self.winner is not None else None,
                time.time(),
                len(self.history),
                self._sequence_text())

    def load_history(self, positions):
        """Rebuild the board from move texts (recovery). Raises ValueError on bad data."""
        self.board = GomokuBoard()
        self.history = []
        self.current_index = 0
        self.finished = False
        self.winner = None
        for index, text in enumerate(positions):
            parsed = self._parse_position(text)
            if parsed is None:
                raise ValueError(f"无效的历史落子记录: {text}")
            row, col = parsed
            piece = BLACK if index % 2 == 0 else WHITE
            previous = self.board.grid[row][col]
            self.board.place_piece(row, col, piece)
            self.history.append({"row": row, "col": col, "previous": previous,
                                 "player_index": index % 2})
        self.current_index = len(positions) % 2
        if self.history:
            last = self.history[-1]
            if self._check_win(last["row"], last["col"]):
                self.finished = True
                self.winner = self.players[last["player_index"]]

    def _restore(self, game_id):
        if self.db_manager is None:
            raise ValueError("缺少数据库连接，无法恢复对局。")
        row = self.db_manager.get_game(game_id)
        if row is None or row["game_type"] != "gomoku":
            raise ValueError("未找到对应的五子棋对局。")
        if row["status"] != "ongoing":
            raise ValueError("该对局已结束，无法恢复。")
        self.game_id = game_id
        self.load_history([text for _, _, text in self.db_manager.get_moves(game_id)])
        self._log("从保存记录恢复对局")

    # ---- interaction -----------------------------------------------------
    def _show_board(self):
        print(self.board.render(self._style()))
        if self.history:
            last = self.history[-1]
            print(f"上一步: {coord_to_text(last['row'], last['col'])}  步数: {len(self.history)}")

    def _handle_command(self, cmd):
        """Returns False when the battle should be paused and returned to the lobby."""
        lower = cmd.lower()
        if not cmd:
            return True
        if lower in ("undo", "悔棋"):
            _, message = self.undo()
            print(message)
            return True
        if lower in ("forfeit", "认输"):
            _, message = self.forfeit()
            print(message)
            return True
        if lower in ("save", "保存", "exit", "退出"):
            self._save_moves()
            print("对局已保存，可在主菜单选择'继续对战'恢复。")
            return False
        if lower in ("help", "帮助"):
            print("输入坐标落子（如 H8，列 A-O，行 1-15）；命令: undo 悔棋 | forfeit 认输 | save 保存退出")
            return True
        parsed = self._parse_position(cmd)
        if parsed is None:
            print("坐标格式错误，请使用如 A10 的格式（列 A-O，行 1-15）。")
            return True
        _, message = self.make_move(*parsed)
        print(message)
        return True

    def play(self, game_id=None):
        """Start a new battle (game_id None) or resume a saved one. Returns the winning Player or None."""
        if game_id is None:
            if self.db_manager is not None:
                self.game_id = self.db_manager.create_game_record(
                    "gomoku", self.player1.player_id, self.player2.player_id, time.time())
            self._log("对局开始")
        else:
            self._restore(game_id)
        print(f"\n五子棋对局: ●{self.player1.name}（黑，先手）  vs  ○{self.player2.name}（白）")
        try:
            while not self.finished:
                self._show_board()
                cmd = input(f"[{self.current_player().name}] 请落子（如 H8）或输入 undo/forfeit/save/help: ").strip()
                if not self._handle_command(cmd):
                    break
        except (EOFError, KeyboardInterrupt):
            print("\n检测到异常退出，正在保存当前对局进度...")
            self._save_moves()
            raise
        if self.finished:
            self._show_board()
            print(f"对局结束: {self.winner.name + ' 获胜' if self.winner else '和棋'}")
        return self.winner
