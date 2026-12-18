"""Gomoku (five in a row) battle module with DFS-based win and threat detection."""
import re

from game.base import BaseGame


class GomokuBoard:
    """15x15 board. grid[row][col] holds 'B' (black), 'W' (white) or None."""

    SIZE = 15

    def __init__(self):
        self.grid = [[None] * self.SIZE for _ in range(self.SIZE)]

    def in_bounds(self, row, col):
        return 0 <= row < self.SIZE and 0 <= col < self.SIZE

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            return False
        self.grid[row][col] = piece
        return True

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
    DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
    WIN_LENGTH = 5
    POSITION_PATTERN = re.compile(r"([A-O])(1[0-5]|[1-9])")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()

    def side_name(self):
        return "黑子" if self.turn == 0 else "白子"

    def _piece_for_turn(self):
        return "B" if self.turn == 0 else "W"

    def _parse_position(self, text):
        """Parse coordinates such as 'A10' into 0-based (row, col); None if invalid."""
        if not isinstance(text, str):
            return None
        match = self.POSITION_PATTERN.fullmatch(text.strip().upper())
        if match is None:
            return None
        col = self.COLUMN_LETTERS.index(match.group(1))
        row = int(match.group(2)) - 1
        return (row, col)

    def _parse_move(self, text):
        return self._parse_position(text)

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    def _to_text(self, row, col):
        return f"{self.COLUMN_LETTERS[col]}{row + 1}"

    def _apply_parsed(self, parsed):
        row, col = parsed
        if not self.board.in_bounds(row, col):
            return False, "坐标超出棋盘范围（列A-O，行1-15）"
        if not self._is_valid_move(row, col):
            return False, "该位置已有棋子，请重新选择"
        piece = self._piece_for_turn()
        mover = self.current_player
        self.board.place_piece(row, col, piece)
        text = self._to_text(row, col)
        self._record_move(text, (row, col))
        message = f"{mover.name} 落子 {text}"
        if self._check_win(row, col):
            self.finish(mover, "五子连珠")
            return True, f"{message}，{mover.name} 获胜！"
        if self.board.is_full():
            self.finish(None, "棋盘已满，平局")
            return True, "棋盘已满，平局"
        opponent_piece = "W" if piece == "B" else "B"
        threats = self._winning_points(opponent_piece)
        if threats:
            cells = ", ".join(self._to_text(r, c) for r, c in threats)
            message += f"\n警告：对方在 {cells} 处可直接成五，请注意防守！"
        return True, message

    def _dfs_count(self, row, col, dr, dc, piece, visited):
        """Depth-first walk along one direction counting consecutive same-colour stones."""
        if not self.board.in_bounds(row, col):
            return 0
        if (row, col) in visited or self.board.get_piece(row, col) != piece:
            return 0
        visited.add((row, col))
        return 1 + self._dfs_count(row + dr, col + dc, dr, dc, piece, visited)

    def _check_win(self, row, col):
        """True if the piece at (row, col) forms a line of at least five."""
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        for dr, dc in self.DIRECTIONS:
            visited = {(row, col)}
            forward = self._dfs_count(row + dr, col + dc, dr, dc, piece, visited)
            backward = self._dfs_count(row - dr, col - dc, -dr, -dc, piece, visited)
            if 1 + forward + backward >= self.WIN_LENGTH:
                return True
        return False

    def _winning_points(self, piece):
        """Empty cells where placing `piece` would complete five (threat pre-check)."""
        points = []
        for row in range(self.board.SIZE):
            for col in range(self.board.SIZE):
                if self.board.get_piece(row, col) is None:
                    self.board.place_piece(row, col, piece)
                    if self._check_win(row, col):
                        points.append((row, col))
                    self.board.place_piece(row, col, None)
        return points

    def _revert_move(self, undo_info):
        row, col = undo_info
        self.board.place_piece(row, col, None)

    def render(self, style=None):
        style = style or self.config_manager.get_display_style()
        sep = {"compact": "", "standard": " ", "expanded": "  "}.get(style, " ")
        symbols = {None: "+", "B": "●", "W": "○"}
        lines = ["   " + sep.join(self.COLUMN_LETTERS)]
        for row in range(self.board.SIZE):
            cells = [symbols[self.board.grid[row][col]] for col in range(self.board.SIZE)]
            lines.append(f"{row + 1:>2} " + sep.join(cells))
        return "\n".join(lines)
