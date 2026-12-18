"""Gomoku (five-in-a-row) battle module."""

import re
import time

from utils.config import STYLE_SPACING

BLACK = "B"
WHITE = "W"
SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
POSITION_RE = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
CACHE_INTERVAL = 5
WIN_LENGTH = 5
WARNING_LENGTH = 4

HELP_TEXT = (
    "命令说明:\n"
    "  坐标落子: 输入列字母+行号，例如 A10 或 H8（不可落在已有棋子上）\n"
    "  replace <坐标>: 覆盖落子，可替换对手棋子，例如 replace H8\n"
    "  undo    : 撤销上一步（仅一步）\n"
    "  forfeit : 认输\n"
    "  save    : 保存进度并返回菜单（可稍后继续）\n"
    "  log     : 查看操作日志\n"
    "  help    : 显示帮助"
)


class GomokuBoard:
    """15x15 board. Each cell holds None, BLACK or WHITE."""

    def __init__(self, size=15):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError("position out of board")
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        spacing = " " * STYLE_SPACING.get(style, 1)
        header = "   " + "".join(letter + spacing for letter in COLUMN_LETTERS).rstrip()
        lines = [header]
        for row_index, line in enumerate(self.grid):
            cells = "".join(SYMBOLS[cell] + spacing for cell in line).rstrip()
            lines.append(f"{row_index + 1:>2} {cells}")
        return "\n".join(lines)


class GomokuGame:
    """A two-player Gomoku match. Player1 plays black (moves first)."""

    BOARD_SIZE = 15

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard(self.BOARD_SIZE)
        self.current_side = BLACK
        self.move_texts = []
        self.history = []          # (row, col, previous piece, mover side)
        self.operation_log = []
        self.game_id = None
        self.start_time = None
        self.winner = None
        self.finished = False
        self.suspended = False
        self._undo_available = False

    # ----- helpers -----
    def player_of(self, side):
        return self.player1 if side == BLACK else self.player2

    def current_player(self):
        return self.player_of(self.current_side)

    def _opponent_side(self):
        return WHITE if self.current_side == BLACK else BLACK

    def _style(self):
        return self.config.board_style if self.config is not None else "standard"

    def _log(self, message):
        self.operation_log.append(f"[{time.strftime('%H:%M:%S')}] {message}")

    def _parse_position(self, text):
        """Convert 'A10' into 0-based (row, col). Returns None when invalid."""
        if not isinstance(text, str):
            return None
        match = POSITION_RE.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not 0 <= row < self.BOARD_SIZE:
            return None
        return row, col

    def _position_text(self, row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _is_valid_move(self, row, col):
        """Bounds check and non-repeated check: the cell must be empty."""
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) is None

    def _can_replace(self, row, col):
        """Replacement is allowed only on an in-bounds cell holding the opponent's piece."""
        if not self.board.in_bounds(row, col):
            return False
        piece = self.board.get_piece(row, col)
        return piece is not None and piece != self.current_side

    # ----- win detection (DFS) -----
    def _dfs_count(self, row, col, d_row, d_col, piece):
        next_row, next_col = row + d_row, col + d_col
        if not self.board.in_bounds(next_row, next_col):
            return 0
        if self.board.get_piece(next_row, next_col) != piece:
            return 0
        return 1 + self._dfs_count(next_row, next_col, d_row, d_col, piece)

    def _line_length(self, row, col, d_row, d_col):
        piece = self.board.get_piece(row, col)
        return (1 + self._dfs_count(row, col, d_row, d_col, piece)
                + self._dfs_count(row, col, -d_row, -d_col, piece))

    def _check_win(self, row, col):
        if self.board.get_piece(row, col) is None:
            return False
        return any(self._line_length(row, col, d_row, d_col) >= WIN_LENGTH
                   for d_row, d_col in DIRECTIONS)

    def _check_four_warning(self, row, col):
        """Pre-check: True when the stone just placed forms a four-in-a-row."""
        if self.board.get_piece(row, col) is None:
            return False
        return any(self._line_length(row, col, d_row, d_col) == WARNING_LENGTH
                   for d_row, d_col in DIRECTIONS)

    # ----- move handling -----
    def _apply_move(self, row, col):
        side = self.current_side
        previous = self.board.get_piece(row, col)
        self.board.place_piece(row, col, side)
        self.history.append((row, col, previous, side))
        self.move_texts.append(self._position_text(row, col))
        self.current_side = self._opponent_side()

    def _maybe_cache(self):
        if self.game_id is not None and self.move_texts and len(self.move_texts) % CACHE_INTERVAL == 0:
            self.db.cache_moves(self.game_id, self.move_texts)

    def make_move(self, text):
        """Process a coordinate move. Returns (success, message).

        A coordinate on an occupied cell is rejected as a duplicate move.
        Use the prefix 'replace <coord>' to overwrite an opponent's piece.
        """
        if self.finished:
            return False, "对局已结束。"
        replace = False
        raw = text.strip() if isinstance(text, str) else ""
        if raw.lower().startswith("replace "):
            replace = True
            raw = raw[len("replace "):].strip()
        position = self._parse_position(raw)
        if position is None:
            return False, "坐标格式错误，请输入类似 A10 的坐标（列 A-O，行 1-15）。"
        row, col = position
        if replace:
            if not self._can_replace(row, col):
                return False, "无效覆盖：只能覆盖对手的棋子（坐标需在棋盘内且为对手棋子）。"
        elif not self._is_valid_move(row, col):
            return False, "无效落子：该位置已有棋子或坐标越界（不可重复落子）。"
        mover = self.current_player()
        label = self._position_text(row, col)
        self._apply_move(row, col)
        self._undo_available = True
        self._log(f"{mover.name} {'覆盖' if replace else '落子'} {label}")
        message = f"{mover.name} {'覆盖' if replace else '落子'}于 {label}。"
        if self._check_win(row, col):
            self._finish(mover)
            return True, message + " 五连珠！对局结束。"
        if self.board.is_full():
            self._finish(None)
            return True, message + " 棋盘已满，平局。"
        self._maybe_cache()
        if self._check_four_warning(row, col):
            message += " ⚠ 四连警告！"
        return True, message

    def undo(self):
        """Undo only the last move (once per move)."""
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self.history or not self._undo_available:
            return False, "只能撤销上一步操作，且每步落子后仅可撤销一次。"
        row, col, previous, side = self.history.pop()
        self.board.place_piece(row, col, previous)
        self.move_texts.pop()
        self.current_side = side
        self._undo_available = False
        self._log("撤销上一步落子")
        return True, "已撤销上一步。"

    def forfeit(self):
        """Current player gives up; the opponent wins."""
        if self.finished:
            return False, "对局已结束。"
        loser = self.current_player()
        winner = self.player_of(self._opponent_side())
        self._log(f"{loser.name} 认输")
        self._finish(winner)
        return True, f"{loser.name} 认输，{winner.name} 获胜。"

    # ----- persistence -----
    def _ensure_record(self):
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, self.start_time
            )

    def _finish(self, winner):
        self.winner = winner
        self.finished = True
        self._ensure_record()
        self.db.cache_moves(self.game_id, self.move_texts)
        self.db.finish_game(
            self.game_id,
            winner.player_id if winner is not None else None,
            int(time.time()),
            len(self.move_texts),
            self.move_texts,
        )

    def save_progress(self):
        """Flush the move cache so the battle can be recovered later."""
        self._ensure_record()
        self.db.cache_moves(self.game_id, self.move_texts)

    def restore(self, game_id, moves, start_time=None):
        """Rebuild the board from a stored move list. Raises ValueError on illegal moves."""
        self.game_id = game_id
        self.start_time = start_time
        self.board = GomokuBoard(self.BOARD_SIZE)
        self.current_side = BLACK
        self.move_texts = []
        self.history = []
        for text in moves:
            position = self._parse_position(text)
            if position is None or not self._is_valid_move(*position):
                raise ValueError(f"非法走法: {text}")
            row, col = position
            mover = self.current_player()
            self._apply_move(row, col)
            if self._check_win(row, col):
                self.winner = mover
                self.finished = True
        self._undo_available = False
        self._log("从存档恢复对局")

    # ----- interactive loop -----
    def run(self):
        """Run the interactive battle. Returns the winner Player, or None if suspended/draw."""
        self._ensure_record()
        print(f"\n===== 五子棋对局: {self.player1.name}(●黑) vs {self.player2.name}(○白) =====")
        print("黑方先手。输入 help 查看命令。")
        try:
            while not self.finished and not self.suspended:
                print(self.board.render(self._style()))
                mover = self.current_player()
                symbol = "●" if self.current_side == BLACK else "○"
                command = input(f"[{mover.name} {symbol}] 请输入命令或坐标: ").strip()
                lowered = command.lower()
                if lowered in ("save", "exit", "quit"):
                    self.save_progress()
                    self.suspended = True
                    print("对局进度已保存，可通过“继续对局”恢复。")
                    break
                if lowered == "undo":
                    _, message = self.undo()
                elif lowered in ("forfeit", "giveup", "resign"):
                    _, message = self.forfeit()
                elif lowered in ("help", "?"):
                    message = HELP_TEXT
                elif lowered == "log":
                    message = "\n".join(self.operation_log[-10:]) or "暂无日志。"
                else:
                    _, message = self.make_move(command)
                print(message)
        except (EOFError, KeyboardInterrupt):
            print("\n检测到中断，对局进度已保存。")
            self.save_progress()
            self.suspended = True
            return None
        if self.finished:
            print(self.board.render(self._style()))
            if self.winner is None:
                print("对局结束：平局。")
            else:
                print(f"对局结束：{self.winner.name} 获胜！")
        return self.winner
