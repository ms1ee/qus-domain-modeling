"""Gomoku (five-in-a-row) battle engine and console interaction."""
import re

from game.common import BattleBase

SIZE = 15
BLACK_PIECE = "●"
WHITE_PIECE = "○"
EMPTY_CELL = "+"
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
POSITION_PATTERN = re.compile(r"^([A-Oa-o])(\d{1,2})$")


def _in_bounds(row, col, size=SIZE):
    return 0 <= row < size and 0 <= col < size


class GomokuBoard:
    """15x15 board; grid[row][col] holds a piece symbol or None."""

    def __init__(self, size=SIZE):
        self.size = size
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render(self, style="standard"):
        if style == "compact":
            separator = ""
        elif style == "expanded":
            separator = "   "
        else:
            separator = " "
        lines = ["   " + separator.join(COLUMN_LETTERS[:self.size])]
        for r in range(self.size):
            cells = [self.grid[r][c] or EMPTY_CELL for c in range(self.size)]
            line = f"{r + 1:>2} " + separator.join(cells)
            if style == "expanded":
                line += f"  {r + 1}"
            lines.append(line)
        return "\n".join(lines)


class GomokuGame(BattleBase):
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(SIZE)

    def current_symbol(self):
        return BLACK_PIECE if self.turn_index == 0 else WHITE_PIECE

    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into a 0-based (row, col)."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not _in_bounds(row, col):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        """Boundary check plus non-repeat rule.

        Placing on an occupied position is allowed and replaces the piece there.
        The only rejected case is an immediate repeat: the current player's piece
        being placed again on the position of the last move.
        """
        if not _in_bounds(row, col):
            return False
        if self.last_move is not None and (row, col) == (self.last_move["row"], self.last_move["col"]):
            if self.board.grid[row][col] == self.current_symbol():
                return False
        return True

    def _dfs_segment(self, row, col, dr, dc, piece):
        """DFS over connected cells of the same piece along one direction line."""
        grid = self.board.grid
        visited = set()

        def dfs(r, c):
            if not _in_bounds(r, c):
                return
            if (r, c) in visited or grid[r][c] != piece:
                return
            visited.add((r, c))
            dfs(r + dr, c + dc)
            dfs(r - dr, c - dc)

        dfs(row, col)
        return visited

    def _check_win(self, row, col):
        piece = self.board.grid[row][col]
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            if len(self._dfs_segment(row, col, dr, dc, piece)) >= 5:
                return True
        return False

    def _check_four(self, row, col):
        """Advanced warning: an open four (four in a row with a free end)."""
        piece = self.board.grid[row][col]
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            segment = self._dfs_segment(row, col, dr, dc, piece)
            if len(segment) != 4:
                continue
            ordered = sorted(segment, key=lambda p: p[0] * dr + p[1] * dc)
            first, last = ordered[0], ordered[-1]
            before = (first[0] - dr, first[1] - dc)
            after = (last[0] + dr, last[1] + dc)
            for end in (before, after):
                if _in_bounds(*end) and self.board.grid[end[0]][end[1]] is None:
                    return True
        return False

    def play(self, row, col):
        """Place the current player's piece. Returns 'invalid', 'win', 'four' or 'ok'."""
        if not self._is_valid_move(row, col):
            return "invalid"
        turn = self.turn_index
        prev = self.board.grid[row][col]
        piece = self.current_symbol()
        self.board.place_piece(row, col, piece)
        token = f"{COLUMN_LETTERS[col]}{row + 1}"
        self.move_tokens.append(token)
        self.last_move = {"row": row, "col": col, "prev": prev, "token": token, "turn_index": turn}
        self.log_operation("move", f"{self.current_player().name} placed {piece} at {token}")
        self._after_move()
        if self._check_win(row, col):
            self.finish(self.current_player(), "five_in_row")
            return "win"
        self.turn_index = 1 - turn
        if self._check_four(row, col):
            return "four"
        return "ok"

    def restore_from_sequence(self, tokens):
        """Replay a stored move list when resuming an unfinished battle."""
        for token in tokens:
            pos = self._parse_position(token)
            if pos is None or not self._is_valid_move(*pos):
                raise ValueError(f"invalid move in stored record: {token}")
            row, col = pos
            self.board.place_piece(row, col, self.current_symbol())
            self.move_tokens.append(f"{COLUMN_LETTERS[col]}{row + 1}")
            self.turn_index = 1 - self.turn_index
        self.last_move = None

    def _revert_move(self, info):
        self.board.place_piece(info["row"], info["col"], info["prev"])

    def _show(self):
        print()
        print(self.board.render(self.display_style()))
        if self.last_move:
            print(f"Last move: {self.last_move['token']}")
        print(f"Black {BLACK_PIECE}: {self.player1.name}    White {WHITE_PIECE}: {self.player2.name}")

    def run(self):
        """Interactive loop. Returns the winner Player, or None if saved/drawn."""
        print("五子棋对局。输入坐标落子（如 A10）；命令: undo 悔棋 / forfeit 认输 / save 保存并返回")
        while not self.finished:
            self._show()
            raw = input(f"[{self.current_player().name}] {self.current_symbol()} 请输入: ").strip()
            command = raw.lower()
            if command == "undo":
                print("已悔棋。" if self.undo() else "没有可以悔的棋（仅可悔最近一步）。")
                continue
            if command in ("forfeit", "giveup", "resign"):
                self.forfeit()
                print(f"{self.winner.name} 获胜（对方认输）。")
                break
            if command in ("save", "exit", "quit"):
                self.save_progress()
                print("对局已保存，可稍后通过「Continue Battle」继续。")
                return None
            pos = self._parse_position(raw)
            if pos is None:
                print("坐标格式错误：请输入 A-O 加 1-15 之间的数字，例如 A10。")
                continue
            if not self._is_valid_move(*pos):
                print("该位置无法落子（超出棋盘或与上一步重复）。")
                continue
            status = self.play(*pos)
            if status == "invalid":
                print("该位置无法落子（超出棋盘或与上一步重复）。")
            elif status == "win":
                self._show()
                print(f"五连珠！{self.winner.name} 获胜。")
            elif status == "four":
                print("警告：对方形成活四，请注意防守！")
        return self.winner
