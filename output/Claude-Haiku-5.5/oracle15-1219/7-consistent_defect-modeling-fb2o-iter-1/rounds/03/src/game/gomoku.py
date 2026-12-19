"""Gomoku (five-in-a-row) battle module on a 15x15 board."""
import re

from game.session import BattleSession

BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
SYMBOLS = {BLACK: "●", WHITE: "○", None: "+"}
CELL_WIDTHS = {"compact": 1, "standard": 2, "expanded": 3}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
TOTAL_CELLS = BOARD_SIZE * BOARD_SIZE
UNDO_COMMANDS = ("undo", "悔棋")
FORFEIT_COMMANDS = ("forfeit", "resign", "认输")
HELP_COMMANDS = ("help", "帮助", "?")
PAUSE_COMMANDS = ("exit", "quit", "pause", "暂停")

_PIECE_ALIASES = {
    "B": BLACK, "●": BLACK, "BLACK": BLACK, "X": BLACK,
    "W": WHITE, "○": WHITE, "WHITE": WHITE, "O": WHITE,
}
_POSITION_PATTERN = re.compile(r"([A-O])\s*(\d{1,2})")


class GomokuBoard:
    """15x15 board; grid[row][col] holds 'B', 'W' or None."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        if piece is None:
            value = None
        else:
            key = piece.upper() if isinstance(piece, str) else piece
            if key not in _PIECE_ALIASES:
                raise ValueError(f"unknown gomoku piece: {piece!r}")
            value = _PIECE_ALIASES[key]
        self.grid[row][col] = value

    def get(self, row, col):
        return self.grid[row][col]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def render(self, style="standard"):
        width = CELL_WIDTHS.get(style, 2)
        lines = ["    " + "".join(letter.ljust(width) for letter in COLUMN_LETTERS[:self.size])]
        for r in range(self.size):
            row_text = "".join(SYMBOLS[cell].ljust(width) for cell in self.grid[r])
            lines.append(f"{r + 1:>2}  " + row_text)
        return "\n".join(lines)


class GomokuGame:
    """Interactive Gomoku battle. player1 plays black (first), player2 plays white."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard(BOARD_SIZE)
        self.session = BattleSession("gomoku", player1, player2, db_manager)
        self.current_color = BLACK
        self.last_move = None  # (row, col, previous_piece, color)
        self.finished = False
        self.winner = None

    # ----- helpers -------------------------------------------------------
    def _player_for(self, color):
        return self.player1 if color == BLACK else self.player2

    def _opposite(self, color):
        return WHITE if color == BLACK else BLACK

    def _parse_position(self, text):
        """Parse coordinates like 'A10' into 0-based (row, col); None if invalid."""
        if not isinstance(text, str):
            return None
        match = _POSITION_PATTERN.fullmatch(text.strip().upper())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1))
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        """Boundary check; repeating the same colour on a cell is invalid.

        Placing the opposite colour on an occupied cell replaces that piece.
        """
        if not self.board.in_bounds(row, col):
            return False
        if self.board.get(row, col) == self.current_color:
            return False
        return True

    def _line_length(self, row, col, dr, dc, color):
        """DFS over same-colour cells connected along one line direction."""
        visited = {(row, col)}
        stack = [(row, col)]
        while stack:
            r, c = stack.pop()
            for sign in (1, -1):
                nr, nc = r + sign * dr, c + sign * dc
                if (nr, nc) in visited or not self.board.in_bounds(nr, nc):
                    continue
                if self.board.get(nr, nc) != color:
                    continue
                visited.add((nr, nc))
                stack.append((nr, nc))
        return len(visited)

    def _open_end_count(self, row, col, dr, dc, color):
        open_count = 0
        for sign in (1, -1):
            r, c = row, col
            while (self.board.in_bounds(r + sign * dr, c + sign * dc)
                   and self.board.get(r + sign * dr, c + sign * dc) == color):
                r += sign * dr
                c += sign * dc
            nr, nc = r + sign * dr, c + sign * dc
            if self.board.in_bounds(nr, nc) and self.board.get(nr, nc) is None:
                open_count += 1
        return open_count

    def _check_win(self, row, col):
        color = self.board.get(row, col)
        if color is None:
            return False
        return any(self._line_length(row, col, dr, dc, color) >= 5 for dr, dc in DIRECTIONS)

    def _threat_level(self, row, col):
        """'win', 'four' (four-in-a-row with an open end), 'three' (open three) or 'none'."""
        color = self.board.get(row, col)
        if color is None:
            return "none"
        level = "none"
        for dr, dc in DIRECTIONS:
            length = self._line_length(row, col, dr, dc, color)
            if length >= 5:
                return "win"
            if length == 4 and self._open_end_count(row, col, dr, dc, color) > 0:
                level = "four"
            elif (length == 3 and level == "none"
                  and self._open_end_count(row, col, dr, dc, color) == 2):
                level = "three"
        return level

    # ----- state changes -------------------------------------------------
    def _make_move(self, row, col):
        color = self.current_color
        previous = self.board.get(row, col)
        self.board.place_piece(row, col, color)
        self.last_move = (row, col, previous, color)
        self.session.add_move(COLUMN_LETTERS[col] + str(row + 1))

        if self._check_win(row, col):
            print(f"五连成功！{self._player_for(color).name} 获胜！")
            self._finish(self._player_for(color))
            return
        level = self._threat_level(row, col)
        if level == "four":
            print("警告：出现四连，请注意防守！")
        elif level == "three":
            print("提示：出现活三，注意对方的进攻。")
        if len(self.session.moves) >= TOTAL_CELLS:
            print("棋盘已满，对局和棋。")
            self._finish(None)
            return
        self.current_color = self._opposite(color)

    def undo(self):
        """Undo only the last move. Returns True on success."""
        if self.finished:
            return False
        if self.last_move is None:
            print("没有可以悔的棋（只能悔上一步）。")
            return False
        row, col, previous, color = self.last_move
        self.board.place_piece(row, col, previous)
        self.session.undo_last_move()
        self.session.log_operation("undo", f"{COLUMN_LETTERS[col]}{row + 1}")
        self.current_color = color
        self.last_move = None
        print("已悔棋，请重新落子。")
        return True

    def forfeit(self):
        if self.finished:
            return
        loser = self.current_color
        winner_player = self._player_for(self._opposite(loser))
        self.session.log_operation("forfeit", f"{self._player_for(loser).name} 认输")
        print(f"{self._player_for(loser).name} 认输。")
        self._finish(winner_player)

    def _finish(self, winner_player):
        self.finished = True
        self.winner = winner_player
        self.session.finish(winner_player.player_id if winner_player else None)

    def resume(self, record):
        """Restore an unfinished battle from a database record and replay its moves."""
        tokens = record.get("move_sequence", "").split() if record.get("move_sequence") else []
        self.session.restore(record["game_id"], record["start_time"], tokens)
        self.board = GomokuBoard(BOARD_SIZE)
        color = BLACK
        last = None
        for token in tokens:
            position = self._parse_position(token)
            if position is None:
                raise ValueError(f"无法恢复的走法记录: {token}")
            row, col = position
            previous = self.board.get(row, col)
            self.board.place_piece(row, col, color)
            last = (row, col, previous, color)
            color = self._opposite(color)
        self.current_color = color
        self.last_move = last
        if last is not None and self._check_win(last[0], last[1]):
            self.finished = True
            self.winner = self._player_for(last[3])
        self.session.log_operation("resume", f"恢复对局，已有 {len(tokens)} 步")
        return self

    # ----- interaction ---------------------------------------------------
    def _print_help(self):
        print("命令：坐标如 H8（列 A-O，行 1-15）落子；undo/悔棋 悔上一步；"
              "forfeit/认输 认输；exit/暂停 保存并返回。")

    def _announce_result(self):
        if not self.finished:
            return
        if self.winner is None:
            print("对局结束：和棋。")
        else:
            print(f"对局结束，胜者：{self.winner.name}")

    def run(self):
        if not self.session.is_started:
            self.session.start()
        print("===== 五子棋对局 (Gomoku) =====")
        print(f"黑子 ●: {self.player1.name}    白子 ○: {self.player2.name}")
        style = self.config_manager.display_style
        try:
            while not self.finished:
                print(self.board.render(style))
                color = self.current_color
                player = self._player_for(color)
                raw = input(f"[{player.name}({SYMBOLS[color]})] 请输入落子坐标(如 H8)"
                            f"或命令 (undo/认输/help): ").strip()
                command = raw.lower()
                if command in PAUSE_COMMANDS:
                    print("对局已暂停，进度已保存，可通过「继续对局」恢复。")
                    break
                if command in UNDO_COMMANDS:
                    self.undo()
                    continue
                if command in FORFEIT_COMMANDS:
                    self.forfeit()
                    continue
                if command in HELP_COMMANDS:
                    self._print_help()
                    continue
                position = self._parse_position(raw)
                if position is None:
                    print("输入错误：坐标格式应为 列字母+行号，例如 H8（列 A-O，行 1-15）。")
                    continue
                row, col = position
                if not self._is_valid_move(row, col):
                    print("该位置不可落子（超出边界或已是同色棋子）。")
                    continue
                self._make_move(row, col)
        except (EOFError, KeyboardInterrupt):
            print("\n检测到中断，对局进度已保存，可通过「继续对局」恢复。")
        finally:
            if not self.finished:
                self.session.flush()
        self._announce_result()
        return self.winner
