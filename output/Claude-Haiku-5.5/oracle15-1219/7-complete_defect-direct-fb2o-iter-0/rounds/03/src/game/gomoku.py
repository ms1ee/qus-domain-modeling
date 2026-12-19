"""Gomoku (five-in-a-row) game: board, rules, threat analysis and battle loop."""

import re
import time

BOARD_SIZE = 15
COLS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○", None: "+"}
EMPTY_VALUES = (None, 0, "", "+")
DIRECTIONS = ((1, 0), (0, 1), (1, 1), (1, -1))
WIN_LENGTH = 5
FLUSH_INTERVAL = 5
STYLE_SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "   "}

_POSITION_RE = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")


def parse_gomoku_position(text):
    """Parse a coordinate such as 'A10' into 0-based (row, col). Returns None if invalid."""
    if not isinstance(text, str):
        return None
    match = _POSITION_RE.match(text.strip())
    if not match:
        return None
    col = COLS.index(match.group(1).upper())
    number = int(match.group(2))
    if not 1 <= number <= BOARD_SIZE:
        return None
    return number - 1, col


def format_gomoku_position(row, col):
    return f"{COLS[col]}{row + 1}"


class GomokuBoard:
    """15x15 board. Cells hold None, BLACK or WHITE."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_full(self):
        return all(cell not in EMPTY_VALUES for row in self.grid for cell in row)

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, STYLE_SEPARATORS["standard"])
        expanded = style == "expanded"
        lines = ["   " + sep.join(COLS)]
        for r in range(self.size):
            cells = sep.join(
                PIECE_SYMBOLS.get(self.grid[r][c], "+") if self.grid[r][c] not in (0, "")
                else "+"
                for c in range(self.size))
            lines.append(f"{r + 1:>2} {cells}")
            if expanded and r < self.size - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame:
    """A two-player Gomoku match. Player1 plays black and moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard()
        self.moves = []                 # list of (row, col, color)
        self.game_id = None
        self.current_color = BLACK
        self.start_time = None
        self.winner = None
        self.finished = False
        self.can_undo = False
        self.operation_log = []
        self._log_cache = []
        self._pending_moves = 0
        self.input_func = input
        self.output_func = print

    # ----- basic helpers -----
    def player_for_color(self, color):
        return self.player1 if color == BLACK else self.player2

    @staticmethod
    def _opponent_color(color):
        return WHITE if color == BLACK else BLACK

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_style()

    def _out(self, text=""):
        self.output_func(text)

    def move_sequence_text(self):
        return " ".join(format_gomoku_position(r, c) for r, c, _ in self.moves)

    def _is_valid_move(self, row, col):
        """A move is valid when the coordinate is inside the board and the cell is empty."""
        if not isinstance(row, int) or not isinstance(col, int):
            return False
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) in EMPTY_VALUES

    # ----- rule engine -----
    def _dfs_count(self, row, col, dr, dc, piece):
        """Count consecutive same-colour pieces from (row, col) in direction (dr, dc)."""
        r, c = row + dr, col + dc
        if self.board.in_bounds(r, c) and self.board.get_piece(r, c) == piece:
            return 1 + self._dfs_count(r, c, dr, dc, piece)
        return 0

    def _check_win(self, row, col):
        piece = self.board.get_piece(row, col)
        if piece in EMPTY_VALUES:
            return False
        for dr, dc in DIRECTIONS:
            total = (1 + self._dfs_count(row, col, dr, dc, piece)
                     + self._dfs_count(row, col, -dr, -dc, piece))
            if total >= WIN_LENGTH:
                return True
        return False

    def analyze_threats(self, row, col):
        """Pre-check lines through (row, col): four-in-a-row and open-three warnings."""
        piece = self.board.get_piece(row, col)
        warnings = []
        if piece in EMPTY_VALUES:
            return warnings
        for dr, dc in DIRECTIONS:
            forward = self._dfs_count(row, col, dr, dc, piece)
            backward = self._dfs_count(row, col, -dr, -dc, piece)
            total = 1 + forward + backward
            if total >= 4:
                warnings.append(f"警告：{format_gomoku_position(row, col)} 处形成 {total} 连，下一手可能五连！")
            elif total == 3:
                end_a = (row + (forward + 1) * dr, col + (forward + 1) * dc)
                end_b = (row - (backward + 1) * dr, col - (backward + 1) * dc)
                if (self.board.in_bounds(*end_a) and self.board.in_bounds(*end_b)
                        and self.board.get_piece(*end_a) in EMPTY_VALUES
                        and self.board.get_piece(*end_b) in EMPTY_VALUES):
                    warnings.append(f"提示：{format_gomoku_position(row, col)} 处形成活三，注意防守。")
        return warnings

    # ----- state changes -----
    def _apply_move(self, row, col):
        color = self.current_color
        self.board.place_piece(row, col, color)
        self.moves.append((row, col, color))
        self.can_undo = True
        self.current_color = self._opponent_color(color)

    def _set_winner(self, color):
        self.winner = self.player_for_color(color)
        self.finished = True

    def _log(self, text):
        self.operation_log.append(f"{time.strftime('%H:%M:%S')} {text}")
        self._log_cache.append((text, int(time.time())))

    def make_move(self, row, col):
        """Place the current colour at (row, col). Returns True when the move is accepted."""
        if self.finished or not self._is_valid_move(row, col):
            return False
        color = self.current_color
        self._apply_move(row, col)
        name = "黑" if color == BLACK else "白"
        self._log(f"{name} {format_gomoku_position(row, col)}")
        if self._check_win(row, col):
            self._set_winner(color)
        elif self.board.is_full():
            self.finished = True
        return True

    def undo(self):
        """Undo only the last move."""
        if self.finished or not self.moves or not self.can_undo:
            return False
        row, col, color = self.moves.pop()
        self.board.place_piece(row, col, None)
        self.current_color = color
        self.can_undo = False
        self._log(f"撤销 {format_gomoku_position(row, col)}")
        return True

    def forfeit(self, color=None):
        """The given colour (default: side to move) gives up."""
        if self.finished:
            return False
        loser = self.current_color if color is None else color
        self._set_winner(self._opponent_color(loser))
        self._log(f"{'黑' if loser == BLACK else '白'}方认输")
        return True

    # ----- persistence -----
    def start(self):
        """Create the database record for this game if not yet created."""
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db_manager.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, self.start_time)

    def restore(self, game_id, move_sequence):
        """Rebuild an unfinished game from its stored move sequence."""
        self.game_id = game_id
        self.board = GomokuBoard()
        self.moves = []
        self.current_color = BLACK
        self.winner = None
        self.finished = False
        self.can_undo = False
        for token in (move_sequence or "").split():
            pos = parse_gomoku_position(token)
            if pos is None or not self._is_valid_move(*pos):
                raise ValueError(f"Corrupted move sequence at token: {token}")
            self._apply_move(*pos)
            if self._check_win(*pos):
                self._set_winner(self.moves[-1][2])
                break
            if self.board.is_full():
                self.finished = True
                break
        return True

    def flush(self):
        """Write cached moves and operation logs to the database."""
        if self.game_id is None or self.db_manager is None:
            return
        self.db_manager.save_progress(self.game_id, self.move_sequence_text(), len(self.moves))
        if self._log_cache:
            self.db_manager.add_operation_logs(self.game_id, self._log_cache)
            self._log_cache = []
        self._pending_moves = 0

    def _finish_record(self):
        if self.game_id is None:
            return
        self.flush()
        winner_id = self.winner.player_id if self.winner is not None else None
        self.db_manager.finish_game(self.game_id, winner_id, int(time.time()),
                                    len(self.moves), self.move_sequence_text())

    # ----- interaction -----
    def render(self):
        self._out(self.board.render(self._style()))

    def _prompt(self):
        color = self.current_color
        player = self.player_for_color(color)
        symbol = "●" if color == BLACK else "○"
        return (f"[{player.name} {symbol}] 请输入落子坐标(如 H8)，"
                f"或输入 undo/forfeit/save/help: ")

    def _print_help(self):
        self._out("命令说明：坐标格式为 列字母A-O + 行号1-15，例如 A10；"
                  "undo 悔棋(仅上一步)；forfeit 认输；save 保存退出；help 帮助。")

    def play(self):
        """Run the battle loop. Returns 'finished' or 'suspended'."""
        self.start()
        self._print_help()
        while not self.finished:
            self.render()
            try:
                raw = self.input_func(self._prompt()).strip()
            except (EOFError, KeyboardInterrupt):
                self._out("\n对局已暂存，可通过'继续对局'恢复。")
                self.flush()
                return "suspended"

            command = raw.lower()
            if command in ("save", "exit", "quit"):
                self.flush()
                self._out("对局已保存，可稍后通过'继续对局'恢复。")
                return "suspended"
            if command == "undo":
                self._out("已悔棋。" if self.undo() else "当前无法悔棋（仅可撤销上一步）。")
                continue
            if command == "forfeit":
                self.forfeit()
                continue
            if command == "help":
                self._print_help()
                continue

            pos = parse_gomoku_position(raw)
            if pos is None:
                self._out("输入无效：请使用如 A10 的坐标格式（列A-O，行1-15）。")
                continue
            row, col = pos
            if not self._is_valid_move(row, col):
                self._out("该位置已有棋子或无法落子，请重新选择。")
                continue

            self.make_move(row, col)
            self._pending_moves += 1
            if self._pending_moves >= FLUSH_INTERVAL:
                self.flush()
            for warning in self.analyze_threats(row, col):
                self._out(warning)

        self._finish_record()
        self.render()
        if self.winner is not None:
            self._out(f"对局结束：{self.winner.name} 获胜！")
        else:
            self._out("对局结束：平局。")
        return "finished"
