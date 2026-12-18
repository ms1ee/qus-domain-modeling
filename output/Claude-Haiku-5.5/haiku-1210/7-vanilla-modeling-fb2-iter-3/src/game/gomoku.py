"""Gomoku (five-in-a-row) battle module on a 15x15 board."""

import re

from game.base import BaseBattle

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
EMPTY_SYMBOL = "+"
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○"}
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
DIRECTION_NAMES = {(0, 1): "横向", (1, 0): "纵向", (1, 1): "主对角线", (1, -1): "副对角线"}
WIN_LENGTH = 5
FOUR_LENGTH = 4
THREE_LENGTH = 3
POSITION_PATTERN = re.compile(r"^([A-Oa-o])(\d{1,2})$")
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}


class GomokuBoard:
    """15x15 board. grid[row][col] holds 'B', 'W' or None (empty). Row 0 is the top row (label 1)."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece; piece None clears the cell."""
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        lines = ["    " + sep.join(COLUMN_LABELS[: self.size])]
        for r in range(self.size):
            cells = []
            for c in range(self.size):
                piece = self.grid[r][c]
                cells.append(EMPTY_SYMBOL if piece is None else PIECE_SYMBOLS[piece])
            lines.append(f"{r + 1:>3} " + sep.join(cells))
            if style == "expanded":
                lines.append("")
        return "\n".join(lines)


class GomokuGame(BaseBattle):
    """Gomoku battle. Black (B) is player1 and moves first; White (W) is player2."""

    GAME_TYPE = "gomoku"
    TITLE = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)

    # ------------------------------------------------------ coordinates
    @staticmethod
    def _coord(row, col):
        return f"{COLUMN_LABELS[col]}{row + 1}"

    def _parse_position(self, text):
        """Parse 'A10' style text into 0-based (row, col). Returns None if invalid."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = COLUMN_LABELS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    def _piece_for_next_move(self):
        return BLACK if len(self.history) % 2 == 0 else WHITE

    # ------------------------------------------------------- win checks
    def _dfs_count(self, row, col, dr, dc, piece, limit):
        """Depth-first walk along one direction counting contiguous same-colour stones."""
        if limit <= 0:
            return 0
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.get_piece(nr, nc) != piece:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, piece, limit - 1)

    def _dfs_open_end(self, row, col, dr, dc, piece):
        """Depth-first walk to the end of a run; True if the cell beyond it is empty."""
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc):
            return False
        cell = self.board.get_piece(nr, nc)
        if cell is None:
            return True
        if cell == piece:
            return self._dfs_open_end(nr, nc, dr, dc, piece)
        return False

    def _check_win(self, row, col):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            total = (
                1
                + self._dfs_count(row, col, dr, dc, piece, WIN_LENGTH - 1)
                + self._dfs_count(row, col, -dr, -dc, piece, WIN_LENGTH - 1)
            )
            if total >= WIN_LENGTH:
                return True
        return False

    def _detect_threats(self, row, col):
        """Pre-check after a move: report four-in-a-row and open-three (advance) warnings."""
        piece = self.board.get_piece(row, col)
        warnings = []
        if piece is None:
            return warnings
        name = PIECE_SYMBOLS[piece]
        for dr, dc in DIRECTIONS:
            count = (
                1
                + self._dfs_count(row, col, dr, dc, piece, BOARD_SIZE)
                + self._dfs_count(row, col, -dr, -dc, piece, BOARD_SIZE)
            )
            open_ends = int(self._dfs_open_end(row, col, dr, dc, piece)) + int(
                self._dfs_open_end(row, col, -dr, -dc, piece)
            )
            direction = DIRECTION_NAMES[(dr, dc)]
            if count >= FOUR_LENGTH:
                if count == FOUR_LENGTH and open_ends == 2:
                    warnings.append(f"【警告】{name} 形成{direction}活四，下一手将形成五连！")
                elif count == FOUR_LENGTH:
                    warnings.append(f"【提示】{name} 形成{direction}冲四，对方必须立即应对。")
            elif count == THREE_LENGTH and open_ends == 2:
                warnings.append(f"【提示】{name} 形成{direction}活三，注意防守。")
        return warnings

    # ----------------------------------------------------------- moves
    def _place(self, row, col):
        piece = self._piece_for_next_move()
        self.board.place_piece(row, col, piece)
        self.history.append((row, col, piece))

    def _revert(self, record):
        row, col, _ = record
        self.board.place_piece(row, col, None)

    def token_of(self, record):
        return self._coord(record[0], record[1])

    def _replay_token(self, token):
        position = self._parse_position(token)
        if position is None or not self._is_valid_move(*position):
            raise ValueError(f"对局记录损坏，无法恢复走法: {token}")
        self._place(*position)

    # ------------------------------------------------------- display
    def _show_status(self):
        print()
        print(self.board.render(self.display_style()))
        player = self.current_player()
        color = PIECE_SYMBOLS[self._piece_for_next_move()]
        last = "无" if not self.history else self.token_of(self.history[-1])
        print(f"第 {len(self.history) + 1} 手 | 轮到: {player.name} ({color}) | 上一手: {last}")

    def _print_help(self):
        print("输入坐标落子（列字母 A-O + 行号 1-15，例如 H8）。")
        print("命令: undo=悔棋(仅一步)  giveup=认输  save=暂存退出  help=帮助")

    def _prompt(self):
        player = self.current_player()
        return f"[{player.name}] 请输入落子坐标 (如 H8) 或命令: "

    def _play(self):
        while True:
            self._show_status()
            text = input(self._prompt()).strip()
            command = text.lower()
            if command in ("save", "quit", "暂存", "暂存退出"):
                return self._suspend()
            if command in ("undo", "悔棋"):
                self._undo()
                continue
            if command in ("giveup", "forfeit", "认输"):
                loser = self.current_player()
                self._log("FORFEIT", f"{loser.name} 认输")
                print(f"{loser.name} 认输，{self.opponent_of(loser).name} 获胜。")
                return self._finish(self.opponent_of(loser), "forfeit")
            if command in ("help", "帮助", "?"):
                self._print_help()
                continue
            position = self._parse_position(text)
            if position is None:
                print("坐标格式错误，请使用“列字母+行号”，例如 H8（列 A-O，行 1-15）。")
                continue
            row, col = position
            if not self._is_valid_move(row, col):
                print("该位置已有棋子或超出棋盘，请重新输入。")
                continue
            mover = self.current_player()
            self._place(row, col)
            self._log("MOVE", f"{mover.name} 落子 {self._coord(row, col)}")
            self._note_move()
            if self._check_win(row, col):
                print(f"五连！{mover.name} 获胜！")
                return self._finish(mover, "win")
            if len(self.history) >= BOARD_SIZE * BOARD_SIZE:
                print("棋盘已满，本局和棋。")
                return self._finish(None, "draw")
            self.undo_available = True
            for warning in self._detect_threats(row, col):
                print(warning)
