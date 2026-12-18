"""Gomoku (five-in-a-row) battle module."""

import re
import time

EMPTY = 0
BLACK = 1
WHITE = 2
BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
PIECE_SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
CELL_SPACING = {"compact": 1, "standard": 2, "expanded": 3}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
CACHE_INTERVAL = 5
_POSITION_PATTERN = re.compile(r"^([A-Oa-o])(\d{1,2})$")


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError(f"position out of board: ({row}, {col})")
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell != EMPTY for row in self.grid for cell in row)

    def render(self, style="standard"):
        spacing = CELL_SPACING.get(style, CELL_SPACING["standard"])
        header = "   " + "".join(letter.ljust(spacing) for letter in COLUMN_LETTERS)
        lines = [header.rstrip()]
        for r in range(self.size):
            cells = "".join(PIECE_SYMBOLS[v].ljust(spacing) for v in self.grid[r])
            lines.append(f"{r + 1:>2} {cells.rstrip()}")
        return "\n".join(lines)


class GomokuGame:
    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1          # black, moves first
        self.player2 = player2          # white
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard()
        self.game_id = None
        self.start_time = None
        self.moves = []                 # move texts such as "H8"
        self.current_color = BLACK
        self.last_move = None           # (row, col, color) of the only undoable move
        self.operation_log = []
        self.winner = None
        self.finished = False

    # ---------------- basic helpers ----------------
    def _player_for_color(self, color):
        return self.player1 if color == BLACK else self.player2

    @staticmethod
    def _opposite(color):
        return WHITE if color == BLACK else BLACK

    @staticmethod
    def _color_name(color):
        return "黑●" if color == BLACK else "白○"

    @staticmethod
    def _format_position(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into a 0-based (row, col), or None."""
        if not isinstance(text, str):
            return None
        match = _POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not 0 <= row < BOARD_SIZE:
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) == EMPTY

    def _walk(self, row, col, dr, dc, piece):
        """DFS along one direction. Returns (steps, last_row, last_col)."""
        nr, nc = row + dr, col + dc
        if self.board.in_bounds(nr, nc) and self.board.get_piece(nr, nc) == piece:
            steps, lr, lc = self._walk(nr, nc, dr, dc, piece)
            return steps + 1, lr, lc
        return 0, row, col

    def _line_status(self, row, col, dr, dc, piece):
        """Return (line_length, number_of_open_ends) through (row, col) in direction (dr, dc)."""
        fwd_steps, fr, fc = self._walk(row, col, dr, dc, piece)
        bwd_steps, br, bc = self._walk(row, col, -dr, -dc, piece)
        length = 1 + fwd_steps + bwd_steps
        open_ends = 0
        for er, ec in ((fr + dr, fc + dc), (br - dr, bc - dc)):
            if self.board.in_bounds(er, ec) and self.board.get_piece(er, ec) == EMPTY:
                open_ends += 1
        return length, open_ends

    def _check_win(self, row, col):
        piece = self.board.get_piece(row, col)
        if piece == EMPTY:
            return False
        for dr, dc in DIRECTIONS:
            length, _ = self._line_status(row, col, dr, dc, piece)
            if length >= WIN_LENGTH:
                return True
        return False

    def _pre_check(self, row, col):
        """Return warnings for four-in-a-row threats and open threes after a move."""
        warnings = []
        piece = self.board.get_piece(row, col)
        if piece == EMPTY:
            return warnings
        name = "黑方" if piece == BLACK else "白方"
        pos = self._format_position(row, col)
        for dr, dc in DIRECTIONS:
            length, open_ends = self._line_status(row, col, dr, dc, piece)
            if length == 4 and open_ends >= 1:
                warnings.append(f"【警告】{name}在 {pos} 形成四连，对方必须立即防守！")
            elif length == 3 and open_ends == 2:
                warnings.append(f"【提示】{name}在 {pos} 形成活三，注意后续威胁。")
        return warnings

    # ---------------- move management ----------------
    def _apply_move(self, row, col, color=None):
        color = self.current_color if color is None else color
        self.board.place_piece(row, col, color)
        self.moves.append(self._format_position(row, col))
        self.last_move = (row, col, color)

    def undo_last_move(self):
        """Undo only the most recent move. Returns True on success."""
        if self.finished or self.last_move is None or not self.moves:
            return False
        row, col, color = self.last_move
        self.board.place_piece(row, col, EMPTY)
        self.moves.pop()
        self.current_color = color
        self.last_move = None
        self._log("undo", self._format_position(row, col))
        return True

    def restore_moves(self, moves):
        """Replay saved moves (used when continuing an unfinished battle)."""
        for text in moves:
            pos = self._parse_position(text)
            if pos is None or not self._is_valid_move(*pos):
                return False
            self._apply_move(*pos)
            self.current_color = self._opposite(self.current_color)
        return True

    def _log(self, action, detail=""):
        self.operation_log.append(f"{time.strftime('%H:%M:%S')} {action} {detail}".rstrip())
        if self.game_id is not None:
            self.db.add_log(self.game_id, action, detail)

    def _save_progress(self):
        if self.game_id is not None and not self.finished:
            self.db.save_moves(self.game_id, self.moves)

    def _finish_game(self, winner):
        self.finished = True
        self.winner = winner
        if self.game_id is not None:
            self.db.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                time.time(),
                len(self.moves),
                " ".join(self.moves),
            )
        self._log("finish", winner.name if winner is not None else "draw")

    # ---------------- interactive loop ----------------
    def run(self):
        """Run the interactive battle. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start_time = time.time()
            self.game_id = self.db.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, self.start_time
            )
            self._log("start", f"{self.player1.name} vs {self.player2.name}")
        style = self.config.get_display_style()
        print("\n五子棋对局开始（黑方先行）。")
        self._print_help()
        while not self.finished:
            print(self.board.render(style))
            player = self._player_for_color(self.current_color)
            print(f"当前回合: {player.name} ({self._color_name(self.current_color)})")
            try:
                raw = input("请输入坐标(如 H8)，或 u悔棋 / q认输 / s保存退出 / h帮助: ")
            except EOFError:
                raw = "s"
            cmd = raw.strip().lower()

            if cmd == "s":
                self._save_progress()
                self._log("suspend", "")
                print("对局已保存，可在主菜单选择“继续对局”恢复。")
                return "suspended"
            if cmd == "u":
                if self.undo_last_move():
                    print("已悔棋（仅可撤销上一步）。")
                else:
                    print("当前无法悔棋：只能撤销上一步，且只能撤销一次。")
                continue
            if cmd == "q":
                opponent = self._player_for_color(self._opposite(self.current_color))
                self._finish_game(opponent)
                print(f"{player.name} 认输，{opponent.name} 获胜！")
                break
            if cmd == "h":
                self._print_help()
                continue

            pos = self._parse_position(raw)
            if pos is None:
                print("坐标格式错误，请使用如 H8 的格式（列 A-O，行 1-15）。")
                continue
            row, col = pos
            if not self._is_valid_move(row, col):
                print("该位置超出棋盘或已有棋子，请重新选择。")
                continue

            color = self.current_color
            self._apply_move(row, col, color)
            self._log("move", self._format_position(row, col))
            if self._check_win(row, col):
                self._finish_game(self._player_for_color(color))
                print(f"五连！{player.name} 获胜！")
                break
            if self.board.is_full():
                self._finish_game(None)
                print("棋盘已满，本局平局。")
                break
            for message in self._pre_check(row, col):
                print(message)
            if len(self.moves) % CACHE_INTERVAL == 0:
                self._save_progress()
            self.current_color = self._opposite(color)

        if self.finished:
            self._save_progress()
        return "finished" if self.finished else "suspended"

    def _print_help(self):
        print("命令: 坐标(如 H8) 落子 | u 悔棋(仅上一步) | q 认输 | s 保存退出 | h 帮助")
