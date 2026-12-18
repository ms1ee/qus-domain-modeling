"""Gomoku (five-in-a-row) battle module."""

from game.base import BaseBattle

BOARD_SIZE = 15
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
EMPTY_SYMBOL = "+"
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○"}
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5

_PIECE_ALIASES = {
    "B": BLACK, "W": WHITE,
    "●": BLACK, "○": WHITE,
    "BLACK": BLACK, "WHITE": WHITE,
    1: BLACK, 2: WHITE,
}


def normalize_piece(piece):
    if piece is None:
        return None
    key = piece.upper() if isinstance(piece, str) else piece
    if key in _PIECE_ALIASES:
        return _PIECE_ALIASES[key]
    raise ValueError(f"unknown gomoku piece: {piece!r}")


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.row_count = size
        self.column_count = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place (or replace) a piece; piece None clears the cell. Returns previous piece."""
        if not self.in_bounds(row, col):
            raise ValueError("position outside the board")
        piece = normalize_piece(piece)
        previous = self.grid[row][col]
        self.grid[row][col] = piece
        return previous

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COLUMN_LABELS[:self.size])]
        for r in range(self.size):
            cells = [PIECE_SYMBOLS.get(self.grid[r][c], EMPTY_SYMBOL) for c in range(self.size)]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
        return "\n".join(lines)


class GomokuGame(BaseBattle):
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self.last_warnings = []

    # ------------------------------------------------------------------
    # rules helpers
    # ------------------------------------------------------------------
    def side_label(self, index):
        return "Black" if index == 0 else "White"

    def _piece_for_index(self, index):
        return BLACK if index == 0 else WHITE

    def _coordinate(self, row, col):
        return f"{COLUMN_LABELS[col]}{row + 1}"

    def _parse_position(self, text):
        """Parse 'A10' (column A-O, row 1-15) into 0-based (row, col)."""
        if not text:
            return None
        s = text.strip().upper().replace(" ", "")
        if len(s) < 2 or len(s) > 3:
            return None
        letter, digits = s[0], s[1:]
        if letter not in COLUMN_LABELS or not digits.isdigit():
            return None
        number = int(digits)
        row = number - 1
        col = COLUMN_LABELS.index(letter)
        if not (0 <= row < BOARD_SIZE):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        # A piece may replace an opponent piece, but re-placing one's own colour is a repeat.
        if self.board.get_piece(row, col) == self._piece_for_index(self.current_index()):
            return False
        return True

    def _dfs_run(self, row, col, dr, dc, piece):
        """DFS along one line direction over same-colour stones.

        Returns (length of connected run, number of empty cells touching the run).
        """
        visited = set()
        open_ends = set()
        stack = [(row, col)]
        while stack:
            r, c = stack.pop()
            if (r, c) in visited:
                continue
            visited.add((r, c))
            for sr, sc in ((dr, dc), (-dr, -dc)):
                nr, nc = r + sr, c + sc
                if not self.board.in_bounds(nr, nc):
                    continue
                cell = self.board.get_piece(nr, nc)
                if cell == piece:
                    if (nr, nc) not in visited:
                        stack.append((nr, nc))
                elif cell is None:
                    open_ends.add((nr, nc))
        return len(visited), len(open_ends)

    def _check_win(self, row, col):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            length, _ = self._dfs_run(row, col, dr, dc, piece)
            if length >= WIN_LENGTH:
                return True
        return False

    def _analyze_threats(self, row, col):
        """Four-in-a-row warning and open-three advisory for the piece just placed."""
        piece = self.board.get_piece(row, col)
        messages = []
        if piece is None:
            return messages
        for dr, dc in DIRECTIONS:
            length, open_ends = self._dfs_run(row, col, dr, dc, piece)
            if length == 4 and open_ends > 0:
                messages.append("警告：已形成四连，若不防守下一步可能五连获胜！")
            elif length == 3 and open_ends >= 2:
                messages.append("提示：形成活三（两端开放），注意防守。")
        return list(dict.fromkeys(messages))

    # ------------------------------------------------------------------
    # moves
    # ------------------------------------------------------------------
    def _perform(self, row, col):
        piece = self._piece_for_index(self.current_index())
        previous = self.board.place_piece(row, col, piece)
        return {"row": row, "col": col, "previous": previous}

    def _apply_move_silently(self, coordinate):
        pos = self._parse_position(coordinate)
        if pos is None:
            return None
        row, col = pos
        if not self._is_valid_move(row, col):
            return None
        return self._perform(row, col)

    def _revert_move(self, entry):
        undo = entry["undo"]
        self.board.place_piece(undo["row"], undo["col"], undo["previous"])

    def play_move(self, row, col):
        if self.finished or not self._is_valid_move(row, col):
            return False
        mover_index = self.current_index()
        undo_info = self._perform(row, col)
        self._record_move(self._coordinate(row, col), undo_info)
        self.last_warnings = self._analyze_threats(row, col)
        if self._check_win(row, col):
            self._finish(mover_index, f"{self.player_for_index(mover_index).name} 五连获胜！")
        return True

    # ------------------------------------------------------------------
    # interaction
    # ------------------------------------------------------------------
    def _print_help(self):
        print("命令: 坐标(如 H8) 落子 | u 撤销上一步 | f 认输 | s 保存退出 | h 帮助")
        print("说明: 列 A-O，行 1-15；落子可覆盖对方棋子，但不能重复放置己方棋子。")

    def _print_status(self):
        print()
        print(self.board.render(self.display_style))
        print(f"第 {len(self.history) + 1} 手，轮到 {self.current_player().name}"
              f"（{'●' if self.current_index() == 0 else '○'}）")
        self._print_recent_moves()

    def run(self):
        self.start()
        self._print_help()
        while not self.finished and not self.saved:
            self._print_status()
            text = self._read_input("请输入坐标或命令: ")
            command = text.lower()
            if not command:
                continue
            if command in ("s", "save"):
                self.save_and_exit()
                print("对局已保存，可通过“继续对局”恢复。")
                break
            if command in ("u", "undo"):
                print("已撤销上一步。" if self.undo() else "当前无法撤销。")
                continue
            if command in ("f", "forfeit", "resign"):
                self.forfeit()
                continue
            if command in ("h", "help", "?"):
                self._print_help()
                continue
            pos = self._parse_position(text)
            if pos is None:
                print("坐标格式错误，请输入如 H8 的坐标（列 A-O，行 1-15）。")
                continue
            row, col = pos
            if not self._is_valid_move(row, col):
                print("该位置不可落子（超出棋盘或重复落子）。")
                continue
            self.play_move(row, col)
            for warning in self.last_warnings:
                print(warning)
        if self.finished:
            print(self.result_text)
            return "finished"
        return "saved"
