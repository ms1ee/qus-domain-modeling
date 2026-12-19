"""Gomoku (five-in-a-row) battle module on a 15x15 board."""

from game.base import BattleSession

BOARD_SIZE = 15
BLACK = "black"
WHITE = "white"
SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
THREAT_LENGTH = 4


class GomokuBoard:
    """15x15 grid; grid[row][col] holds BLACK, WHITE or None."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)


class GomokuGame(BattleSession):
    """Two-player gomoku battle. Player1 plays black and moves first."""

    GAME_TYPE = "gomoku"
    PROMPT = "请输入落子坐标(如 H8)或指令: "

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self.current_color = BLACK
        self.history = []

    # ----- basic helpers -----
    def _player_for_color(self, color):
        return self.player1 if color == BLACK else self.player2

    def _symbol_for_color(self, color):
        return SYMBOLS[color]

    def _in_bounds(self, row, col):
        return 0 <= row < self.board.size and 0 <= col < self.board.size

    def format_position(self, row, col):
        return f"{chr(ord('A') + col)}{row + 1}"

    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into a 0-based (row, col), or None."""
        if not isinstance(text, str):
            return None
        token = text.strip().upper()
        if len(token) < 2 or len(token) > 3:
            return None
        letter = token[0]
        if not ("A" <= letter <= chr(ord("A") + self.board.size - 1)):
            return None
        number = token[1:]
        if not number.isdigit():
            return None
        row_number = int(number)
        if not 1 <= row_number <= self.board.size:
            return None
        return row_number - 1, ord(letter) - ord("A")

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not self._in_bounds(row, col):
            return False
        return self.board.grid[row][col] is None

    def _place(self, row, col, color):
        self.board.place_piece(row, col, color)
        self.history.append((row, col, color))

    def _switch_turn(self):
        self.current_color = WHITE if self.current_color == BLACK else BLACK
        self.current_player = self._player_for_color(self.current_color)

    # ----- win detection (DFS) -----
    def _dfs_count(self, row, col, dr, dc, color):
        """Count consecutive same-colour stones from (row, col) in one direction (DFS)."""
        count = 0
        visited = set()
        stack = [(row + dr, col + dc)]
        while stack and count < WIN_LENGTH:
            r, c = stack.pop()
            if (r, c) in visited or not self._in_bounds(r, c):
                continue
            visited.add((r, c))
            if self.board.grid[r][c] != color:
                continue
            count += 1
            stack.append((r + dr, c + dc))
        return count

    def _line_length(self, row, col):
        """Longest line through (row, col) of the colour stored there."""
        color = self.board.grid[row][col]
        if color is None:
            return 0
        best = 1
        for dr, dc in DIRECTIONS:
            length = 1 + self._dfs_count(row, col, dr, dc, color) + self._dfs_count(row, col, -dr, -dc, color)
            best = max(best, length)
        return best

    def _check_win(self, row, col):
        """True if the piece at (row, col) completes five or more in a row."""
        return self._line_length(row, col) >= WIN_LENGTH

    # ----- moves -----
    def make_move(self, row, col):
        if not self._is_valid_move(row, col):
            return False
        player = self.current_player
        color = self.current_color
        self._place(row, col, color)
        text = self.format_position(row, col)
        self._record_move(text)
        self.undo_available = True
        self._log(f"{player.name} 落子 {text}")
        self.notice = f"{player.name} 落子 {text}"

        if self._check_win(row, col):
            self._finish(player)
            self.notice = f"{player.name} 连成五子，获得胜利！"
            return True
        if self.board.is_full():
            self._finish(None)
            self.notice = "棋盘已满，平局。"
            return True

        self._switch_turn()
        if self._line_length(row, col) >= THREAT_LENGTH:
            self.notice += "  【注意: 已形成四连威胁】"
        return True

    def _apply_text(self, text):
        position = self._parse_position(text)
        if position is None or not self._is_valid_move(*position):
            return False
        self._place(position[0], position[1], self.current_color)
        self._switch_turn()
        return True

    def _revert_last(self):
        row, col, color = self.history.pop()
        self.board.place_piece(row, col, None)
        self.current_color = color
        self.current_player = self._player_for_color(color)

    # ----- presentation -----
    def render_board(self):
        style = self._display_style()
        size = self.board.size
        grid = self.board.grid
        if style == "compact":
            return "\n".join(
                " ".join(SYMBOLS[grid[r][c]] for c in range(size)) for r in range(size)
            )
        separator = "  " if style == "expanded" else " "
        letters = [chr(ord("A") + i) for i in range(size)]
        header = "   " + separator.join(letters)
        lines = [header]
        for r in range(size):
            cells = separator.join(SYMBOLS[grid[r][c]] for c in range(size))
            lines.append(f"{r + 1:>2} " + cells)
        return "\n".join(lines)

    def status_line(self):
        symbol = self._symbol_for_color(self.current_color)
        return f"当前回合: {self.current_player.name} ({symbol})  手数: {len(self.moves)}"

    def help_text(self):
        return (
            "指令说明: 输入坐标(如 H8)落子 | undo/撤销 悔棋(仅上一步) | "
            "giveup/认输 | help/帮助"
        )

    def handle_command(self, raw):
        if self.handle_common(raw):
            return
        position = self._parse_position(raw)
        if position is None:
            self.notice = "输入错误：请使用“字母+数字”坐标，例如 A10 (列A-O，行1-15)。"
            return
        if not self._is_valid_move(*position):
            self.notice = "该位置不可落子（已有棋子或超出棋盘）。"
            return
        self.make_move(*position)
