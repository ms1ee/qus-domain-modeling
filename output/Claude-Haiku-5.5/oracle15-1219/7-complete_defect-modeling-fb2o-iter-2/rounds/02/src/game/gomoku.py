"""Gomoku (five-in-a-row) battle module on a 15x15 board."""
import re

from game.base_game import BaseGame

BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
BLACK = "B"
WHITE = "W"
SYMBOLS = {BLACK: "●", WHITE: "○"}
CELL_WIDTH = {"compact": 2, "standard": 3, "expanded": 4}
_BLACK_ALIASES = {"B", "b", "black", "●", "X", "x", 1}
_WHITE_ALIASES = {"W", "w", "white", "○", "O", "o", 2}
_EMPTY_ALIASES = {None, "", " ", "+", 0}
_POSITION_PATTERN = re.compile(r"([A-Oa-o])(\d{1,2})")


def normalize_piece(piece):
    """Maps user-supplied piece values to 'B' (black), 'W' (white) or None (empty)."""
    if piece in _EMPTY_ALIASES:
        return None
    if piece in _BLACK_ALIASES:
        return BLACK
    if piece in _WHITE_ALIASES:
        return WHITE
    raise ValueError(f"Unknown gomoku piece: {piece!r}")


class GomokuBoard:
    def __init__(self):
        self.rows = BOARD_SIZE
        self.columns = BOARD_SIZE
        self.grid = [[None] * BOARD_SIZE for _ in range(BOARD_SIZE)]

    def in_bounds(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.columns

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = normalize_piece(piece)

    def render(self, style="standard"):
        width = CELL_WIDTH.get(style, CELL_WIDTH["standard"])
        lines = ["   " + "".join(letter.center(width) for letter in COLUMN_LETTERS)]
        for r in range(self.rows):
            cells = []
            for c in range(self.columns):
                piece = self.grid[r][c]
                symbol = SYMBOLS[piece] if piece else "+"
                cells.append(symbol.center(width))
            lines.append(f"{r + 1:>2} " + "".join(cells))
            if style == "expanded" and r < self.rows - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    P1_COLOR = BLACK
    P2_COLOR = WHITE

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.last_move_undoable = False

    def _create_board(self):
        return GomokuBoard()

    # ----- coordinates -----------------------------------------------------
    def _parse_position(self, text):
        """Parses 'A10' style coordinates into 0-based (row, col), or None."""
        if not isinstance(text, str):
            return None
        match = _POSITION_PATTERN.fullmatch(text.strip())
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not self.board.in_bounds(row, col):
            return None
        return row, col

    @staticmethod
    def _format_position(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.grid[row][col] is None

    # ----- win detection (DFS along each line) -----------------------------
    def _dfs_run(self, row, col, dr, dc, color):
        """Counts consecutive same-colored stones from (row, col) in one direction."""
        next_row, next_col = row + dr, col + dc
        if not self.board.in_bounds(next_row, next_col):
            return 0
        if self.board.grid[next_row][next_col] != color:
            return 0
        return 1 + self._dfs_run(next_row, next_col, dr, dc, color)

    def _line_info(self, row, col, dr, dc):
        color = self.board.grid[row][col]
        forward = self._dfs_run(row, col, dr, dc, color)
        backward = self._dfs_run(row, col, -dr, -dc, color)
        count = 1 + forward + backward
        ahead_r, ahead_c = row + dr * (forward + 1), col + dc * (forward + 1)
        behind_r, behind_c = row - dr * (backward + 1), col - dc * (backward + 1)
        open_ends = (
            self.board.in_bounds(ahead_r, ahead_c)
            and self.board.grid[ahead_r][ahead_c] is None
            and self.board.in_bounds(behind_r, behind_c)
            and self.board.grid[behind_r][behind_c] is None
        )
        return count, open_ends

    def _check_win(self, row, col):
        if not self.board.in_bounds(row, col) or self.board.grid[row][col] is None:
            return False
        for dr, dc in DIRECTIONS:
            count, _ = self._line_info(row, col, dr, dc)
            if count >= 5:
                return True
        return False

    def _threat_warnings(self, row, col):
        warnings = []
        for dr, dc in DIRECTIONS:
            count, open_ends = self._line_info(row, col, dr, dc)
            if count == 4:
                warnings.append("警告：出现四连，下一手若成五连对手将获胜，请注意防守！")
            elif count == 3 and open_ends:
                warnings.append("提示：形成活三，请注意对手的进攻。")
        return warnings

    # ----- persistence / replay -------------------------------------------
    def _apply_coordinate(self, coordinate, color):
        position = self._parse_position(coordinate)
        if position is None or not self._is_valid_move(*position):
            return False
        if color not in (BLACK, WHITE):
            return False
        self.board.place_piece(position[0], position[1], color)
        return True

    # ----- commands --------------------------------------------------------
    def _undo(self):
        if not self.move_records:
            print("当前没有可悔的棋。")
            return
        if not self.last_move_undoable:
            print("只能悔棋一步（最后一手）。")
            return
        _, coordinate, _ = self.move_records[-1]
        row, col = self._parse_position(coordinate)
        self._undo_record()
        self.board.place_piece(row, col, None)
        self.last_move_undoable = False
        self._log("undo_move")
        print(f"已悔掉最后一手 {coordinate}。")

    def _play(self):
        print(f"五子棋对局开始：{self.player1.name}(●) 对 {self.player2.name}(○)")
        while not self.finished:
            self._show_board()
            player = self.current_player()
            color = self.current_color()
            text = input(
                f"{player.name} [{SYMBOLS[color]}] 请输入落子坐标(如 H8)，"
                "或输入 undo(悔棋) / forfeit(认输) / quit(暂停退出): "
            ).strip()
            command = text.lower()

            if command == "undo":
                self._undo()
                continue
            if command == "forfeit":
                winner = self.opponent_of(player)
                self._log("forfeit")
                self._finish_battle(winner)
                print(f"{player.name} 认输，{winner.name} 获胜！")
                return "finished"
            if command in ("quit", "exit", "save"):
                self.suspend()
                print("对局已保存，可在主菜单选择“继续对局”恢复。")
                return "suspended"

            position = self._parse_position(text)
            if position is None:
                print("坐标格式错误，请使用“列字母+行号”，例如 H8（列 A-O，行 1-15）。")
                continue
            row, col = position
            if not self._is_valid_move(row, col):
                print("该位置已有棋子，请重新选择。")
                continue

            self.board.place_piece(row, col, color)
            coordinate = self._format_position(row, col)
            self._record_move(coordinate, color)
            self.last_move_undoable = True
            self._log(f"move {coordinate}")

            for warning in self._threat_warnings(row, col):
                print(warning)
            if self._check_win(row, col):
                self._finish_battle(player)
                self._show_board()
                print(f"恭喜！{player.name} 五连获胜！")
                return "finished"
            if len(self.move_records) >= BOARD_SIZE * BOARD_SIZE:
                self._finish_battle(None)
                print("棋盘已满，对局平局。")
                return "finished"
        return "finished"
