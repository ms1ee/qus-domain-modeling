"""Gomoku (five-in-a-row) rule engine and battle controller."""
import re
import time

from game.battle_log import BattleLog
from game.renderer import render_board

SIZE = 15
WIN_LENGTH = 5
BLACK = "B"
WHITE = "W"
EMPTY_SYMBOL = "+"
PIECE_SYMBOL = {BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
COL_LABELS = [chr(ord("A") + i) for i in range(SIZE)]
ROW_LABELS = [str(i + 1) for i in range(SIZE)]
UNDO_COMMANDS = ("undo", "悔棋")
FORFEIT_COMMANDS = ("forfeit", "认输")
QUIT_COMMANDS = ("quit", "exit", "save", "退出", "保存退出")
HELP_COMMANDS = ("help", "帮助", "?")
HELP_TEXT = (
    "命令说明：\n"
    "  坐标落子：列字母 + 行号，例如 H8（列 A-O，行 1-15）\n"
    "  undo / 悔棋：撤销上一步（仅一步）\n"
    "  forfeit / 认输：认输并判对方获胜\n"
    "  quit / 退出：保存并返回主菜单，可通过“继续对战”恢复"
)
_POSITION_PATTERN = re.compile(r"\s*([A-Oa-o])\s*(\d{1,2})\s*")


def _other(piece):
    return WHITE if piece == BLACK else BLACK


class GomokuBoard:
    """15x15 board; grid[row][col] holds None, BLACK or WHITE."""

    def __init__(self, size=SIZE):
        self.size = size
        self.rows = size
        self.columns = size
        self.grid = [[None for _ in range(size)] for _ in range(size)]

    def place_piece(self, row, col, piece):
        if not (0 <= row < self.size and 0 <= col < self.size):
            raise IndexError("position outside the board")
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style):
        def cell(r, c):
            return PIECE_SYMBOL.get(self.grid[r][c], EMPTY_SYMBOL)
        return render_board(self.size, self.size, cell, style, COL_LABELS, ROW_LABELS)


class GomokuGame:
    """A gomoku battle between player1 (black, first) and player2 (white)."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard()
        self.moves = []  # list of (row, col, piece)
        self.current_piece = BLACK
        self.game_id = None
        self.start_time = None
        self.log = None
        self.finished = False
        self.winner_piece = None
        self.result_text = ""
        self.warnings = []

    # ------------------------------------------------------------ helpers
    def _player_of(self, piece):
        return self.player1 if piece == BLACK else self.player2

    @staticmethod
    def _side_label(piece):
        return "黑方(●)" if piece == BLACK else "白方(○)"

    @staticmethod
    def _parse_position(text):
        """Parses e.g. 'A10' into 0-based (row, col); returns None when invalid."""
        if not isinstance(text, str):
            return None
        match = _POSITION_PATTERN.fullmatch(text)
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if 0 <= row < SIZE and 0 <= col < SIZE:
            return row, col
        return None

    def _is_valid_move(self, row, col):
        if not (0 <= row < SIZE and 0 <= col < SIZE):
            return False
        return self.board.grid[row][col] is None

    def _dfs_count(self, row, col, dr, dc, piece):
        """Depth-first count of consecutive same-colour pieces from (row, col) along (dr, dc)."""
        r, c = row + dr, col + dc
        if 0 <= r < SIZE and 0 <= c < SIZE and self.board.grid[r][c] == piece:
            return 1 + self._dfs_count(r, c, dr, dc, piece)
        return 0

    def _check_win(self, row, col):
        piece = self.board.grid[row][col]
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            total = (1 + self._dfs_count(row, col, dr, dc, piece)
                     + self._dfs_count(row, col, -dr, -dc, piece))
            if total >= WIN_LENGTH:
                return True
        return False

    def _line_threat(self, row, col, dr, dc, piece):
        grid = self.board.grid
        forward = self._dfs_count(row, col, dr, dc, piece)
        backward = self._dfs_count(row, col, -dr, -dc, piece)
        run = 1 + forward + backward
        open_ends = 0
        for sign, steps in ((1, forward), (-1, backward)):
            r = row + sign * dr * (steps + 1)
            c = col + sign * dc * (steps + 1)
            if 0 <= r < SIZE and 0 <= c < SIZE and grid[r][c] is None:
                open_ends += 1
        return run, open_ends

    def _pre_check(self, row, col):
        """Pre-check of threats created by the piece at (row, col) using DFS line scans."""
        piece = self.board.grid[row][col]
        messages = []
        if piece is None:
            return messages
        for dr, dc in DIRECTIONS:
            run, open_ends = self._line_threat(row, col, dr, dc, piece)
            if run >= WIN_LENGTH:
                continue
            if run == 4 and open_ends == 2:
                messages.append("【预警】活四：下一手将形成五连，必须立即封堵！")
            elif run == 4 and open_ends == 1:
                messages.append("【预警】冲四：对方需立即封堵一端。")
            elif run == 3 and open_ends == 2:
                messages.append("【预警】活三：三手之内可能形成活四。")
        return messages

    def _print_status(self):
        print(f"当前手数: {len(self.moves)}  轮到: {self._side_label(self.current_piece)}")
        for message in self.warnings:
            print(message)

    def _token(self, row, col):
        return f"{COL_LABELS[col]}{row + 1}"

    # ---------------------------------------------------------- lifecycle
    def start(self):
        if self.game_id is not None:
            return
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            "gomoku", self.player1.player_id, self.player2.player_id, self.start_time)
        self.log = BattleLog(self.db, self.game_id)
        self.log.log_operation("start", f"{self.player1.name} vs {self.player2.name}")
        self.config_manager.set_unfinished_battle(self.game_id)

    def resume(self, game_id, start_time, tokens):
        """Restores an unfinished battle by replaying its recorded moves."""
        self.game_id = game_id
        self.start_time = start_time
        self.log = BattleLog(self.db, game_id)
        for token in tokens:
            position = self._parse_position(token)
            if position is None or not self._is_valid_move(*position):
                raise ValueError(f"invalid recorded move: {token}")
            piece = self._apply(*position)
            if self._check_win(*position):
                self.finished = True
                self.winner_piece = piece
                break
        self.config_manager.set_unfinished_battle(game_id)

    def _apply(self, row, col):
        piece = self.current_piece
        self.board.place_piece(row, col, piece)
        self.moves.append((row, col, piece))
        self.current_piece = _other(piece)
        return piece

    def make_move(self, row, col):
        """Places a piece (position must be valid). Returns 'ok', 'win' or 'draw'."""
        if self.finished:
            raise RuntimeError("the battle is already finished")
        piece = self._apply(row, col)
        self.log.record_move(len(self.moves), self._token(row, col))
        self.warnings = self._pre_check(row, col)
        if self._check_win(row, col):
            self._finish(piece, f"{self._player_of(piece).name} 连成五子")
            return "win"
        if self.board.is_full():
            self._finish(None, "棋盘已满")
            return "draw"
        return "ok"

    def undo(self):
        """Undoes only the last move."""
        if not self.moves or self.finished:
            return False
        row, col, piece = self.moves.pop()
        self.board.place_piece(row, col, None)
        self.current_piece = piece
        self.warnings = []
        self.log.undo_last(len(self.moves) + 1)
        self.log.log_operation("undo", self._token(row, col))
        return True

    def forfeit(self):
        if self.finished:
            return
        loser = self.current_piece
        self._finish(_other(loser), f"{self._player_of(loser).name} 认输")

    def _finish(self, winner_piece, reason):
        self.finished = True
        self.winner_piece = winner_piece
        winner_id = self._player_of(winner_piece).player_id if winner_piece else None
        tokens = [self._token(r, c) for r, c, _ in self.moves]
        end_time = time.time()
        self.log.log_operation("finish", reason)
        self.log.flush()
        self.db.finish_game(self.game_id, winner_id, end_time, len(self.moves), " ".join(tokens))
        self.config_manager.set_unfinished_battle(None)
        if winner_piece is None:
            self.result_text = f"对战结束：平局。（{reason}）"
        else:
            self.result_text = f"对战结束：{self._player_of(winner_piece).name} 获胜！（{reason}）"

    def suspend(self):
        """Saves the battle so it can be continued later."""
        if self.finished or self.log is None:
            return
        self.log.flush()
        self.log.log_operation("suspend", f"手数 {len(self.moves)}")
        self.config_manager.set_unfinished_battle(self.game_id)

    # --------------------------------------------------------- interaction
    def run(self):
        if self.game_id is None:
            self.start()
        print("\n=== 五子棋对战 ===  输入 help 查看命令")
        while not self.finished:
            print(self.board.render(self.config_manager.board_style))
            self._print_status()
            text = input(f"[{self._side_label(self.current_piece)}] 请落子: ").strip()
            if not text:
                continue
            command = text.lower()
            if command in UNDO_COMMANDS:
                print("已悔棋。" if self.undo() else "当前没有可以悔的棋。")
                continue
            if command in FORFEIT_COMMANDS:
                self.forfeit()
                continue
            if command in QUIT_COMMANDS:
                self.suspend()
                return "suspended"
            if command in HELP_COMMANDS:
                print(HELP_TEXT)
                continue
            position = self._parse_position(text)
            if position is None:
                print("坐标格式错误，请输入列字母加行号，例如 H8（列 A-O，行 1-15）。")
                continue
            row, col = position
            if not self._is_valid_move(row, col):
                print("该位置已有棋子，请重新选择。")
                continue
            self.make_move(row, col)
        print(self.board.render(self.config_manager.board_style))
        print(self.result_text)
        return "finished"
