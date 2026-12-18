"""Gomoku (five in a row) rules, board and battle session."""
import re

from game.base import BaseBattle, render_grid

BOARD_SIZE = 15
COL_LABELS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
WIN_LENGTH = 5
POSITION_RE = re.compile(r"^\s*([A-Oa-o])\s*(\d{1,2})\s*$")


class GomokuBoard:
    """15x15 board; grid[row][col] holds 'B', 'W' or None."""

    def __init__(self, size=BOARD_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        if 0 <= row < self.rows and 0 <= col < self.columns:
            return self.grid[row][col]
        return None

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)


class GomokuGame(BaseBattle):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"
    SIDES = (BLACK, WHITE)
    SIDE_NAMES = {BLACK: "黑子(●)", WHITE: "白子(○)"}
    SUPPORTS_UNDO = True
    DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self._cells = []  # (row, col, piece) in play order, used for undo

    # ----- coordinates and validation -----
    def _parse_position(self, text):
        """Parse 'A10' style coordinates into 0-based (row, col), or None if invalid."""
        if not isinstance(text, str):
            return None
        match = POSITION_RE.match(text)
        if not match:
            return None
        col = COL_LABELS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not isinstance(row, int) or not isinstance(col, int):
            return False
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return False
        return self.board.grid[row][col] is None

    # ----- win detection (DFS along lines) -----
    def _dfs_line(self, row, col, dr, dc, color):
        """Depth-first walk from (row, col) in direction (dr, dc), counting same-colour stones."""
        grid = self.board.grid
        count = 0
        visited = set()
        stack = [(row + dr, col + dc)]
        while stack:
            r, c = stack.pop()
            if (r, c) in visited:
                continue
            visited.add((r, c))
            if not (0 <= r < BOARD_SIZE and 0 <= c < BOARD_SIZE):
                continue
            if grid[r][c] != color:
                continue
            count += 1
            stack.append((r + dr, c + dc))
        return count

    def _check_win(self, row, col):
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return False
        color = self.board.grid[row][col]
        if color is None:
            return False
        for dr, dc in self.DIRECTIONS:
            total = 1 + self._dfs_line(row, col, dr, dc, color) + self._dfs_line(row, col, -dr, -dc, color)
            if total >= WIN_LENGTH:
                return True
        return False

    def _winning_cells(self, color):
        """Pre-check by DFS: empty cells where `color` would complete five in a row."""
        cells = []
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                if self.board.grid[r][c] is None:
                    self.board.place_piece(r, c, color)
                    win = self._check_win(r, c)
                    self.board.place_piece(r, c, None)
                    if win:
                        cells.append(f"{COL_LABELS[c]}{r + 1}")
        return cells

    # ----- battle hooks -----
    def _apply_move(self, text):
        pos = self._parse_position(text)
        if pos is None:
            raise ValueError("坐标格式无效，请使用如 A10 的格式（列 A-O，行 1-15）。")
        row, col = pos
        if self.finished:
            raise ValueError("对局已经结束。")
        if not self._is_valid_move(row, col):
            raise ValueError("该位置不可落子（已有棋子）。")
        piece = self.side_to_move()
        self.board.place_piece(row, col, piece)
        self._cells.append((row, col, piece))
        notation = f"{COL_LABELS[col]}{row + 1}"
        if self._check_win(row, col):
            self.finished = True
            self.winner_side = piece
        elif self.board.is_full():
            self.finished = True
            self.winner_side = None
        return notation

    def _undo_last(self):
        if not self._cells:
            return False
        row, col, _ = self._cells.pop()
        self.board.place_piece(row, col, None)
        self.finished = False
        self.winner_side = None
        return True

    def _post_move_hint(self):
        if self.finished:
            return ""
        messages = []
        next_side = self.side_to_move()
        own_wins = self._winning_cells(next_side)
        if own_wins:
            messages.append(f"提示: 您可以在 {', '.join(own_wins)} 形成五连获胜。")
        just_moved = self.SIDES[(len(self.move_history) + 1) % 2]
        threats = self._winning_cells(just_moved)
        if threats:
            messages.append(f"警告: 对方在 {', '.join(threats)} 可形成五连，请注意防守。")
        return "\n".join(messages)

    def _render(self):
        cells = []
        for row in self.board.grid:
            cells.append([
                "●" if piece == BLACK else "○" if piece == WHITE else "+"
                for piece in row
            ])
        row_labels = [str(i) for i in range(1, BOARD_SIZE + 1)]
        return render_grid(cells, list(COL_LABELS), row_labels, self.display_style())
