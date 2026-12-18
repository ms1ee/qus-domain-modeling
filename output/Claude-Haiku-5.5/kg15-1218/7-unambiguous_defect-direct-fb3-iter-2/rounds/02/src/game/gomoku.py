"""Gomoku (five-in-a-row) battle module."""

import time

BOARD_SIZE = 15
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
BLACK_STONE = "●"
WHITE_STONE = "○"
EMPTY_CELL = "+"
WIN_LENGTH = 5
THREAT_LENGTH = 4
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SAVE_INTERVAL = 5
OPERATION_LOG_PATH = "battle_operations.log"
STYLE_SPACING = {"compact": 1, "standard": 2, "expanded": 3}

HELP_TEXT = (
    "命令: 坐标落子(如 H8)  undo=悔棋(仅最后一手,一次)  "
    "forfeit=认输  save=保存并返回菜单  help=帮助"
)


def parse_gomoku_position(text):
    """Parse 'A10' style coordinates into 0-based (row, col); None if invalid.

    Columns A-O map to col 0-14; row numbers 1-15 (top to bottom) map to row 0-14.
    """
    if not isinstance(text, str):
        return None
    s = text.strip().upper()
    if len(s) < 2 or len(s) > 3:
        return None
    col_char, num_part = s[0], s[1:]
    if col_char not in COLUMN_LABELS or not num_part.isdecimal():
        return None
    number = int(num_part)
    if not 1 <= number <= BOARD_SIZE:
        return None
    return number - 1, COLUMN_LABELS.index(col_char)


def format_gomoku_position(row, col):
    return f"{COLUMN_LABELS[col]}{row + 1}"


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        """Place a stone; piece None clears the cell."""
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        spacing = STYLE_SPACING.get(style, 2)
        lines = ["    " + "".join(label.ljust(spacing) for label in COLUMN_LABELS[:self.size])]
        for r in range(self.size):
            cells = []
            for c in range(self.size):
                piece = self.grid[r][c]
                symbol = piece if piece else EMPTY_CELL
                cells.append(symbol.ljust(spacing))
            lines.append(f"{r + 1:>3} " + "".join(cells).rstrip())
        return "\n".join(lines)


class GomokuGame:
    """A gomoku match between two players. Black (●) moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard(BOARD_SIZE)
        self.colors = {player1.player_id: BLACK_STONE, player2.player_id: WHITE_STONE}
        self.current_player = player1
        self.moves = []  # list of (row, col, player_id)
        self.game_id = None
        self.start_time = None
        self.winner = None
        self.finished = False
        self.undo_available = False
        self.operation_log = []

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _style(self):
        if self.config is None:
            return "standard"
        return self.config.get_board_style()

    def _opponent(self, player):
        if player.player_id == self.player1.player_id:
            return self.player2
        return self.player1

    def _player_by_id(self, player_id):
        return self.player1 if player_id == self.player1.player_id else self.player2

    def _piece_of(self, player):
        return self.colors[player.player_id]

    def _parse_position(self, text):
        return parse_gomoku_position(text)

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not self.board.in_bounds(row, col):
            return False
        return self.board.grid[row][col] is None

    def _dfs_line(self, row, col, dr, dc, piece):
        """DFS over same-colour stones connected along one direction line."""
        visited = {(row, col)}
        stack = [(row, col)]
        while stack:
            r, c = stack.pop()
            for sr, sc in ((dr, dc), (-dr, -dc)):
                nr, nc = r + sr, c + sc
                if (nr, nc) in visited or not self.board.in_bounds(nr, nc):
                    continue
                if self.board.grid[nr][nc] == piece:
                    visited.add((nr, nc))
                    stack.append((nr, nc))
        return visited

    def _check_win(self, row, col):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            if len(self._dfs_line(row, col, dr, dc, piece)) >= WIN_LENGTH:
                return True
        return False

    def _threat_count(self, row, col):
        """Pre-check: number of lines of length 4 with at least one open end."""
        piece = self.board.get_piece(row, col)
        if piece is None:
            return 0
        count = 0
        for dr, dc in DIRECTIONS:
            cells = self._dfs_line(row, col, dr, dc, piece)
            if len(cells) != THREAT_LENGTH:
                continue
            ordered = sorted(cells, key=lambda p: p[0] * dr + p[1] * dc)
            head, tail = ordered[0], ordered[-1]
            ends = ((head[0] - dr, head[1] - dc), (tail[0] + dr, tail[1] + dc))
            for r, c in ends:
                if self.board.in_bounds(r, c) and self.board.grid[r][c] is None:
                    count += 1
                    break
        return count

    def _ensure_record(self):
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, self.start_time
            )

    def move_sequence_text(self):
        return " ".join(format_gomoku_position(r, c) for r, c, _ in self.moves)

    def _save_progress(self):
        if self.game_id is not None:
            self.db.update_game_progress(self.game_id, len(self.moves),
                                         self.move_sequence_text())

    def _log(self, message):
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        entry = f"[{stamp}] gomoku game={self.game_id} {message}"
        self.operation_log.append(entry)
        try:
            with open(OPERATION_LOG_PATH, "a", encoding="utf-8") as handle:
                handle.write(entry + "\n")
        except OSError:
            pass

    # ------------------------------------------------------------------
    # moves
    # ------------------------------------------------------------------
    def _place(self, row, col, player):
        self.board.place_piece(row, col, self._piece_of(player))
        self.moves.append((row, col, player.player_id))
        self.current_player = self._opponent(player)

    def make_move(self, row, col):
        if not self._is_valid_move(row, col):
            return False
        self._place(row, col, self.current_player)
        self.undo_available = True
        return True

    def undo(self):
        """Undo only the last move, and only once in a row."""
        if not self.undo_available or not self.moves:
            return False
        row, col, player_id = self.moves.pop()
        self.board.place_piece(row, col, None)
        self.current_player = self._player_by_id(player_id)
        self.undo_available = False
        return True

    def replay(self, tokens):
        """Rebuild the position from saved move tokens (used for recovery)."""
        for token in tokens:
            position = parse_gomoku_position(token)
            if position is None or not self._is_valid_move(*position):
                raise ValueError(f"invalid saved move: {token}")
            self._place(position[0], position[1], self.current_player)
        self.undo_available = False

    def forfeit(self, player):
        self._log(f"{player.name} forfeits")
        self._finish(self._opponent(player), "forfeit")

    def _finish(self, winner, note=""):
        if self.finished:
            return
        self._ensure_record()
        self.winner = winner
        self.finished = True
        winner_id = winner.player_id if winner is not None else None
        self.db.finish_game(self.game_id, winner_id, int(time.time()), len(self.moves),
                            self.move_sequence_text(), note)
        self._log(f"finished winner={winner.name if winner else 'draw'} note={note}")

    def _suspend(self):
        self._ensure_record()
        self._save_progress()
        self._log("suspended")

    # ------------------------------------------------------------------
    # interaction loop
    # ------------------------------------------------------------------
    def _show_board(self):
        print(self.board.render(self._style()))

    def play(self):
        """Run the interactive match. Returns the winner Player, or None."""
        self._ensure_record()
        self._log("battle started or resumed")
        print(f"\n=== 五子棋 Gomoku ===  ●黑: {self.player1.name}   ○白: {self.player2.name}")
        print(HELP_TEXT)
        try:
            while not self.finished:
                self._show_board()
                mover = self.current_player
                print(f"轮到 {mover.name} ({self._piece_of(mover)})  已走 {len(self.moves)} 手")
                text = input("请输入落子坐标或命令: ").strip()
                command = text.lower()

                if command in ("undo", "悔棋"):
                    if self.undo():
                        self._log("undo last move")
                        self._save_progress()
                        print("已悔棋（仅可撤销最后一手）。")
                    else:
                        print("无法悔棋：只能撤销最后一手，且不能连续悔棋。")
                    continue
                if command in ("forfeit", "resign", "认输"):
                    self.forfeit(mover)
                    print(f"{mover.name} 认输，{self.winner.name} 获胜！")
                    break
                if command in ("save", "exit", "保存"):
                    self._suspend()
                    print("对局已保存，可通过「继续对局」恢复。")
                    return None
                if command in ("help", "?"):
                    print(HELP_TEXT)
                    continue

                position = self._parse_position(text)
                if position is None:
                    print("坐标格式错误，请输入列字母加行号，例如 H8（列A-O，行1-15）。")
                    continue
                row, col = position
                if not self._is_valid_move(row, col):
                    if self.finished:
                        break
                    print("该位置不可落子（已有棋子）。")
                    continue

                self._ensure_record()
                self.make_move(row, col)
                coord = format_gomoku_position(row, col)
                self._log(f"move {coord} by {mover.name}")

                if self._check_win(row, col):
                    self._finish(mover, "five in a row")
                    self._show_board()
                    print(f"恭喜 {mover.name} 连成五子，获得胜利！")
                    break
                if self.board.is_full():
                    self._finish(None, "board full")
                    print("棋盘已满，本局和棋。")
                    break

                if len(self.moves) % SAVE_INTERVAL == 0:
                    self._save_progress()

                threats = self._threat_count(row, col)
                if threats > 0:
                    print(f"⚠ 警告：你的棋形已形成 {threats} 条威胁线，对手需立即防守。")
        except (EOFError, KeyboardInterrupt):
            print("\n检测到异常退出，对局已自动保存。")
            self._suspend()
        return self.winner
