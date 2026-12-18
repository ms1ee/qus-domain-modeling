"""Gomoku (five-in-a-row) battle module on a 15x15 board."""

import re

from game.base import BattleSession

SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
POSITION_PATTERN = re.compile(r"\s*([A-Oa-o])\s*(\d{1,2})\s*")
PAD = {"compact": 1, "standard": 2, "expanded": 4}


class GomokuBoard:
    """15x15 grid; cells hold None, BLACK or WHITE."""

    SIZE = SIZE

    def __init__(self):
        self.grid = [[None] * self.SIZE for _ in range(self.SIZE)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)


class GomokuGame(BattleSession):
    """A Gomoku battle between two players. Player1 plays black."""

    GAME_TYPE = "gomoku"
    SIZE = SIZE

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()

    # ---------------------------------------------------------- coordinates
    def _side_for_turn(self):
        return BLACK if self._red_or_first_turn() else WHITE

    def _in_bounds(self, row, col):
        return 0 <= row < self.SIZE and 0 <= col < self.SIZE

    def _parse_position(self, text):
        """Parse 'A10' style input into 0-based (row, col); None when invalid."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.fullmatch(text)
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not self._in_bounds(row, col):
            return None
        return row, col

    def _notation(self, row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _is_valid_move(self, row, col):
        """Bounds check and non-repeated check: the target cell must be empty."""
        if self.finished or not self._in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) is None

    def _can_place(self, row, col):
        """Playable check used by actual play: empty cells, or cells holding the
        opponent's piece (which gets replaced). Own-colour cells are rejected."""
        if self.finished or not self._in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) != self._side_for_turn()

    # ---------------------------------------------------- win determination
    def _dfs_line(self, row, col, dr, dc, piece):
        """Depth-first walk along one direction counting consecutive same-colour stones."""
        nr, nc = row + dr, col + dc
        if not self._in_bounds(nr, nc) or self.board.get_piece(nr, nc) != piece:
            return 0
        return 1 + self._dfs_line(nr, nc, dr, dc, piece)

    def _check_win(self, row, col):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            total = 1 + self._dfs_line(row, col, dr, dc, piece) + self._dfs_line(row, col, -dr, -dc, piece)
            if total >= 5:
                return True
        return False

    def _pre_check(self, row, col):
        """Advance warning when a four-in-a-row with an open extension exists."""
        piece = self.board.get_piece(row, col)
        for dr, dc in DIRECTIONS:
            fwd = self._dfs_line(row, col, dr, dc, piece)
            back = self._dfs_line(row, col, -dr, -dc, piece)
            if 1 + fwd + back == 4:
                ends = [(row + dr * (fwd + 1), col + dc * (fwd + 1)),
                        (row - dr * (back + 1), col - dc * (back + 1))]
                if any(self._in_bounds(r, c) and self.board.get_piece(r, c) is None
                       for r, c in ends):
                    return "预警：已形成四连，下一手可能形成五连！"
        return None

    # ----------------------------------------------------------- actions
    def _place(self, row, col):
        side = self._side_for_turn()
        prev = self.board.get_piece(row, col)
        self.board.place_piece(row, col, side)
        self._undo_info = (row, col, prev)

    def _apply_notation(self, notation):
        pos = self._parse_position(notation)
        if pos is None or not self._can_place(*pos):
            return False
        self._place(*pos)
        return True

    def undo(self):
        """Undo only the last move."""
        if not self.can_undo():
            return False
        row, col, prev = self._undo_info
        self.board.place_piece(row, col, prev)
        self._undo_info = None
        self._drop_last_record()
        self.log("undo", self._notation(row, col))
        return True

    def play_move(self, text):
        """Process a coordinate move; returns (ok, message)."""
        pos = self._parse_position(text)
        if pos is None:
            return False, "坐标格式错误，请输入如 H8 的坐标（列 A-O，行 1-15）。"
        row, col = pos
        if not self._can_place(row, col):
            return False, "该位置不可落子（已是同色棋子）。"
        mover = self.current_player()
        self._place(row, col)
        notation = self._notation(row, col)
        warning = self._pre_check(row, col)
        self._record_move(notation)
        if self._check_win(row, col):
            self.finish(mover, "finished", f"{mover.name} 五连获胜")
        elif self.board.is_full():
            self.finish(None, "finished", "棋盘已满，平局")
        return True, warning or f"{mover.name} 落子 {notation}"

    # ----------------------------------------------------------- display
    def render_board(self):
        pad = PAD.get(self._style(), 2)
        lines = ["   " + "".join(letter.ljust(pad) for letter in COLUMN_LETTERS)]
        for r in range(self.SIZE):
            cells = "".join(SYMBOLS[self.board.get_piece(r, c)].ljust(pad) for c in range(self.SIZE))
            lines.append(f"{r + 1:>2} {cells}".rstrip())
        return "\n".join(lines)

    def _print_board(self):
        print(self.render_board())
        if self.records:
            seq, pid, notation, _ = self.records[-1]
            print(f"上一手: 第{seq}手 {notation}")

    def _help(self):
        print("输入坐标落子（如 H8），命令: u=悔棋(仅上一步)  f=认输  q=暂存退出  h=帮助")

    def run(self):
        """Interactive battle loop."""
        if self.game_id is None:
            self.start_new()
        print(f"对局开始  ●黑(先手): {self.player1.name}   ○白(后手): {self.player2.name}")
        self._help()
        try:
            while not self.finished:
                self._print_board()
                mover = self.current_player()
                symbol = SYMBOLS[self._side_for_turn()]
                text = input(f"[{mover.name}{symbol}] 请落子: ").strip()
                if not self._handle_command(text):
                    return
        except (EOFError, KeyboardInterrupt):
            print("\n检测到中断，对局进度已暂存，可通过“继续对局”恢复。")
            self.suspend()
            return
        self._print_board()
        print(f"对局结束：{self.result_text}")

    def _handle_command(self, text):
        """Returns False when the loop should stop (suspend)."""
        low = text.lower()
        if low == "q":
            self.suspend()
            print("对局已暂存。")
            return False
        if low == "u":
            print("已悔棋。" if self.undo() else "无法悔棋（仅可撤销上一步，且需存在上一手）。")
        elif low == "f":
            mover = self.current_player()
            self.finish(self.other_player(mover), "forfeited", f"{mover.name} 认输")
        elif low == "h":
            self._help()
        else:
            _, message = self.play_move(text)
            print(message)
        return True
