"""Gomoku (five in a row) battle module."""

import re
import time

BOARD_SIZE = 15
WIN_LENGTH = 5
BLACK = "B"
WHITE = "W"
COL_LETTERS = "ABCDEFGHIJKLMNO"
SPACING = {"compact": " ", "standard": "  ", "expanded": "   "}
SYMBOLS = {BLACK: "●", WHITE: "○", None: "+"}
COLOR_NAMES = {BLACK: "黑方(●)", WHITE: "白方(○)"}
CACHE_INTERVAL = 5
MAX_MOVES = BOARD_SIZE * BOARD_SIZE

_PIECE_ALIASES = {
    "B": BLACK, "BLACK": BLACK, "●": BLACK,
    "W": WHITE, "WHITE": WHITE, "○": WHITE,
}
_POSITION_RE = re.compile(r"([A-O])\s*(\d{1,2})")


def _normalize_piece(piece):
    if piece is None:
        return None
    key = str(piece).upper()
    if key not in _PIECE_ALIASES:
        raise ValueError(f"unknown piece: {piece}")
    return _PIECE_ALIASES[key]


def parse_gomoku_position(text):
    """Parses a coordinate such as 'A10' into 0-based (row, col), or None if invalid."""
    if not isinstance(text, str):
        return None
    match = _POSITION_RE.fullmatch(text.strip().upper())
    if not match:
        return None
    col = COL_LETTERS.index(match.group(1))
    row = int(match.group(2)) - 1
    if not (0 <= row < BOARD_SIZE):
        return None
    return row, col


def format_gomoku_position(row, col):
    return f"{COL_LETTERS[col]}{row + 1}"


class GomokuBoard:
    def __init__(self):
        self.size = BOARD_SIZE
        self.grid = [[None] * BOARD_SIZE for _ in range(BOARD_SIZE)]

    def in_bounds(self, row, col):
        return 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE

    def is_empty(self, row, col):
        return self.in_bounds(row, col) and self.grid[row][col] is None

    def get_piece(self, row, col):
        return self.grid[row][col] if self.in_bounds(row, col) else None

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError("coordinate out of bounds")
        self.grid[row][col] = _normalize_piece(piece)

    def remove_piece(self, row, col):
        if self.in_bounds(row, col):
            self.grid[row][col] = None

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        sep = SPACING.get(style, SPACING["standard"])
        lines = ["   " + sep.join(COL_LETTERS)]
        for r in range(BOARD_SIZE):
            cells = [SYMBOLS[self.grid[r][c]] for c in range(BOARD_SIZE)]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
        return "\n".join(lines)


class GomokuGame:
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard()
        self.moves = []  # list of (row, col, color)
        self.current_color = BLACK
        self.game_id = None
        self.start_time = None
        self.winner = None
        self.finished = False
        self.undo_used = False
        self.operation_log = []

    # ----- players / helpers ----------------------------------------------
    def _player_of(self, color):
        return self.player1 if color == BLACK else self.player2

    @staticmethod
    def _opponent(color):
        return WHITE if color == BLACK else BLACK

    def current_player(self):
        return self._player_of(self.current_color)

    def move_sequence_text(self):
        return " ".join(format_gomoku_position(r, c) for r, c, _ in self.moves)

    def _log(self, message):
        self.operation_log.append(f"{time.strftime('%H:%M:%S')} {message}")

    def _parse_position(self, text):
        return parse_gomoku_position(text)

    def _is_valid_move(self, row, col):
        return self.board.is_empty(row, col)

    # ----- victory determination (DFS) ------------------------------------
    def _dfs_line_length(self, row, col, dr, dc, color):
        """Counts same-colored stones connected to (row, col) along one direction axis (DFS)."""
        visited = {(row, col)}
        stack = [(row + dr, col + dc), (row - dr, col - dc)]
        count = 0
        while stack:
            r, c = stack.pop()
            if (r, c) in visited or not self.board.in_bounds(r, c):
                continue
            visited.add((r, c))
            if self.board.get_piece(r, c) != color:
                continue
            count += 1
            stack.append((r + dr, c + dc))
            stack.append((r - dr, c - dc))
        return count

    def _check_win(self, row, col):
        color = self.board.get_piece(row, col)
        if color is None:
            return False
        for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
            if 1 + self._dfs_line_length(row, col, dr, dc, color) >= WIN_LENGTH:
                return True
        return False

    def _has_threat(self, row, col):
        """Pre-check: True when the stone at (row, col) forms a line of four or more."""
        color = self.board.get_piece(row, col)
        if color is None:
            return False
        for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
            if 1 + self._dfs_line_length(row, col, dr, dc, color) >= WIN_LENGTH - 1:
                return True
        return False

    # ----- move application -----------------------------------------------
    def _apply_move(self, row, col, persist=True):
        color = self.current_color
        self.board.place_piece(row, col, color)
        self.moves.append((row, col, color))
        self.undo_used = False
        self._log(f"第{len(self.moves)}步 {COLOR_NAMES[color]} 落子 {format_gomoku_position(row, col)}")
        if self._check_win(row, col):
            self.winner = self._player_of(color)
            self.finished = True
        elif len(self.moves) >= MAX_MOVES:
            self.winner = None
            self.finished = True
        else:
            self.current_color = self._opponent(color)
        if persist and not self.finished and len(self.moves) % CACHE_INTERVAL == 0:
            self._save_progress()

    def undo(self):
        """Undoes only the last move."""
        if not self.moves:
            print("当前没有可悔的棋。")
            return False
        if self.undo_used:
            print("只能悔棋一步。")
            return False
        row, col, color = self.moves.pop()
        self.board.remove_piece(row, col)
        self.current_color = color
        self.winner = None
        self.finished = False
        self.undo_used = True
        self._log(f"悔棋: 撤销 {COLOR_NAMES[color]} 的 {format_gomoku_position(row, col)}")
        self._save_progress()
        print("已悔棋一步。")
        return True

    def forfeit(self, color=None):
        loser = color or self.current_color
        self.winner = self._player_of(self._opponent(loser))
        self.finished = True
        self._log(f"{COLOR_NAMES[loser]} 认输")

    # ----- persistence ----------------------------------------------------
    def _create_record(self):
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.config.set("last_unfinished_game_id", self.game_id)

    def _save_progress(self):
        if self.game_id is None:
            return
        self.db.update_game_progress(self.game_id, len(self.moves), self.move_sequence_text())

    def _finish_record(self):
        if self.game_id is None:
            return
        winner_id = self.winner.player_id if self.winner else None
        self.db.finish_game(
            self.game_id, winner_id, int(time.time()), len(self.moves), self.move_sequence_text()
        )
        if self.config.get("last_unfinished_game_id") == self.game_id:
            self.config.set("last_unfinished_game_id", None)

    def restore_from_record(self, game_id, start_time, move_tokens):
        """Rebuilds an unfinished battle by replaying its stored moves."""
        self.game_id = game_id
        self.start_time = start_time
        for index, token in enumerate(move_tokens, 1):
            pos = self._parse_position(token)
            if pos is None or not self._is_valid_move(*pos):
                raise ValueError(f"第{index}步 '{token}' 无效，对局记录可能已损坏")
            self._apply_move(pos[0], pos[1], persist=False)
            if self.finished:
                break
        self.config.set("last_unfinished_game_id", self.game_id)

    # ----- interaction ----------------------------------------------------
    def show_board(self):
        print(self.board.render(self.config.get_board_style()))

    @staticmethod
    def _print_help():
        print("命令: 坐标(如 A10) 落子 | UNDO/悔棋 撤销上一步 | GIVEUP/认输 | PAUSE/暂停 保存退出 | HELP/帮助")

    def _handle_input(self, text):
        cmd = text.strip().upper()
        if not cmd:
            return None
        if cmd in ("HELP", "帮助"):
            self._print_help()
        elif cmd in ("UNDO", "悔棋"):
            self.undo()
        elif cmd in ("GIVEUP", "认输"):
            self.forfeit()
        elif cmd in ("PAUSE", "暂停", "EXIT", "退出"):
            return "pause"
        else:
            pos = self._parse_position(cmd)
            if pos is None:
                print("坐标格式错误，请输入列字母加行号，例如 A10。")
                return None
            if not self._is_valid_move(*pos):
                print("该位置不可落子（越界或已有棋子）。")
                return None
            self._apply_move(*pos)
            if not self.finished and self._has_threat(*pos):
                print("提示: 该落子形成威胁线，请注意防守。")
        return None

    def play(self):
        """Runs the interactive battle. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self._create_record()
        self._print_help()
        try:
            while not self.finished:
                self.show_board()
                player = self.current_player()
                print(f"当前回合: {COLOR_NAMES[self.current_color]} {player.name}")
                text = input("请输入落子坐标或命令: ")
                if self._handle_input(text) == "pause":
                    self._save_progress()
                    return "suspended"
        except (KeyboardInterrupt, EOFError):
            self._save_progress()
            return "suspended"
        self._finish_record()
        self.show_board()
        if self.winner is not None:
            print(f"对局结束: {self.winner.name} 获胜！")
        else:
            print("对局结束: 平局。")
        return "finished"
