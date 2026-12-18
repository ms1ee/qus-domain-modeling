"""Gomoku (five-in-a-row) battle module with DFS-based win and threat detection."""

import re

from game.base import BattleBase

BOARD_SIZE = 15
BLACK_PIECE = "B"
WHITE_PIECE = "W"
PIECE_SYMBOLS = {BLACK_PIECE: "●", WHITE_PIECE: "○", "●": "●", "○": "○"}
EMPTY_SYMBOL = "+"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
POSITION_PATTERN = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")
CELL_SPACING = {"compact": " ", "standard": " ", "expanded": "  "}


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE, display_style="standard"):
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]
        self.display_style = display_style
        self.has_river = False

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    @staticmethod
    def _symbol(piece):
        if piece is None:
            return EMPTY_SYMBOL
        return PIECE_SYMBOLS.get(piece, str(piece))

    def render(self, style=None):
        style = style or self.display_style
        spacing = CELL_SPACING.get(style, " ")
        width = 1 + len(spacing)
        show_labels = style != "compact"
        lines = []
        if show_labels:
            header = "".join(chr(65 + c).ljust(width) for c in range(self.columns)).rstrip()
            lines.append("    " + header)
        for r in range(self.rows):
            cells = "".join(self._symbol(self.grid[r][c]).ljust(width) for c in range(self.columns)).rstrip()
            prefix = f"{r + 1:>3} " if show_labels else ""
            lines.append(prefix + cells)
        return "\n".join(lines)


class GomokuGame(BattleBase):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"
    HELP_TEXT = (
        "落子：输入坐标，如 H8（列 A-O，行 1-15）\n"
        "指令：u 悔棋（仅可撤销最后一步） | g 认输 | q 保存并返回主菜单 | h 帮助"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)

    def create_board(self):
        return GomokuBoard(BOARD_SIZE, self.get_display_style())

    def render_board(self):
        return self.board.render(self.get_display_style())

    def side_label(self, index):
        return "●黑子" if index == 0 else "○白子"

    def _piece_for_index(self, index):
        return BLACK_PIECE if index % 2 == 0 else WHITE_PIECE

    def _parse_position(self, text):
        """Parse a coordinate like 'A10' into 0-based (row, col); None if invalid."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = ord(match.group(1).upper()) - 65
        row = int(match.group(2)) - 1
        if 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE:
            return row, col
        return None

    @staticmethod
    def _format_position(row, col):
        return f"{chr(65 + col)}{row + 1}"

    def _is_valid_move(self, row, col):
        if not (0 <= row < self.board.rows and 0 <= col < self.board.columns):
            return False
        return self.board.grid[row][col] is None

    def _place_at(self, row, col):
        piece = self._piece_for_index(len(self.move_history))
        self.board.place_piece(row, col, piece)
        return piece

    def place_coordinate(self, coord):
        position = self._parse_position(coord)
        if position is None or not self._is_valid_move(*position):
            return False
        self._place_at(*position)
        return True

    def _dfs_count(self, row, col, dr, dc, piece):
        """Depth-first walk along one direction counting consecutive same pieces."""
        nr, nc = row + dr, col + dc
        if not (0 <= nr < self.board.rows and 0 <= nc < self.board.columns):
            return 0
        if self.board.grid[nr][nc] != piece:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, piece)

    def _is_open(self, row, col):
        return (0 <= row < self.board.rows and 0 <= col < self.board.columns
                and self.board.grid[row][col] is None)

    def _check_win(self, row, col):
        piece = self.board.grid[row][col]
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            total = 1 + self._dfs_count(row, col, dr, dc, piece) + self._dfs_count(row, col, -dr, -dc, piece)
            if total >= 5:
                return True
        return False

    def _threat_level(self, row, col):
        """Pre-check for four-in-a-row (one move from win) and open three."""
        piece = self.board.grid[row][col]
        if piece is None:
            return None
        level = None
        for dr, dc in DIRECTIONS:
            forward = self._dfs_count(row, col, dr, dc, piece)
            backward = self._dfs_count(row, col, -dr, -dc, piece)
            count = 1 + forward + backward
            front_open = self._is_open(row + dr * (forward + 1), col + dc * (forward + 1))
            back_open = self._is_open(row - dr * (backward + 1), col - dc * (backward + 1))
            if count == 4 and (front_open or back_open):
                return "four"
            if count == 3 and front_open and back_open and level is None:
                level = "three"
        return level

    def handle_move_input(self, text):
        position = self._parse_position(text)
        if position is None:
            print("坐标格式错误！请输入类似 H8 的坐标（列 A-O，行 1-15）。")
            return
        row, col = position
        if not self._is_valid_move(row, col):
            print("该位置超出棋盘或已有棋子，请重新选择。")
            return
        player = self.current_player()
        snapshot = self.snapshot_board()
        self._place_at(row, col)
        self.commit_move(self._format_position(row, col), snapshot)

        if self._check_win(row, col):
            print(f"五连！{player.name} 获胜！")
            self.finish(player)
            return
        if self.board.is_full():
            print("棋盘已满，和棋。")
            self.finish(None, "draw")
            return
        level = self._threat_level(row, col)
        if level == "four":
            print(f"【威胁提示】{player.name} 已形成四连，对方需立即防守！")
        elif level == "three":
            print(f"【提示】{player.name} 形成活三，请注意防守。")
