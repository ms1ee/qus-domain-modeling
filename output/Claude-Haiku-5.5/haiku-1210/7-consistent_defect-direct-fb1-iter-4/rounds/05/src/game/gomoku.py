"""Gomoku (five-in-a-row) battle module on a 15x15 board."""
import re

from game.base import BaseBattle

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
GLYPH = {None: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
CELL_WIDTH = {"compact": 2, "standard": 3, "expanded": 4}
_POSITION = re.compile(r"^([A-Oa-o])(\d{1,2})$")


class GomokuBoard:
    """15x15 grid. Cells hold 'B', 'W' or None (empty).

    place_piece overwrites any cell, which is how a piece replaces an existing one.
    """

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)


class GomokuGame(BaseBattle):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self._reset_state()

    def _reset_state(self):
        self.board = GomokuBoard()
        self._history = []
        self._undo_available = False

    @staticmethod
    def _parse_position(text):
        """Parse 'A10' style coordinates into a 0-based (row, col), or None."""
        if not isinstance(text, str):
            return None
        match = _POSITION.fullmatch(text.strip())
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return row, col

    @staticmethod
    def _coord(row, col):
        return f"{chr(ord('A') + col)}{row + 1}"

    def _current_piece(self):
        return BLACK if len(self.moves) % 2 == 0 else WHITE

    def _is_valid_move(self, row, col):
        """Valid when the coordinate is on the board and the point is not already occupied."""
        if not self.board.in_bounds(row, col):
            return False
        return self.board.grid[row][col] is None

    def _apply_move(self, row, col):
        piece = self._current_piece()
        self._history.append((row, col, self.board.grid[row][col]))
        self.board.place_piece(row, col, piece)
        self.moves.append(self._coord(row, col))
        self._undo_available = True
        return piece

    def _apply_token(self, token):
        pos = self._parse_position(token)
        if pos is None or not self._is_valid_move(*pos):
            return False
        self._apply_move(*pos)
        return True

    def _dfs_count(self, row, col, dr, dc, color):
        """Depth-first walk counting consecutive same-colour stones in one direction."""
        if not self.board.in_bounds(row, col):
            return 0
        if self.board.grid[row][col] != color:
            return 0
        return 1 + self._dfs_count(row + dr, col + dc, dr, dc, color)

    def _check_win(self, row, col):
        """True when the stone at (row, col) forms five or more in a row."""
        color = self.board.grid[row][col]
        if color is None:
            return False
        for dr, dc in DIRECTIONS:
            total = (1
                     + self._dfs_count(row + dr, col + dc, dr, dc, color)
                     + self._dfs_count(row - dr, col - dc, -dr, -dc, color))
            if total >= 5:
                return True
        return False

    def _line_warnings(self, row, col):
        """Four-in-a-row and open-three advanced warnings after a move."""
        color = self.board.grid[row][col]
        messages = []
        if color is None:
            return messages
        for dr, dc in DIRECTIONS:
            back = self._dfs_count(row - dr, col - dc, -dr, -dc, color)
            fwd = self._dfs_count(row + dr, col + dc, dr, dc, color)
            total = 1 + back + fwd
            if total == 4:
                messages.append("[预警] 出现四连，请注意防守！")
            elif total == 3:
                start = (row - (back + 1) * dr, col - (back + 1) * dc)
                end = (row + (fwd + 1) * dr, col + (fwd + 1) * dc)
                if (self.board.in_bounds(*start) and self.board.in_bounds(*end)
                        and self.board.grid[start[0]][start[1]] is None
                        and self.board.grid[end[0]][end[1]] is None):
                    messages.append("[预警] 出现活三，下一步可能形成四连！")
        return messages

    def _play_move(self, row, col):
        player = self.current_player()
        self._apply_move(row, col)
        coord = self._coord(row, col)
        self._log(f"{player.name} 落子 {coord}")
        if self._check_win(row, col):
            print(f"五连成线！{player.name} 获胜。")
            self._finish(player)
            return
        for message in self._line_warnings(row, col):
            print(message)
        if self.board.is_full():
            print("棋盘已满，对局平局。")
            self._finish(None)
            return
        self._checkpoint()

    def _undo(self):
        if not self.moves:
            print("当前没有可撤销的落子。")
            return
        if not self._undo_available:
            print("只能撤销最后一步落子。")
            return
        row, col, previous = self._history.pop()
        token = self.moves.pop()
        self.board.place_piece(row, col, previous)
        self._undo_available = False
        self._log(f"撤销落子 {token}")
        print(f"已撤销落子 {token}。")

    def _render(self):
        width = CELL_WIDTH.get(self._board_style(), 3)
        lines = ["    " + "".join(chr(ord("A") + c).ljust(width) for c in range(BOARD_SIZE))]
        for r in range(BOARD_SIZE):
            cells = "".join(GLYPH[self.board.grid[r][c]].ljust(width) for c in range(BOARD_SIZE))
            lines.append(f"{r + 1:>3} {cells}")
        print("\n".join(lines))

    @staticmethod
    def _print_help():
        print("命令：直接输入坐标(如 H8) 落子；undo 撤销上一步；forfeit 认输；"
              "quit 暂存并返回菜单；help 查看帮助。")
        print("说明：先手为黑子●，后手为白子○；每个交叉点只能落一子。")

    def _game_loop(self):
        self._print_help()
        while not self.finished:
            self._render()
            player = self.current_player()
            stone = "●" if len(self.moves) % 2 == 0 else "○"
            raw = self._ask(f"{player.name}({stone}) 请输入落子坐标或命令: ")
            cmd = raw.strip().lower()
            if not cmd:
                continue
            if cmd in self.CANCEL_COMMANDS:
                self._log(f"{player.name} 暂存对局")
                print("对局已暂存，可通过【继续对局】恢复。")
                return
            if cmd in self.FORFEIT_COMMANDS:
                self._log(f"{player.name} 认输")
                print(f"{player.name} 认输。")
                self._finish(self.opponent_of(player))
                return
            if cmd == "undo":
                self._undo()
                continue
            if cmd == "help":
                self._print_help()
                continue
            pos = self._parse_position(raw)
            if pos is None:
                print("坐标格式错误，请输入列字母A-O加行号1-15，例如 H8。")
                continue
            row, col = pos
            if not self._is_valid_move(row, col):
                print("非法落子：坐标越界，或该位置已有棋子。")
                continue
            self._play_move(row, col)
