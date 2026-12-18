"""Gomoku (five in a row) battle module."""

import re

from game.base import BaseGame

BOARD_SIZE = 15
WIN_LENGTH = 5
BLACK = "B"
WHITE = "W"
SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "   "}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
_POSITION_RE = re.compile(r"\s*([A-Oa-o])\s*(\d{1,2})\s*")


class GomokuBoard:
    """15x15 board. grid[row][col] holds 'B', 'W' or None."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, SEPARATORS["standard"])
        lines = ["    " + sep.join(COLUMN_LETTERS[:self.size])]
        for r in range(self.size):
            cells = sep.join(SYMBOLS[self.grid[r][c]] for c in range(self.size))
            lines.append(f"{r + 1:>3} {cells}")
            if style == "expanded" and r < self.size - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self.can_undo = False

    # ------------------------------------------------------------------ #
    # Coordinates and validity
    # ------------------------------------------------------------------ #
    def _parse_position(self, text):
        """Parse 'A10'-style text into 0-based (row, col), or None if invalid."""
        if not isinstance(text, str):
            return None
        match = _POSITION_RE.fullmatch(text)
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return (row, col)

    @staticmethod
    def _format_position(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _is_valid_move(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) is None

    def _current_code(self):
        return BLACK if self.current_index == 0 else WHITE

    # ------------------------------------------------------------------ #
    # Win detection (DFS along lines)
    # ------------------------------------------------------------------ #
    def _dfs_line_cells(self, row, col, dr, dc, piece):
        """DFS over same-colour stones connected to (row, col) along one direction."""
        visited = {(row, col)}
        stack = [(row, col)]
        while stack:
            r, c = stack.pop()
            for sign in (1, -1):
                nr, nc = r + sign * dr, c + sign * dc
                if (nr, nc) in visited or not self.board.in_bounds(nr, nc):
                    continue
                if self.board.get_piece(nr, nc) != piece:
                    continue
                visited.add((nr, nc))
                stack.append((nr, nc))
        return visited

    def _open_ends(self, row, col, dr, dc, cells):
        """Count empty cells at both ends of the run containing (row, col)."""
        open_count = 0
        for sign in (1, -1):
            r, c = row, col
            while (r + sign * dr, c + sign * dc) in cells:
                r += sign * dr
                c += sign * dc
            nr, nc = r + sign * dr, c + sign * dc
            if self.board.in_bounds(nr, nc) and self.board.get_piece(nr, nc) is None:
                open_count += 1
        return open_count

    def _check_win(self, row, col):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            if len(self._dfs_line_cells(row, col, dr, dc, piece)) >= WIN_LENGTH:
                return True
        return False

    def _line_threat(self, row, col):
        """Pre-check threatening lines created by the stone at (row, col)."""
        piece = self.board.get_piece(row, col)
        if piece is None:
            return None
        level = None
        for dr, dc in DIRECTIONS:
            cells = self._dfs_line_cells(row, col, dr, dc, piece)
            length = len(cells)
            if length >= WIN_LENGTH:
                return "五连"
            if length == WIN_LENGTH - 1:
                opens = self._open_ends(row, col, dr, dc, cells)
                if opens == 2:
                    return "活四"
                if opens == 1:
                    level = "冲四"
            elif length == WIN_LENGTH - 2 and level is None:
                if self._open_ends(row, col, dr, dc, cells) == 2:
                    level = "活三"
        return level

    # ------------------------------------------------------------------ #
    # Move execution (used by play and by data recovery)
    # ------------------------------------------------------------------ #
    def _execute(self, token):
        pos = self._parse_position(token)
        if pos is None:
            return False
        row, col = pos
        if not self._is_valid_move(row, col):
            return False
        self.board.place_piece(row, col, self._current_code())
        self._next_turn()
        return True

    def _unexecute(self, token):
        pos = self._parse_position(token)
        if pos is None:
            return
        self.board.place_piece(pos[0], pos[1], None)
        self._next_turn()

    # ------------------------------------------------------------------ #
    # Interactive loop
    # ------------------------------------------------------------------ #
    def _handle_undo(self, output_func):
        if not self.can_undo or not self.move_tokens:
            output_func("只能悔棋一步，且当前没有可撤销的棋步。")
            return
        token = self._pop_move()
        self._unexecute(token)
        self.can_undo = False
        self._log("undo", token)
        output_func(f"已撤销上一步 {token}。")

    def run(self, input_func=input, output_func=print, game_id=None):
        """Run the battle loop. Returns 'finished' or 'suspended'."""
        self._begin(game_id)
        self.can_undo = False
        style = self.config.get_board_style()
        output_func("五子棋对局开始！黑子(●)先手，输入坐标如 H8 落子。")
        while not self.finished:
            output_func(self.board.render(style))
            code = self._current_code()
            symbol = SYMBOLS[code]
            output_func(f"当前回合：{self.current_player.name}（执{symbol}）已走 {len(self.move_tokens)} 步")
            text = input_func("请输入落子坐标(如 H8)，或 undo(悔棋) / forfeit(认输) / quit(退出): ").strip()
            cmd = text.lower()

            if cmd in ("quit", "exit", "q", "退出"):
                self.suspend()
                output_func("对局已暂存，可通过“继续对局”恢复。")
                return "suspended"
            if cmd in ("undo", "悔棋"):
                self._handle_undo(output_func)
                continue
            if cmd in ("forfeit", "resign", "认输"):
                loser = self.current_player.name
                self._finish(self.current_index ^ 1, f"{loser}认输")
                output_func(f"{loser}认输，{self.winner.name}获胜。")
                break

            pos = self._parse_position(text)
            if pos is None:
                output_func("坐标格式错误，请输入 A1~O15 范围内的坐标（如 H8）。")
                continue
            row, col = pos
            if not self.board.in_bounds(row, col):
                output_func("坐标超出棋盘范围。")
                continue
            if not self._is_valid_move(row, col):
                output_func("该位置已有棋子，请重新选择。")
                continue

            mover = self.current_index
            token = self._format_position(row, col)
            self._execute(token)
            self._record_move(token)
            self.can_undo = True
            self._log("move", token)

            if self._check_win(row, col):
                output_func(self.board.render(style))
                self._finish(mover, "五连获胜")
                output_func(f"恭喜 {self.winner.name} 获胜！")
                break
            if self.board.is_full():
                self._finish(None, "棋盘已满，平局")
                output_func("棋盘已满，对局平局。")
                break
            threat = self._line_threat(row, col)
            if threat:
                output_func(f"提示：{self.players[mover].name} 形成{threat}。")

        return "finished" if self.finished else "suspended"
