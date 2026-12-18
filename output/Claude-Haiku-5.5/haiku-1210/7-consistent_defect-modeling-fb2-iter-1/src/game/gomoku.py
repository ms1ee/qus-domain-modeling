"""Gomoku (five in a row) battle module."""
import re

from data.recorder import BattleRecorder
from utils.display import cell_separator

GOMOKU_SIZE = 15
GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"
BLACK = "black"
WHITE = "white"
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○", None: "+"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
_POSITION_RE = re.compile(r"([A-Oa-o])\s*(\d{1,2})")


def parse_gomoku_position(text):
    """Parse a coordinate such as 'A10' into a 0-based (row, col), or None if invalid."""
    if not isinstance(text, str):
        return None
    match = _POSITION_RE.fullmatch(text.strip())
    if not match:
        return None
    col = GOMOKU_COLUMNS.index(match.group(1).upper())
    row = int(match.group(2)) - 1
    if not 0 <= row < GOMOKU_SIZE:
        return None
    return row, col


def format_gomoku_position(row, col):
    return f"{GOMOKU_COLUMNS[col]}{row + 1}"


class GomokuBoard:
    def __init__(self, size=GOMOKU_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """piece is BLACK, WHITE or None (None clears the cell)."""
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def _dfs_count(self, row, col, dr, dc, color):
        """Depth-first search counting consecutive same-colour pieces in one direction."""
        nr, nc = row + dr, col + dc
        if not self.in_bounds(nr, nc) or self.grid[nr][nc] != color:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, color)

    def line_length(self, row, col, dr, dc, color):
        return (1 + self._dfs_count(row, col, dr, dc, color)
                + self._dfs_count(row, col, -dr, -dc, color))

    def open_completion_points(self, row, col, dr, dc, color):
        """Empty cells directly beyond both ends of the continuous line through (row, col)."""
        points = []
        for sign in (1, -1):
            steps = self._dfs_count(row, col, sign * dr, sign * dc, color)
            er = row + sign * (steps + 1) * dr
            ec = col + sign * (steps + 1) * dc
            if self.in_bounds(er, ec) and self.grid[er][ec] is None:
                points.append((er, ec))
        return points

    def render(self, style):
        sep = cell_separator(style)
        lines = ["   " + sep.join(GOMOKU_COLUMNS[:self.size])]
        for r in range(self.size):
            cells = [PIECE_SYMBOLS[self.grid[r][c]] for c in range(self.size)]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
        return "\n".join(lines)


class GomokuGame:
    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard()
        self.players = {BLACK: player1, WHITE: player2}
        self.current_color = BLACK
        self.history = []  # dicts: row, col, color, prev
        self.recorder = BattleRecorder(db_manager, batch_size=config_manager.get_batch_size())
        self.undo_available = False
        self.finished = False
        self.winner_color = None

    # ----- coordinate helpers -----
    def _parse_position(self, text):
        """Parse 'A10' into 0-based (row, col), or None if invalid."""
        return parse_gomoku_position(text)

    # ----- lifecycle -----
    def start(self, game_id=None):
        if game_id is None:
            self.recorder.start("gomoku", self.player1.player_id, self.player2.player_id)
            return
        texts = self.recorder.resume(game_id)
        for index, text in enumerate(texts):
            position = self._parse_position(text)
            if position is None:
                raise ValueError(f"corrupt move record: {text}")
            color = BLACK if index % 2 == 0 else WHITE
            self._apply(position[0], position[1], color)
        self.undo_available = False

    def _apply(self, row, col, color):
        prev = self.board.get(row, col)
        self.board.place_piece(row, col, color)
        self.history.append({"row": row, "col": col, "color": color, "prev": prev})
        self.current_color = WHITE if color == BLACK else BLACK
        self.undo_available = True

    def _is_valid_move(self, row, col):
        """A normal move must be in bounds and on an empty cell (no duplicate moves)."""
        return self.board.in_bounds(row, col) and self.board.get(row, col) is None

    def _is_valid_replace(self, row, col):
        """Explicit replacement: in bounds, and not already the current player's own piece."""
        return self.board.in_bounds(row, col) and self.board.get(row, col) != self.current_color

    def _check_win(self, row, col):
        color = self.board.get(row, col)
        if color is None:
            return False
        return any(self.board.line_length(row, col, dr, dc, color) >= 5 for dr, dc in DIRECTIONS)

    def _four_threats(self, row, col):
        """Completion points of any four-in-a-row formed by the piece at (row, col)."""
        color = self.board.get(row, col)
        points = []
        for dr, dc in DIRECTIONS:
            if self.board.line_length(row, col, dr, dc, color) == 4:
                points.extend(self.board.open_completion_points(row, col, dr, dc, color))
        return points

    def undo_last_move(self):
        if not self.history or not self.undo_available:
            return False
        entry = self.history.pop()
        self.board.place_piece(entry["row"], entry["col"], entry["prev"])
        self.current_color = entry["color"]
        self.recorder.undo_last()
        self.undo_available = False
        return True

    def _finish(self, winner_color):
        self.finished = True
        self.winner_color = winner_color
        winner_id = self.players[winner_color].player_id if winner_color else None
        self.recorder.finish(winner_id)
        return winner_id

    def _opponent(self, color):
        return WHITE if color == BLACK else BLACK

    def _color_name(self, color):
        return "黑方(●)" if color == BLACK else "白方(○)"

    def _render(self):
        style = self.config_manager.get_board_style()
        print(self.board.render(style))
        print(f"黑●: {self.player1.name}    白○: {self.player2.name}")
        print(f"当前回合: {self._color_name(self.current_color)}    已走 {len(self.history)} 步")

    # ----- main loop -----
    def play(self):
        if self.recorder.game_id is None:
            raise RuntimeError("请先调用 start() 再开始对局")
        print("\n五子棋对局开始！坐标格式如 H8（列 A-O，行 1-15）")
        print("可用命令: undo(撤销) / forfeit(认输) / save(保存退出)")
        print("覆盖已有棋子请使用: replace H8（或 r H8）")
        while not self.finished:
            self._render()
            mover = self.current_color
            name = self.players[mover].name
            command = input(
                f"[{name}] 请输入落子坐标，或输入 undo / forfeit / save: "
            ).strip()
            lowered = command.lower()

            if lowered in ("save", "quit", "q", "保存", "退出"):
                self.recorder.suspend()
                print("对局已保存，可在 '继续对局' 中恢复。")
                return "suspended"

            if lowered in ("undo", "u", "撤销"):
                if self.undo_last_move():
                    print("已撤销上一步。")
                else:
                    print("无法撤销：只能撤销最后一步，且必须存在可撤销的落子。")
                continue

            if lowered in ("forfeit", "f", "resign", "认输"):
                self.recorder.log("forfeit", f"{self._color_name(mover)} 认输")
                winner = self._opponent(mover)
                self._finish(winner)
                print(f"{name} 认输，{self.players[winner].name} 获胜！")
                return "finished"

            replace_mode = False
            if lowered.startswith("replace ") or lowered.startswith("r "):
                replace_mode = True
                command = command.split(" ", 1)[1]

            position = self._parse_position(command)
            if position is None:
                print("坐标格式错误，请输入如 A10 的坐标（列 A-O，行 1-15）。")
                continue
            row, col = position
            if replace_mode:
                if not self._is_valid_replace(row, col):
                    print("该位置已是你的棋子，不能覆盖。")
                    continue
            elif not self._is_valid_move(row, col):
                print("该位置已有棋子，不能重复落子（如需覆盖请使用 replace 命令）。")
                continue

            self._apply(row, col, mover)
            self.recorder.append(format_gomoku_position(row, col))

            if self._check_win(row, col):
                self._render()
                self._finish(mover)
                print(f"恭喜 {name} 五子连珠获胜！")
                return "finished"

            if self.board.is_full():
                self._finish(None)
                print("棋盘已满，本局平局。")
                return "finished"

            threats = self._four_threats(row, col)
            if threats:
                points = "、".join(format_gomoku_position(r, c) for r, c in threats)
                print(f"⚠ 四连预警：{name} 已形成四连，可在 {points} 形成五连！")
        return "finished"
