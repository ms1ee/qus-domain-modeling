"""Gomoku (five-in-a-row) battle module with DFS based victory detection."""
import re

from game.base import BaseBattle

BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
BLACK_SIDE = "B"
WHITE_SIDE = "W"
BLACK_SYMBOL = "●"
WHITE_SYMBOL = "○"
EMPTY_SYMBOL = "+"
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
_POSITION_RE = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")


def other_side(side):
    return WHITE_SIDE if side == BLACK_SIDE else BLACK_SIDE


def parse_position(text, size=BOARD_SIZE):
    """Parse a coordinate like 'A10' into 0-based (row, col); return None if invalid."""
    if not isinstance(text, str):
        return None
    match = _POSITION_RE.match(text.strip())
    if not match:
        return None
    col = ord(match.group(1).upper()) - ord("A")
    row = int(match.group(2)) - 1
    if row < 0 or row >= size or col < 0 or col >= size:
        return None
    return row, col


def format_position(row, col):
    return f"{COLUMN_LETTERS[col]}{row + 1}"


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_empty(self, row, col):
        return self.in_bounds(row, col) and self.grid[row][col] is None

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COLUMN_LETTERS[:self.size])]
        for r in range(self.size):
            symbols = []
            for c in range(self.size):
                piece = self.grid[r][c]
                if piece == BLACK_SIDE:
                    symbols.append(BLACK_SYMBOL)
                elif piece == WHITE_SIDE:
                    symbols.append(WHITE_SYMBOL)
                else:
                    symbols.append(EMPTY_SYMBOL)
            lines.append(f"{r + 1:>2} " + sep.join(symbols))
            if style == "expanded" and r < self.size - 1:
                lines.append("")
        return "\n".join(lines)


class VictoryDetector:
    """Uses depth-first search along each line to find runs of identical pieces."""

    def __init__(self, board_size=BOARD_SIZE):
        self.search_algorithm = "DFS"
        self.board_size = board_size
        self.max_consecutive_count = 0
        self.warning_level = 0

    def _dfs(self, board, row, col, dr, dc, piece, visited):
        visited.add((row, col))
        for sign in (1, -1):
            nr, nc = row + sign * dr, col + sign * dc
            if board.in_bounds(nr, nc) and (nr, nc) not in visited \
                    and board.get_piece(nr, nc) == piece:
                self._dfs(board, nr, nc, dr, dc, piece, visited)

    @staticmethod
    def _open_ends(board, row, col, dr, dc, piece):
        ends = 0
        for sign in (1, -1):
            r, c = row, col
            while board.in_bounds(r + sign * dr, c + sign * dc) \
                    and board.get_piece(r + sign * dr, c + sign * dc) == piece:
                r += sign * dr
                c += sign * dc
            if board.is_empty(r + sign * dr, c + sign * dc):
                ends += 1
        return ends

    def analyze(self, board, row, col):
        """Return {'win': bool, 'count': int, 'warning': str} for the piece at (row, col)."""
        piece = board.get_piece(row, col)
        self.max_consecutive_count = 0
        self.warning_level = 0
        if piece is None:
            return {"win": False, "count": 0, "warning": ""}
        best = 0
        warning = ""
        level = 0
        for dr, dc in DIRECTIONS:
            visited = set()
            self._dfs(board, row, col, dr, dc, piece, visited)
            count = len(visited)
            best = max(best, count)
            if count == WIN_LENGTH - 1:
                if self._open_ends(board, row, col, dr, dc, piece) > 0 and level < 2:
                    level = 2
                    warning = "四连预警：对方可能形成五连，请注意防守！"
            elif count == 3 and level < 1:
                if self._open_ends(board, row, col, dr, dc, piece) == 2:
                    level = 1
                    warning = "活三提示：该方向存在形成活四的机会。"
        self.max_consecutive_count = best
        self.warning_level = level
        return {"win": best >= WIN_LENGTH, "count": best, "warning": warning}


class GomokuGame(BaseBattle):
    GAME_TYPE = "gomoku"
    PROMPT = "请输入落子坐标(如 H8)或指令: "

    def __init__(self, player1, player2, db_manager, config_manager=None, output=print):
        super().__init__(player1, player2, db_manager, config_manager, output)
        self.board = GomokuBoard(BOARD_SIZE)
        self.detector = VictoryDetector(BOARD_SIZE)
        self.current_side = BLACK_SIDE
        self.last_move = None          # (row, col, side)
        self.can_undo = False

    # ----- rules -----
    def player_for_side(self, side):
        return self.player1 if side == BLACK_SIDE else self.player2

    def _parse_position(self, text):
        return parse_position(text, self.board.size)

    def _is_valid_move(self, row, col):
        return self.board.is_empty(row, col)

    def _check_win(self, row, col):
        return self.detector.analyze(self.board, row, col)["win"]

    def _apply_notation(self, notation):
        pos = self._parse_position(notation)
        if pos is None or not self._is_valid_move(*pos):
            return False
        self.board.place_piece(pos[0], pos[1], self.current_side)
        self.current_side = other_side(self.current_side)
        return True

    def make_move(self, row, col):
        """Place a piece for the current side. Returns 'ok', 'win', 'draw', 'invalid' or 'over'."""
        if self.status != "in_progress":
            return "over"
        if not self._is_valid_move(row, col):
            return "invalid"
        side = self.current_side
        self.board.place_piece(row, col, side)
        self.current_side = other_side(side)
        self.last_move = (row, col, side)
        self.can_undo = True
        notation = format_position(row, col)
        self._record_move(notation)
        self.log_operation("move", f"{side}:{notation}")
        info = self.detector.analyze(self.board, row, col)
        if info["win"]:
            self.end_reason = "五连获胜"
            self.finish_game(self.player_for_side(side))
            return "win"
        if self.board.is_full():
            self.finish_game(None)
            return "draw"
        if info["warning"]:
            self.output(info["warning"])
        return "ok"

    def undo(self):
        """Undo only the most recent move."""
        if self.status != "in_progress" or not self.can_undo or self.last_move is None:
            return False
        row, col, side = self.last_move
        self.board.place_piece(row, col, None)
        self.current_side = side
        self.moves.pop()
        self.last_move = None
        self.can_undo = False
        self.flushed_count = min(self.flushed_count, len(self.moves))
        self.save_progress()
        self.log_operation("undo", f"{side}:{format_position(row, col)}")
        return True

    def forfeit(self):
        if self.status != "in_progress":
            return False
        loser = self.current_side
        self.log_operation("forfeit", loser)
        self.end_reason = "认输"
        self.finish_game(self.player_for_side(other_side(loser)), forfeited=True)
        return True

    # ----- interaction -----
    def render_board(self):
        return self.board.render(self.display_style)

    def status_line(self):
        player = self.player_for_side(self.current_side)
        symbol = BLACK_SYMBOL if self.current_side == BLACK_SIDE else WHITE_SYMBOL
        return f"第{len(self.moves) + 1}手 | 当前执子: {player.name} ({symbol})"

    def help_text(self):
        return ("指令: 坐标落子(如 H8) | undo/悔棋 撤销上一步 | forfeit/认输 | "
                "exit/退出 保存并返回大厅 | help/帮助")

    def handle_command(self, lower, raw):
        if lower in ("undo", "悔棋"):
            if self.undo():
                self.output("已撤销上一步。")
            else:
                self.output("无法悔棋：只能撤销最后一步，且当前必须存在可撤销的落子。")
            return "continue"
        if lower in ("forfeit", "认输"):
            if self.forfeit():
                self.output("已认输。")
            return "continue"
        pos = self._parse_position(raw)
        if pos is None:
            self.output("坐标格式错误，请输入列字母加行号，例如 H8（列 A-O，行 1-15）。")
            return "continue"
        result = self.make_move(*pos)
        if result == "invalid":
            self.output("该位置不可落子：已有棋子或超出棋盘范围。")
        return "continue"
