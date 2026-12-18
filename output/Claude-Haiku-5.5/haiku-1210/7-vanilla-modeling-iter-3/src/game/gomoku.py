"""Gomoku (five-in-a-row) board, rules and battle module."""

import re

from game.base import BaseGame

BOARD_SIZE = 15
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
POSITION_PATTERN = re.compile(r"\s*([A-Oa-o])\s*(\d{1,2})\s*")


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.columns

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render_lines(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        labels = COLUMN_LABELS[: self.columns]
        lines = ["   " + sep.join(labels)]
        for r in range(self.rows):
            cells = [SYMBOLS[self.grid[r][c]] for c in range(self.columns)]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
        return lines


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)
        self.colors = {player1.player_id: BLACK, player2.player_id: WHITE}
        self.last_move = None
        self.undo_available = False

    # ------------------------------------------------------ helpers
    @staticmethod
    def color_name(color):
        return "黑" if color == BLACK else "白"

    def _parse_position(self, text):
        m = POSITION_PATTERN.fullmatch(text or "")
        if not m:
            return None
        col = COLUMN_LABELS.index(m.group(1).upper())
        row = int(m.group(2)) - 1
        if not self.board.in_bounds(row, col):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    def _is_empty(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    def _dfs(self, row, col, dr, dc, color, visited):
        """Depth-first walk along one direction counting consecutive stones of `color`."""
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or (nr, nc) in visited:
            return 0
        if self.board.get_piece(nr, nc) != color:
            return 0
        visited.add((nr, nc))
        return 1 + self._dfs(nr, nc, dr, dc, color, visited)

    def _line_info(self, row, col, dr, dc):
        """Returns (line length, whether both ends are open) through (row, col)."""
        color = self.board.get_piece(row, col)
        visited = {(row, col)}
        forward = self._dfs(row, col, dr, dc, color, visited)
        backward = self._dfs(row, col, -dr, -dc, color, visited)
        length = 1 + forward + backward
        end_r, end_c = row + dr * (forward + 1), col + dc * (forward + 1)
        start_r, start_c = row - dr * (backward + 1), col - dc * (backward + 1)
        open_ends = self._is_empty(end_r, end_c) and self._is_empty(start_r, start_c)
        return length, open_ends

    def _check_win(self, row, col):
        if self.board.get_piece(row, col) is None:
            return False
        return any(self._line_info(row, col, dr, dc)[0] >= WIN_LENGTH for dr, dc in DIRECTIONS)

    def _threat_warnings(self, row, col):
        warnings = []
        for dr, dc in DIRECTIONS:
            length, open_ends = self._line_info(row, col, dr, dc)
            if length >= 4:
                if open_ends:
                    warnings.append("警告：活四（两端开放），对手无法同时防守！")
                else:
                    warnings.append("警告：形成四连，对手必须立即防守！")
            elif length == 3 and open_ends:
                warnings.append("提示：形成活三，请注意对手的防守。")
        return list(dict.fromkeys(warnings))

    # --------------------------------------------------- execution
    def handle_move(self, text):
        pos = self._parse_position(text)
        if pos is None:
            print("坐标格式错误，请输入如 A10 的坐标（列 A-O，行 1-15）。")
            return False
        row, col = pos
        if not self._is_valid_move(row, col):
            print("该位置已有棋子，请重新选择。")
            return False
        return self._execute_move(row, col)

    def _execute_notation(self, token):
        pos = self._parse_position(token)
        if pos is None or not self._is_valid_move(*pos):
            return False
        return self._execute_move(pos[0], pos[1], announce=False)

    def _execute_move(self, row, col, announce=True):
        mover = self.current_player
        color = self.colors[mover.player_id]
        self.board.place_piece(row, col, color)
        notation = f"{COLUMN_LABELS[col]}{row + 1}"
        entry = {
            "notation": notation,
            "row": row,
            "col": col,
            "color": color,
            "player_id": mover.player_id,
            "undone": False,
        }
        self.record_move(entry)
        self.last_move = entry
        self.undo_available = True
        if announce:
            print(f"{mover.name}({self.color_name(color)}) 落子 {notation}")
        if self._check_win(row, col):
            if announce:
                print(f"恭喜 {mover.name} 五连获胜！")
            self.finish(mover, "win")
            return True
        if self.total_moves() == BOARD_SIZE * BOARD_SIZE:
            if announce:
                print("棋盘已满，本局平局。")
            self.finish(None, "draw")
            return True
        if announce:
            for msg in self._threat_warnings(row, col):
                print(msg)
        self.current_player = self.opponent_of(mover)
        return True

    def undo(self):
        if self.finished:
            return
        if not self.undo_available or self.last_move is None:
            print("悔棋失败：只能撤销上一步棋，且每次落子后仅可悔棋一次。")
            return
        entry = self.last_move
        self.board.place_piece(entry["row"], entry["col"], None)
        entry["undone"] = True
        if self.colors[self.player1.player_id] == entry["color"]:
            self.current_player = self.player1
        else:
            self.current_player = self.player2
        self.undo_available = False
        self.last_move = None
        self.record_operation("undo", f"撤销第 {self.total_moves() + 1} 手 {entry['notation']}")
        self.flush()
        print("已悔棋。")

    # ---------------------------------------------------- display
    def render(self):
        print()
        for line in self.board.render_lines(self.board_style()):
            print(line)
        last = self.last_move["notation"] if self.last_move else "-"
        print(f"第 {self.total_moves()} 手 | 当前落子: {self.current_player.name}"
              f"({self.color_name(self.colors[self.current_player.player_id])}) | 上一手: {last}")

    def prompt_text(self):
        color = self.color_name(self.colors[self.current_player.player_id])
        return f"{self.current_player.name}({color}) 请落子(如 H8) > "

    def help_text(self):
        return ("命令说明:\n"
                "  坐标落子: 如 H8 (列 A-O, 行 1-15)\n"
                "  undo     悔棋（仅可撤销上一步）\n"
                "  forfeit  认输\n"
                "  exit     保存并返回主菜单")
