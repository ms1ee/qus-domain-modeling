"""Gomoku (five-in-a-row) battle module on a 15x15 board."""
from __future__ import annotations

import re

from game.base import BattleBase

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
_SYMBOLS = {"B": "●", 1: "●", "●": "●", "W": "○", 2: "○", "○": "○"}
_GAPS = {"compact": "", "standard": " ", "expanded": "  "}
_COORD_RE = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))


def coordinate_text(row, col):
    """Convert a 0-based (row, col) into a coordinate such as A10."""
    return f"{chr(ord('A') + col)}{row + 1}"


def _symbol(piece):
    if piece is None:
        return "+"
    return _SYMBOLS.get(piece, "?")


class GomokuBoard:
    """15x15 grid. grid[row][col] holds None (empty) or a piece marker."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        """Place a piece at 0-based (row, col). piece None clears the cell."""
        if not self.is_inside(row, col):
            raise IndexError(f"position out of board: ({row}, {col})")
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_inside(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def clear(self):
        self.grid = [[None] * self.size for _ in range(self.size)]

    def render(self, style="standard"):
        gap = _GAPS.get(style, " ")
        lines = ["   " + gap.join(chr(ord("A") + c) for c in range(self.size))]
        for r in range(self.size):
            cells = gap.join(_symbol(self.grid[r][c]) for c in range(self.size))
            lines.append(f"{r + 1:>2} {cells}")
        return "\n".join(lines)


class GomokuGame(BattleBase):
    """A Gomoku battle between two players. Player1 plays black and moves first."""

    GAME_TYPE = "gomoku"
    TITLE = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)
        self.last_move = None
        self.warnings = []

    # ----- coordinate and validity helpers ---------------------------------
    def _color_for_index(self, index):
        return BLACK if index == 0 else WHITE

    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into 0-based (row, col), or None if invalid."""
        if not isinstance(text, str):
            return None
        match = _COORD_RE.match(text.strip())
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        """Boundary check for a target position."""
        if not isinstance(row, int) or not isinstance(col, int):
            return False
        return self.board.is_inside(row, col)

    # ----- DFS line analysis -----------------------------------------------
    def _dfs_count(self, row, col, dr, dc, piece):
        """Depth-first walk counting consecutive same-colour stones in one direction."""
        r, c = row + dr, col + dc
        if not self.board.is_inside(r, c) or self.board.grid[r][c] != piece:
            return 0
        return 1 + self._dfs_count(r, c, dr, dc, piece)

    def _line_info(self, row, col, dr, dc, piece):
        """Return (length of the line through the cell, number of open ends)."""
        forward = self._dfs_count(row, col, dr, dc, piece)
        backward = self._dfs_count(row, col, -dr, -dc, piece)
        total = 1 + forward + backward
        open_ends = 0
        for r, c in (
            (row + dr * (forward + 1), col + dc * (forward + 1)),
            (row - dr * (backward + 1), col - dc * (backward + 1)),
        ):
            if self.board.is_inside(r, c) and self.board.grid[r][c] is None:
                open_ends += 1
        return total, open_ends

    def _check_win(self, row, col):
        """True if the piece at (row, col) completes five or more in a row."""
        if not self._is_valid_move(row, col):
            return False
        piece = self.board.grid[row][col]
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            total, _ = self._line_info(row, col, dr, dc, piece)
            if total >= 5:
                return True
        return False

    def _threats_at(self, row, col):
        """Advance warnings (four-in-a-row and open three) for the piece at (row, col)."""
        piece = self.board.grid[row][col]
        warnings = []
        if piece is None:
            return warnings
        notation = coordinate_text(row, col)
        for dr, dc in DIRECTIONS:
            total, open_ends = self._line_info(row, col, dr, dc, piece)
            if total >= 5:
                continue
            if total == 4 and open_ends >= 1:
                warnings.append(f"{notation} 形成四连，存在冲五威胁")
            elif total == 3 and open_ends == 2:
                warnings.append(f"{notation} 形成活三，注意发展")
        return warnings

    def _scan_threat_points(self, color):
        points = []
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                if self.board.grid[r][c] != color:
                    continue
                for dr, dc in DIRECTIONS:
                    total, open_ends = self._line_info(r, c, dr, dc, color)
                    if (total == 4 and open_ends >= 1) or (total == 3 and open_ends == 2):
                        points.append(coordinate_text(r, c))
                        break
        return list(dict.fromkeys(points))

    # ----- moves -----------------------------------------------------------
    def execute_move(self, text):
        if self.finished:
            return False, "对局已结束，无法继续落子。"
        position = self._parse_position(text)
        if position is None:
            return False, "坐标格式错误，请输入列字母加行号，例如 A10（列 A-O，行 1-15）。"
        row, col = position
        if not self._is_valid_move(row, col):
            return False, "坐标越界，请在 A1 至 O15 范围内落子。"
        index = self.current_player_index()
        color = self._color_for_index(index)
        existing = self.board.get_piece(row, col)
        if existing == color:
            return False, "该位置已是己方棋子，不能重复落子。"
        self.board.place_piece(row, col, color)
        notation = coordinate_text(row, col)
        self.record_move(notation, index, {"row": row, "col": col, "previous": existing})
        self.last_move = (row, col)
        player = self.players[index]
        symbol = "●" if color == BLACK else "○"
        message = f"{player.name}({symbol}) 落子 {notation}"
        if existing is not None:
            message += "（替换了原有棋子）"
        if self._check_win(row, col):
            self.warnings = []
            self.finish(index, "five")
            return True, message + "，形成五连，对局结束！"
        if self.total_moves >= BOARD_SIZE * BOARD_SIZE:
            self.finish(None, "draw")
            return True, message + "，棋盘已满，和棋。"
        self.warnings = self._threats_at(row, col)
        if self.warnings:
            message += "\n提示: " + "；".join(self.warnings)
        return True, message

    def _undo_board(self, record):
        data = record.undo_data
        self.board.place_piece(data["row"], data["col"], data.get("previous"))
        self.warnings = []
        if self.history:
            last = self.history[-1].undo_data
            self.last_move = (last["row"], last["col"])
        else:
            self.last_move = None

    # ----- presentation ----------------------------------------------------
    def render(self):
        return self.board.render(self.display_style())

    def help_text(self):
        return ("五子棋指令: 坐标落子(如 A10) | u 悔棋 | f 认输 | h 提示 | "
                "s 切换显示样式 | q 保存并返回主菜单\n符号: ● 黑棋(先手)  ○ 白棋(后手)  + 空位")

    def tip_text(self):
        opponent_color = self._color_for_index(1 - self.current_player_index())
        points = self._scan_threat_points(opponent_color)
        if points:
            return "对手威胁点: " + ", ".join(points) + "，建议优先封堵。"
        return "暂未发现对手的明显威胁，可尝试在中心区域扩展棋形。"
