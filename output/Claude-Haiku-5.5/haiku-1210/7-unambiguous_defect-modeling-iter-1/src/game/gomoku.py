"""Gomoku (five-in-a-row) rules, board and battle logic."""
import re

from game.base import BaseBattle

BLACK = "B"
WHITE = "W"
BOARD_SIZE = 15
WIN_LENGTH = 5
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
EMPTY_SYMBOL = "+"
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○"}
COLOR_NAMES = {BLACK: "黑方", WHITE: "白方"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
POSITION_PATTERN = re.compile(r"^([A-Oa-o])(\d{1,2})$")
STYLE_SPACING = {"compact": "", "standard": " ", "expanded": "  "}


class GomokuBoard:
    """15x15 board. grid[row][col] holds 'B', 'W' or None."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_inside(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_empty(self, row, col):
        return self.is_inside(row, col) and self.grid[row][col] is None

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        spacing = STYLE_SPACING.get(style, " ")
        cols = COLUMN_LETTERS[: self.size]
        lines = ["   " + spacing.join(cols)]
        for r in range(self.size):
            symbols = []
            for cell in self.grid[r]:
                symbols.append(PIECE_SYMBOLS[cell] if cell else EMPTY_SYMBOL)
            lines.append(f"{r + 1:>2} " + spacing.join(symbols))
        return "\n".join(lines)


class GomokuGame(BaseBattle):
    """A Gomoku battle between two players. Player1 plays black and moves first."""

    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager, BLACK, WHITE)
        self.board = GomokuBoard()
        self.last_move = None  # (row, col, color)

    def color_symbol(self, color):
        return PIECE_SYMBOLS[color]

    def color_name(self, color):
        return COLOR_NAMES[color]

    # ----- coordinates ---------------------------------------------------
    def _parse_position(self, text):
        """Parse 'A10' into 0-based (row, col). Row 1 is the top row."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        label = int(match.group(2))
        if not 1 <= label <= BOARD_SIZE:
            return None
        return label - 1, col

    def _token(self, row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _is_valid_move(self, row, col):
        return self.board.is_empty(row, col)

    # ----- DFS line analysis ---------------------------------------------
    def _dfs_extend(self, row, col, dr, dc, color):
        """Depth-first walk along one direction counting consecutive stones."""
        nr, nc = row + dr, col + dc
        if not self.board.is_inside(nr, nc) or self.board.get_piece(nr, nc) != color:
            return 0
        return 1 + self._dfs_extend(nr, nc, dr, dc, color)

    def _line_run(self, row, col, dr, dc, color):
        """Stones of `color` connected to (row, col) along a line, excluding it."""
        return self._dfs_extend(row, col, dr, dc, color) + self._dfs_extend(
            row, col, -dr, -dc, color
        )

    def _line_end(self, row, col, dr, dc, color):
        nr, nc = row + dr, col + dc
        if self.board.is_inside(nr, nc) and self.board.get_piece(nr, nc) == color:
            return self._line_end(nr, nc, dr, dc, color)
        return row, col

    def _check_win(self, row, col):
        color = self.board.get_piece(row, col)
        if color is None:
            return False
        for dr, dc in DIRECTIONS:
            if 1 + self._line_run(row, col, dr, dc, color) >= WIN_LENGTH:
                return True
        return False

    def _threat_pre_check(self, row, col, color):
        """DFS pre-check of lines through the stone at (row, col).

        Returns the most severe threat description ('活四', '冲四', '活三') or None.
        """
        best = None
        for dr, dc in DIRECTIONS:
            run = 1 + self._line_run(row, col, dr, dc, color)
            if run < 3:
                continue
            head_r, head_c = self._line_end(row, col, dr, dc, color)
            tail_r, tail_c = self._line_end(row, col, -dr, -dc, color)
            open_ends = 0
            for er, ec, sr, sc in ((head_r, head_c, dr, dc), (tail_r, tail_c, -dr, -dc)):
                nr, nc = er + sr, ec + sc
                if self.board.is_empty(nr, nc):
                    open_ends += 1
            if run >= 4 and open_ends == 2:
                candidate = (3, "活四")
            elif run == 4 and open_ends == 1:
                candidate = (2, "冲四")
            elif run == 3 and open_ends == 2:
                candidate = (1, "活三")
            else:
                continue
            if best is None or candidate[0] > best[0]:
                best = candidate
        return best[1] if best else None

    # ----- moves ---------------------------------------------------------
    def make_move(self, text):
        if self.is_finished:
            return False, "对局已结束"
        position = self._parse_position(text)
        if position is None:
            return False, "坐标格式错误，请输入列字母加行号，例如 H8（列 A-O，行 1-15）"
        row, col = position
        if not self._is_valid_move(row, col):
            return False, "该位置不可落子（越界或已有棋子）"

        color = self.current_color
        self.board.place_piece(row, col, color)
        token = self._token(row, col)
        self.tokens.append(token)
        self.last_move = (row, col, color)
        self.can_undo = True

        if self._check_win(row, col):
            winner_name = self.player_of(color).name
            self._finish(color, "five_in_row", f"{winner_name} 五连获胜")
            return True, f"{self.color_name(color)}形成五连，{winner_name} 获胜！"
        if self.board.is_full():
            self._finish(None, "draw", "棋盘已满，和棋")
            return True, "棋盘已满，和棋"

        self.current_color = self.opponent_color(color)
        self._sync()
        message = f"{self.color_name(color)}落子 {token}"
        threat = self._threat_pre_check(row, col, color)
        if threat:
            message += f"，{self.color_name(color)}形成{threat}"
        return True, message

    def _revert_last(self):
        row, col, color = self.last_move
        self.board.place_piece(row, col, None)
        self.current_color = color
        self.last_move = None

    # ----- tips ----------------------------------------------------------
    def suggest_move(self):
        """Heuristic best empty point: favours own lines and blocking opponent lines."""
        own = self.current_color
        opp = self.opponent_color(own)
        center = BOARD_SIZE // 2
        best = None
        best_score = -1
        stones_exist = any(cell is not None for row in self.board.grid for cell in row)
        if not stones_exist:
            return self._token(center, center)
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                if not self.board.is_empty(r, c):
                    continue
                if not self._has_neighbor(r, c):
                    continue
                score = 0
                for dr, dc in DIRECTIONS:
                    own_run = self._line_run(r, c, dr, dc, own)
                    opp_run = self._line_run(r, c, dr, dc, opp)
                    score += (own_run + 1) ** 2 + (opp_run + 1) ** 2
                score -= (abs(r - center) + abs(c - center)) // 4
                if score > best_score:
                    best_score = score
                    best = (r, c)
        if best is None:
            return None
        return self._token(*best)

    def _has_neighbor(self, row, col):
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if (dr or dc) and self.board.is_inside(row + dr, col + dc):
                    if self.board.get_piece(row + dr, col + dc) is not None:
                        return True
        return False

    def tip(self):
        token = self.suggest_move()
        if token is None:
            return "提示：没有可用的落子位置。"
        return f"提示：推荐落子 {token}（综合进攻与防守评分）"

    # ----- display -------------------------------------------------------
    def render(self):
        header = (
            f"五子棋  黑方●：{self.player1.name}（{self.player1.player_id}）  "
            f"白方○：{self.player2.name}（{self.player2.player_id}）"
        )
        return header + "\n" + self.board.render(self.display_style)
