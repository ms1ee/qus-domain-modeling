"""Gomoku (five-in-a-row) battle module on a 15x15 board."""

import re

from game.session import GameSession

BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
SYMBOLS = {BLACK: "●", WHITE: "○", None: "+"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
_POSITION_RE = re.compile(r"([A-Oa-o])\s*(\d{1,2})")
_PIECE_ALIASES = {
    "B": BLACK, "b": BLACK, "●": BLACK, "black": BLACK, "BLACK": BLACK, "X": BLACK, "x": BLACK, 1: BLACK,
    "W": WHITE, "w": WHITE, "○": WHITE, "white": WHITE, "WHITE": WHITE, "O": WHITE, "o": WHITE, 2: WHITE,
}

HELP_TEXT = (
    "命令说明:\n"
    "  坐标落子  : 输入列字母+行号，如 H8（列 A-O，行 1-15，1 为最上一行）\n"
    "  undo      : 悔棋（仅可撤销最后一步）\n"
    "  forfeit   : 认输\n"
    "  exit      : 保存并返回大厅（可在【继续对局】中恢复）\n"
    "  help      : 显示帮助\n"
    "说明: 可在已有对方棋子的位置落子，将替换该棋子。"
)


def normalize_piece(piece):
    if piece is None:
        return None
    try:
        return _PIECE_ALIASES[piece]
    except (KeyError, TypeError):
        raise ValueError(f"invalid gomoku piece: {piece!r}")


def coordinate_text(row, col):
    return f"{COLUMN_LETTERS[col]}{row + 1}"


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece ('B'/'W', or '●'/'○'); None clears the cell."""
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of board: {row}, {col}")
        self.grid[row][col] = normalize_piece(piece)

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        if style == "compact":
            sep = ""
        elif style == "expanded":
            sep = "   "
        else:
            sep = " "
        lines = ["   " + sep.join(COLUMN_LETTERS[:self.size])]
        for r in range(self.size):
            cells = sep.join(SYMBOLS[self.grid[r][c]] for c in range(self.size))
            lines.append(f"{r + 1:>2} {cells}")
        return "\n".join(lines)


class GomokuGame(GameSession):
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager,
                 input_func=None, output_func=None):
        super().__init__(player1, player2, db_manager, config_manager, input_func, output_func)
        self.board = GomokuBoard()
        self._last_move = None

    # ----- turn handling -----

    def current_color(self):
        return BLACK if len(self.move_tokens) % 2 == 0 else WHITE

    def current_player(self):
        return self.player1 if self.current_color() == BLACK else self.player2

    # ----- coordinates and validity -----

    def _parse_position(self, text):
        """Parse 'A10' into 0-based (row, col); return None if malformed."""
        if not isinstance(text, str):
            return None
        match = _POSITION_RE.fullmatch(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        """Inside the board, and not already occupied by the mover's own piece.

        Placing on an opponent piece is allowed and replaces that piece.
        """
        if self.finished or not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) != self.current_color()

    # ----- victory detection (DFS) -----

    def _dfs_count(self, row, col, dr, dc, color):
        """Depth-first walk along one direction counting consecutive same-colour stones."""
        r, c = row + dr, col + dc
        if not self.board.in_bounds(r, c) or self.board.get_piece(r, c) != color:
            return 0
        return 1 + self._dfs_count(r, c, dr, dc, color)

    def _line_analysis(self, row, col, dr, dc):
        """Return (run length, number of open ends) for the line through (row, col)."""
        color = self.board.get_piece(row, col)
        forward = self._dfs_count(row, col, dr, dc, color)
        backward = self._dfs_count(row, col, -dr, -dc, color)
        count = 1 + forward + backward
        open_ends = 0
        for sign, side in ((1, forward), (-1, backward)):
            r = row + sign * dr * (side + 1)
            c = col + sign * dc * (side + 1)
            if self.board.in_bounds(r, c) and self.board.get_piece(r, c) is None:
                open_ends += 1
        return count, open_ends

    def _check_win(self, row, col):
        if not self.board.in_bounds(row, col) or self.board.get_piece(row, col) is None:
            return False
        return any(self._line_analysis(row, col, dr, dc)[0] >= 5 for dr, dc in DIRECTIONS)

    def _threat(self, row, col):
        """Pre-check threats through (row, col): 'four' (one move from five) or 'open_three'."""
        if self.board.get_piece(row, col) is None:
            return None
        threat = None
        for dr, dc in DIRECTIONS:
            count, open_ends = self._line_analysis(row, col, dr, dc)
            if count >= 5:
                return "five"
            if count == 4 and open_ends >= 1:
                threat = "four"
            elif count == 3 and open_ends == 2 and threat is None:
                threat = "open_three"
        return threat

    # ----- moves -----

    def make_move(self, row, col):
        if not self._is_valid_move(row, col):
            return False
        mover = self.current_player()
        color = self.current_color()
        previous = self.board.get_piece(row, col)
        self.board.place_piece(row, col, color)
        self._last_move = (row, col, previous)
        token = coordinate_text(row, col)
        self._record_move(token)
        self._log(f"{mover.name} 落子 {token}")

        if self._check_win(row, col):
            self._finish(mover)
            return True
        if self.board.is_full():
            self._finish(None)
            return True
        threat = self._threat(row, col)
        if threat == "four":
            self._say(f"⚠ 警告：{mover.name} 形成四连，对方必须立即防守！")
        elif threat == "open_three":
            self._say(f"提示：{mover.name} 形成活三，注意防守。")
        return True

    def undo(self):
        if self.finished or self._last_move is None or not self.move_tokens:
            self._say("没有可以悔的棋（仅可撤销最后一步）。")
            return False
        row, col, previous = self._last_move
        self.board.place_piece(row, col, previous)
        self.move_tokens.pop()
        self._last_move = None
        self._log("悔棋")
        self.flush()
        return True

    def forfeit(self):
        if self.finished:
            return False
        loser = self.current_player()
        winner = self.opponent_of(loser)
        self._log(f"{loser.name} 认输")
        self._finish(winner)
        return True

    def load_moves(self, tokens):
        for token in tokens:
            pos = self._parse_position(token)
            if pos is None:
                raise ValueError(f"invalid move token: {token}")
            row, col = pos
            color = self.current_color()
            self.board.place_piece(row, col, color)
            self.move_tokens.append(coordinate_text(row, col))
        self._last_move = None

    # ----- interactive loop -----

    def run(self):
        self.start_record()
        self._say("五子棋对局开始！黑子(●)先手。输入坐标如 H8 落子，输入 help 查看命令。")
        while not self.finished:
            self._say(self.board.render(self._style()))
            color = self.current_color()
            self._say(f"当前回合: {self.current_player().name} ({SYMBOLS[color]})  已下 {len(self.move_tokens)} 步")
            try:
                text = self._ask("> ")
            except (EOFError, KeyboardInterrupt):
                self.suspend()
                return "suspended"
            command = text.strip().lower()
            if command == "":
                continue
            if command in ("undo", "悔棋"):
                self.undo()
                continue
            if command in ("forfeit", "认输"):
                self.forfeit()
                continue
            if command in ("help", "帮助", "h", "?"):
                self._say(HELP_TEXT)
                continue
            if command in ("exit", "quit", "退出"):
                self.suspend()
                return "suspended"
            pos = self._parse_position(text)
            if pos is None:
                self._say("坐标格式错误，请输入如 A10 的坐标（列 A-O，行 1-15）。")
                continue
            row, col = pos
            if not self._is_valid_move(row, col):
                self._say("该位置不可落子：已有己方棋子。")
                continue
            self.make_move(row, col)

        self._say(self.board.render(self._style()))
        if self.winner is not None:
            self._say(f"对局结束：{self.winner.name} 获胜！")
        else:
            self._say("对局结束：棋盘已满，平局。")
        return "finished"
