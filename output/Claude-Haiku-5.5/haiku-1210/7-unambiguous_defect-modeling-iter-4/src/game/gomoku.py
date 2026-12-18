"""Gomoku (five in a row) battle module."""
import re

from game.base_game import BaseGame


class GomokuBoard:
    """15x15 Gomoku board. Cell values are None, 'B' (black) or 'W' (white)."""

    SIZE = 15
    COLUMN_LABELS = "ABCDEFGHIJKLMNO"
    EMPTY_SYMBOL = "+"
    SYMBOLS = {"B": "●", "W": "○"}
    _ALIASES = {
        "B": "B", "BLACK": "B", "●": "B", "X": "B",
        "W": "W", "WHITE": "W", "○": "W", "O": "W",
    }
    SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "    "}

    def __init__(self, size=SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def is_inside(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_empty(self, row, col):
        return self.is_inside(row, col) and self.grid[row][col] is None

    def place_piece(self, row, col, piece):
        """Place a stone. piece None clears the cell. Row and column are 0-based."""
        if not self.is_inside(row, col):
            raise ValueError("position out of range")
        if piece is None:
            self.grid[row][col] = None
            return
        key = str(piece).strip().upper()
        if key not in self._ALIASES:
            raise ValueError("unknown piece: %r" % (piece,))
        self.grid[row][col] = self._ALIASES[key]

    def render(self, style="standard"):
        sep = self.SEPARATORS.get(style, self.SEPARATORS["standard"])
        lines = ["   " + "".join(label + sep for label in self.COLUMN_LABELS).rstrip()]
        for r in range(self.size):
            cells = []
            for c in range(self.size):
                value = self.grid[r][c]
                symbol = self.SYMBOLS[value] if value else self.EMPTY_SYMBOL
                cells.append(symbol + sep)
            lines.append("%2d " % (r + 1) + "".join(cells).rstrip())
        return "\n".join(lines)


class GomokuGame(BaseGame):
    """Interactive Gomoku battle. Black moves first."""

    GAME_TYPE = "gomoku"
    WIN_LENGTH = 5
    DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
    COORD_PATTERN = re.compile(r"^\s*([A-Oa-o])\s*(\d{1,2})\s*$")
    HELP_TEXT = (
        "命令: 坐标落子(如 H8)  undo 悔棋(仅可撤销上一步)  resign 认输\n"
        "      save 保存并返回菜单  help 帮助"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self.current_color = "B"
        self.last_move = None
        self.undo_available = False

    def _player_of(self, color):
        return self.player1 if color == "B" else self.player2

    @staticmethod
    def _opposite(color):
        return "W" if color == "B" else "B"

    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into 0-based (row, col), or None if invalid."""
        if not isinstance(text, str):
            return None
        match = self.COORD_PATTERN.match(text)
        if not match:
            return None
        col = GomokuBoard.COLUMN_LABELS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not 0 <= row < GomokuBoard.SIZE:
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        return self.board.is_inside(row, col) and self.board.grid[row][col] is None

    def _dfs_count(self, row, col, dr, dc, color):
        """DFS: number of consecutive stones of `color` starting at (row, col) along (dr, dc)."""
        if not self.board.is_inside(row, col) or self.board.grid[row][col] != color:
            return 0
        return 1 + self._dfs_count(row + dr, col + dc, dr, dc, color)

    def _check_win(self, row, col):
        """True if the stone at (row, col) forms a line of at least WIN_LENGTH."""
        color = self.board.grid[row][col]
        if color is None:
            return False
        for dr, dc in self.DIRECTIONS:
            forward = self._dfs_count(row + dr, col + dc, dr, dc, color)
            backward = self._dfs_count(row - dr, col - dc, -dr, -dc, color)
            if 1 + forward + backward >= self.WIN_LENGTH:
                return True
        return False

    def _threat_message(self, row, col):
        """Pre-check of threatening lines created by the stone at (row, col)."""
        color = self.board.grid[row][col]
        best = 0
        open_four = False
        for dr, dc in self.DIRECTIONS:
            forward = self._dfs_count(row + dr, col + dc, dr, dc, color)
            backward = self._dfs_count(row - dr, col - dc, -dr, -dc, color)
            length = 1 + forward + backward
            best = max(best, length)
            if length == 4:
                ends = [(row + dr * (forward + 1), col + dc * (forward + 1)),
                        (row - dr * (backward + 1), col - dc * (backward + 1))]
                if all(self.board.is_empty(r, c) for r, c in ends):
                    open_four = True
        if best == 4:
            return "活四，对手必须立即防守！" if open_four else "冲四，对手需要立即防守。"
        return ""

    def _board_full(self):
        return all(cell is not None for line in self.board.grid for cell in line)

    def apply_move_token(self, token):
        pos = self._parse_position(token)
        if pos is None:
            return False
        row, col = pos
        if not self._is_valid_move(row, col):
            return False
        self.board.place_piece(row, col, self.current_color)
        self.last_move = (row, col, self.current_color)
        self.current_color = self._opposite(self.current_color)
        return True

    def undo_last(self):
        """Undo only the most recent move. Returns the undone token or None."""
        if not self.undo_available or self.last_move is None:
            return None
        row, col, color = self.last_move
        self.board.place_piece(row, col, None)
        token = "%s%d" % (GomokuBoard.COLUMN_LABELS[col], row + 1)
        self.moves.pop()
        self.current_color = color
        self.last_move = None
        self.undo_available = False
        return token

    def _print_board(self):
        print(self.board.render(self.display_style))

    def run(self):
        """Interactive battle loop. Returns the battle result string."""
        self.ensure_record()
        print("\n五子棋对局开始: %s (黑●) vs %s (白○)" % (self.player1.name, self.player2.name))
        print(self.HELP_TEXT)
        while not self.finished:
            self._print_board()
            player = self._player_of(self.current_color)
            label = "黑子●" if self.current_color == "B" else "白子○"
            try:
                text = input("[%s · %s] 请落子: " % (player.name, label)).strip()
            except (EOFError, KeyboardInterrupt):
                print()
                self.suspend()
                return "suspended"
            if not text:
                continue
            command = text.lower()
            if command in ("help", "h", "?"):
                print(self.HELP_TEXT)
                continue
            if command in ("save", "quit", "exit"):
                self.suspend()
                print("对局已保存，可通过'继续对局'恢复。")
                return "suspended"
            if command == "undo":
                token = self.undo_last()
                if token is None:
                    print("只能撤销上一步棋，当前不可悔棋。")
                else:
                    self.log("undo", token)
                    self.flush()
                    print("已撤销 %s 的落子。" % token)
                continue
            if command in ("resign", "forfeit"):
                opponent = self._player_of(self._opposite(self.current_color))
                print("%s 认输，%s 获胜。" % (player.name, opponent.name))
                self.log("forfeit", "%s resigned" % player.name)
                self.finish(opponent, "forfeit")
                break
            pos = self._parse_position(text)
            if pos is None:
                print("输入无效：请使用'字母+数字'坐标(如 A10)，字母 A-O，数字 1-15。")
                continue
            row, col = pos
            if not self._is_valid_move(row, col):
                print("该位置已有棋子或超出范围，请重新选择。")
                continue
            token = "%s%d" % (GomokuBoard.COLUMN_LABELS[col], row + 1)
            self.apply_move_token(token)
            self.record_move(token)
            self.undo_available = True
            if self._check_win(row, col):
                self._print_board()
                print("恭喜 %s 五连获胜！" % player.name)
                self.finish(player, "win")
                break
            if self._board_full():
                self._print_board()
                print("棋盘已满，对局平局。")
                self.finish(None, "draw")
                break
            warning = self._threat_message(row, col)
            if warning:
                print("威胁提示: " + warning)
        if self.finished:
            self._print_board()
        return self.result
