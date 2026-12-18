"""Gomoku (five-in-a-row) battle module on a 15x15 board."""
import re

from game.base import BaseGame

BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
BLACK_VALUES = ("B", "black", "X", 1, "●")
BLACK_SYMBOL = "●"
WHITE_SYMBOL = "○"
EMPTY_SYMBOL = "+"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
FOUR_LENGTH = 4
POSITION_PATTERN = re.compile(r"([A-O])\s*(\d{1,2})")


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def is_inside(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def symbol_at(self, row, col):
        piece = self.grid[row][col]
        if piece is None:
            return EMPTY_SYMBOL
        if piece in BLACK_VALUES:
            return BLACK_SYMBOL
        return WHITE_SYMBOL


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"
    SUPPORTS_UNDO = True

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)

    # ---- coordinates ----
    def _coordinate(self, row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _parse_position(self, text):
        """Parse 'A10' into 0-based (row, col). Returns None if malformed or out of range."""
        if not isinstance(text, str):
            return None
        m = POSITION_PATTERN.fullmatch(text.strip().upper())
        if m is None:
            return None
        col = COLUMN_LETTERS.index(m.group(1))
        number = int(m.group(2))
        if not 1 <= number <= BOARD_SIZE:
            return None
        return (number - 1, col)

    def _is_valid_move(self, row, col):
        return self.board.is_inside(row, col) and self.board.get_piece(row, col) is None

    def _color_for_turn(self):
        return BLACK if len(self.moves) % 2 == 0 else WHITE

    # ---- victory detection (DFS) ----
    def _dfs_line_length(self, row, col, dr, dc, color):
        """Iterative DFS over same-colored stones connected along the (dr, dc) axis."""
        visited = set()
        stack = [(row, col)]
        while stack:
            r, c = stack.pop()
            if (r, c) in visited:
                continue
            visited.add((r, c))
            for nr, nc in ((r + dr, c + dc), (r - dr, c - dc)):
                if (self.board.is_inside(nr, nc) and (nr, nc) not in visited
                        and self.board.get_piece(nr, nc) == color):
                    stack.append((nr, nc))
        return len(visited)

    def _check_win(self, row, col):
        color = self.board.get_piece(row, col)
        if color is None:
            return False
        for dr, dc in DIRECTIONS:
            if self._dfs_line_length(row, col, dr, dc, color) >= WIN_LENGTH:
                return True
        return False

    def _has_four(self, row, col):
        color = self.board.get_piece(row, col)
        if color is None:
            return False
        for dr, dc in DIRECTIONS:
            if self._dfs_line_length(row, col, dr, dc, color) == FOUR_LENGTH:
                return True
        return False

    # ---- move application ----
    def _place(self, row, col, color, persist=True, timestamp=None):
        replaced = self.board.get_piece(row, col)
        player = self.current_player()
        self.board.place_piece(row, col, color)
        return self._record_move(self._coordinate(row, col), player, timestamp=timestamp,
                                 persist=persist, row=row, col=col, color=color, replaced=replaced)

    def _revert_move(self, mv):
        self.board.place_piece(mv["row"], mv["col"], mv["replaced"])

    def _replay_move(self, coordinate, player_id, timestamp):
        pos = self._parse_position(coordinate)
        if pos is None:
            raise ValueError(f"无效的历史坐标: {coordinate}")
        self._place(pos[0], pos[1], self._color_for_turn(), persist=False, timestamp=timestamp)

    # ---- input ----
    def handle_input(self, text):
        forced = False
        if text.startswith(("!", "！")):
            forced = True
            text = text[1:].strip()
        pos = self._parse_position(text)
        if pos is None:
            self._say("输入无效：请输入坐标（如 A10），或指令 undo / forfeit / exit；覆盖请用 !A10")
            return False
        row, col = pos
        if not self._is_valid_move(row, col):
            if not forced:
                self._say("该位置已有棋子，请选择其他位置，或使用 !坐标 覆盖该位置")
                return False
        player = self.current_player()
        mv = self._place(row, col, self._color_for_turn())
        if mv["replaced"] is not None:
            self._log("overwrite", f"{player.name} 覆盖 {mv['coordinate']}")
            self._say(f"{player.name} 覆盖落子 {mv['coordinate']}")
        else:
            self._say(f"{player.name} 落子 {mv['coordinate']}")
        if self._check_win(row, col):
            self._conclude(player, f"{player.name} 五连获胜")
            return True
        if self._has_four(row, col):
            self._say("警告: 出现四连，下一手可能形成五连！")
        if self.board.is_full():
            self._conclude(None, "棋盘已满，和棋")
        return True

    # ---- rendering ----
    def render_lines(self):
        spacing = " " * self._spacing()
        lines = [f"● 黑方: {self.player1.name}    ○ 白方: {self.player2.name}",
                 "   " + spacing.join(COLUMN_LETTERS)]
        for row in range(BOARD_SIZE - 1, -1, -1):
            cells = [self.board.symbol_at(row, col) for col in range(BOARD_SIZE)]
            lines.append(f"{row + 1:>2} " + spacing.join(cells))
        return lines
