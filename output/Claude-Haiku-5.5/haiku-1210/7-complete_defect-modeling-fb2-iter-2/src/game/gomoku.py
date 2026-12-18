"""Gomoku (five-in-a-row) battle module."""

import re

from game.base import BattleBase

BOARD_SIZE = 15
WIN_LENGTH = 5
BLACK = "B"
WHITE = "W"
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○", None: "+"}
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
POSITION_PATTERN = re.compile(r"^([A-Oa-o])(\d{1,2})$")
CELL_SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        sep = CELL_SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COLUMN_LETTERS[:self.size])]
        for r in range(self.size):
            cells = [PIECE_SYMBOLS.get(self.grid[r][c], "+") for c in range(self.size)]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
        return "\n".join(lines)


class GomokuGame(BattleBase):
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)
        self.last_move = None
        self.can_undo = False

    # ----- basic state -------------------------------------------------------
    @property
    def current_color(self):
        return BLACK if len(self.moves) % 2 == 0 else WHITE

    @staticmethod
    def _notation(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _parse_position(self, text):
        """Parse coordinates like 'A10' into 0-based (row, col); None if invalid."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE:
            return (row, col)
        return None

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    # ----- victory and threat detection (DFS) --------------------------------
    def _dfs_count(self, row, col, dr, dc, color):
        """Depth-first walk from (row, col) along (dr, dc) counting consecutive stones
        of `color`, excluding the start cell."""
        r, c = row + dr, col + dc
        if not self.board.in_bounds(r, c) or self.board.get_piece(r, c) != color:
            return 0
        return 1 + self._dfs_count(r, c, dr, dc, color)

    def _line_info(self, row, col, dr, dc):
        """Return (line length, number of open ends) through (row, col) in one direction."""
        color = self.board.get_piece(row, col)
        forward = self._dfs_count(row, col, dr, dc, color)
        backward = self._dfs_count(row, col, -dr, -dc, color)
        length = 1 + forward + backward
        open_ends = 0
        end_r, end_c = row + dr * (forward + 1), col + dc * (forward + 1)
        if self.board.in_bounds(end_r, end_c) and self.board.get_piece(end_r, end_c) is None:
            open_ends += 1
        end_r, end_c = row - dr * (backward + 1), col - dc * (backward + 1)
        if self.board.in_bounds(end_r, end_c) and self.board.get_piece(end_r, end_c) is None:
            open_ends += 1
        return length, open_ends

    def _check_win(self, row, col):
        if not self.board.in_bounds(row, col) or self.board.get_piece(row, col) is None:
            return False
        return any(self._line_info(row, col, dr, dc)[0] >= WIN_LENGTH
                   for dr, dc in DIRECTIONS)

    def _threat_warning(self, row, col):
        """Advanced warning after a move: four-in-a-row (must block) or open three."""
        if not self.board.in_bounds(row, col) or self.board.get_piece(row, col) is None:
            return None
        open_three = False
        for dr, dc in DIRECTIONS:
            length, open_ends = self._line_info(row, col, dr, dc)
            if length == WIN_LENGTH - 1:
                return "警告：形成冲四（四连），对方必须立即防守！"
            if length == 3 and open_ends == 2:
                open_three = True
        if open_three:
            return "预警：形成活三，请注意防守。"
        return None

    # ----- stone handling ----------------------------------------------------
    def _place_stone(self, row, col):
        color = self.current_color
        self.board.place_piece(row, col, color)
        self.moves.append(self._notation(row, col))
        self.last_move = (row, col, color)

    def _undo_stone(self):
        notation = self.moves.pop()
        row, col = self._parse_position(notation)
        self.board.place_piece(row, col, None)
        self._refresh_last_move()
        return notation

    def _refresh_last_move(self):
        if not self.moves:
            self.last_move = None
            return
        row, col = self._parse_position(self.moves[-1])
        self.last_move = (row, col, self.board.get_piece(row, col))

    def _replay_notation(self, notation):
        pos = self._parse_position(notation)
        if pos is None or not self._is_valid_move(*pos):
            return False
        self._place_stone(*pos)
        return True

    # ----- presentation ------------------------------------------------------
    def _render(self):
        print(f"\n【五子棋】{self.player1.name}(●黑) vs {self.player2.name}(○白)  "
              f"步数: {len(self.moves)}")
        print(self.board.render(self._display_style()))
        if self.last_move is not None:
            row, col, color = self.last_move
            symbol = "●" if color == BLACK else "○"
            print(f"上一步: {self._notation(row, col)} ({symbol})")

    @staticmethod
    def _print_help():
        print("操作说明: 输入坐标(如 H8)落子 | u 悔棋(仅可撤销最近一步) | "
              "f 认输 | s 保存并暂停 | h 帮助")

    # ----- commands ----------------------------------------------------------
    def _handle_undo(self):
        if not self.moves:
            print("当前没有可以悔的棋。")
            return
        if not self.can_undo:
            print("只能撤销最近一步，且撤销后不能连续悔棋。")
            return
        notation = self._undo_stone()
        self.recorder.undo_last()
        self.can_undo = False
        self.log_operation("undo", f"悔棋: {notation}")
        print(f"已撤销上一步 {notation}")

    def _handle_forfeit(self, player):
        winner = self._opponent(player)
        self.log_operation("forfeit", f"{player.name} 认输")
        self._finish(winner, "forfeit")
        print(f"{player.name} 认输，{winner.name} 获胜。")

    def play(self):
        """Run the interactive loop. Returns 'finished' or 'suspended'."""
        if self.finished:
            return "finished"
        if self.game_id is None:
            self.start_new()
        self._print_help()
        try:
            while True:
                if self.board.is_full():
                    self._finish(None, "draw")
                    self._render()
                    print("棋盘已满，本局和棋。")
                    return "finished"
                player = self.current_player
                side = "黑子●" if self.current_color == BLACK else "白子○"
                self._render()
                try:
                    raw = input(f"[{player.name} · {side}] 请落子: ")
                except EOFError:
                    raw = "s"
                command = raw.strip().lower()
                if command in ("s", "q"):
                    self.recorder.flush()
                    print("对局已保存，可通过【继续对局】恢复。")
                    return "suspended"
                if command == "h":
                    self._print_help()
                    continue
                if command == "u":
                    self._handle_undo()
                    continue
                if command == "f":
                    self._handle_forfeit(player)
                    return "finished"
                pos = self._parse_position(raw)
                if pos is None:
                    print("输入格式错误：请使用如 H8 的坐标（字母A-O，数字1-15）。")
                    continue
                row, col = pos
                if not self._is_valid_move(row, col):
                    print("该位置超出棋盘或已有棋子，请重新选择。")
                    continue
                self._place_stone(row, col)
                self.recorder.record_move(self.moves[-1])
                self.can_undo = True
                if self._check_win(row, col):
                    self._finish(player, "five_in_row")
                    self._render()
                    print(f"恭喜 {player.name} 五连获胜！")
                    return "finished"
                warning = self._threat_warning(row, col)
                if warning:
                    print(warning)
        finally:
            if not self.finished and self.recorder is not None:
                self.recorder.flush()
