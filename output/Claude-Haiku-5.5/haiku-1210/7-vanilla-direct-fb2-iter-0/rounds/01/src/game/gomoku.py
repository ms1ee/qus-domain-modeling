"""Gomoku (five-in-a-row) battle module."""

import time

from game.render import render_grid
from utils.console import safe_input

GOMOKU_SIZE = 15
GOMOKU_COLS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
PIECE_SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
FLUSH_INTERVAL = 5
WIN_LENGTH = 5
FOUR_LENGTH = 4
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))


def opposite_color(color):
    return WHITE if color == BLACK else BLACK


def normalize_piece(piece):
    """Accept 'B'/'W', '●'/'○' or None and return the canonical value."""
    if piece is None:
        return None
    if not isinstance(piece, str):
        raise ValueError(f"无效棋子: {piece!r}")
    text = piece.strip()
    if text == "":
        return None
    upper = text.upper()
    if upper in (BLACK, "BLACK", "●"):
        return BLACK
    if upper in (WHITE, "WHITE", "○"):
        return WHITE
    raise ValueError(f"无效棋子: {piece!r}")


def parse_gomoku_position(text):
    """Parse a coordinate such as 'A10' into a 0-based (row, col). Returns None if invalid."""
    if not isinstance(text, str):
        return None
    cleaned = text.strip().upper()
    if len(cleaned) < 2 or len(cleaned) > 3:
        return None
    col_char = cleaned[0]
    digits = cleaned[1:]
    if col_char not in GOMOKU_COLS or not digits.isdigit():
        return None
    number = int(digits)
    if not 1 <= number <= GOMOKU_SIZE:
        return None
    return (number - 1, GOMOKU_COLS.index(col_char))


def format_gomoku_position(row, col):
    return f"{GOMOKU_COLS[col]}{row + 1}"


class GomokuBoard:
    """15x15 Gomoku board. grid[row][col] holds 'B', 'W' or None."""

    def __init__(self, size=GOMOKU_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = normalize_piece(piece)

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_inside(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_empty(self, row, col):
        return self.grid[row][col] is None

    def render(self, style="standard"):
        cells = [[PIECE_SYMBOLS[p] for p in row] for row in self.grid]
        row_labels = [str(i + 1) for i in range(self.size)]
        col_labels = list(GOMOKU_COLS[:self.size])
        return render_grid(cells, row_labels, col_labels, style)


class GomokuGame:
    """Interactive Gomoku match between two players."""

    game_type = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1          # plays black (first)
        self.player2 = player2          # plays white
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard(GOMOKU_SIZE)
        self.current_color = BLACK
        self.move_history = []          # list of (row, col, color)
        self.operation_log = []
        self.game_id = None
        self.start_time = None
        self.winner = None
        self.finished = False
        self.suspended = False
        self.last_message = ""
        self._can_undo = False
        self._recording = True
        self._finish_saved = False

    # ----- basic properties -----
    def _player_of(self, color):
        return self.player1 if color == BLACK else self.player2

    @property
    def current_player(self):
        return self._player_of(self.current_color)

    @property
    def total_moves(self):
        return len(self.move_history)

    def move_sequence(self):
        return " ".join(format_gomoku_position(r, c) for r, c, _ in self.move_history)

    def _style(self):
        if self.config is not None and hasattr(self.config, "get_board_style"):
            return self.config.get_board_style()
        return "standard"

    def render_board(self):
        return self.board.render(self._style())

    def _log(self, action):
        self.operation_log.append(f"{time.strftime('%H:%M:%S')} {action}")
        if self.game_id is not None and self._recording:
            self.db.add_operation_log(self.game_id, action)

    # ----- lifecycle -----
    def start(self):
        if self.game_id is not None:
            return self.game_id
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            self.game_type, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self._log("开始对局")
        return self.game_id

    def resume(self, game_id, start_time, move_tokens):
        """Restore an unfinished battle by replaying its recorded moves."""
        self.game_id = game_id
        self.start_time = start_time
        self._recording = False
        try:
            for token in move_tokens:
                pos = self._parse_position(token)
                if pos is None or not self.make_move(*pos):
                    raise ValueError(f"无法恢复走法: {token}")
        finally:
            self._recording = True
        self._log("恢复对局")

    # ----- rules -----
    def _parse_position(self, text):
        return parse_gomoku_position(text)

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not self.board.is_inside(row, col):
            return False
        return self.board.is_empty(row, col)

    def _count_direction(self, row, col, dr, dc, piece):
        """DFS: count consecutive pieces of the same colour from (row, col) along (dr, dc)."""
        r, c = row + dr, col + dc
        if not self.board.is_inside(r, c) or self.board.get_piece(r, c) != piece:
            return 0
        return 1 + self._count_direction(r, c, dr, dc, piece)

    def _line_length(self, row, col):
        """Return the longest line length through (row, col) for each direction."""
        piece = self.board.get_piece(row, col)
        if piece is None:
            return []
        lengths = []
        for dr, dc in DIRECTIONS:
            total = 1 + self._count_direction(row, col, dr, dc, piece) \
                + self._count_direction(row, col, -dr, -dc, piece)
            lengths.append(total)
        return lengths

    def _check_win(self, row, col):
        return any(length >= WIN_LENGTH for length in self._line_length(row, col))

    def _has_four(self, row, col):
        """Pre-check: a four-in-a-row (one move away from five) through the piece."""
        return any(length == FOUR_LENGTH for length in self._line_length(row, col))

    # ----- actions -----
    def make_move(self, row, col):
        if not self._is_valid_move(row, col):
            return False
        color = self.current_color
        mover = self.current_player
        self.board.place_piece(row, col, color)
        self.move_history.append((row, col, color))
        self._can_undo = True
        self._log(f"{mover.name} 落子 {format_gomoku_position(row, col)}")
        if self._check_win(row, col):
            self.finished = True
            self.winner = mover
            self._log(f"{mover.name} 五连获胜")
        else:
            self.current_color = opposite_color(color)
            if self._has_four(row, col):
                self.last_message = f"⚠ 四连预警：{mover.name} 已形成四连，下一手可能五连获胜！"
        self._save_progress()
        return True

    def apply_move_text(self, text):
        """Parse and play a coordinate string. Returns (ok, message)."""
        pos = self._parse_position(text)
        if pos is None:
            return False, "坐标格式错误，请输入如 A10 的坐标（列A-O，行1-15）。"
        row, col = pos
        if not self.board.is_inside(row, col):
            return False, "坐标超出棋盘范围。"
        if not self.board.is_empty(row, col):
            return False, "该位置已有棋子，请重新选择。"
        if self.finished:
            return False, "对局已结束。"
        self.make_move(row, col)
        return True, "落子成功。"

    def undo(self):
        """Undo only the most recent move."""
        if self.finished or not self.move_history or not self._can_undo:
            return False
        row, col, color = self.move_history.pop()
        self.board.place_piece(row, col, None)
        self.current_color = color
        self._can_undo = False
        self._log(f"悔棋 {format_gomoku_position(row, col)}")
        self._save_progress(force=True)
        return True

    def forfeit(self, color=None):
        """The given side (default: side to move) gives up."""
        if self.finished:
            return False
        loser_color = self.current_color if color is None else color
        winner = self._player_of(opposite_color(loser_color))
        self._log(f"{self._player_of(loser_color).name} 认输")
        self.finished = True
        self.winner = winner
        return True

    def suspend(self):
        self.suspended = True
        self._log("暂存对局")
        self._save_progress(force=True)

    # ----- persistence -----
    def _save_progress(self, force=False):
        if self.game_id is None or not self._recording or self.finished:
            return
        if force or self.total_moves % FLUSH_INTERVAL == 0:
            self.db.update_game_progress(self.game_id, self.total_moves, self.move_sequence())

    def _persist(self):
        if self.game_id is None or not self._recording:
            return
        if self.finished:
            if not self._finish_saved and self.winner is not None:
                self.db.finish_game(self.game_id, self.winner.player_id, int(time.time()),
                                    self.total_moves, self.move_sequence())
                self._finish_saved = True
        else:
            self._save_progress(force=True)

    # ----- interaction -----
    def _show(self):
        print(self.render_board())
        symbol = PIECE_SYMBOLS[self.current_color]
        print(f"第 {self.total_moves + 1} 手 | 当前执子：{self.current_player.name}（{symbol}）")
        if self.last_message:
            print(self.last_message)
            self.last_message = ""

    @staticmethod
    def _print_help():
        print("命令：坐标如 H8 落子 | undo 悔棋(仅一步) | giveup 认输 | save 暂存退出 | help 帮助")

    def run(self):
        """Run the interactive loop. Returns 'finished' or 'suspended'."""
        self.start()
        print(f"\n五子棋对局开始：{self.player1.name}（●黑） vs {self.player2.name}（○白）")
        try:
            while not self.finished and not self.suspended:
                self._show()
                text = safe_input("请输入落子坐标或命令: ")
                if text is None:
                    self.suspend()
                    break
                cmd = text.strip().lower()
                if cmd == "":
                    continue
                if cmd in ("help", "h", "帮助"):
                    self._print_help()
                elif cmd in ("undo", "u", "悔棋"):
                    if self.undo():
                        print("已悔棋。")
                    else:
                        print("当前无法悔棋（只能撤销上一步）。")
                elif cmd in ("giveup", "forfeit", "认输"):
                    answer = safe_input("确认认输？(y/n): ")
                    if answer and answer.strip().lower() in ("y", "yes", "是"):
                        self.forfeit()
                elif cmd in ("save", "s", "exit", "暂存"):
                    self.suspend()
                    break
                else:
                    _, message = self.apply_move_text(text)
                    print(message)
        except KeyboardInterrupt:
            if not self.finished:
                self.suspend()
        finally:
            self._persist()

        if self.finished and self.winner is not None:
            print(f"\n对局结束，胜者：{self.winner.name}")
            return "finished"
        if self.suspended:
            print("对局已暂存，可通过【继续对局】恢复。")
        return "finished" if self.finished else "suspended"
