"""Gomoku (five-in-a-row) battle module."""

import re

from game.base import BaseBattle

BOARD_SIZE = 15
EMPTY, BLACK, WHITE = 0, 1, 2
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "   "}
POSITION_PATTERN = re.compile(r"^([A-Za-z])\s*(\d{1,2})$")
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
HELP_TEXT = (
    "命令: 落子坐标(如 A10) | undo 撤销上一步 | forfeit 认输 | save 保存退出 | help 帮助\n"
    "注: 可在对方棋子处落子以替换该棋子；己方棋子处重复落子无效。"
)


class GomokuBoard:
    """15x15 board; grid[row][col] with row 0 at the top (labelled 1)."""

    def __init__(self):
        self.size = BOARD_SIZE
        self.grid = [[EMPTY] * BOARD_SIZE for _ in range(BOARD_SIZE)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_full(self):
        return all(cell != EMPTY for line in self.grid for cell in line)


class GomokuGame(BaseBattle):
    GAME_TYPE = "gomoku"
    SIDE_NAMES = ("黑方", "白方")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self.history = []   # (row, col, previous value) for every token, used by undo
        self.can_undo = False

    # ------------------------------------------------------------------
    # Coordinates and validity
    # ------------------------------------------------------------------
    def _current_color(self):
        return BLACK if self.side_to_move() == 0 else WHITE

    def _parse_position(self, text):
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = COLUMN_LABELS.find(match.group(1).upper())
        row = int(match.group(2)) - 1
        if col < 0 or not self.board.in_bounds(row, col):
            return None
        return row, col

    def _format_position(self, row, col):
        return f"{COLUMN_LABELS[col]}{row + 1}"

    def _is_valid_move(self, row, col):
        """A move is valid only on an on-board, unoccupied intersection (no duplicates)."""
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) == EMPTY

    def _can_place(self, row, col):
        """Placement rule used for play: empty squares, or replacing an opponent's piece."""
        if not self.board.in_bounds(row, col):
            return False
        cell = self.board.get_piece(row, col)
        return cell == EMPTY or cell != self._current_color()

    # ------------------------------------------------------------------
    # Victory detection (DFS over same-colour pieces along each line)
    # ------------------------------------------------------------------
    def _dfs_line_length(self, row, col, dr, dc):
        color = self.board.get_piece(row, col)
        if color == EMPTY:
            return 0
        visited = {(row, col)}
        stack = [(row, col)]
        while stack:
            r, c = stack.pop()
            for sign in (1, -1):
                nr, nc = r + sign * dr, c + sign * dc
                if (self.board.in_bounds(nr, nc)
                        and (nr, nc) not in visited
                        and self.board.get_piece(nr, nc) == color):
                    visited.add((nr, nc))
                    stack.append((nr, nc))
        return len(visited)

    def _max_line_length(self, row, col):
        return max(self._dfs_line_length(row, col, dr, dc) for dr, dc in DIRECTIONS)

    def _check_win(self, row, col):
        return self._max_line_length(row, col) >= 5

    # ------------------------------------------------------------------
    # Move application and undo
    # ------------------------------------------------------------------
    def _apply_token(self, token):
        pos = self._parse_position(token)
        if pos is None:
            return False
        row, col = pos
        if not self._can_place(row, col):
            return False
        self.history.append((row, col, self.board.get_piece(row, col)))
        self.board.place_piece(row, col, self._current_color())
        return True

    def _undo(self):
        if not self.tokens:
            self.message = "当前没有可撤销的落子。"
            return
        if not self.can_undo:
            self.message = "只能撤销最后一步落子。"
            return
        row, col, previous = self.history.pop()
        self.board.place_piece(row, col, previous)
        self.tokens.pop()
        self.can_undo = False
        self._save_progress()
        self.message = "已撤销上一步落子。"

    # ------------------------------------------------------------------
    # Display
    # ------------------------------------------------------------------
    def render(self):
        style = self.config.get_board_style()
        sep = SEPARATORS.get(style, SEPARATORS["standard"])
        lines = ["   " + sep.join(COLUMN_LABELS)]
        for r in range(BOARD_SIZE):
            cells = sep.join(SYMBOLS[value] for value in self.board.grid[r])
            lines.append(f"{r + 1:>2} {cells}")
            if style == "expanded" and r < BOARD_SIZE - 1:
                lines.append("")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Input handling
    # ------------------------------------------------------------------
    def handle_input(self, text):
        if self.finished:
            return
        command = text.strip().lower()
        if command == "undo":
            self._undo()
            return
        if command in ("forfeit", "resign"):
            self.message = "已认输。"
            self._finish(1 - self.side_to_move(), "认输")
            return
        if command in ("save", "exit"):
            self.exit_requested = True
            return
        if command in ("help", "?"):
            self.message = HELP_TEXT
            return

        pos = self._parse_position(text)
        if pos is None:
            self.message = "坐标格式错误！请输入列字母加行号，例如 A10（列 A-O，行 1-15）。"
            return
        row, col = pos
        if not self._can_place(row, col):
            self.message = "无效落子：该坐标已有己方棋子（重复落子）。"
            return

        side = self.side_to_move()
        token = self._format_position(row, col)
        self._apply_token(token)
        self._commit_token(token)
        self.can_undo = True

        if self._check_win(row, col):
            self._finish(side, "五连获胜")
            return
        if self.board.is_full():
            self._finish(None, "棋盘已满")
            return

        length = self._max_line_length(row, col)
        if length >= 4:
            self.message = "【四连预警】已形成四连，下一手即可形成五连，请注意防守！"
        elif length == 3:
            self.message = "【三连提示】已形成三连，注意观察对方的应对。"
