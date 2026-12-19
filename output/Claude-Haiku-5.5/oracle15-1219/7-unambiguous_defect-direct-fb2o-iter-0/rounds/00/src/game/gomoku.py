"""Gomoku (five-in-a-row) battle module."""
from game.base import BaseBoardGame, read_line
from utils.notation import GOMOKU_COLUMNS, gomoku_position_text, parse_gomoku_position

EMPTY, BLACK, WHITE = 0, 1, 2
EMPTY_SYMBOL, BLACK_SYMBOL, WHITE_SYMBOL = "+", "●", "○"
SIZE = 15
SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}

_EMPTY_ALIASES = {0, "0", "", ".", "+"}
_BLACK_ALIASES = {1, "1", "B", "b", "BLACK", "black", "●", "X", "x"}
_WHITE_ALIASES = {2, "2", "W", "w", "WHITE", "white", "○", "O"}


def normalize_piece(piece):
    """Map the many accepted piece spellings to EMPTY / BLACK / WHITE."""
    if piece is None or piece in _EMPTY_ALIASES:
        return EMPTY
    if piece in _BLACK_ALIASES:
        return BLACK
    if piece in _WHITE_ALIASES:
        return WHITE
    raise ValueError(f"invalid gomoku piece: {piece!r}")


def opposite_color(color):
    return WHITE if color == BLACK else BLACK


class GomokuBoard:
    SIZE = SIZE

    def __init__(self):
        self.grid = [[EMPTY] * SIZE for _ in range(SIZE)]

    def in_bounds(self, row, col):
        return 0 <= row < SIZE and 0 <= col < SIZE

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError("position out of bounds")
        self.grid[row][col] = normalize_piece(piece)

    def is_full(self):
        return all(cell != EMPTY for line in self.grid for cell in line)

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        symbols = {EMPTY: EMPTY_SYMBOL, BLACK: BLACK_SYMBOL, WHITE: WHITE_SYMBOL}
        lines = ["    " + sep.join(GOMOKU_COLUMNS[c] for c in range(SIZE))]
        for r in range(SIZE):
            cells = sep.join(symbols[self.grid[r][c]] for c in range(SIZE))
            lines.append(f"{r + 1:>3} {cells}")
            if style == "expanded" and r != SIZE - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame(BaseBoardGame):
    game_type = "gomoku"
    WIN_LENGTH = 5
    DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))

    HELP_TEXT = ("命令: 坐标(如 H8) 落子 | u 悔棋(仅上一步) | g 认输 | "
                 "h 帮助 | q 保存并退出")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self.current_color = BLACK
        self._history = []
        self._can_undo = False

    # ----- rules ----------------------------------------------------------
    def _parse_position(self, text):
        return parse_gomoku_position(text)

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) == EMPTY

    def _dfs_line_count(self, row, col, dr, dc, color):
        """Iterative DFS counting connected same-colour stones along one direction."""
        stack = [(row + dr, col + dc)]
        visited = set()
        count = 0
        while stack:
            r, c = stack.pop()
            if (r, c) in visited or not self.board.in_bounds(r, c):
                continue
            if self.board.get_piece(r, c) != color:
                continue
            visited.add((r, c))
            count += 1
            stack.append((r + dr, c + dc))
        return count

    def _check_win(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        color = self.board.get_piece(row, col)
        if color == EMPTY:
            return False
        for dr, dc in self.DIRECTIONS:
            total = (1 + self._dfs_line_count(row, col, dr, dc, color)
                     + self._dfs_line_count(row, col, -dr, -dc, color))
            if total >= self.WIN_LENGTH:
                return True
        return False

    def find_winning_points(self, color):
        """Pre-check: empty cells where `color` would immediately make five."""
        points = []
        for r in range(SIZE):
            for c in range(SIZE):
                if self.board.get_piece(r, c) != EMPTY:
                    continue
                self.board.grid[r][c] = color
                if self._check_win(r, c):
                    points.append((r, c))
                self.board.grid[r][c] = EMPTY
        return points

    # ----- state changes --------------------------------------------------
    def _place_stone(self, row, col, color):
        self.board.place_piece(row, col, color)
        self._history.append((row, col, color))
        self.current_color = opposite_color(color)

    def _execute_move(self, move_text):
        pos = self._parse_position(move_text)
        if pos is None:
            return False
        row, col = pos
        if not self._is_valid_move(row, col):
            return False
        self._place_stone(row, col, self.current_color)
        return True

    def undo_last_move(self):
        """Undo only the most recent move."""
        if self.finished or not self._can_undo or not self._history:
            return False
        row, col, color = self._history.pop()
        self.board.place_piece(row, col, EMPTY)
        self.current_color = color
        self._remove_last_move()
        self._can_undo = False
        self._log(f"{self._player_of(color).name} 悔棋 ({gomoku_position_text(row, col)})")
        return True

    def restore(self, game_id, move_texts):
        super().restore(game_id, move_texts)
        self._can_undo = bool(self._history)

    def _player_of(self, color):
        return self.player1 if color == BLACK else self.player2

    # ----- presentation ---------------------------------------------------
    def render_board(self):
        return self.board.render(self._board_style())

    def show_board(self):
        print()
        print(self.render_board())
        if self._history:
            row, col, color = self._history[-1]
            print(f"上一步: {self._player_of(color).name} {gomoku_position_text(row, col)}")

    # ----- game loop ------------------------------------------------------
    def run(self):
        """Interactive game loop. Returns the winner Player, None for draw or saved exit."""
        self._ensure_record()
        print(self.HELP_TEXT)
        try:
            while not self.finished:
                self.show_board()
                color = self.current_color
                player = self._player_of(color)
                symbol = BLACK_SYMBOL if color == BLACK else WHITE_SYMBOL
                raw = read_line(f"{player.name}({symbol}) 请落子 (如 H8): ")
                if raw is None:
                    raw = "q"
                cmd = raw.strip().lower()

                if cmd in ("q", "quit", "exit"):
                    self.flush(force=True)
                    print("对局已保存，可通过【继续对局】恢复。")
                    return None
                if cmd in ("g", "forfeit"):
                    self._log(f"{player.name} 认输")
                    self._finish(self._player_of(opposite_color(color)))
                    break
                if cmd in ("u", "undo"):
                    if self.undo_last_move():
                        print("已悔棋。")
                    else:
                        print("当前无法悔棋（只能悔回上一步）。")
                    continue
                if cmd in ("h", "help"):
                    print(self.HELP_TEXT)
                    continue

                pos = self._parse_position(raw)
                if pos is None:
                    print("坐标格式错误，请输入列字母加行号，例如 A10。")
                    continue
                row, col = pos
                if not self._is_valid_move(row, col):
                    print("该位置不可落子，请重新选择。")
                    continue

                text = gomoku_position_text(row, col)
                self._place_stone(row, col, color)
                self._record_move(text)
                self._can_undo = True
                self._log(f"{player.name} 落子 {text}")

                if self._check_win(row, col):
                    self._finish(player)
                    break
                if self.board.is_full():
                    self._finish(None)
                    break
                if self.find_winning_points(self.current_color):
                    print("提示：下一位玩家已有即刻取胜点！")
        finally:
            if not self.finished:
                self.flush(force=True)
        if self.winner is not None:
            print(f"恭喜 {self.winner.name} 获胜！")
        elif self.finished:
            print("棋盘已满，本局和棋。")
        return self.winner
