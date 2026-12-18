"""Gomoku (five-in-a-row) battle module."""
import re

from game.base_game import BaseBoardGame, MoveResult

BOARD_SIZE = 15
EMPTY, BLACK, WHITE = 0, 1, 2
SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5

_PIECE_ALIASES = {
    None: EMPTY,
    0: EMPTY,
    1: BLACK,
    2: WHITE,
    "+": EMPTY,
    ".": EMPTY,
    "●": BLACK,
    "○": WHITE,
    "B": BLACK,
    "W": WHITE,
}

_POSITION_PATTERN = re.compile(r"([A-O])\s*(\d{1,2})")


def _normalize_piece(piece):
    key = piece.upper() if isinstance(piece, str) else piece
    if key in _PIECE_ALIASES:
        return _PIECE_ALIASES[key]
    raise ValueError(f"无效棋子: {piece!r}")


def parse_gomoku_position(text, size=BOARD_SIZE):
    """Parse 'H8' style coordinates into 0-based (row, col); None if invalid."""
    if not isinstance(text, str):
        return None
    match = _POSITION_PATTERN.fullmatch(text.strip().upper())
    if not match:
        return None
    col = ord(match.group(1)) - ord("A")
    row = int(match.group(2)) - 1
    if not (0 <= row < size and 0 <= col < size):
        return None
    return (row, col)


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def reset(self):
        self.grid = [[EMPTY] * self.size for _ in range(self.size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def piece_at(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = _normalize_piece(piece)

    def is_full(self):
        return all(cell != EMPTY for row in self.grid for cell in row)

    def render(self, style="standard"):
        if style == "compact":
            sep = ""
        elif style == "expanded":
            sep = "   "
        else:
            sep = " "
        cols = [chr(ord("A") + c) for c in range(self.size)]
        lines = ["   " + sep.join(cols)]
        for r in range(self.size):
            cells = sep.join(SYMBOLS[self.grid[r][c]] for c in range(self.size))
            lines.append(f"{r + 1:>2} {cells}")
        return "\n".join(lines)


class GomokuGame(BaseBoardGame):
    game_type = "gomoku"
    game_name = "五子棋"
    coordinate_hint = "落子格式：列字母 A-O + 行号 1-15，例如 H8。黑 ● 先手，白 ○ 后手。"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)

    # ---------------------------------------------------------- basics
    def _reset_board(self):
        self.board.reset()

    def _color_of_turn(self):
        return BLACK if len(self.move_records) % 2 == 0 else WHITE

    def _parse_position(self, text):
        return parse_gomoku_position(text, self.board.size)

    def _format_position(self, row, col):
        return f"{chr(ord('A') + col)}{row + 1}"

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.piece_at(row, col) == EMPTY

    # ------------------------------------------------------ DFS checks
    def _dfs_count(self, row, col, dr, dc, piece, steps=0):
        """Depth-first walk counting consecutive same-colour stones in one direction."""
        if steps >= WIN_LENGTH - 1:
            return 0
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.piece_at(nr, nc) != piece:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, piece, steps + 1)

    def _line_count(self, row, col, dr, dc, piece):
        return 1 + self._dfs_count(row, col, dr, dc, piece) + self._dfs_count(row, col, -dr, -dc, piece)

    def _open_ends(self, row, col, dr, dc, piece):
        """Count empty cells at both ends of the contiguous run through (row, col)."""
        open_count = 0
        for sign in (1, -1):
            r, c = row, col
            while (
                self.board.in_bounds(r + dr * sign, c + dc * sign)
                and self.board.piece_at(r + dr * sign, c + dc * sign) == piece
            ):
                r += dr * sign
                c += dc * sign
            nr, nc = r + dr * sign, c + dc * sign
            if self.board.in_bounds(nr, nc) and self.board.piece_at(nr, nc) == EMPTY:
                open_count += 1
        return open_count

    def _check_win(self, row, col):
        piece = self.board.piece_at(row, col)
        if piece == EMPTY:
            return False
        return any(
            self._line_count(row, col, dr, dc, piece) >= WIN_LENGTH
            for dr, dc in DIRECTIONS
        )

    def _threat_messages(self, row, col):
        piece = self.board.piece_at(row, col)
        messages = []
        for dr, dc in DIRECTIONS:
            count = self._line_count(row, col, dr, dc, piece)
            if count >= 4:
                kind = "活四" if self._open_ends(row, col, dr, dc, piece) == 2 else "冲四"
                messages.append(f"警告：出现{kind}，对方需立即防守！")
            elif count == 3 and self._open_ends(row, col, dr, dc, piece) == 2:
                messages.append("提示：出现活三，注意对方可能形成活四。")
        return messages

    # ----------------------------------------------------------- moves
    def _try_move(self, text):
        pos = self._parse_position(text)
        if pos is None:
            return MoveResult(
                False,
                "坐标格式错误或超出棋盘范围，请输入如 H8 的坐标（列 A-O，行 1-15）。",
                None,
                None,
            )
        row, col = pos
        if not self._is_valid_move(row, col):
            return MoveResult(False, "该位置已有棋子或不可落子，请重新选择。", None, None)
        mover = self.current_player()
        self.board.place_piece(row, col, self._color_of_turn())
        move_text = self._format_position(row, col)
        if self._check_win(row, col):
            return MoveResult(True, f"{mover.name} 连成五子，获得胜利！", move_text, "win")
        if self.board.is_full():
            return MoveResult(True, "棋盘已满，本局平局。", move_text, "draw")
        notes = self._threat_messages(row, col)
        return MoveResult(True, "\n".join(notes) if notes else "落子成功。", move_text, None)

    def _replay_move(self, text):
        pos = self._parse_position(text)
        if pos is None:
            return False
        row, col = pos
        if not self._is_valid_move(row, col):
            return False
        self.board.place_piece(row, col, self._color_of_turn())
        return True

    def render(self):
        style = self.display_style()
        print()
        print(f"五子棋  ●黑：{self.player1.name}  ○白：{self.player2.name}  第 {len(self.move_records) + 1} 手")
        print(self.board.render(style))
        if self.move_records:
            last_text, last_pid = self.move_records[-1]
            print(f"上一手：{last_text}")
        if not self.finished:
            print(f"轮到：{self.current_player().name}")
