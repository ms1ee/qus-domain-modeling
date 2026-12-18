"""Gomoku (five-in-a-row) battle module."""
import re
import time

SIZE = 15
BLACK = "B"
WHITE = "W"
BLACK_SYMBOL = "●"
WHITE_SYMBOL = "○"
EMPTY_SYMBOL = "+"
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
SYNC_INTERVAL = 5
STYLE_GAP = {"compact": " ", "standard": "  ", "expanded": "   "}
POSITION_PATTERN = re.compile(r"\s*([A-Oa-o])\s*(\d{1,2})\s*")


def position_to_text(row, col):
    """Convert 0-based (row, col) into a coordinate such as 'A10'."""
    return f"{COLUMN_LETTERS[col]}{row + 1}"


class GomokuBoard:
    """15x15 Gomoku board. Empty cells are None, 'B' black, 'W' white."""

    def __init__(self):
        self.size = SIZE
        self.grid = [[None] * SIZE for _ in range(SIZE)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        if 0 <= row < SIZE and 0 <= col < SIZE:
            return self.grid[row][col]
        return None

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        gap = STYLE_GAP.get(style, STYLE_GAP["standard"])
        symbols = {None: EMPTY_SYMBOL, BLACK: BLACK_SYMBOL, WHITE: WHITE_SYMBOL}
        lines = ["   " + gap.join(COLUMN_LETTERS)]
        for r in range(SIZE):
            cells = [symbols[self.grid[r][c]] for c in range(SIZE)]
            lines.append(f"{r + 1:>2} " + gap.join(cells))
        return "\n".join(lines)


class GomokuGame:
    """Two-player Gomoku match. Constructing it does not start or read input."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard()
        self.current_player = player1
        self.history = []          # list of (row, col, player)
        self.operation_log = []
        self.game_id = None
        self.start_time = None
        self.winner = None
        self.finished = False
        self.last_undoable = False

    # ----- helpers -------------------------------------------------------

    def _color_of(self, player):
        return BLACK if player.player_id == self.player1.player_id else WHITE

    def _opponent_of(self, player):
        if player.player_id == self.player1.player_id:
            return self.player2
        return self.player1

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def _parse_position(self, text):
        """Parse 'A10' style text into 0-based (row, col), or None if invalid."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.fullmatch(text)
        if match is None:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < SIZE and 0 <= col < SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        if not (0 <= row < SIZE and 0 <= col < SIZE):
            return False
        return self.board.grid[row][col] is None

    def _dfs_count(self, row, col, dr, dc, piece):
        """Depth-first count of consecutive same-colour stones in one direction."""
        r, c = row + dr, col + dc
        if 0 <= r < SIZE and 0 <= c < SIZE and self.board.grid[r][c] == piece:
            return 1 + self._dfs_count(r, c, dr, dc, piece)
        return 0

    def _line_length(self, row, col, dr, dc):
        piece = self.board.grid[row][col]
        return (1
                + self._dfs_count(row, col, dr, dc, piece)
                + self._dfs_count(row, col, -dr, -dc, piece))

    def _check_win(self, row, col):
        if self.board.get_piece(row, col) is None:
            return False
        return any(self._line_length(row, col, dr, dc) >= WIN_LENGTH
                   for dr, dc in DIRECTIONS)

    def _threat_count(self, row, col):
        """Pre-check of threatening lines (four stones in a line) through a point."""
        if self.board.get_piece(row, col) is None:
            return 0
        return sum(1 for dr, dc in DIRECTIONS
                   if self._line_length(row, col, dr, dc) >= WIN_LENGTH - 1)

    def move_sequence(self):
        return ";".join(position_to_text(r, c) for r, c, _ in self.history)

    def _apply_move(self, row, col):
        """Place the current player's stone. Returns True if it wins."""
        mover = self.current_player
        self.board.place_piece(row, col, self._color_of(mover))
        self.history.append((row, col, mover))
        self.current_player = self._opponent_of(mover)
        return self._check_win(row, col)

    def _sync_progress(self):
        if self.game_id is not None and not self.finished:
            self.db_manager.save_progress(
                self.game_id, len(self.history), self.move_sequence())

    def _finish(self, winner):
        self.finished = True
        self.winner = winner
        if self.game_id is not None:
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                time.time(),
                len(self.history),
                self.move_sequence(),
            )

    # ----- lifecycle -----------------------------------------------------

    def start(self):
        """Create the battle record in the database."""
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            "gomoku", self.player1.player_id, self.player2.player_id, self.start_time)
        return self.game_id

    def restore(self, game_id, move_sequence, start_time=None):
        """Rebuild an unfinished game from its recorded move sequence."""
        self.game_id = game_id
        self.start_time = start_time
        moves = [m for m in (move_sequence or "").split(";") if m.strip()]
        for text in moves:
            pos = self._parse_position(text)
            if pos is None or not self._is_valid_move(*pos):
                raise ValueError("invalid move in record: %r" % (text,))
            mover = self.current_player
            if self._apply_move(*pos):
                self.finished = True
                self.winner = mover
                break
        self.last_undoable = False
        self.operation_log.append("对局已从记录中恢复")

    def make_move(self, text):
        """Process a move request. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束。"
        pos = self._parse_position(text)
        if pos is None:
            return False, "坐标格式错误，请输入字母A-O加数字1-15，例如 A10 或 h8。"
        row, col = pos
        if not self._is_valid_move(row, col):
            return False, "该位置已有棋子，请重新选择。"
        mover = self.current_player
        won = self._apply_move(row, col)
        self.last_undoable = True
        coord = position_to_text(row, col)
        self.operation_log.append(f"第{len(self.history)}手: {mover.name} 落子 {coord}")
        message = f"{mover.name} 落子 {coord}"
        if won:
            self._finish(mover)
            message += " —— 五连珠，{}获胜！".format(mover.name)
        elif self.board.is_full():
            self._finish(None)
            message += " —— 棋盘已满，和棋。"
        else:
            if self._threat_count(row, col):
                message += " 形成威胁线（四连）。"
            if len(self.history) % SYNC_INTERVAL == 0:
                self._sync_progress()
        return True, message

    def undo(self):
        """Undo the last move only. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self.history:
            return False, "没有可以悔的棋。"
        if not self.last_undoable:
            return False, "只能撤销上一手棋。"
        row, col, player = self.history.pop()
        self.board.place_piece(row, col, None)
        self.current_player = player
        self.last_undoable = False
        coord = position_to_text(row, col)
        self.operation_log.append(f"悔棋: 撤销 {player.name} 的落子 {coord}")
        self._sync_progress()
        return True, f"已撤销 {player.name} 的落子 {coord}"

    def forfeit(self, player=None):
        """A player resigns. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束。"
        loser = player if player is not None else self.current_player
        winner = self._opponent_of(loser)
        self.operation_log.append(f"{loser.name} 认输")
        self._finish(winner)
        return True, f"{loser.name} 认输，{winner.name} 获胜。"

    # ----- interactive loop ----------------------------------------------

    def _show_board(self):
        print(self.board.render(self._style()))

    def run(self):
        """Interactive battle loop. Returns the winner (or None if saved/draw)."""
        if self.game_id is None and not self.finished:
            self.start()
        print("=== 五子棋对局 ===")
        print(f"黑子(●): {self.player1.name}    白子(○): {self.player2.name}")
        print("命令: undo 悔棋 | forfeit 认输 | log 操作日志 | save 保存并返回")
        while not self.finished:
            self._show_board()
            color = "黑" if self._color_of(self.current_player) == BLACK else "白"
            prompt = f"[{self.current_player.name}({color})] 请输入坐标(如 A10): "
            try:
                text = input(prompt).strip()
            except EOFError:
                print("\n对局已保存，可在“继续对局”中恢复。")
                return None
            command = text.lower()
            if not command:
                continue
            if command in ("save", "quit"):
                self._sync_progress()
                print("对局已保存，可在“继续对局”中恢复。")
                return None
            if command == "log":
                for entry in self.operation_log[-10:]:
                    print("  " + entry)
                continue
            if command == "undo":
                _, message = self.undo()
            elif command in ("forfeit", "认输"):
                _, message = self.forfeit()
            else:
                _, message = self.make_move(text)
            print(message)
        self._show_board()
        if self.winner is not None:
            print(f"对局结束，胜者: {self.winner.name}")
        else:
            print("对局结束，和棋。")
        return self.winner
