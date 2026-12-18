"""Gomoku (five-in-a-row) battle module."""

import re
import time

from game.common import BattleRecorder, GAME_NAMES, normalize_style, read_input, render_matrix

BOARD_SIZE = 15
WIN_LENGTH = 5
BLACK = "B"
WHITE = "W"
PIECE_SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
COLOR_NAMES = {BLACK: "黑(●)", WHITE: "白(○)"}
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
POSITION_PATTERN = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")

_EMPTY_ALIASES = {None, "", "+", ".", "-", "empty", "EMPTY"}
_BLACK_ALIASES = {"B", "b", "●", "black", "BLACK", "Black", "X", "x", 1}
_WHITE_ALIASES = {"W", "w", "○", "white", "WHITE", "White", "O", "o", 2}


def normalize_piece(piece):
    """Map any accepted stone representation to BLACK, WHITE or None. Raises ValueError otherwise."""
    if piece in _EMPTY_ALIASES:
        return None
    if piece in _BLACK_ALIASES:
        return BLACK
    if piece in _WHITE_ALIASES:
        return WHITE
    raise ValueError(f"unknown piece: {piece!r}")


def opponent_color(color):
    return WHITE if color == BLACK else BLACK


class GomokuBoard:
    """15x15 board. grid[row][col] holds BLACK, WHITE or None. Row 0 is the bottom line (label 1)."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError("position out of board")
        self.grid[row][col] = normalize_piece(piece)

    def is_full(self):
        return all(self.grid[r][c] is not None for r in range(self.size) for c in range(self.size))

    def dfs_line_count(self, row, col, dr, dc, color):
        """Depth-first search along one direction, counting connected pieces of `color` through (row, col)."""
        if color is None:
            return 0
        visited = {(row, col)}
        stack = [(row, col)]
        while stack:
            r, c = stack.pop()
            for sr, sc in ((dr, dc), (-dr, -dc)):
                nr, nc = r + sr, c + sc
                if self.in_bounds(nr, nc) and (nr, nc) not in visited and self.grid[nr][nc] == color:
                    visited.add((nr, nc))
                    stack.append((nr, nc))
        return len(visited)

    def line_status(self, row, col, dr, dc):
        """Return (connected count, number of open ends) for the piece at (row, col) in a direction."""
        color = self.grid[row][col]
        count = self.dfs_line_count(row, col, dr, dc, color)
        open_ends = 0
        for sign in (1, -1):
            r, c = row, col
            while self.in_bounds(r + sign * dr, c + sign * dc) and self.grid[r + sign * dr][c + sign * dc] == color:
                r += sign * dr
                c += sign * dc
            nr, nc = r + sign * dr, c + sign * dc
            if self.in_bounds(nr, nc) and self.grid[nr][nc] is None:
                open_ends += 1
        return count, open_ends

    def check_win(self, row, col):
        """True if the piece at (row, col) is part of a line of at least five same-coloured pieces."""
        if not self.in_bounds(row, col):
            return False
        color = self.grid[row][col]
        if color is None:
            return False
        return any(self.dfs_line_count(row, col, dr, dc, color) >= WIN_LENGTH for dr, dc in DIRECTIONS)

    def threat_warnings(self, row, col):
        """Pre-check warnings for the piece at (row, col): four-in-a-row threats and open-three advance warnings."""
        warnings = []
        if self.grid[row][col] is None:
            return warnings
        for dr, dc in DIRECTIONS:
            count, open_ends = self.line_status(row, col, dr, dc)
            if 4 <= count < WIN_LENGTH and open_ends >= 1:
                warnings.append("四连警告：下一手可能形成五连，请注意防守。")
            elif count == 3 and open_ends == 2:
                warnings.append("三连预警：该方向存在两端开放的三连，可能在三手内形成活四。")
        return warnings

    def render(self, style):
        cells = []
        row_labels = []
        for r in range(self.size - 1, -1, -1):
            cells.append([PIECE_SYMBOLS[self.grid[r][c]] for c in range(self.size)])
            row_labels.append(str(r + 1))
        col_labels = list(COLUMN_LETTERS[:self.size])
        return render_matrix(cells, row_labels, col_labels, normalize_style(style))


class GomokuGame:
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard()
        self.history = []
        self.game_id = None
        self.recorder = None
        self.finished = False
        self.winner = None
        self.winning_color = None
        self._undo_available = False

    # ------------------------------------------------------------ basics
    def _style(self):
        style = self.config.get("display_style", "standard") if self.config else "standard"
        return normalize_style(style)

    def current_color(self):
        return BLACK if len(self.history) % 2 == 0 else WHITE

    def player_for_color(self, color):
        return self.player1 if color == BLACK else self.player2

    @staticmethod
    def _token(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into 0-based (row, col). Returns None if invalid."""
        if text is None:
            return None
        match = POSITION_PATTERN.match(str(text).strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        number = int(match.group(2))
        if not 1 <= number <= BOARD_SIZE:
            return None
        return number - 1, col

    def _is_valid_move(self, row, col):
        """A normal move must be on an empty, in-bounds intersection (duplicate moves are rejected)."""
        if self.finished:
            return False
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get(row, col) is None

    def _is_replace_allowed(self, row, col):
        """Replacement: placing on an opponent's stone, which is replaced by the current colour."""
        if self.finished:
            return False
        if not self.board.in_bounds(row, col):
            return False
        occupant = self.board.get(row, col)
        return occupant is not None and occupant != self.current_color()

    def _check_win(self, row, col):
        return self.board.check_win(row, col)

    def entries(self):
        return [(h["player_id"], h["token"]) for h in self.history]

    def place_stone(self, row, col, replace=False):
        valid = self._is_replace_allowed(row, col) if replace else self._is_valid_move(row, col)
        if not valid:
            return False
        color = self.current_color()
        previous = self.board.get(row, col)
        self.board.place_piece(row, col, color)
        self.history.append({
            "color": color,
            "row": row,
            "col": col,
            "prev": previous,
            "player_id": self.player_for_color(color).player_id,
            "token": self._token(row, col),
        })
        self._undo_available = True
        if self.board.check_win(row, col):
            self.winning_color = color
        return True

    def undo_last(self):
        """Undo only the last move, and only once."""
        if self.finished or not self._undo_available or not self.history:
            return False
        last = self.history.pop()
        self.board.place_piece(last["row"], last["col"], last["prev"])
        self._undo_available = False
        self.winning_color = None
        return True

    def replay(self, entries):
        """Rebuild the board from stored (player_id, coordinate) entries."""
        self.history = []
        self.board = GomokuBoard()
        self._undo_available = False
        self.winning_color = None
        for _, token in entries:
            position = self._parse_position(token)
            if position is None:
                raise ValueError(f"invalid stored move: {token}")
            replace = self.board.get(*position) is not None
            if not self.place_stone(*position, replace=replace):
                raise ValueError(f"invalid stored move: {token}")
        self._undo_available = False

    # ------------------------------------------------------- life cycle
    def start_new(self):
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, time.time()
        )
        self.recorder = BattleRecorder(self.db, self.game_id)
        self.db.log_operation(self.game_id, "start", f"{self.player1.name} vs {self.player2.name}")
        return self.play()

    def resume(self, game_id, entries):
        self.replay(entries)
        self.game_id = game_id
        self.recorder = BattleRecorder(self.db, game_id)
        self.recorder.flushed_count = len(entries)
        self.db.log_operation(game_id, "resume", f"restored {len(entries)} moves")
        return self.play()

    def _sync(self, force=False):
        if self.recorder is not None:
            self.recorder.sync(self.entries(), force=force)

    def _save_progress(self, reason):
        if self.finished or self.recorder is None:
            return
        self._sync(force=True)
        self.db.log_operation(self.game_id, "save", reason)

    def _finish(self, winner, reason):
        if self.finished:
            return
        self.finished = True
        self.winner = winner
        entries = self.entries()
        self.recorder.sync(entries, force=True)
        winner_id = winner.player_id if winner else None
        move_sequence = " ".join(token for _, token in entries)
        self.db.finish_game(self.game_id, winner_id, time.time(), len(entries), move_sequence)
        self.db.log_operation(self.game_id, "finish", reason)
        if winner:
            print(f"\n对局结束：{winner.name} 获胜！（{reason}）")
        else:
            print("\n对局结束：平局。")

    def _undo(self):
        if self.undo_last():
            self._sync(force=True)
            self.db.log_operation(self.game_id, "undo", "undo last move")
            print("已悔棋：撤销上一手。")
        else:
            print("无法悔棋：只能撤销最近的一手，且只能撤销一次。")

    def _print_help(self):
        print("命令：坐标（如 H8，列 A-O，行 1-15）、r H8 或 H8!（替换对方棋子）、undo（悔棋，仅一步）、"
              "forfeit（认输）、exit（保存并返回主菜单）、help（帮助）")

    def _show_board(self):
        print()
        print(self.board.render(self._style()))
        print()

    @staticmethod
    def _split_replace(text):
        """Return (raw coordinate text, replace flag). Supports 'r H8' and 'H8!' replacement syntax."""
        raw = text.strip()
        if raw[:2].lower() == "r ":
            return raw[2:].strip(), True
        if raw.endswith("!"):
            return raw[:-1].strip(), True
        return raw, False

    def play(self):
        """Interactive loop. Returns True if the game finished, False if suspended."""
        print(f"\n===== 五子棋对局 {self.game_id} =====")
        print(f"黑(●) {self.player1.name}  vs  白(○) {self.player2.name}")
        try:
            while not self.finished:
                self._show_board()
                color = self.current_color()
                player = self.player_for_color(color)
                text = read_input(f"[{player.name} {PIECE_SYMBOLS[color]}] 请输入坐标（如 H8），"
                                  f"或输入 undo/forfeit/exit/help: ")
                command = text.lower()
                if command in ("exit", "退出"):
                    self._save_progress("exit")
                    print("对局已保存，可在主菜单选择“Continue Battle”继续。")
                    return False
                if command in ("forfeit", "认输"):
                    self._finish(self.player_for_color(opponent_color(color)), "forfeit")
                    break
                if command in ("undo", "悔棋"):
                    self._undo()
                    continue
                if command in ("help", "帮助"):
                    self._print_help()
                    continue
                raw, replace = self._split_replace(text)
                position = self._parse_position(raw)
                if position is None:
                    print("坐标格式错误：请输入字母加数字，例如 A10 或 H8（列 A-O，行 1-15）。")
                    continue
                row, col = position
                if not self.board.in_bounds(row, col):
                    print("坐标超出棋盘范围。")
                    continue
                occupant = self.board.get(row, col)
                if occupant == color:
                    print("该位置已有你的棋子，不能重复落子。")
                    continue
                if occupant is not None and not replace:
                    print("该位置已有棋子，不能重复落子（如需替换对方棋子，请输入 r H8 或 H8!）。")
                    continue
                use_replace = occupant is not None
                if not self.place_stone(row, col, replace=use_replace):
                    print("该落子不合法。")
                    continue
                self.db.log_operation(self.game_id, "move", f"{self._token(row, col)} by {player.player_id}")
                for warning in self.board.threat_warnings(row, col):
                    print("⚠ " + warning)
                if self.board.check_win(row, col):
                    self._show_board()
                    self._finish(player, "five in a row")
                    break
                if self.board.is_full():
                    self._finish(None, "board full")
                    break
                self._sync()
        except (EOFError, KeyboardInterrupt):
            self._save_progress("interrupted")
            raise
        return self.finished

    def result_text(self):
        if not self.finished:
            return "进行中"
        return f"{self.winner.name} 获胜" if self.winner else "平局"

    @staticmethod
    def game_name():
        return GAME_NAMES[GomokuGame.GAME_TYPE]
