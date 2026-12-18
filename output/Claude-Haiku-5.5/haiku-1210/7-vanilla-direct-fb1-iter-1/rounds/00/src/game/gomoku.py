"""Gomoku (five-in-a-row) battle module."""
from game.base import BaseGame
from ui.board_view import render_gomoku

BLACK = 1
WHITE = 2
BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
THREAT_LENGTH = 4


class GomokuBoard:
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
        return all(cell is not None for line in self.grid for cell in line)


class GomokuGame(BaseGame):
    game_type = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self.stones = []          # (row, col, color) in play order
        self.undo_available = False

    # ----- basic helpers -------------------------------------------------
    def _current_color(self):
        return BLACK if len(self.stones) % 2 == 0 else WHITE

    def _current_player(self):
        return self.player1 if self._current_color() == BLACK else self.player2

    def move_tokens(self):
        return [self._format_position(r, c) for r, c, _ in self.stones]

    @staticmethod
    def _format_position(row, col):
        return "%s%d" % (COLUMN_LETTERS[col], row + 1)

    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into a 0-based (row, col)."""
        if not isinstance(text, str):
            return None
        token = text.strip().upper()
        if len(token) < 2 or len(token) > 3:
            return None
        letter = token[0]
        if letter not in COLUMN_LETTERS:
            return None
        number_text = token[1:]
        if not number_text.isdigit():
            return None
        number = int(number_text)
        if not 1 <= number <= BOARD_SIZE:
            return None
        return number - 1, COLUMN_LETTERS.index(letter)

    def _is_valid_move(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) is None

    # ----- DFS-based victory detection ----------------------------------
    def _dfs_line(self, row, col, dr, dc, color, visited):
        """Depth-first walk along one ray, counting connected stones of `color`."""
        r, c = row + dr, col + dc
        if not self.board.in_bounds(r, c) or (r, c) in visited:
            return 0
        if self.board.get_piece(r, c) != color:
            return 0
        visited.add((r, c))
        return 1 + self._dfs_line(r, c, dr, dc, color, visited)

    def _line_length(self, row, col, dr, dc):
        color = self.board.get_piece(row, col)
        visited = {(row, col)}
        return (1 + self._dfs_line(row, col, dr, dc, color, visited)
                + self._dfs_line(row, col, -dr, -dc, color, visited))

    def _check_win(self, row, col):
        if self.board.get_piece(row, col) is None:
            return False
        return any(self._line_length(row, col, dr, dc) >= WIN_LENGTH for dr, dc in DIRECTIONS)

    def _threat_on_move(self, row, col):
        """Pre-check: True when the stone at (row, col) forms a four-in-a-row threat."""
        if self.board.get_piece(row, col) is None:
            return False
        return any(self._line_length(row, col, dr, dc) == THREAT_LENGTH for dr, dc in DIRECTIONS)

    # ----- board mutation ------------------------------------------------
    def _place(self, row, col, color):
        self.board.place_piece(row, col, color)
        self.stones.append((row, col, color))

    def _remove_last(self):
        row, col, _ = self.stones.pop()
        self.board.place_piece(row, col, None)

    def make_move(self, row, col):
        if not self._is_valid_move(row, col):
            return False, "该位置无效：超出棋盘范围或已有棋子。"
        color = self._current_color()
        player = self._current_player()
        self._place(row, col, color)
        self.undo_available = True
        token = self._format_position(row, col)
        color_name = "黑" if color == BLACK else "白"
        self._log_operation("第%d手 %s(%s) 落子 %s" % (len(self.stones), player.name, color_name, token))
        self._record_action("move", token)
        message = "%s 落子 %s" % (player.name, token)
        if self._check_win(row, col):
            self.finish(player, "五连获胜")
            return True, message + "，五连获胜！"
        if self._threat_on_move(row, col):
            message += "，【四连警告】对手需立即防守！"
        if self.board.is_full():
            self.finish(None, "棋盘已满，平局")
            return True, message + "，平局！"
        return True, message

    def undo(self):
        if not self.stones:
            return False, "当前没有可悔的棋。"
        if not self.undo_available:
            return False, "只能悔棋上一手。"
        row, col, _ = self.stones[-1]
        token = self._format_position(row, col)
        self._remove_last()
        self.undo_available = False
        self._log_operation("悔棋：撤销 %s" % token)
        self._record_action("undo", "")
        return True, "已悔棋，撤销 %s。" % token

    def forfeit(self):
        current = self._current_player()
        winner = self.player2 if current is self.player1 else self.player1
        self.finish(winner, "认输")
        return True, "%s 认输，%s 获胜。" % (current.name, winner.name)

    def replay(self, entries):
        for action, payload in entries:
            if action == "move":
                pos = self._parse_position(payload)
                if pos is not None and self._is_valid_move(*pos):
                    self._place(pos[0], pos[1], self._current_color())
            elif action == "undo":
                if self.stones:
                    self._remove_last()
        self.undo_available = False

    # ----- interactive loop ---------------------------------------------
    def show_board(self):
        print(render_gomoku(self.board.grid, self._style()))

    def _style(self):
        return self.config.get_board_style()

    def run(self):
        if self.game_id is None:
            self.start_record()
        print("\n=== 五子棋对局 ===")
        print("黑方(●): %s    白方(○): %s" % (self.player1.name, self.player2.name))
        print("输入坐标落子（如 H8）。命令：undo 悔棋 / giveup 认输 / save 保存退出")
        try:
            while not self.finished:
                self.show_board()
                player = self._current_player()
                side = "黑(●)" if self._current_color() == BLACK else "白(○)"
                raw = self.read_input("[%s] %s 请落子: " % (side, player.name)).strip()
                command = raw.lower()
                if command in ("undo", "悔棋"):
                    ok, message = self.undo()
                elif command in ("giveup", "认输"):
                    ok, message = self.forfeit()
                elif command in ("save", "quit", "退出"):
                    self.flush()
                    print("对局已保存（编号 %s），可通过'继续对局'恢复。" % self.game_id)
                    return
                else:
                    pos = self._parse_position(raw)
                    if pos is None:
                        print("坐标格式错误，请输入列字母加行号，例如 H8。")
                        continue
                    ok, message = self.make_move(pos[0], pos[1])
                print(message)
            self.show_board()
        finally:
            self.flush()
