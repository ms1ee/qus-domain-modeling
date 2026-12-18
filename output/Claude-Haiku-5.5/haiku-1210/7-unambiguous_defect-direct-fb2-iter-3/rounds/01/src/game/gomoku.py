"""Gomoku (five-in-a-row) battle module."""
from game.base import BaseGame

BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
EMPTY_SYMBOL = "+"
SYMBOLS = {BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
CELL_WIDTH = {"compact": 2, "standard": 3, "expanded": 4}


def parse_coordinate(text, size=BOARD_SIZE):
    """Parse a coordinate such as 'A10' into 0-based (row, col); None if invalid."""
    if not isinstance(text, str):
        return None
    text = text.strip().upper()
    if len(text) < 2:
        return None
    letter, number = text[0], text[1:]
    if letter not in COLUMN_LETTERS[:size] or not number.isdigit():
        return None
    row = int(number) - 1
    col = COLUMN_LETTERS.index(letter)
    if not 0 <= row < size:
        return None
    return row, col


def format_coordinate(row, col):
    return f"{COLUMN_LETTERS[col]}{row + 1}"


class GomokuBoard:
    """15x15 board. grid[row][col] holds 'B', 'W' or None (empty)."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        width = CELL_WIDTH.get(style, 3)
        lines = ["    " + "".join(COLUMN_LETTERS[c].ljust(width) for c in range(self.size))]
        for r in range(self.size):
            cells = [SYMBOLS.get(self.grid[r][c], EMPTY_SYMBOL).ljust(width)
                     for c in range(self.size)]
            lines.append(f"{r + 1:>3} " + "".join(cells).rstrip())
            if style == "expanded" and r < self.size - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)
        self.undo_used = False

    # ----------------------------------------------------------- rules
    def current_color(self):
        return BLACK if len(self.move_history) % 2 == 0 else WHITE

    def _parse_position(self, text):
        return parse_coordinate(text, self.board.size)

    def _is_valid_move(self, row, col):
        return (0 <= row < self.board.size and 0 <= col < self.board.size
                and self.board.grid[row][col] is None)

    def _dfs_count(self, row, col, dr, dc, color):
        """Depth-first walk counting consecutive stones of `color` in one direction."""
        nr, nc = row + dr, col + dc
        size = self.board.size
        if not (0 <= nr < size and 0 <= nc < size):
            return 0
        if self.board.grid[nr][nc] != color:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, color)

    def _line_length(self, row, col, color):
        best = 1
        for dr, dc in DIRECTIONS:
            total = (1 + self._dfs_count(row, col, dr, dc, color)
                     + self._dfs_count(row, col, -dr, -dc, color))
            best = max(best, total)
        return best

    def _check_win(self, row, col):
        color = self.board.grid[row][col]
        if color is None:
            return False
        return self._line_length(row, col, color) >= WIN_LENGTH

    def _threat_messages(self, row, col, color):
        """Pre-check of threatening lines (open/closed four and open three) via DFS."""
        size = self.board.size
        messages = []
        for dr, dc in DIRECTIONS:
            fwd = self._dfs_count(row, col, dr, dc, color)
            back = self._dfs_count(row, col, -dr, -dc, color)
            run = 1 + fwd + back
            ends = [(row + dr * (fwd + 1), col + dc * (fwd + 1)),
                    (row - dr * (back + 1), col - dc * (back + 1))]
            open_ends = sum(1 for r, c in ends
                            if 0 <= r < size and 0 <= c < size and self.board.grid[r][c] is None)
            if run == 4 and open_ends == 2:
                messages.append("活四：下一手必成五连，需立即防守")
            elif run == 4 and open_ends == 1:
                messages.append("冲四：对方必须立即防守")
            elif run == 3 and open_ends == 2:
                messages.append("活三：注意防守")
        return messages

    # ------------------------------------------------------------ moves
    def _apply_move(self, text):
        pos = self._parse_position(text)
        if pos is None:
            return None
        row, col = pos
        if not self._is_valid_move(row, col):
            return None
        self.board.place_piece(row, col, self.current_color())
        return format_coordinate(row, col)

    def render_text(self):
        return self.board.render(self._style())

    def help_text(self):
        return ("指令: 坐标落子（如 A10，列A-O，行1-15）| undo 悔棋(仅最后一步) | "
                "board 显示棋盘 | resign 认输 | quit 保存退出")

    def handle_command(self, cmd):
        if cmd in ("undo", "悔棋"):
            self.undo_last_move()
            return True
        if cmd in ("board", "棋盘"):
            self.render_board()
            return True
        return False

    def handle_move_input(self, text):
        if self.finished:
            return
        pos = self._parse_position(text)
        if pos is None:
            print("输入错误：坐标格式为 列字母+行号，例如 A10（列 A-O，行 1-15）。")
            return
        row, col = pos
        if not self._is_valid_move(row, col):
            print("该位置已有棋子，请重新选择。")
            return
        mover = self.current_player()
        color = self.current_color()
        canonical = self._apply_move(text)
        self._commit(canonical)
        self.undo_used = False
        self.render_board()
        print(f"{mover.name} 落子 {canonical}")
        if self._check_win(row, col):
            self._finish(mover, "five_in_row")
            return
        for msg in self._threat_messages(row, col, color):
            print(f"提示：{msg}")
        if self.board.is_full():
            self._finish(None, "draw")

    def undo_last_move(self):
        if self.finished:
            return
        if not self.move_history:
            print("当前没有可悔的棋步。")
            return
        if self.undo_used:
            print("只能悔棋一步，不可连续悔棋。")
            return
        last = self.move_history.pop()
        row, col = parse_coordinate(last, self.board.size)
        self.board.place_piece(row, col, None)
        self.undo_used = True
        self.flush_moves(force=True)
        self.log_operation("undo", last, self.current_player())
        print(f"已悔棋，撤销落子 {last}。")
        self.render_board()
