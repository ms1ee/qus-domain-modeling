"""Gomoku (five-in-a-row) battle engine on a 15x15 board."""

import re

from .base import BaseGame

BOARD_SIZE = 15
EMPTY, BLACK, WHITE = 0, 1, 2
SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
MAX_SEARCH_DEPTH = 4
SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "   "}

_POSITION_RE = re.compile(r"\s*([A-Oa-o])\s*(\d{1,2})\s*")
_PIECE_ALIASES = {
    None: EMPTY, 0: EMPTY, 1: BLACK, 2: WHITE,
    "B": BLACK, "b": BLACK, "●": BLACK,
    "W": WHITE, "w": WHITE, "○": WHITE,
}


def _normalize_piece(piece):
    try:
        return _PIECE_ALIASES[piece]
    except (KeyError, TypeError):
        raise ValueError(f"Invalid gomoku piece: {piece!r}")


def _opponent(color):
    return WHITE if color == BLACK else BLACK


class GomokuBoard:
    """15x15 grid. grid[row][col] holds EMPTY, BLACK or WHITE."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError(f"Position out of board: ({row}, {col})")
        self.grid[row][col] = _normalize_piece(piece)

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell != EMPTY for row in self.grid for cell in row)


class GomokuGame(BaseGame):
    """Two-player gomoku battle. Black (player1) moves first."""

    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)
        self.current_color = BLACK
        self.undo_available = False

    # ----- players / coordinates -----
    def _player_of(self, color):
        return self.player1 if color == BLACK else self.player2

    def current_player(self):
        return self._player_of(self.current_color)

    @staticmethod
    def _format_position(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _parse_position(self, text):
        """Parse 'A10' style coordinates into 0-based (row, col); None if invalid."""
        match = _POSITION_RE.fullmatch(text or "")
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) == EMPTY

    # ----- win detection -----
    def _dfs_count(self, row, col, dr, dc, color, depth=0):
        """Depth-first walk counting consecutive stones of `color` in one direction."""
        if depth >= MAX_SEARCH_DEPTH or not self.board.in_bounds(row, col):
            return 0
        if self.board.get_piece(row, col) != color:
            return 0
        return 1 + self._dfs_count(row + dr, col + dc, dr, dc, color, depth + 1)

    def _line_length(self, row, col, dr, dc, color):
        return (1
                + self._dfs_count(row + dr, col + dc, dr, dc, color)
                + self._dfs_count(row - dr, col - dc, -dr, -dc, color))

    def _open_ends(self, row, col, dr, dc, color):
        ends = 0
        for sign in (1, -1):
            r, c = row + sign * dr, col + sign * dc
            while self.board.in_bounds(r, c) and self.board.get_piece(r, c) == color:
                r += sign * dr
                c += sign * dc
            if self.board.in_bounds(r, c) and self.board.get_piece(r, c) == EMPTY:
                ends += 1
        return ends

    def _check_win(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        color = self.board.get_piece(row, col)
        if color == EMPTY:
            return False
        return any(self._line_length(row, col, dr, dc, color) >= WIN_LENGTH
                   for dr, dc in DIRECTIONS)

    def _threat_warnings(self, row, col):
        """Pre-check warnings: four-in-a-row threats and open threes."""
        color = self.board.get_piece(row, col)
        if color == EMPTY:
            return []
        warnings = []
        name = self._player_of(color).name
        for dr, dc in DIRECTIONS:
            length = self._line_length(row, col, dr, dc, color)
            if length >= WIN_LENGTH:
                continue
            ends = self._open_ends(row, col, dr, dc, color)
            if length == 4 and ends >= 1:
                warnings.append(f"【四连预警】{name} 形成四连，下一手可能五连获胜！")
            elif length == 3 and ends == 2:
                warnings.append(f"【活三提示】{name} 形成活三，注意防守。")
        return warnings

    # ----- moves -----
    def make_move(self, row, col):
        color = self.current_color
        player = self._player_of(color)
        self.board.place_piece(row, col, color)
        text = self._format_position(row, col)
        move = self._register_move(player, text, {"row": row, "col": col, "color": color})
        self.current_color = _opponent(color)
        self.undo_available = True
        return move

    def undo_last_move(self):
        """Undo only the most recent move, once."""
        if not self.undo_available or not self.moves:
            return False
        move = self._pop_last_move()
        self.board.place_piece(move["row"], move["col"], EMPTY)
        self.current_color = move["color"]
        self.undo_available = False
        self._log("undo", move["text"])
        return True

    def _replay_move(self, player_id, text, timestamp):
        pos = self._parse_position(text)
        if pos is None or not self._is_valid_move(*pos):
            return False
        row, col = pos
        color = self.current_color
        self.board.place_piece(row, col, color)
        self.moves.append({
            "index": len(self.moves) + 1,
            "player_id": player_id,
            "text": text,
            "timestamp": timestamp,
            "row": row,
            "col": col,
            "color": color,
        })
        self.current_color = _opponent(color)
        return True

    # ----- rendering -----
    def render_board(self, style=None):
        style = style or self.get_board_style()
        sep = SEPARATORS.get(style, SEPARATORS["standard"])
        blank_lines = style == "expanded"
        lines = ["   " + sep.join(COLUMN_LETTERS[:BOARD_SIZE])]
        for r in range(BOARD_SIZE):
            if blank_lines and r > 0:
                lines.append("")
            cells = sep.join(SYMBOLS[self.board.get_piece(r, c)] for c in range(BOARD_SIZE))
            lines.append(f"{r + 1:>2} {cells}")
        return "\n".join(lines)

    # ----- interactive loop -----
    def _run(self, input_func, output_func):
        output_func("五子棋对局开始：黑方先手。输入坐标落子（如 H8）。"
                    "命令：悔棋(undo)、认输(forfeit)、退出(exit)。")
        while not self.finished:
            output_func(self.render_board())
            player = self.current_player()
            side = "黑" if self.current_color == BLACK else "白"
            text = input_func(f"[{player.name}·{side}方] 请输入落子坐标: ").strip()
            command = text.lower()

            if command in ("exit", "退出"):
                self.suspend()
                output_func("对局已保存并挂起。")
                return "suspended"
            if command in ("undo", "悔棋"):
                if self.undo_last_move():
                    output_func("已悔棋。")
                else:
                    output_func("当前无法悔棋（仅可撤销上一步）。")
                continue
            if command in ("forfeit", "认输"):
                self._log("forfeit", player.name)
                self._finish(self._player_of(_opponent(self.current_color)))
                output_func(f"{player.name} 认输。")
                return "finished"

            pos = self._parse_position(text)
            if pos is None:
                output_func("坐标格式无效，请输入 A-O 加 1-15 之间的数字，例如 H8。")
                continue
            row, col = pos
            if not self._is_valid_move(row, col):
                output_func("该位置已有棋子，请重新选择。")
                continue

            self.make_move(row, col)
            if self._check_win(row, col):
                self._finish(player)
                output_func(self.render_board())
                output_func(f"恭喜 {player.name} 五连获胜！")
                return "finished"
            if self.board.is_full():
                self._finish(None, draw=True)
                output_func("棋盘已满，和棋。")
                return "finished"
            for warning in self._threat_warnings(row, col):
                output_func(warning)
        return "finished"
