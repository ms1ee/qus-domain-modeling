"""Gomoku (five-in-a-row) battle module."""

import time

BOARD_SIZE = 15
EMPTY, BLACK, WHITE = 0, 1, 2
COL_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
WIN_LENGTH = 5
SAVE_INTERVAL = 5
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
UNDO_KEYWORD = "undo"
FORFEIT_KEYWORDS = ("forfeit", "resign")
SAVE_KEYWORDS = ("save", "quit", "exit")
LOG_KEYWORD = "log"


def parse_gomoku_position(text):
    """Parse coordinates such as 'A10' into 0-based (row, col); None if invalid."""
    if not isinstance(text, str):
        return None
    token = text.strip().upper()
    if len(token) < 2 or len(token) > 3:
        return None
    letter, digits = token[0], token[1:]
    if letter not in COL_LETTERS or not digits.isdigit():
        return None
    number = int(digits)
    if not 1 <= number <= BOARD_SIZE:
        return None
    return (number - 1, COL_LETTERS.index(letter))


def position_to_text(row, col):
    return f"{COL_LETTERS[col]}{row + 1}"


def _position_error(text):
    token = text.strip().upper()
    if len(token) >= 2 and token[0] in COL_LETTERS and token[1:].isdigit():
        return f"坐标超出棋盘范围（列 A-O，行 1-{BOARD_SIZE}）。"
    return "坐标格式错误，请输入如 A10 或 H8 的坐标。"


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def is_inside(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        self.grid[row][col] = EMPTY if piece is None else piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        if style == "compact":
            return "\n".join(sep.join(SYMBOLS[cell] for cell in row) for row in self.grid)
        label_width = 3
        lines = [" " * label_width + sep.join(COL_LETTERS[:self.size])]
        for index, row in enumerate(self.grid, start=1):
            cells = sep.join(SYMBOLS[cell] for cell in row)
            lines.append(f"{index:>2} {cells}")
        return "\n".join(lines)


class GomokuGame:
    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard(BOARD_SIZE)
        self.current_color = BLACK
        self.move_history = []   # list of (row, col, color)
        self.operation_log = []
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self._undo_used = False
        self._unsaved_moves = 0

    # ----- helpers -----
    def _player_for(self, color):
        return self.player1 if color == BLACK else self.player2

    @staticmethod
    def _opponent(color):
        return WHITE if color == BLACK else BLACK

    def _parse_position(self, text):
        return parse_gomoku_position(text)

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not self.board.is_inside(row, col):
            return False
        return self.board.grid[row][col] == EMPTY

    def _dfs_count(self, row, col, d_row, d_col, color):
        """Depth-first walk along one direction counting consecutive same-color stones."""
        next_row, next_col = row + d_row, col + d_col
        if not self.board.is_inside(next_row, next_col):
            return 0
        if self.board.grid[next_row][next_col] != color:
            return 0
        return 1 + self._dfs_count(next_row, next_col, d_row, d_col, color)

    def _line_length(self, row, col, d_row, d_col, color):
        return (1 + self._dfs_count(row, col, d_row, d_col, color)
                + self._dfs_count(row, col, -d_row, -d_col, color))

    def _max_line(self, row, col):
        color = self.board.grid[row][col]
        if color == EMPTY:
            return 0
        return max(self._line_length(row, col, d_row, d_col, color)
                   for d_row, d_col in DIRECTIONS)

    def _check_win(self, row, col):
        if not self.board.is_inside(row, col):
            return False
        return self._max_line(row, col) >= WIN_LENGTH

    def _threat_message(self, row, col):
        length = self._max_line(row, col)
        if length >= 4:
            return "警告：对方形成冲四（四连），请立即防守！"
        if length == 3:
            return "提示：出现三连，注意防范三转四。"
        return None

    def move_sequence_text(self):
        return " ".join(position_to_text(row, col) for row, col, _ in self.move_history)

    def save_progress(self):
        if self.game_id is None:
            return
        self.db_manager.save_progress(self.game_id, len(self.move_history),
                                      self.move_sequence_text())
        self._unsaved_moves = 0

    def _finish(self, winner_color):
        self.finished = True
        self.winner = None if winner_color is None else self._player_for(winner_color)
        if self.game_id is not None:
            winner_id = self.winner.player_id if self.winner is not None else None
            self.db_manager.finish_game(self.game_id, winner_id, int(time.time()),
                                        len(self.move_history), self.move_sequence_text())
            self._unsaved_moves = 0

    # ----- moves -----
    def apply_move(self, row, col):
        """Place the current player's stone; returns a list of messages."""
        if not self._is_valid_move(row, col):
            raise ValueError("invalid move")
        color = self.current_color
        player = self._player_for(color)
        self.board.place_piece(row, col, color)
        self.move_history.append((row, col, color))
        self._undo_used = False
        self._unsaved_moves += 1
        self.operation_log.append(
            f"第{len(self.move_history)}手 {player.name} 落子 {position_to_text(row, col)}")
        messages = [f"{player.name} 落子 {position_to_text(row, col)}"]
        if self._check_win(row, col):
            self._finish(color)
            messages.append(f"五连成功！{player.name} 获胜！")
        elif len(self.move_history) == BOARD_SIZE * BOARD_SIZE:
            self._finish(None)
            messages.append("棋盘已满，和棋。")
        else:
            self.current_color = self._opponent(color)
            warning = self._threat_message(row, col)
            if warning:
                messages.append(warning)
        if not self.finished and self._unsaved_moves >= SAVE_INTERVAL:
            self.save_progress()
        return messages

    def undo_last_move(self):
        """Undo only the most recent move; consecutive undos are not allowed."""
        if self.finished or not self.move_history or self._undo_used:
            return False
        row, col, color = self.move_history.pop()
        self.board.place_piece(row, col, None)
        self.current_color = color
        self._undo_used = True
        self.operation_log.append(f"撤销第{len(self.move_history) + 1}手 {position_to_text(row, col)}")
        self.save_progress()
        return True

    def forfeit(self):
        loser = self.current_color
        self.operation_log.append(f"{self._player_for(loser).name} 认输")
        self._finish(self._opponent(loser))

    def replay(self, move_text):
        for token in (move_text or "").split():
            position = self._parse_position(token)
            if position is None or not self._is_valid_move(*position):
                raise ValueError(f"无效的历史步: {token}")
            self.apply_move(*position)
        self._unsaved_moves = 0

    # ----- session -----
    def _show_board(self, style):
        print(self.board.render(style))
        player = self._player_for(self.current_color)
        symbol = SYMBOLS[self.current_color]
        print(f"当前回合: {player.name} ({symbol}) 已走 {len(self.move_history)} 手")

    def _play_loop(self):
        style = self.config_manager.get_display_style()
        while not self.finished:
            self._show_board(style)
            try:
                text = input("请输入坐标(如 H8)，或输入 undo/forfeit/log/save: ").strip()
            except (EOFError, KeyboardInterrupt):
                self.save_progress()
                print("\n对局已暂存，可通过“继续对局”恢复。")
                return
            if not text:
                continue
            command = text.lower()
            if command == UNDO_KEYWORD:
                if self.undo_last_move():
                    print("已悔棋一步。")
                else:
                    print("当前无法悔棋（只能撤销上一手，且不能连续悔棋）。")
            elif command in FORFEIT_KEYWORDS:
                self.forfeit()
                print(f"{self._player_for(self._opponent(self.current_color)).name} 获胜（对方认输）。")
            elif command in SAVE_KEYWORDS:
                self.save_progress()
                print("对局已保存，返回主菜单。")
                return
            elif command == LOG_KEYWORD:
                print("\n".join(self.operation_log) or "暂无操作记录。")
            else:
                position = self._parse_position(text)
                if position is None:
                    print(_position_error(text))
                    continue
                if not self._is_valid_move(*position):
                    print("该位置已有棋子，或对局已结束。")
                    continue
                for message in self.apply_move(*position):
                    print(message)
        self._announce_result()

    def _announce_result(self):
        if self.winner is None:
            print("对局结束，和棋。")
        else:
            print(f"对局结束，{self.winner.name} 获胜！")

    def run(self, record=None):
        """Start a new battle, or resume one from a database record dict."""
        if record is None:
            self.start_time = int(time.time())
            self.game_id = self.db_manager.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, self.start_time)
        else:
            self.game_id = record["game_id"]
            self.start_time = record["start_time"]
            self.replay(record.get("move_sequence", ""))
        self.config_manager.set("unfinished_game_id", self.game_id)
        self._play_loop()
        if self.finished:
            self.config_manager.set("unfinished_game_id", None)
        return self.winner
