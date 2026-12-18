"""Gomoku (five-in-a-row) battle module on a 15x15 board."""
import re

from game.base import BaseGame

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
COORD_PATTERN = re.compile(r"^([A-Za-z])(\d{1,2})$")
LINE_DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
SYMBOLS = {BLACK: "●", WHITE: "○"}
EMPTY_SYMBOL = "+"
HELP_TEXT = (
    "落子: 输入列字母A-O加行号1-15, 如 H8\n"
    "u=悔棋(仅可撤销上一步)  s=保存并返回菜单  q=认输  h=帮助"
)


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)

    # ----- coordinates and validity -----
    def _in_bounds(self, row, col):
        return 0 <= row < self.board.size and 0 <= col < self.board.size

    def _parse_position(self, text):
        """Parses coordinates like 'A10' into 0-based (row, col); None if invalid."""
        if not isinstance(text, str):
            return None
        match = COORD_PATTERN.match(text.strip())
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not self._in_bounds(row, col):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        return self._in_bounds(row, col) and self.board.grid[row][col] is None

    # ----- game logic -----
    def _next_color(self):
        return BLACK if len(self.moves) % 2 == 0 else WHITE

    def _player_for_color(self, color):
        return self.player1 if color == BLACK else self.player2

    def _apply(self, row, col):
        color = self._next_color()
        self.board.place_piece(row, col, color)
        self.moves.append((row, col))

    def _replay(self, move):
        row, col = move
        self._apply(row, col)

    def _undo_last(self, move):
        row, col = move
        self.board.place_piece(row, col, None)

    def _format_move(self, move):
        row, col = move
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _count_line(self, row, col, dr, dc, color):
        """DFS over connected same-colour stones along one line direction."""
        visited = {(row, col)}
        stack = [(row, col)]
        count = 0
        while stack:
            r, c = stack.pop()
            count += 1
            for sign in (1, -1):
                nr, nc = r + sign * dr, c + sign * dc
                if (
                    self._in_bounds(nr, nc)
                    and (nr, nc) not in visited
                    and self.board.grid[nr][nc] == color
                ):
                    visited.add((nr, nc))
                    stack.append((nr, nc))
        return count

    def _check_win(self, row, col):
        color = self.board.grid[row][col]
        if color is None:
            return False
        for dr, dc in LINE_DIRECTIONS:
            if self._count_line(row, col, dr, dc, color) >= 5:
                return True
        return False

    def _threat_warning(self, row, col):
        color = self.board.grid[row][col]
        longest = 0
        for dr, dc in LINE_DIRECTIONS:
            longest = max(longest, self._count_line(row, col, dr, dc, color))
        if longest >= 4:
            return "警告: 已形成四连, 对方必须立即防守!"
        if longest == 3:
            return "提示: 形成三连, 注意后续威胁。"
        return None

    # ----- display -----
    def render_board(self, style=None):
        style = style or self.config.get_board_style()
        sep = SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COLUMN_LETTERS)]
        for r in range(BOARD_SIZE):
            cells = []
            for c in range(BOARD_SIZE):
                cell = self.board.grid[r][c]
                cells.append(EMPTY_SYMBOL if cell is None else SYMBOLS.get(cell, "?"))
            lines.append(f"{r + 1:>2} " + sep.join(cells))
        return "\n".join(lines)

    def _show_status(self):
        color = self._next_color()
        player = self._player_for_color(color)
        print()
        print(self.render_board())
        print(f"第 {len(self.moves) + 1} 手 | 轮到: {player.name} ({SYMBOLS[color]})")

    # ----- main loop -----
    def run(self):
        self.start_session()
        while True:
            self._show_status()
            color = self._next_color()
            player = self._player_for_color(color)
            text = input(
                f"[{player.name} {SYMBOLS[color]}] 落子 / u悔棋 / s保存退出 / q认输 / h帮助: "
            ).strip()
            command = text.lower()

            if command == "s":
                self.save_state()
                print("对局已保存, 可通过“继续对局”恢复。")
                return "suspended"
            if command == "u":
                if self.undo():
                    print("已悔棋 (仅可撤销上一步)。")
                else:
                    print("当前无法悔棋: 只能撤销上一步操作。")
                continue
            if command == "q":
                confirm = input("确认认输? (y/n): ").strip().lower()
                if confirm != "y":
                    continue
                opponent = self.opponent_of(player)
                self.forfeit(player)
                print(f"{player.name} 认输, {opponent.name} 获胜。")
                return "finished"
            if command == "h":
                print(HELP_TEXT)
                continue

            position = self._parse_position(text)
            if position is None:
                print("坐标无效: 请输入 A1 至 O15 之间的坐标, 例如 H8。")
                continue
            row, col = position
            if not self._is_valid_move(row, col):
                print("该位置已有棋子或不可落子, 请重新选择。")
                continue

            self._apply(row, col)
            self.can_undo = True
            self._after_move()

            if self._check_win(row, col):
                self.finish(player)
                print(f"恭喜 {player.name} 五连获胜!")
                return "finished"
            if self.board.is_full():
                self.finish(None)
                print("棋盘已满, 对局平局。")
                return "finished"
            warning = self._threat_warning(row, col)
            if warning:
                print(warning)
