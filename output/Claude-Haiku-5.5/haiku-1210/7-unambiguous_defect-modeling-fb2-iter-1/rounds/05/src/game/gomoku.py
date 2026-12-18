"""Gomoku (five-in-a-row) battle module on a 15x15 board."""
import re
import time

from utils.console import ask, ExitRequested

BOARD_SIZE = 15
WIN_LENGTH = 5
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
EMPTY_SYMBOL = "+"
PIECE_SYMBOLS = {"B": "●", "W": "○"}
SIDE_NAMES = {"B": "黑方(●)", "W": "白方(○)"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SAVE_INTERVAL = 5
STYLE_SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "   "}
POSITION_PATTERN = re.compile(r"\s*([A-Oa-o])\s*(\d{1,2})\s*")


class GomokuBoard:
    """15x15 board; grid[row][col] holds 'B', 'W' or None."""

    def __init__(self):
        self.rows = BOARD_SIZE
        self.columns = BOARD_SIZE
        self.grid = [[None] * BOARD_SIZE for _ in range(BOARD_SIZE)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, STYLE_SEPARATORS["standard"])
        lines = ["   " + sep.join(COLUMN_LETTERS)]
        for r in range(self.rows):
            cells = [PIECE_SYMBOLS.get(self.grid[r][c], EMPTY_SYMBOL) for c in range(self.columns)]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
        return "\n".join(lines)


class GomokuGame:
    """A two-player Gomoku match. Player1 plays black (moves first)."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_type = "gomoku"
        self.board = GomokuBoard()
        self.moves = []
        self.current_side = "B"
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.finished = False
        self.forfeited = False
        self.winner = None
        self._undo_available = False

    @property
    def move_count(self):
        return len(self.moves)

    # ----- helpers -----
    def _display_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    def _player_for(self, side):
        return self.player1 if side == "B" else self.player2

    @staticmethod
    def _opponent(side):
        return "W" if side == "B" else "B"

    @staticmethod
    def _coordinate(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _sequence_string(self):
        return " ".join(move["coordinate"] for move in self.moves)

    def _log(self, operation_type, details):
        if self.game_id is None or self.db_manager is None:
            return
        self.db_manager.insert_operation_log(self.game_id, operation_type, time.time(), details)

    def _save_progress(self):
        if self.game_id is None or self.db_manager is None:
            return
        current = self._player_for(self.current_side).player_id
        self.db_manager.save_progress(self.game_id, self.move_count, self._sequence_string(),
                                      current, time.time())

    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into 0-based (row, col); None if invalid."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.fullmatch(text)
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return False
        return self.board.get_piece(row, col) is None

    def _dfs_count(self, row, col, dr, dc, piece):
        """Depth-first walk along one direction counting consecutive pieces of the same colour."""
        next_row, next_col = row + dr, col + dc
        if not (0 <= next_row < BOARD_SIZE and 0 <= next_col < BOARD_SIZE):
            return 0
        if self.board.get_piece(next_row, next_col) != piece:
            return 0
        return 1 + self._dfs_count(next_row, next_col, dr, dc, piece)

    def _line_length(self, row, col, dr, dc):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return 0
        return 1 + self._dfs_count(row, col, dr, dc, piece) + self._dfs_count(row, col, -dr, -dc, piece)

    def _max_line_length(self, row, col):
        return max(self._line_length(row, col, dr, dc) for dr, dc in DIRECTIONS)

    def _check_win(self, row, col):
        """True when the piece at (row, col) completes five or more in a line."""
        return any(self._line_length(row, col, dr, dc) >= WIN_LENGTH for dr, dc in DIRECTIONS)

    # ----- rule actions -----
    def make_move(self, row, col):
        if not self._is_valid_move(row, col):
            return False
        side = self.current_side
        self.board.place_piece(row, col, side)
        coordinate = self._coordinate(row, col)
        self.moves.append({"row": row, "col": col, "side": side, "coordinate": coordinate})
        self._undo_available = True
        self.current_side = self._opponent(side)
        self._log("move", f"{SIDE_NAMES[side]} {coordinate}")
        if self._check_win(row, col):
            self._finish(self._player_for(side), False)
        elif self.board.is_full():
            self._finish(None, False)
        elif self.move_count % SAVE_INTERVAL == 0:
            self._save_progress()
        return True

    def undo_last(self):
        """Undo only the most recent move."""
        if self.finished or not self.moves or not self._undo_available:
            return False
        last = self.moves.pop()
        self.board.place_piece(last["row"], last["col"], None)
        self.current_side = last["side"]
        self._undo_available = False
        self._log("undo", f"{SIDE_NAMES[last['side']]} undo {last['coordinate']}")
        self._save_progress()
        return True

    def forfeit(self, side=None):
        """The given side (default: side to move) resigns."""
        if self.finished:
            return False
        side = side or self.current_side
        self._log("forfeit", f"{SIDE_NAMES[side]} 认输")
        self._finish(self._player_for(self._opponent(side)), True)
        return True

    def _finish(self, winner, forfeited):
        self.finished = True
        self.winner = winner
        self.forfeited = forfeited
        self.end_time = time.time()
        if self.game_id is not None and self.db_manager is not None:
            if forfeited:
                self.db_manager.set_forfeited(self.game_id, True)
            winner_id = winner.player_id if winner is not None else None
            self.db_manager.finish_game(self.game_id, winner_id, self.end_time,
                                        self.move_count, self._sequence_string())
            self._log("finish", f"winner={winner_id} forfeited={forfeited}")

    def restore(self, move_sequence):
        """Replay a stored move sequence (used when recovering an unfinished battle)."""
        tokens = move_sequence.split() if move_sequence else []
        for token in tokens:
            position = self._parse_position(token)
            if position is None or not self.make_move(*position):
                raise ValueError(f"无法恢复对局：非法走法 {token}")

    # ----- session flow -----
    def start(self):
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            self.game_type, self.player1.player_id, self.player2.player_id, self.start_time)
        self._log("start", f"{self.player1.name}(黑) vs {self.player2.name}(白)")
        return self._run_loop()

    def resume(self, game_id, move_sequence, start_time=None):
        self.restore(move_sequence)
        self.game_id = game_id
        self.start_time = start_time if start_time is not None else time.time()
        self.db_manager.mark_recovered(game_id)
        self._log("resume", f"recovered after {self.move_count} moves")
        return self._run_loop()

    def _print_status(self):
        print(self.board.render(self._display_style()))
        player = self._player_for(self.current_side)
        last = f"上一手: {self.moves[-1]['coordinate']}" if self.moves else "尚未落子"
        print(f"第 {self.move_count + 1} 手 | 轮到 {player.name} ({SIDE_NAMES[self.current_side]}) | {last}")

    def _warn_threat(self, row, col):
        length = self._max_line_length(row, col)
        if length >= 4:
            print(f"提示：刚才的落子形成 {length} 连威胁，请注意防守。")

    def _handle_input(self, text):
        lowered = text.lower()
        if lowered in ("悔棋", "undo"):
            print("悔棋成功。" if self.undo_last() else "无法悔棋：只能撤销上一步，且上一步后未再悔棋。")
        elif lowered in ("认输", "forfeit"):
            self.forfeit()
        elif lowered in ("帮助", "help"):
            print("输入坐标落子（如 A10，列 A-O，行 1-15）；命令：悔棋、认输、帮助、退出。")
        elif lowered in ("退出", "exit"):
            raise ExitRequested()
        else:
            position = self._parse_position(text)
            if position is None:
                print("坐标格式无效：请输入列字母(A-O)加行号(1-15)，例如 A10。")
                return
            row, col = position
            if not self._is_valid_move(row, col):
                print("该位置已有棋子或不可落子，请重新选择。")
                return
            self.make_move(row, col)
            if not self.finished:
                self._warn_threat(row, col)

    def _print_result(self):
        if self.winner is not None:
            suffix = "（对方认输）" if self.forfeited else ""
            print(f"对局结束！{self.winner.name} 获胜{suffix}。")
        elif self.finished:
            print("对局结束：棋盘已满，平局。")

    def _run_loop(self):
        print("=" * 40)
        print(f"五子棋对局 #{self.game_id}：{self.player1.name}(黑) vs {self.player2.name}(白)")
        print("=" * 40)
        try:
            while not self.finished:
                self._print_status()
                text = ask("请输入落子坐标(如 A10)，或 悔棋/认输/帮助/退出: ").strip()
                self._handle_input(text)
        except ExitRequested:
            self._save_progress()
            self._log("suspend", "battle suspended by user")
            print("对局已保存，可在主菜单【继续对局】中恢复。")
            return False
        self._print_result()
        return True
