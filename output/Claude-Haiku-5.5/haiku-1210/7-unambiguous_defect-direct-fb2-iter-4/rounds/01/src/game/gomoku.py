"""Gomoku (five-in-a-row) battle module on a 15x15 board."""

import re

from game.base import BaseGame, get_board_style, cell_separator

BOARD_SIZE = 15
EMPTY, BLACK, WHITE = 0, 1, 2
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
_COORD_RE = re.compile(r"\s*([A-Oa-o])\s*(\d{1,2})\s*")
_BLACK_ALIASES = {"1", "b", "black", "x", "●"}
_WHITE_ALIASES = {"2", "w", "white", "o", "○"}
_EMPTY_ALIASES = {"0", "", "empty", ".", "+"}


def normalize_piece(piece):
    """Map piece representations to EMPTY(0)/BLACK(1)/WHITE(2)."""
    if piece is None:
        return EMPTY
    if isinstance(piece, bool):
        raise ValueError(f"invalid gomoku piece: {piece!r}")
    if isinstance(piece, int):
        if piece in (EMPTY, BLACK, WHITE):
            return piece
        raise ValueError(f"invalid gomoku piece: {piece!r}")
    if isinstance(piece, str):
        key = piece.strip().lower()
        if key in _BLACK_ALIASES:
            return BLACK
        if key in _WHITE_ALIASES:
            return WHITE
        if key in _EMPTY_ALIASES:
            return EMPTY
    raise ValueError(f"invalid gomoku piece: {piece!r}")


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece (1/2 or aliases such as 'B'/'W'); None clears the cell."""
        if not self.in_bounds(row, col):
            raise ValueError("position out of range")
        self.grid[row][col] = normalize_piece(piece)

    def is_full(self):
        return all(cell != EMPTY for row in self.grid for cell in row)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)
        self.current_color = BLACK          # player1 plays black and moves first
        self._undo_stack = []               # (row, col, color) per move
        self.last_move = None

    # ------------------------------------------------------ coordinates
    def _parse_position(self, text):
        """Parse 'A10'-style coordinates into (row, col); None when invalid."""
        if not isinstance(text, str):
            return None
        match = _COORD_RE.fullmatch(text)
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        number = int(match.group(2))
        if not 1 <= number <= BOARD_SIZE:
            return None
        return BOARD_SIZE - number, col

    @staticmethod
    def _notation(row, col):
        return f"{chr(65 + col)}{BOARD_SIZE - row}"

    # --------------------------------------------------------- rules
    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get(row, col) == EMPTY

    def _dfs_count(self, row, col, dr, dc, color):
        """Depth-first walk counting consecutive stones of `color` in one direction."""
        nr, nc = row + dr, col + dc
        if self.board.in_bounds(nr, nc) and self.board.grid[nr][nc] == color:
            return 1 + self._dfs_count(nr, nc, dr, dc, color)
        return 0

    def _line_length(self, row, col, dr, dc, color):
        return 1 + self._dfs_count(row, col, dr, dc, color) + self._dfs_count(row, col, -dr, -dc, color)

    def _check_win(self, row, col):
        color = self.board.get(row, col)
        if color == EMPTY:
            return False
        return any(self._line_length(row, col, dr, dc, color) >= 5 for dr, dc in DIRECTIONS)

    def _analyze_line(self, row, col, dr, dc, color):
        forward = self._dfs_count(row, col, dr, dc, color)
        backward = self._dfs_count(row, col, -dr, -dc, color)
        length = 1 + forward + backward
        open_ends = 0
        for step in (forward + 1, -(backward + 1)):
            r, c = row + step * dr, col + step * dc
            if self.board.in_bounds(r, c) and self.board.grid[r][c] == EMPTY:
                open_ends += 1
        return length, open_ends

    def _threat_level(self, row, col, color):
        """Pre-check of threatening lines through (row, col) for a stone already placed."""
        level = None
        for dr, dc in DIRECTIONS:
            length, open_ends = self._analyze_line(row, col, dr, dc, color)
            if length >= 4:
                return "four"
            if length == 3 and open_ends == 2:
                level = "open_three"
        return level

    def _side_to_move_index(self):
        return 0 if self.current_color == BLACK else 1

    # ---------------------------------------------------------- moves
    def _try_move(self, text):
        if self.finished:
            return None, "对局已结束。"
        pos = self._parse_position(text)
        if pos is None:
            return None, "坐标格式错误，请输入字母A-O加数字1-15的坐标，例如 H8。"
        row, col = pos
        if self.board.get(row, col) != EMPTY:
            return None, f"{self._notation(row, col)} 位置已有棋子，请重新选择。"
        if not self._is_valid_move(row, col):
            return None, "该位置不可落子。"

        color = self.current_color
        mover_index = self._side_to_move_index()
        self.board.place_piece(row, col, color)
        self._undo_stack.append((row, col, color))
        self.last_move = (row, col)
        notation = self._notation(row, col)
        name = self.players[mover_index].name
        message = f"{name} 落子于 {notation}"

        if self._check_win(row, col):
            self.finished = True
            self.winner_index = mover_index
            self.result = "five_in_row"
            message += "，五连珠，获胜！"
        elif self.board.is_full():
            self.finished = True
            self.winner_index = None
            self.result = "draw"
            message += "，棋盘已满，和棋。"
        else:
            self.current_color = WHITE if color == BLACK else BLACK
            level = self._threat_level(row, col, color)
            if level == "four":
                message += "（形成冲四）"
            elif level == "open_three":
                message += "（形成活三）"
        return notation, message

    def _undo_internal(self):
        row, col, color = self._undo_stack.pop()
        self.board.place_piece(row, col, None)
        self.current_color = color
        self.last_move = self._undo_stack[-1][:2] if self._undo_stack else None

    # ------------------------------------------------------ rendering
    def _render(self):
        style = get_board_style(self.config)
        sep = cell_separator(style)
        lines = [f"●黑方: {self.player1.name}    ○白方: {self.player2.name}    手数: {len(self._undo_stack)}"]
        lines.append("   " + sep.join(chr(65 + c) for c in range(BOARD_SIZE)))
        for r in range(BOARD_SIZE):
            cells = [SYMBOLS[self.board.get(r, c)] for c in range(BOARD_SIZE)]
            lines.append(f"{BOARD_SIZE - r:>2} " + sep.join(cells))
        return "\n".join(lines)

    def _status_line(self):
        idx = self._side_to_move_index()
        mark = "●黑" if self.current_color == BLACK else "○白"
        return f"当前回合：{self.players[idx].name}（{mark}）"

    # ------------------------------------------------------------ tips
    def _find_winning_move(self, color):
        for row in range(BOARD_SIZE):
            for col in range(BOARD_SIZE):
                if self.board.get(row, col) != EMPTY:
                    continue
                self.board.place_piece(row, col, color)
                win = self._check_win(row, col)
                self.board.place_piece(row, col, None)
                if win:
                    return row, col
        return None

    def _evaluate_point(self, row, col, color):
        self.board.place_piece(row, col, color)
        score = 0
        for dr, dc in DIRECTIONS:
            length, open_ends = self._analyze_line(row, col, dr, dc, color)
            score += length * length + open_ends
        self.board.place_piece(row, col, None)
        return score

    def get_tip(self):
        if self.finished:
            return "对局已结束。"
        me = self.current_color
        opp = WHITE if me == BLACK else BLACK
        win = self._find_winning_move(me)
        if win:
            return f"建议落子 {self._notation(*win)}，可以形成五连珠获胜！"
        block = self._find_winning_move(opp)
        if block:
            return f"注意：对手在 {self._notation(*block)} 可形成五连珠，建议立即防守。"
        best = None
        best_score = -1.0
        for row in range(BOARD_SIZE):
            for col in range(BOARD_SIZE):
                if self.board.get(row, col) != EMPTY:
                    continue
                score = self._evaluate_point(row, col, me) + 0.8 * self._evaluate_point(row, col, opp)
                if score > best_score:
                    best, best_score = (row, col), score
        if best is None:
            return "棋盘已满，无可用建议。"
        return f"建议落子 {self._notation(*best)}（综合攻防评分 {best_score:.1f}）。"
