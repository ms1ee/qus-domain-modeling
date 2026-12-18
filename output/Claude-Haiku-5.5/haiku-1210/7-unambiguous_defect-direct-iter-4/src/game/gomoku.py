"""Gomoku (five-in-a-row) battle module."""
import re

from game.base import BaseGame

BOARD_SIZE = 15
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
BLACK_SYMBOL = "●"
WHITE_SYMBOL = "○"
EMPTY_SYMBOL = "+"
_EMPTY_ALIASES = (None, 0, "", " ", "+", ".", "EMPTY", "empty")
_BLACK_ALIASES = (1, "●", "B", "b", "X", "x", "BLACK", "black")
_WHITE_ALIASES = (2, "○", "W", "w", "O", "o", "WHITE", "white")
HELP_TEXT = (
    "命令: 坐标落子(如 H8) | undo 悔棋(仅上一步) | forfeit 认输 | "
    "save 保存退出 | help 帮助"
)


def normalize_piece(piece):
    """Map various piece representations to '●', '○' or None (empty)."""
    if piece is None or (isinstance(piece, str) and piece in _EMPTY_ALIASES):
        return None
    if piece is False or piece is True:
        raise ValueError(f"invalid piece: {piece!r}")
    if piece in _EMPTY_ALIASES:
        return None
    if piece in _BLACK_ALIASES:
        return BLACK_SYMBOL
    if piece in _WHITE_ALIASES:
        return WHITE_SYMBOL
    raise ValueError(f"invalid piece: {piece!r}")


class GomokuBoard:
    """15x15 Gomoku board. grid[row][col] holds None, '●' or '○'."""

    def __init__(self):
        self.size = BOARD_SIZE
        self.grid = [[None] * BOARD_SIZE for _ in range(BOARD_SIZE)]

    @staticmethod
    def in_bounds(row, col):
        return 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            return False
        self.grid[row][col] = normalize_piece(piece)
        return True

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        spacer = {"compact": "", "standard": " ", "expanded": "  "}.get(style, " ")
        lines = ["   " + spacer.join(COLUMN_LABELS)]
        for r in range(BOARD_SIZE):
            cells = [self.grid[r][c] or EMPTY_SYMBOL for c in range(BOARD_SIZE)]
            lines.append(f"{r + 1:>2} " + spacer.join(cells))
        return "\n".join(lines)


class GomokuGame(BaseGame):
    """Two-player Gomoku. Black (player1) moves first."""

    GAME_TYPE = "gomoku"
    POSITION_PATTERN = re.compile(r"^\s*([A-Oa-o])\s*(\d{1,2})\s*$")
    DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self.moves = []  # list of (row, col, symbol)
        self.current_player = player1
        self.current_symbol = BLACK_SYMBOL
        self._can_undo = False

    # ----- coordinate handling -----
    def _parse_position(self, text):
        """Parse 'A10' style text into 0-based (row, col), or None if invalid."""
        if not isinstance(text, str):
            return None
        match = self.POSITION_PATTERN.match(text)
        if not match:
            return None
        col = COLUMN_LABELS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return (row, col)

    @staticmethod
    def _format_position(row, col):
        return f"{COLUMN_LABELS[col]}{row + 1}"

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) is None

    # ----- win detection (DFS along each line direction) -----
    def _dfs_line_length(self, row, col, dr, dc, color):
        """Count connected stones of `color` through (row, col) along one axis via DFS."""
        visited = set()
        stack = [(row, col)]
        count = 0
        while stack:
            r, c = stack.pop()
            if (r, c) in visited:
                continue
            if not self.board.in_bounds(r, c):
                continue
            if self.board.get_piece(r, c) != color:
                continue
            visited.add((r, c))
            count += 1
            stack.append((r + dr, c + dc))
            stack.append((r - dr, c - dc))
        return count

    def _check_win(self, row, col):
        color = self.board.get_piece(row, col)
        if color is None:
            return False
        for dr, dc in self.DIRECTIONS:
            if self._dfs_line_length(row, col, dr, dc, color) >= 5:
                return True
        return False

    def _find_winning_points(self, symbol):
        """Pre-check: empty cells where `symbol` would immediately make five in a row."""
        points = []
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                if self.board.get_piece(r, c) is not None:
                    continue
                self.board.place_piece(r, c, symbol)
                win = self._check_win(r, c)
                self.board.place_piece(r, c, None)
                if win:
                    points.append((r, c))
        return points

    def _threat_warnings(self):
        opponent_symbol = WHITE_SYMBOL if self.current_symbol == BLACK_SYMBOL else BLACK_SYMBOL
        points = self._find_winning_points(opponent_symbol)
        if not points:
            return []
        cells = ", ".join(self._format_position(r, c) for r, c in points[:6])
        return [f"警告：对方可在 {cells} 形成五连，请注意防守！"]

    # ----- turn handling -----
    def get_current_player(self):
        return self.current_player

    def _switch_turn(self):
        if self.current_symbol == BLACK_SYMBOL:
            self.current_symbol = WHITE_SYMBOL
            self.current_player = self.player2
        else:
            self.current_symbol = BLACK_SYMBOL
            self.current_player = self.player1

    def _place(self, row, col, symbol):
        self.board.place_piece(row, col, symbol)
        self.moves.append((row, col, symbol))

    def make_move(self, row, col):
        """Place the current player's piece. Returns True if the move was accepted."""
        if not self._is_valid_move(row, col):
            return False
        mover = self.current_player
        self._place(row, col, self.current_symbol)
        self._record_move(self._format_position(row, col))
        self._can_undo = True
        if self._check_win(row, col):
            self._finish(mover)
            return True
        if self.board.is_full():
            self._finish(None)
            return True
        self._switch_turn()
        return True

    def undo(self):
        """Undo only the last move."""
        if self.finished or not self._can_undo or not self.moves:
            return False
        row, col, _ = self.moves.pop()
        self.board.place_piece(row, col, None)
        text = self._drop_last_move()
        self._switch_turn()
        self._can_undo = False
        self.log_operation("undo", text)
        return True

    def _replay_move(self, text):
        pos = self._parse_position(text)
        if pos is None or not self._is_valid_move(*pos):
            return False
        row, col = pos
        mover = self.current_player
        self._place(row, col, self.current_symbol)
        self._can_undo = True
        if self._check_win(row, col):
            self.finished = True
            self.winner = mover
            return True
        if self.board.is_full():
            self.finished = True
            return True
        self._switch_turn()
        return True

    # ----- presentation and interaction -----
    def show_board(self, output_func=print):
        output_func(
            f"{self.player1.name}(●)  vs  {self.player2.name}(○)    已走 {len(self.moves)} 步"
        )
        output_func(self.board.render(self.board_style()))

    def play(self, input_func=input, output_func=print):
        """Run the interactive battle loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start_game()
        output_func("对局开始！输入坐标落子（如 H8）。" + HELP_TEXT)
        while not self.finished:
            self.show_board(output_func)
            raw = input_func(f"[{self.current_player.name} ({self.current_symbol})] 请输入: ").strip()
            command = raw.lower()
            if command in ("save", "exit", "quit", "退出", "保存退出"):
                self.suspend()
                output_func("对局已保存，可通过【继续对局】恢复。")
                return "suspended"
            if command in ("undo", "悔棋"):
                if self.undo():
                    output_func("已悔棋一步。")
                else:
                    output_func("当前无法悔棋（只能撤销上一步）。")
                continue
            if command in ("forfeit", "resign", "认输"):
                self.forfeit()
                continue
            if command in ("help", "帮助", "?"):
                output_func(HELP_TEXT)
                continue
            pos = self._parse_position(raw)
            if pos is None:
                output_func("坐标格式错误，请输入列字母 A-O 加行号 1-15，例如 A10。")
                continue
            row, col = pos
            if self.board.get_piece(row, col) is not None:
                output_func("该位置已有棋子，请重新选择。")
                continue
            if not self.make_move(row, col):
                output_func("落子失败，请重试。")
                continue
            if self.finished:
                break
            for warning in self._threat_warnings():
                output_func(warning)

        self.show_board(output_func)
        if self.winner is not None:
            output_func(f"对局结束，胜者：{self.winner.name}")
        else:
            output_func("对局结束，和棋。")
        return "finished"
