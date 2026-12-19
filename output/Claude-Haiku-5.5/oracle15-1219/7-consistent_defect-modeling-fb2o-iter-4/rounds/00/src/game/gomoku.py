"""Gomoku (five in a row) battle module: board, rules, win detection and flow."""

from game.base import BaseGame

BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
PIECE_SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
WARNING_LENGTH = 4
CELL_WIDTH = {"compact": 2, "standard": 3, "expanded": 4}


def parse_coordinate(text):
    """Parse a coordinate such as 'A10' into a 0-based (row, col). Returns None if invalid."""
    if not isinstance(text, str):
        return None
    value = text.strip().upper()
    if len(value) < 2 or len(value) > 3:
        return None
    column_char = value[0]
    if column_char not in COLUMN_LETTERS:
        return None
    number_text = value[1:]
    if not number_text.isdigit():
        return None
    number = int(number_text)
    if not 1 <= number <= BOARD_SIZE:
        return None
    return number - 1, COLUMN_LETTERS.index(column_char)


def format_coordinate(row, col):
    return f"{COLUMN_LETTERS[col]}{row + 1}"


class GomokuBoard:
    """15x15 board. grid[row][col] holds BLACK, WHITE or None."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        width = CELL_WIDTH.get(style, CELL_WIDTH["standard"])
        lines = ["    " + "".join(letter.center(width) for letter in COLUMN_LETTERS[:self.size])]
        for row in range(self.size):
            cells = "".join(
                PIECE_SYMBOLS[self.grid[row][col]].center(width) for col in range(self.size)
            )
            lines.append(f"{row + 1:>3} {cells}".rstrip())
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"
    PROMPT = "落子坐标(如 H8) / undo悔棋 / forfeit认输 / quit暂存退出 / help帮助: "

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)
        self.last_move = None  # (row, col, previous_piece, token) of the last move only

    # ----- rules -----
    def _current_piece(self):
        return BLACK if len(self.tokens) % 2 == 0 else WHITE

    def _parse_position(self, text):
        return parse_coordinate(text)

    def _in_bounds(self, row, col):
        return 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE

    def _is_valid_move(self, row, col):
        """Boundary check; placing the same colour on the same cell is a repeated move.
        Placing over an opposing piece is allowed and replaces it."""
        if not self._in_bounds(row, col):
            return False
        return self.board.grid[row][col] != self._current_piece()

    def _dfs_count(self, row, col, d_row, d_col, piece):
        """Depth-first walk counting consecutive same-coloured pieces in one direction."""
        next_row = row + d_row
        next_col = col + d_col
        if not self._in_bounds(next_row, next_col):
            return 0
        if self.board.grid[next_row][next_col] != piece:
            return 0
        return 1 + self._dfs_count(next_row, next_col, d_row, d_col, piece)

    def _line_length(self, row, col, d_row, d_col):
        piece = self.board.grid[row][col]
        if piece is None:
            return 0
        return (1 + self._dfs_count(row, col, d_row, d_col, piece)
                + self._dfs_count(row, col, -d_row, -d_col, piece))

    def _check_win(self, row, col):
        """True when the piece at (row, col) completes five or more in a row."""
        return any(self._line_length(row, col, d_row, d_col) >= WIN_LENGTH
                   for d_row, d_col in DIRECTIONS)

    def _max_line(self, row, col):
        return max(self._line_length(row, col, d_row, d_col) for d_row, d_col in DIRECTIONS)

    # ----- state changes -----
    def apply_token(self, token):
        parsed = parse_coordinate(token)
        if parsed is None:
            return False
        row, col = parsed
        if not self._is_valid_move(row, col):
            return False
        self.board.place_piece(row, col, self._current_piece())
        self.tokens.append(format_coordinate(row, col))
        self.last_move = None
        return True

    def _commit_move(self, row, col):
        mover = self.current_player()
        piece = self._current_piece()
        previous = self.board.grid[row][col]
        self.board.place_piece(row, col, piece)
        token = format_coordinate(row, col)
        self.tokens.append(token)
        self.last_move = (row, col, previous, token)
        self.recorder.record(token)
        print(f"{mover.name} 落子: {token}")
        if self._check_win(row, col):
            self.finish(mover, f"{mover.name} 五连获胜")
            return
        if self.board.is_full():
            self.finish(None, "棋盘已满，平局")
            return
        if self._max_line(row, col) == WARNING_LENGTH:
            print(f"警告: {mover.name} 形成四连，对手请立即防守！")

    def _undo(self):
        if self.last_move is None:
            print("只能撤销上一步，且不能连续撤销。")
            return
        row, col, previous, token = self.last_move
        self.board.place_piece(row, col, previous)
        self.tokens.pop()
        self.last_move = None
        self.recorder.sync(self.tokens)
        self.log_operation("undo", f"撤销落子 {token}")
        print(f"已撤销上一步: {token}")

    # ----- interaction -----
    def render_board(self):
        return self.board.render(self._style())

    def turn_description(self):
        symbol = "●(黑)" if self._current_piece() == BLACK else "○(白)"
        return f"当前回合: {self.current_player().name} 执 {symbol}"

    def _print_help(self):
        print("输入坐标落子，例如 H8（列 A-O，行 1-15）。")
        print("命令: undo 悔棋(仅上一步) | forfeit 认输 | quit 暂存并返回 | help 帮助")

    def handle_input(self, text):
        command = text.strip().lower()
        if command in ("quit", "exit", "save", "退出"):
            self.suspend()
            return
        if command in ("help", "?", "帮助"):
            self._print_help()
            return
        if command in ("undo", "悔棋"):
            self._undo()
            return
        if command in ("forfeit", "resign", "认输"):
            loser = self.current_player()
            self.finish(self.opponent_of(loser), f"{loser.name} 认输")
            return
        position = self._parse_position(text)
        if position is None:
            print("坐标格式错误，请输入列字母加行号，例如 H8。")
            return
        row, col = position
        if not self._is_valid_move(row, col):
            print("该位置非法（超出边界或与已有同色棋子重复）。")
            return
        self._commit_move(row, col)
