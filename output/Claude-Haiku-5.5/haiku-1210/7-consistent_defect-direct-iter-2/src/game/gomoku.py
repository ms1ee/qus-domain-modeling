"""Gomoku (five-in-a-row) battle module with DFS-based win and threat detection."""

from game.base import BaseGame, FORFEIT_COMMANDS, HELP_COMMANDS, PAUSE_COMMANDS

BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
PIECE_SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
MAX_DFS_DEPTH = WIN_LENGTH - 1
UNDO_COMMANDS = ("undo", "u", "悔棋")
SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
HELP_TEXT = (
    "坐标格式: 列字母A-O + 行号1-15，例如 H8（同一位置可落子替换对方棋子）\n"
    "指令: undo/悔棋 撤销上一步 | forfeit/认输 | pause/暂停 保存退出 | help/帮助"
)


class GomokuBoard:
    """15x15 board. grid[row][col] holds None, BLACK or WHITE."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get(self, row, col):
        return self.grid[row][col] if self.in_bounds(row, col) else None

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError(f"position out of range: {row}, {col}")
        self.grid[row][col] = piece

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        lines = ["    " + sep.join(COLUMN_LETTERS[:self.size])]
        for r in range(self.size):
            cells = sep.join(PIECE_SYMBOLS[self.grid[r][c]] for c in range(self.size))
            lines.append(f"{r + 1:>3} {cells}")
            if style == "expanded" and r < self.size - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self._last_action = None  # (row, col, previous piece) for single-step undo

    # ------------------------------------------------------------ basics
    def _piece_for_turn(self):
        return BLACK if len(self.moves) % 2 == 0 else WHITE

    @staticmethod
    def _label(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _parse_position(self, text):
        """Parses 'A10' style coordinates. Returns 0-based (row, col) or None."""
        if not isinstance(text, str):
            return None
        t = text.strip().upper()
        if len(t) < 2 or len(t) > 3:
            return None
        letter, number = t[0], t[1:]
        if letter not in COLUMN_LETTERS or not number.isdigit():
            return None
        row = int(number)
        if not 1 <= row <= BOARD_SIZE:
            return None
        return row - 1, COLUMN_LETTERS.index(letter)

    def _is_valid_move(self, row, col):
        """Valid when inside the board and not already holding the mover's own piece.
        Placing on an opponent's piece is allowed and replaces it."""
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get(row, col) != self._piece_for_turn()

    # ------------------------------------------------------- DFS detection
    def _dfs_run(self, row, col, dr, dc, color, depth=0):
        """Depth-first walk counting consecutive same-colour stones in one direction."""
        nr, nc = row + dr, col + dc
        if (depth >= MAX_DFS_DEPTH or not self.board.in_bounds(nr, nc)
                or self.board.get(nr, nc) != color):
            return 0
        return 1 + self._dfs_run(nr, nc, dr, dc, color, depth + 1)

    def _line_length(self, row, col, dr, dc):
        color = self.board.get(row, col)
        if color is None:
            return 0
        return 1 + self._dfs_run(row, col, dr, dc, color) + self._dfs_run(row, col, -dr, -dc, color)

    def _open_ends(self, row, col, dr, dc):
        color = self.board.get(row, col)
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
        if self.board.get(row, col) is None:
            return False
        return any(self._line_length(row, col, dr, dc) >= WIN_LENGTH for dr, dc in DIRECTIONS)

    def _threat_warnings(self, row, col):
        """Four-in-a-row pre-check and open-three advanced warning."""
        warnings = []
        if self.board.get(row, col) is None:
            return warnings
        for dr, dc in DIRECTIONS:
            length = self._line_length(row, col, dr, dc)
            if length >= WIN_LENGTH:
                continue
            ends = self._open_ends(row, col, dr, dc)
            if length == 4:
                if ends == 2:
                    warnings.append("警告：活四（两端开放），下一手必成五连！")
                elif ends == 1:
                    warnings.append("警告：冲四，请立即防守！")
            elif length == 3 and ends == 2:
                warnings.append("提示：活三，注意防守。")
        return warnings

    # ------------------------------------------------------------ actions
    def make_move(self, row, col):
        """Places a piece for the side to move. Returns (ok, message)."""
        if self.finished:
            return False, "对战已结束。"
        if not self._is_valid_move(row, col):
            return False, "落子无效：坐标越界或该位置已是你的棋子。"
        self.ensure_record()
        mover = self.current_player()
        piece = self._piece_for_turn()
        previous = self.board.get(row, col)
        self.board.place_piece(row, col, piece)
        self._record_move(f"{row},{col}")
        self._last_action = (row, col, previous)
        label = self._label(row, col)
        self._log(f"{mover.name} 落子 {label}" + (" (替换对方棋子)" if previous else ""))
        message = f"{mover.name} 落子 {label}。"
        warnings = self._threat_warnings(row, col)
        if warnings:
            message += "\n" + "\n".join(warnings)
        if self._check_win(row, col):
            self.finish(mover)
            message += f"\n{mover.name} 连成五子获胜！"
        return True, message

    def undo(self):
        """Undoes only the last move."""
        if self.finished or self._last_action is None or not self.moves:
            return False, "没有可以撤销的操作（仅支持撤销上一步）。"
        row, col, previous = self._last_action
        self.board.place_piece(row, col, previous)
        self.moves.pop()
        self._last_action = None
        self.flush_progress()
        self._log(f"撤销上一步 {self._label(row, col)}")
        return True, "已撤销上一步。"

    def forfeit(self, player):
        if self.finished:
            return False
        self._log(f"{player.name} 认输")
        self.finish(self.opponent_of(player))
        return True

    def replay(self, tokens):
        for token in tokens:
            row, col = (int(x) for x in token.split(","))
            self.board.place_piece(row, col, self._piece_for_turn())
            self.moves.append(token)
        self._last_action = None

    # ------------------------------------------------------------ interaction
    def _status_text(self):
        mover = self.current_player()
        symbol = "●" if self._piece_for_turn() == BLACK else "○"
        return f"第 {len(self.moves) + 1} 手 | 轮到 {mover.name} ({symbol}) | 已走 {len(self.moves)} 手"

    def handle_input(self, raw):
        """Handles one line of user input. Returns False when the battle should pause."""
        cmd = raw.strip().lower()
        if not cmd:
            return True
        if cmd in PAUSE_COMMANDS:
            return False
        if cmd in UNDO_COMMANDS:
            _, msg = self.undo()
            print(msg)
            return True
        if cmd in FORFEIT_COMMANDS:
            self.forfeit(self.current_player())
            return True
        if cmd in HELP_COMMANDS:
            print(HELP_TEXT)
            return True
        pos = self._parse_position(raw)
        if pos is None:
            print("坐标格式错误，请输入列字母+行号，例如 H8。")
            return True
        _, msg = self.make_move(*pos)
        print(msg)
        return True

    def run(self):
        """Interactive loop. Returns True if the battle finished, False if paused."""
        self.ensure_record()
        print("对战开始！" + HELP_TEXT)
        try:
            while not self.finished:
                print(self.board.render(self.board_style))
                print(self._status_text())
                raw = input("> ")
                if not self.handle_input(raw):
                    self.suspend()
                    return False
        except (EOFError, KeyboardInterrupt):
            print()
            self.suspend()
            return False
        self._announce_result()
        return True
