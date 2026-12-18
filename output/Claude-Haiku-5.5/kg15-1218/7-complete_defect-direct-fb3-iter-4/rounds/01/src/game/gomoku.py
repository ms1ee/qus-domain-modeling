"""Gomoku (five-in-a-row) battle module."""

import re
import time
from typing import List, Optional, Tuple

from utils.console import prompt

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
POSITION_PATTERN = re.compile(r"^([A-Oa-o])(\d{1,2})$")
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
CACHE_INTERVAL = 5
CELL_SYMBOLS = {BLACK: "●", WHITE: "○"}
EMPTY_SYMBOL = "+"
GAP_BY_STYLE = {"compact": 1, "standard": 2, "expanded": 3}


class GomokuBoard:
    """15x15 board; grid[row][col] holds BLACK, WHITE or None."""

    def __init__(self, size: int = BOARD_SIZE) -> None:
        self.size = size
        self.grid: List[List[Optional[str]]] = [[None] * size for _ in range(size)]

    def place_piece(self, row: int, col: int, piece: Optional[str]) -> None:
        self.grid[row][col] = piece

    def get_piece(self, row: int, col: int) -> Optional[str]:
        return self.grid[row][col]

    def is_inside(self, row: int, col: int) -> bool:
        return 0 <= row < self.size and 0 <= col < self.size

    def is_empty(self, row: int, col: int) -> bool:
        return self.is_inside(row, col) and self.grid[row][col] is None

    def is_full(self) -> bool:
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style: str = "standard") -> str:
        gap = GAP_BY_STYLE.get(style, 2)
        cell_width = gap + 1
        header = "".join(letter.ljust(cell_width) for letter in COLUMN_LETTERS)
        lines = ["   " + header.rstrip()]
        for row in range(self.size - 1, -1, -1):
            cells = "".join(
                CELL_SYMBOLS.get(self.grid[row][col], EMPTY_SYMBOL).ljust(cell_width)
                for col in range(self.size)
            )
            lines.append(f"{row + 1:>2} " + cells.rstrip())
            if style == "expanded" and row > 0:
                lines.append("")
        return "\n".join(lines)


class GomokuGame:
    """Interactive two-player gomoku match."""

    def __init__(self, player1, player2, db_manager, config_manager) -> None:
        self.player1 = player1  # plays BLACK
        self.player2 = player2  # plays WHITE
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard()
        self.current_piece = BLACK
        self.history: List[Tuple[int, int, str]] = []  # (row, col, piece)
        self.move_texts: List[str] = []
        self.game_id: Optional[int] = None
        self.start_time: Optional[int] = None
        self.finished = False
        self.winner_player = None
        self.can_undo = False
        self.operation_log: List[str] = []

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def current_player(self):
        return self.player1 if self.current_piece == BLACK else self.player2

    def _player_of_piece(self, piece: str):
        return self.player1 if piece == BLACK else self.player2

    @staticmethod
    def _side_name(piece: str) -> str:
        return "黑方(●)" if piece == BLACK else "白方(○)"

    @staticmethod
    def _format_position(row: int, col: int) -> str:
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _parse_position(self, text: str) -> Optional[Tuple[int, int]]:
        """Parse a coordinate such as 'A10' into 0-based (row, col)."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if match is None:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not 0 <= row < BOARD_SIZE:
            return None
        return row, col

    def _is_valid_move(self, row: int, col: int) -> bool:
        return self.board.is_empty(row, col)

    def _dfs_scan(self, row: int, col: int, dr: int, dc: int, piece: str) -> Tuple[int, int]:
        """DFS along one direction: returns (same-colour run length, open ends)."""
        next_row, next_col = row + dr, col + dc
        if not self.board.is_inside(next_row, next_col):
            return 0, 0
        cell = self.board.grid[next_row][next_col]
        if cell == piece:
            run, opens = self._dfs_scan(next_row, next_col, dr, dc, piece)
            return run + 1, opens
        if cell is None:
            return 0, 1
        return 0, 0

    def _line_info(self, row: int, col: int, dr: int, dc: int, piece: str) -> Tuple[int, int]:
        forward_run, forward_open = self._dfs_scan(row, col, dr, dc, piece)
        backward_run, backward_open = self._dfs_scan(row, col, -dr, -dc, piece)
        return 1 + forward_run + backward_run, forward_open + backward_open

    def _check_win(self, row: int, col: int) -> bool:
        """True if the stone at (row, col) forms five or more in a line."""
        piece = self.board.grid[row][col]
        if piece is None:
            return False
        return any(
            self._line_info(row, col, dr, dc, piece)[0] >= 5 for dr, dc in DIRECTIONS
        )

    def _threat_warning(self, row: int, col: int) -> Optional[str]:
        """Pre-check for four-in-a-row (warning) and open three (advisory)."""
        piece = self.board.grid[row][col]
        if piece is None:
            return None
        for dr, dc in DIRECTIONS:
            length, _ = self._line_info(row, col, dr, dc, piece)
            if length == 4:
                return f"警告：{self._side_name(piece)}形成四连，下一手有可能成五，请注意防守！"
        for dr, dc in DIRECTIONS:
            length, open_ends = self._line_info(row, col, dr, dc, piece)
            if length == 3 and open_ends == 2:
                return f"提示：{self._side_name(piece)}形成活三，请注意对方防守。"
        return None

    def _log(self, text: str) -> None:
        self.operation_log.append(text)
        if self.game_id is not None:
            self.db_manager.log_operation(self.game_id, text)

    # ------------------------------------------------------------------
    # move handling
    # ------------------------------------------------------------------
    def make_move(self, row: int, col: int) -> bool:
        if self.finished or not self._is_valid_move(row, col):
            return False
        piece = self.current_piece
        self.board.place_piece(row, col, piece)
        self.history.append((row, col, piece))
        self.move_texts.append(self._format_position(row, col))
        self.current_piece = WHITE if piece == BLACK else BLACK
        self.can_undo = True
        return True

    def undo(self) -> bool:
        """Undo only the last move; a second consecutive undo is refused."""
        if self.finished or not self.can_undo or not self.history:
            return False
        row, col, piece = self.history.pop()
        self.move_texts.pop()
        self.board.place_piece(row, col, None)
        self.current_piece = piece
        self.can_undo = False
        self._log(f"悔棋：撤销 {self._format_position(row, col)}")
        return True

    def _flush_cache(self) -> None:
        if self.game_id is not None and not self.finished:
            self.db_manager.cache_moves(self.game_id, self.move_texts)

    def _finish(self, winner_piece: Optional[str]) -> None:
        self.finished = True
        winner = self._player_of_piece(winner_piece) if winner_piece else None
        self.winner_player = winner
        end_time = int(time.time())
        if self.game_id is not None:
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner else None,
                end_time,
                len(self.move_texts),
                self.move_texts,
            )
        self._log("对局结束")
        print(self.board.render(self.config_manager.board_style))
        if winner is None:
            print("对局结束：平局。")
        else:
            print(f"对局结束！胜者：{winner.name}")

    # ------------------------------------------------------------------
    # session control
    # ------------------------------------------------------------------
    def start(self, resume_game_id: Optional[int] = None, resume_moves: Optional[List[str]] = None) -> None:
        """Start a new battle, or resume an unfinished one by replaying its moves."""
        if resume_game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db_manager.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, self.start_time
            )
            self._log("新对局开始")
        else:
            self.game_id = resume_game_id
            record = self.db_manager.get_game_record(resume_game_id)
            self.start_time = record.start_time if record else int(time.time())
            for text in resume_moves or []:
                position = self._parse_position(text)
                if position is None or not self.make_move(*position):
                    raise ValueError(f"无法恢复的走法记录: {text}")
            self.can_undo = False
            self._log("对局恢复")
        try:
            self._game_loop()
        finally:
            self._flush_cache()

    def _game_loop(self) -> None:
        style = self.config_manager.board_style
        print("\n=== 五子棋对局 ===")
        print(f"黑方(●): {self.player1.name}    白方(○): {self.player2.name}")
        print("输入坐标落子（如 H8）；命令：u=悔棋  f=认输  s=保存并退出")
        while not self.finished:
            print(self.board.render(style))
            player = self.current_player()
            text = prompt(f"[{self._side_name(self.current_piece)} {player.name}] 请输入: ")
            command = text.lower()
            if command == "u":
                print("悔棋成功。" if self.undo() else "无法悔棋（仅可撤销上一手）。")
                continue
            if command == "f":
                winner_piece = WHITE if self.current_piece == BLACK else BLACK
                self._log(f"{player.name} 认输")
                self._finish(winner_piece)
                return
            if command == "s":
                self._flush_cache()
                print("对局已保存，可通过“继续对局”恢复。")
                return
            position = self._parse_position(text)
            if position is None:
                print("坐标格式错误，请输入如 H8 的格式（列 A-O，行 1-15）。")
                continue
            row, col = position
            if not self._is_valid_move(row, col):
                print("该位置超出棋盘或已有棋子，请重新选择。")
                continue
            self.make_move(row, col)
            self._log(f"{player.name} 落子 {self._format_position(row, col)}")
            if self._check_win(row, col):
                self._finish(self.board.grid[row][col])
                return
            if self.board.is_full():
                self._finish(None)
                return
            if len(self.move_texts) % CACHE_INTERVAL == 0:
                self._flush_cache()
            warning = self._threat_warning(row, col)
            if warning:
                print(warning)
