"""Gomoku (five-in-a-row) battle module."""

import re

from game.base_battle import BaseBattle

BOARD_SIZE = 15
COL_LABELS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
PIECE_ALIASES = {
    "B": BLACK, "b": BLACK, "●": BLACK, "X": BLACK,
    "W": WHITE, "w": WHITE, "○": WHITE, "O": WHITE,
}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
POSITION_RE = re.compile(r"^([A-Oa-o])(\d{1,2})$")


def _normalize_piece(piece):
    if piece not in PIECE_ALIASES:
        raise ValueError(f"未知的棋子: {piece}")
    return PIECE_ALIASES[piece]


class GomokuBoard:
    """15x15 board. grid[row][col] holds None, BLACK or WHITE."""

    def __init__(self, size=BOARD_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def is_inside(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.columns

    def get_piece(self, row, col):
        if not self.is_inside(row, col):
            return None
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.is_inside(row, col):
            raise IndexError(f"坐标越界: ({row}, {col})")
        self.grid[row][col] = None if piece is None else _normalize_piece(piece)

    def is_empty(self, row, col):
        return self.is_inside(row, col) and self.grid[row][col] is None

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        labels = sep.join(COL_LABELS[:self.columns])
        header = "    " + labels
        lines = [header]
        for r in range(self.rows):
            if style == "expanded" and r > 0:
                lines.append("")
            cells = sep.join(SYMBOLS[self.grid[r][c]] for c in range(self.columns))
            lines.append(f"{r + 1:>3} {cells}")
        lines.append(header)
        return "\n".join(lines)


class GomokuGame(BaseBattle):
    """Two-player gomoku battle. player1 plays black (first), player2 plays white."""

    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()

    # ------------------------------------------------------------------
    # hooks
    # ------------------------------------------------------------------
    def _reset_board(self):
        self.board = GomokuBoard()

    def render_board(self):
        return self.board.render(self._style())

    def side_label(self):
        return "黑方 ●" if len(self.moves) % 2 == 0 else "白方 ○"

    def get_tip(self):
        return "五子棋提示：优先在对方的活三/四的空位落子进行防守，或在自己的连线延长处落子。"

    # ------------------------------------------------------------------
    # coordinate handling
    # ------------------------------------------------------------------
    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        cleaned = text.strip().replace(" ", "")
        match = POSITION_RE.match(cleaned)
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        if self.ended:
            return False
        if not self.board.is_inside(row, col):
            return False
        return self.board.get_piece(row, col) is None

    # ------------------------------------------------------------------
    # win detection (DFS)
    # ------------------------------------------------------------------
    def _dfs_count(self, row, col, dr, dc, color):
        """Counts consecutive same-colour stones from (row, col) in direction (dr, dc), excluding start."""
        r, c = row + dr, col + dc
        if not self.board.is_inside(r, c) or self.board.get_piece(r, c) != color:
            return 0
        return 1 + self._dfs_count(r, c, dr, dc, color)

    def _check_win(self, row, col):
        color = self.board.get_piece(row, col)
        if color is None:
            return False
        for dr, dc in DIRECTIONS:
            total = 1 + self._dfs_count(row, col, dr, dc, color) + self._dfs_count(row, col, -dr, -dc, color)
            if total >= 5:
                return True
        return False

    def _line_threat(self, row, col):
        """Pre-check for four-in-a-row threats and open threes after a move."""
        color = self.board.get_piece(row, col)
        if color is None:
            return None
        has_open_three = False
        for dr, dc in DIRECTIONS:
            forward = self._dfs_count(row, col, dr, dc, color)
            backward = self._dfs_count(row, col, -dr, -dc, color)
            run = 1 + forward + backward
            if run < 3:
                continue
            open_ends = 0
            ends = (
                (row + dr * (forward + 1), col + dc * (forward + 1)),
                (row - dr * (backward + 1), col - dc * (backward + 1)),
            )
            for r, c in ends:
                if self.board.is_inside(r, c) and self.board.get_piece(r, c) is None:
                    open_ends += 1
            if run >= 4 and open_ends > 0:
                return "⚠ 警告：当前落子方已形成四连，若不及时防守下一步将五连获胜！"
            if run == 3 and open_ends == 2:
                has_open_three = True
        if has_open_three:
            return "提示：形成活三，约三步内可能形成必胜的四连，请注意防守。"
        return None

    # ------------------------------------------------------------------
    # move processing
    # ------------------------------------------------------------------
    def _attempt_move(self, text):
        pos = self._parse_position(text)
        if pos is None:
            return False, "坐标格式错误，请输入列字母加行号，例如 A10（列 A-O，行 1-15）。", None
        row, col = pos
        if self.board.get_piece(row, col) is not None:
            return False, "该位置已有棋子，请选择其他位置。", None
        if not self._is_valid_move(row, col):
            return False, "该落子不合法。", None
        color = BLACK if len(self.moves) % 2 == 0 else WHITE
        self.board.place_piece(row, col, color)
        record = {
            "coordinate": f"{COL_LABELS[col]}{row + 1}",
            "from_coordinate": None,
            "to_coordinate": None,
            "row": row,
            "col": col,
            "color": color,
        }
        return True, "", record

    def _after_move(self, record):
        row, col = record["row"], record["col"]
        mover = self.player_by_id(record["player_id"])
        if self._check_win(row, col):
            self._set_result(mover, "five_in_row")
            return f"恭喜 {mover.name} 五连获胜！"
        return self._line_threat(row, col) or ""

    def _revert_board(self, record):
        self.board.place_piece(record["row"], record["col"], None)

    def _replay_record(self, record):
        pos = self._parse_position(record["coordinate"])
        if pos is None:
            raise ValueError(f"损坏的走法记录: {record['coordinate']}")
        row, col = pos
        color = BLACK if (record["move_index"] - 1) % 2 == 0 else WHITE
        self.board.place_piece(row, col, color)
        record["row"] = row
        record["col"] = col
        record["color"] = color
        return record
