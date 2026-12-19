"""Gomoku (five-in-a-row) battle module with DFS-based win detection."""
import re

from game.base import BattleBase

BOARD_SIZE = 15
WIN_LENGTH = 5
FOUR_LENGTH = 4
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
EMPTY_SYMBOL = "+"
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○", None: EMPTY_SYMBOL}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
STYLE_SPACING = {"compact": "", "standard": " ", "expanded": "  "}
COORDINATE_PATTERN = re.compile(r"([A-O])\s*(\d{1,2})")


def normalize_piece(piece):
    """Map the accepted piece representations to BLACK, WHITE or None."""
    if piece is None or piece == "" or piece == 0:
        return None
    if piece in (BLACK, "●", 1, "black", "BLACK"):
        return BLACK
    if piece in (WHITE, "○", 2, "white", "WHITE"):
        return WHITE
    raise ValueError(f"unknown gomoku piece: {piece!r}")


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.columns

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = normalize_piece(piece)

    def render(self, style="standard"):
        sep = STYLE_SPACING.get(style, " ")
        lines = ["   " + sep.join(COLUMN_LABELS[: self.columns])]
        for r in range(self.rows):
            cells = [PIECE_SYMBOLS[self.grid[r][c]] for c in range(self.columns)]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
        return "\n".join(lines)


class GomokuGame(BattleBase):
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self._last_move = None

    # ---------- coordinates and validation ----------
    def current_color(self):
        return BLACK if self.turn == 0 else WHITE

    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        match = COORDINATE_PATTERN.fullmatch(text.strip().upper())
        if match is None:
            return None
        col = COLUMN_LABELS.index(match.group(1))
        row = int(match.group(2)) - 1
        if not self.board.in_bounds(row, col):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        """Bounds check; a cell holding the opponent's piece may be replaced,
        but re-placing one's own colour on the same cell is a repeated move."""
        if self.finished or not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) != self.current_color()

    # ---------- DFS win detection ----------
    def _line_length(self, row, col, dr, dc):
        """Size of the same-colour connected group through (row, col) along one axis (DFS)."""
        color = self.board.get_piece(row, col)
        if color is None:
            return 0
        visited = {(row, col)}
        stack = [(row, col)]
        while stack:
            r, c = stack.pop()
            for sr, sc in ((dr, dc), (-dr, -dc)):
                nr, nc = r + sr, c + sc
                if (nr, nc) in visited or not self.board.in_bounds(nr, nc):
                    continue
                if self.board.get_piece(nr, nc) != color:
                    continue
                visited.add((nr, nc))
                stack.append((nr, nc))
        return len(visited)

    def _max_line_length(self, row, col):
        return max(self._line_length(row, col, dr, dc) for dr, dc in DIRECTIONS)

    def _check_win(self, row, col):
        return self._max_line_length(row, col) >= WIN_LENGTH

    def _has_four(self, row, col):
        return any(self._line_length(row, col, dr, dc) == FOUR_LENGTH for dr, dc in DIRECTIONS)

    # ---------- actions ----------
    def play_move(self, text):
        if self.finished:
            return False, "对局已结束"
        position = self._parse_position(text)
        if position is None:
            return False, "坐标格式错误，请输入类似 A10 的坐标（列 A-O，行 1-15）"
        row, col = position
        if not self._is_valid_move(row, col):
            return False, "该位置不可落子（超出边界或与己方棋子重复）"
        return True, self._place(row, col)

    def _place(self, row, col):
        mover = self.current_player
        color = self.current_color()
        previous = self.board.get_piece(row, col)
        token = f"{COLUMN_LABELS[col]}{row + 1}"
        self.board.place_piece(row, col, color)
        self._last_move = {
            "row": row,
            "col": col,
            "previous": previous,
            "token": token,
            "turn": self.turn,
        }
        if previous is not None:
            symbol = PIECE_SYMBOLS[previous]
            self.log_operation("REPLACE", f"{mover.name} 在 {token} 替换了 {symbol}")
        self._record_move(token, f"{mover.name} 落子 {token}")
        if self._check_win(row, col):
            self._finish(mover, "win")
            return f"{mover.name} 五连获胜！"
        self.turn = 1 - self.turn
        if self._has_four(row, col):
            return f"【预警】{mover.name} 形成四连，{self.current_player.name} 请立即防守！"
        return f"{mover.name} 落子 {token}"

    def undo(self):
        """Undo only the most recent move."""
        if self.finished:
            return False, "对局已结束，无法悔棋"
        if self._last_move is None:
            return False, "没有可以撤销的落子"
        last = self._last_move
        self.board.place_piece(last["row"], last["col"], last["previous"])
        self.moves.pop()
        self.turn = last["turn"]
        self._last_move = None
        self.log_operation("UNDO", f"撤销落子 {last['token']}")
        self.flush()
        return True, f"已撤销 {last['token']}"

    def load_moves(self, tokens):
        """Replay stored moves to restore an unfinished game (no database writes)."""
        for token in tokens:
            position = self._parse_position(token)
            if position is None or not self._is_valid_move(*position):
                raise ValueError(f"无法恢复落子 {token}")
            row, col = position
            previous = self.board.get_piece(row, col)
            color = self.current_color()
            self.board.place_piece(row, col, color)
            self._last_move = {
                "row": row,
                "col": col,
                "previous": previous,
                "token": f"{COLUMN_LABELS[col]}{row + 1}",
                "turn": self.turn,
            }
            self.moves.append(f"{COLUMN_LABELS[col]}{row + 1}")
            if self._check_win(row, col):
                self.finished = True
                self.winner = self.current_player
                self.result = "win"
                return
            self.turn = 1 - self.turn

    # ---------- display ----------
    def render_board(self):
        return self.board.render(self.board_style())

    def title(self):
        return f"=== 五子棋 Gomoku ===  ● 黑方: {self.player1.name}   ○ 白方: {self.player2.name}"

    def status_text(self):
        symbol = "●" if self.turn == 0 else "○"
        return f"轮到 {self.current_player.name}（{symbol}）落子"

    def help_text(self):
        return "坐标示例 H8 | U 悔棋 | F 认输 | Q 保存并返回"
