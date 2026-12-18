"""Gomoku (five-in-a-row) battle module on a 15x15 board."""

import re

from game.battle_base import (BattleBase, QUIT_WORDS, FORFEIT_WORDS,
                              UNDO_WORDS, HELP_WORDS)

BOARD_SIZE = 15
EMPTY = 0
BLACK = 1
WHITE = 2
SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
COLOR_NAMES = {BLACK: "黑", WHITE: "白"}
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
POSITION_PATTERN = re.compile(r"^([A-Oa-o])(\d{1,2})$")
HELP_TEXT = ("输入坐标落子（列字母A-O + 行号1-15，如 A10）；"
             "undo/悔棋 撤销上一步；forfeit/认输；quit/暂停 保存并退出。")


class GomokuBoard:
    """15x15 grid. grid[row][col]; row 0 is the top line, values EMPTY/BLACK/WHITE."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = EMPTY if piece is None else piece

    def is_empty(self, row, col):
        return self.grid[row][col] == EMPTY

    def render(self, spacing=2):
        sep = " " * spacing
        lines = ["   " + sep.join(COLUMN_LETTERS[:self.size])]
        for r in range(self.size):
            cells = [SYMBOLS.get(v, "?") for v in self.grid[r]]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
        return "\n".join(lines)


class GomokuGame(BattleBase):
    """A Gomoku match. Player1 plays black and moves first."""

    game_type = "gomoku"
    GAME_NAME = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self.current_color = BLACK
        self.move_history = []  # (row, col, color)
        self._can_undo = False

    # ------------------------------------------------------------------ #
    # Basic helpers
    # ------------------------------------------------------------------ #
    def current_player(self):
        return self.player1 if self.current_color == BLACK else self.player2

    @staticmethod
    def _coord_text(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _parse_position(self, text):
        """Parse 'A10' style text into 0-based (row, col); None when invalid."""
        if not isinstance(text, str):
            return None
        m = POSITION_PATTERN.match(text.strip())
        if not m:
            return None
        row = int(m.group(2)) - 1
        col = COLUMN_LETTERS.index(m.group(1).upper())
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not self.board.in_bounds(row, col):
            return False
        return self.board.is_empty(row, col)

    # ------------------------------------------------------------------ #
    # Win detection (DFS along each line)
    # ------------------------------------------------------------------ #
    def _line_length(self, row, col, dr, dc, color):
        """Iterative DFS over same-colour stones connected along one line direction."""
        total = 1
        visited = {(row, col)}
        stack = [(row + dr, col + dc), (row - dr, col - dc)]
        while stack:
            r, c = stack.pop()
            if (r, c) in visited or not self.board.in_bounds(r, c):
                continue
            visited.add((r, c))
            if self.board.get(r, c) != color:
                continue
            total += 1
            stack.append((r + dr, c + dc))
            stack.append((r - dr, c - dc))
        return total

    def _check_win(self, row, col):
        color = self.board.get(row, col)
        if color == EMPTY:
            return False
        return any(self._line_length(row, col, dr, dc, color) >= WIN_LENGTH
                   for dr, dc in DIRECTIONS)

    def _find_win_points(self, color):
        """Pre-check: empty points where `color` would complete five in a row."""
        points = []
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                if not self.board.is_empty(r, c):
                    continue
                self.board.place_piece(r, c, color)
                if self._check_win(r, c):
                    points.append((r, c))
                self.board.place_piece(r, c, EMPTY)
        return points

    # ------------------------------------------------------------------ #
    # Move application
    # ------------------------------------------------------------------ #
    def _apply_token(self, token):
        pos = self._parse_position(token)
        if pos is None:
            return "invalid"
        row, col = pos
        if not self._is_valid_move(row, col):
            return "invalid"
        color = self.current_color
        self.board.place_piece(row, col, color)
        self.move_history.append((row, col, color))
        self._can_undo = True
        if self._check_win(row, col):
            return "win"
        if len(self.move_history) == BOARD_SIZE * BOARD_SIZE:
            return "draw"
        self.current_color = WHITE if color == BLACK else BLACK
        return "continue"

    def undo_last_move(self):
        """Undo only the most recent move. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self._can_undo or not self.move_history:
            return False, "只能撤销最后一步棋。"
        row, col, color = self.move_history.pop()
        self.board.place_piece(row, col, EMPTY)
        self.current_color = color
        if self.move_tokens:
            self.move_tokens.pop()
        self._can_undo = False
        self.log_operation("undo", f"撤销 {self._coord_text(row, col)}")
        self.flush()
        return True, f"已撤销 {self._coord_text(row, col)}。"

    # ------------------------------------------------------------------ #
    # Interaction
    # ------------------------------------------------------------------ #
    def render_board(self):
        mover = self.current_player()
        header = f"当前回合: {mover.name}（{COLOR_NAMES[self.current_color]}方 {SYMBOLS[self.current_color]}）"
        return header + "\n" + self.board.render(self.board_spacing())

    def prompt(self):
        return f"{self.current_player().name} 请落子（如 H8）或输入 undo/forfeit/quit/help: "

    def handle_input(self, text):
        lower = text.lower()
        if lower in QUIT_WORDS:
            self.log_operation("pause", "保存并退出")
            return "quit"
        if lower in UNDO_WORDS:
            _, message = self.undo_last_move()
            print(message)
            return None
        if lower in FORFEIT_WORDS:
            self.forfeit(self.current_player())
            return None
        if lower in HELP_WORDS:
            print(HELP_TEXT)
            return None
        pos = self._parse_position(text)
        if pos is None:
            print("坐标格式错误：请输入列字母加行号，例如 A10（列 A-O，行 1-15）。")
            return None
        row, col = pos
        if not self._is_valid_move(row, col):
            print("该位置不可落子：超出棋盘或已有棋子。")
            return None
        status = self.play_token(self._coord_text(row, col))
        if status == "invalid":
            print("落子失败。")
            return None
        if status == "win":
            print("五连珠！对局结束。")
            return None
        if status == "draw":
            print("棋盘已满，本局和棋。")
            return None
        self._print_threat_warnings()
        return None

    def _print_threat_warnings(self):
        """Warn the next mover about completing-five points of the player who just moved."""
        threat_owner = WHITE if self.current_color == BLACK else BLACK
        points = self._find_win_points(threat_owner)
        if points:
            shown = "、".join(self._coord_text(r, c) for r, c in points[:5])
            print(f"警告：{COLOR_NAMES[threat_owner]}方可在 {shown} 形成五连，请注意防守！")
