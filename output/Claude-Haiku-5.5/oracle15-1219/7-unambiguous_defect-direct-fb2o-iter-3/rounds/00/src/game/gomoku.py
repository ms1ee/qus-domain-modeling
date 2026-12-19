"""Gomoku (five in a row) battle module."""
import re

from game.base import BaseGame

EMPTY = 0
BLACK = 1
WHITE = 2
BOARD_SIZE = 15
WIN_LENGTH = 5
COLUMNS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
POSITION_PATTERN = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")
EMPTY_VALUES = (None, 0, "", "+")


def is_empty_cell(value):
    return value in EMPTY_VALUES


class GomokuBoard:
    """15x15 board. grid[row][col], row 0 is the top row (labelled 1)."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(not is_empty_cell(cell) for row in self.grid for cell in row)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    MOVE_HELP = "a move such as H8 (column letter A-O, row number 1-15)"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self._positions = []  # (row, col) of every move, for undo

    def side_name(self, index):
        return "Black" if index == 0 else "White"

    def _current_color(self):
        return BLACK if self.current_index == 0 else WHITE

    @staticmethod
    def _format_position(row, col):
        return f"{COLUMNS[col]}{row + 1}"

    def _parse_position(self, text):
        """Parse 'A10' style text into 0-based (row, col), or None if malformed."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = COLUMNS.index(match.group(1).upper())
        row_number = int(match.group(2))
        if not 1 <= row_number <= BOARD_SIZE:
            return None
        return (row_number - 1, col)

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return False
        return is_empty_cell(self.board.grid[row][col])

    def _dfs_count(self, row, col, dr, dc, color, remaining):
        """Depth-first walk counting consecutive same-colour stones in one direction."""
        r, c = row + dr, col + dc
        if remaining == 0 or not (0 <= r < BOARD_SIZE and 0 <= c < BOARD_SIZE):
            return 0
        if self.board.grid[r][c] != color:
            return 0
        return 1 + self._dfs_count(r, c, dr, dc, color, remaining - 1)

    def _check_win(self, row, col):
        """True if the stone at (row, col) completes five or more in a line."""
        color = self.board.grid[row][col]
        if is_empty_cell(color):
            return False
        for dr, dc in DIRECTIONS:
            total = (1
                     + self._dfs_count(row, col, dr, dc, color, WIN_LENGTH - 1)
                     + self._dfs_count(row, col, -dr, -dc, color, WIN_LENGTH - 1))
            if total >= WIN_LENGTH:
                return True
        return False

    def _line_threats(self, row, col):
        """DFS pre-check of lines through (row, col): 'four' or 'open three' threats."""
        color = self.board.grid[row][col]
        threats = []
        for dr, dc in DIRECTIONS:
            fwd = self._dfs_count(row, col, dr, dc, color, WIN_LENGTH - 1)
            bwd = self._dfs_count(row, col, -dr, -dc, color, WIN_LENGTH - 1)
            length = 1 + fwd + bwd
            open_ends = 0
            for steps, sign in ((fwd, 1), (bwd, -1)):
                r = row + sign * dr * (steps + 1)
                c = col + sign * dc * (steps + 1)
                if 0 <= r < BOARD_SIZE and 0 <= c < BOARD_SIZE and \
                        is_empty_cell(self.board.grid[r][c]):
                    open_ends += 1
            if length == WIN_LENGTH - 1 and open_ends >= 1:
                threats.append("four")
            elif length == WIN_LENGTH - 2 and open_ends == 2:
                threats.append("open three")
        return threats

    def process_move(self, text):
        if self.finished:
            return "The battle is already over."
        position = self._parse_position(text)
        if position is None:
            return "Invalid coordinate. Use a column letter A-O and row 1-15, e.g. H8."
        row, col = position
        if not self._is_valid_move(row, col):
            return "Illegal move: the position is occupied or out of range."
        self.board.place_piece(row, col, self._current_color())
        self._positions.append((row, col))
        token = self._format_position(row, col)
        self._commit_move(token)
        mover = self.current_player
        if self._check_win(row, col):
            self._finish(mover, f"five in a row at {token}")
            return f"{mover.name} wins with five in a row at {token}!"
        if self.board.is_full():
            self._finish(None, "board is full")
            return "The board is full. The battle is a draw."
        threats = self._line_threats(row, col)
        self._switch_turn()
        message = f"Move {token} accepted."
        if threats:
            message += f" Threat created: {', '.join(threats)}."
        return message

    def _apply_token(self, token):
        position = self._parse_position(token)
        if position is None:
            return False
        row, col = position
        if not self._is_valid_move(row, col):
            return False
        self.board.place_piece(row, col, self._current_color())
        self._positions.append((row, col))
        return True

    def _revert_board(self):
        row, col = self._positions.pop()
        self.board.place_piece(row, col, EMPTY)

    def board_text(self):
        from ui.renderer import render_gomoku
        return render_gomoku(self.board.grid, self.board_style())
