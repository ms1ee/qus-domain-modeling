"""Gomoku (five-in-a-row) battle module on a 15x15 board."""

from game.base import BaseGame

BOARD_SIZE = 15
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
SYMBOLS = {BLACK: "●", WHITE: "○", None: "+"}


class GomokuBoard:
    """15x15 board; grid[row][col] holds 'B', 'W' or None. Row 0 is the top row."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COLUMN_LABELS[:self.size])]
        for r in range(self.size):
            cells = sep.join(SYMBOLS[self.grid[r][c]] for c in range(self.size))
            lines.append(f"{r + 1:>2} {cells}")
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()

    def _reset_board(self):
        self.board = GomokuBoard()

    # ----- coordinates ---------------------------------------------------
    @staticmethod
    def _token(row, col):
        return f"{COLUMN_LABELS[col]}{row + 1}"

    def _parse_position(self, text):
        """Parse 'A10' style coordinates into 0-based (row, col), or None."""
        if not isinstance(text, str):
            return None
        t = text.strip().upper()
        if len(t) < 2 or len(t) > 3:
            return None
        col_char = t[0]
        if col_char not in COLUMN_LABELS:
            return None
        number = t[1:]
        if not number.isdigit():
            return None
        row = int(number) - 1
        if not 0 <= row < BOARD_SIZE:
            return None
        return row, COLUMN_LABELS.index(col_char)

    def _in_bounds(self, row, col):
        return 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE

    def _is_valid_move(self, row, col):
        if not self._in_bounds(row, col):
            return False
        return self.board.grid[row][col] is None

    # ----- victory detection --------------------------------------------
    def _dfs_count(self, row, col, dr, dc, color):
        """Depth-first walk counting consecutive stones of `color` in one direction."""
        nr, nc = row + dr, col + dc
        if not self._in_bounds(nr, nc) or self.board.grid[nr][nc] != color:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, color)

    def _line_length(self, row, col, dr, dc):
        color = self.board.grid[row][col]
        return 1 + self._dfs_count(row, col, dr, dc, color) + self._dfs_count(row, col, -dr, -dc, color)

    def _max_line(self, row, col):
        if self.board.grid[row][col] is None:
            return 0
        return max(self._line_length(row, col, dr, dc) for dr, dc in DIRECTIONS)

    def _check_win(self, row, col):
        """True if the stone at (row, col) forms five or more in a row."""
        return self._max_line(row, col) >= 5

    def find_five_points(self, color):
        """Empty points where placing `color` would complete five in a row."""
        points = []
        grid = self.board.grid
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                if grid[r][c] is None:
                    grid[r][c] = color
                    if self._max_line(r, c) >= 5:
                        points.append((r, c))
                    grid[r][c] = None
        return points

    # ----- move handling -------------------------------------------------
    def _color_to_move(self):
        return BLACK if len(self.moves) % 2 == 0 else WHITE

    def _apply_token(self, token):
        pos = self._parse_position(token)
        if pos is None:
            return False
        row, col = pos
        if not self._is_valid_move(row, col):
            return False
        color = self._color_to_move()
        self.board.place_piece(row, col, color)
        self.moves.append(self._token(row, col))
        return True

    def _label(self, color):
        return "黑方●" if color == BLACK else "白方○"

    def _warn_after_move(self, row, col, mover):
        line = self._max_line(row, col)
        if line >= 4:
            print(f"警告：{self._label(mover)}已形成 {line} 连，对手必须立即防守！")
        elif line == 3:
            print(f"提示：{self._label(mover)}形成三连，注意后续威胁。")
        opponent = WHITE if mover == BLACK else BLACK
        threats = self.find_five_points(opponent)
        if threats:
            spots = ", ".join(self._token(r, c) for r, c in threats)
            print(f"高危预警：对手可在 {spots} 形成五连，请立即防守！")

    # ----- presentation --------------------------------------------------
    def render(self):
        print("\n" + "=" * 44)
        print(f"五子棋 | 第 {len(self.moves) + 1} 手 | "
              f"黑●: {self.player1.name}  白○: {self.player2.name}")
        print(self.board.render(self.config.board_style))
        last = self.moves[-1] if self.moves else "无"
        print(f"上一手: {last}")

    def _print_help(self):
        print("输入坐标落子（列字母A-O + 行号1-15，例如 H8）。")
        print("命令: undo 悔棋(仅上一手) | forfeit 认输 | save 保存退出 | help 帮助")

    # ----- main loop -----------------------------------------------------
    def play(self):
        while not self.finished:
            self.render()
            player = self.current_player()
            color = self._color_to_move()
            text = self._read(
                f"[{self._label(color)} {player.name}] 落子坐标 / undo / forfeit / save / help: "
            ).strip()
            cmd = text.lower()
            if cmd in ("save", "quit", "exit", "q"):
                self.suspend()
                return "suspended"
            if cmd == "undo":
                self.undo()
                continue
            if cmd in ("forfeit", "giveup"):
                self.forfeit()
                continue
            if cmd in ("help", "h", "?"):
                self._print_help()
                continue
            pos = self._parse_position(text)
            if pos is None:
                print("输入错误：坐标格式应为列字母+行号，例如 H8（A-O，1-15）。")
                continue
            row, col = pos
            if not self._is_valid_move(row, col):
                print("该位置不可落子：超出棋盘或已有棋子。")
                continue
            self._apply_token(self._token(row, col))
            token = self.moves[-1]
            self.undo_available = True
            self._log("move", f"{token} by {player.name}")
            self._after_move()
            if self._check_win(row, col):
                self.render()
                self._finalize(player, "five_in_a_row")
                continue
            if self.board.is_full():
                self.render()
                self._finalize(None, "draw")
                continue
            self._warn_after_move(row, col, color)
        return "finished"
