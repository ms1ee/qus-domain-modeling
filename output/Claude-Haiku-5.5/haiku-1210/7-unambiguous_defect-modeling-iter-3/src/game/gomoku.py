"""Gomoku (five-in-a-row) rules and terminal interaction."""
import re

from game.recorder import BattleRecorder

BOARD_SIZE = 15
WIN_LENGTH = 5
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
EMPTY_SYMBOL = "+"
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○"}
COLOR_NAMES = {BLACK: "黑子(●)", WHITE: "白子(○)"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
POSITION_PATTERN = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}

HELP_TEXT = (
    "命令: 坐标(如 H8)落子 | undo/悔棋 撤销上一步 | forfeit/认输 | "
    "exit/退出 保存并返回大厅 | help/帮助"
)


def opposite(color):
    return WHITE if color == BLACK else BLACK


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_inside(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COLUMN_LETTERS[:self.size])]
        for r in range(self.size):
            cells = [PIECE_SYMBOLS.get(self.grid[r][c], EMPTY_SYMBOL) for c in range(self.size)]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
            if style == "expanded" and r < self.size - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame:
    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1          # black, moves first
        self.player2 = player2          # white
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_type = "gomoku"
        self.board = GomokuBoard(BOARD_SIZE)
        self.current_color = BLACK
        self.move_history = []          # list of (row, col, color)
        self.undo_available = False
        self.finished = False
        self.winner = None
        self.recorder = None

    @property
    def game_id(self):
        return self.recorder.game_id if self.recorder else None

    # ---- helpers ----
    def _player_of(self, color):
        return self.player1 if color == BLACK else self.player2

    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        m = POSITION_PATTERN.match(text.strip())
        if not m:
            return None
        col = COLUMN_LETTERS.index(m.group(1).upper())
        row = int(m.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return (row, col)

    def _format_position(self, row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        return self.board.is_inside(row, col) and self.board.get_piece(row, col) is None

    def _dfs_count(self, row, col, dr, dc, color, visited):
        """Depth-first walk along one direction counting consecutive same-colour stones."""
        nr, nc = row + dr, col + dc
        if not self.board.is_inside(nr, nc) or (nr, nc) in visited:
            return 0
        if self.board.get_piece(nr, nc) != color:
            return 0
        visited.add((nr, nc))
        return 1 + self._dfs_count(nr, nc, dr, dc, color, visited)

    def _line_length(self, row, col, dr, dc, color):
        visited = {(row, col)}
        return (1 + self._dfs_count(row, col, dr, dc, color, visited)
                + self._dfs_count(row, col, -dr, -dc, color, visited))

    def _check_win(self, row, col):
        color = self.board.get_piece(row, col)
        if color is None:
            return False
        return any(self._line_length(row, col, dr, dc, color) >= WIN_LENGTH
                   for dr, dc in DIRECTIONS)

    def _has_four_threat(self, color):
        """Pre-check of threatening lines: any open run of four stones of one colour."""
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                if self.board.get_piece(r, c) != color:
                    continue
                for dr, dc in DIRECTIONS:
                    pr, pc = r - dr, c - dc
                    if self.board.is_inside(pr, pc) and self.board.get_piece(pr, pc) == color:
                        continue  # only scan from the start of a run
                    length = 1 + self._dfs_count(r, c, dr, dc, color, {(r, c)})
                    if length >= WIN_LENGTH - 1:
                        return True
        return False

    def _apply_move(self, row, col, color):
        self.board.place_piece(row, col, color)
        self.move_history.append((row, col, color))
        self.current_color = opposite(color)
        self.undo_available = True

    def _undo_last(self):
        row, col, color = self.move_history.pop()
        self.board.place_piece(row, col, None)
        self.current_color = color
        self.undo_available = False
        return row, col

    def _finish(self, winner_color, reason):
        self.finished = True
        self.winner = winner_color
        if self.recorder is not None:
            winner_id = self._player_of(winner_color).player_id if winner_color else None
            self.recorder.log(reason, f"winner={winner_color}")
            self.recorder.finish(winner_id)

    def _suspend(self):
        if self.recorder is not None:
            self.recorder.flush()
            self.recorder.log("suspend", f"moves={len(self.move_history)}")

    def _ensure_recorder(self):
        if self.recorder is None:
            self.recorder = BattleRecorder(
                self.db_manager, self.game_type,
                self.player1.player_id, self.player2.player_id,
                self.config_manager,
            )
            self.recorder.start()

    # ---- replay / restore ----
    def replay_moves(self, moves):
        for token in moves:
            pos = self._parse_position(token)
            if pos is None or not self._is_valid_move(*pos):
                raise ValueError(f"非法走法: {token}")
            row, col = pos
            color = self.current_color
            self._apply_move(row, col, color)
            self.undo_available = False
            if self._check_win(row, col):
                self._finish(color, "win")
                break
            if self.board.is_full():
                self._finish(None, "draw")
                break

    def restore(self, game_id, moves):
        self.replay_moves(moves)
        self.recorder = BattleRecorder(
            self.db_manager, self.game_type,
            self.player1.player_id, self.player2.player_id,
            self.config_manager, game_id=game_id, moves=moves,
        )
        if self.finished:
            winner_id = self._player_of(self.winner).player_id if self.winner else None
            self.recorder.finish(winner_id)

    # ---- actions ----
    def undo_move(self):
        if not self.move_history:
            return "当前没有可悔的棋。"
        if not self.undo_available:
            return "只能悔棋一步，请先落下一子后再悔棋。"
        row, col = self._undo_last()
        if self.recorder is not None:
            self.recorder.remove_last_move()
            self.recorder.log("undo", self._format_position(row, col))
        return f"已撤销 {self._format_position(row, col)} 的落子。"

    def forfeit(self, color=None):
        color = color or self.current_color
        self._finish(opposite(color), "forfeit")

    def place(self, row, col):
        """Place a stone for the side to move; returns (ok, message)."""
        if not self._is_valid_move(row, col):
            if self.board.is_inside(row, col) and self.board.get_piece(row, col) is not None:
                return False, "该位置已有棋子，请重新选择。"
            return False, "该位置不可落子。"
        mover = self.current_color
        self._apply_move(row, col, mover)
        token = self._format_position(row, col)
        if self.recorder is not None:
            self.recorder.record_move(token)
            self.recorder.log("move", f"{token} by {mover}")
        if self._check_win(row, col):
            self._finish(mover, "win")
        elif self.board.is_full():
            self._finish(None, "draw")
        elif self._has_four_threat(mover):
            return True, "提示：对方已形成四连，请注意防守！"
        return True, f"{COLOR_NAMES[mover]} 落子于 {token}"

    # ---- terminal loop ----
    def _show_board(self):
        style = self.config_manager.get_board_style() if self.config_manager else "standard"
        print(self.board.render(style))
        if not self.finished:
            print(f"当前回合：{self._player_of(self.current_color).name} {COLOR_NAMES[self.current_color]}")

    def run(self):
        if self.finished:
            print("该对局已结束。")
            return "finished"
        self._ensure_recorder()
        try:
            return self._game_loop()
        except Exception:
            self._suspend()
            raise

    def _game_loop(self):
        print("五子棋对局。" + HELP_TEXT)
        self._show_board()
        while not self.finished:
            color = self.current_color
            name = self._player_of(color).name
            try:
                text = input(f"[{name} {COLOR_NAMES[color]}] 请输入坐标: ").strip()
            except EOFError:
                self._suspend()
                return "suspended"
            cmd = text.lower()
            if cmd in ("exit", "退出", "quit"):
                self._suspend()
                print("对局已保存，可通过“继续对局”恢复。")
                return "suspended"
            if cmd in ("undo", "悔棋"):
                print(self.undo_move())
                self._show_board()
                continue
            if cmd in ("forfeit", "认输"):
                self.forfeit(color)
                print(f"{name} 认输，{COLOR_NAMES[opposite(color)]} 获胜！")
                break
            if cmd in ("help", "帮助"):
                print(HELP_TEXT)
                continue
            if not text:
                continue
            pos = self._parse_position(text)
            if pos is None:
                print("坐标无效，请输入类似 A10 的坐标（列 A-O，行 1-15）。")
                continue
            ok, message = self.place(*pos)
            if not ok:
                print(message)
                continue
            print(message)
            self._show_board()
            if self.finished and self.winner:
                print(f"恭喜 {self._player_of(self.winner).name} 获胜！")
            elif self.finished:
                print("棋盘已满，对局和棋。")
        return "finished"
