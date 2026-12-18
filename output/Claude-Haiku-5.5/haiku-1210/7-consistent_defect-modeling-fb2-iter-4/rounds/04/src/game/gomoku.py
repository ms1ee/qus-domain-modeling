"""Gomoku (five in a row) board, DFS win detection and interactive session."""
from __future__ import annotations

import re

from game.recorder import BattleRecorder

BOARD_SIZE = 15
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
BLACK_PIECE = "B"
WHITE_PIECE = "W"
PIECE_COLOR = {BLACK_PIECE: "black", WHITE_PIECE: "white"}
PIECE_SYMBOL = {None: "+", BLACK_PIECE: "●", WHITE_PIECE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
WARNING_LENGTH = 4
DISPLAY_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}

HELP_TEXT = (
    "命令: 坐标(如 A10) | u/悔棋 撤销上一步 | r/认输 认输 | q/退出 保存并返回菜单 | h/帮助"
)


class GomokuBoard:
    """15x15 board. grid[row][col] holds 'B', 'W' or None."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError("position out of board")
        self.grid[row][col] = piece

    def render(self, style="standard"):
        sep = DISPLAY_SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COLUMN_LABELS[:self.size])]
        for r in range(self.size):
            cells = [PIECE_SYMBOL[self.grid[r][c]] for c in range(self.size)]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
        return "\n".join(lines)


class GomokuGame:
    """Gomoku battle. player1 plays black (moves first), player2 plays white."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard()
        self.recorder = BattleRecorder(db_manager)
        self.moves = []
        self.game_id = None
        self.started = False
        self.finished = False
        self.winner = None
        self.result_label = None
        self.current_piece = BLACK_PIECE

    # ----- lifecycle -----
    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    def start(self):
        if not self.started:
            self.game_id = self.recorder.create("gomoku", self.player1.player_id, self.player2.player_id)
            self.started = True
        return self.game_id

    def restore(self, game_id):
        """Rebuild the board from the recovered move history of an unfinished battle."""
        entries = self.recorder.load(game_id)
        self.game_id = game_id
        self.started = True
        for token, _ in entries:
            position = self._parse_position(token)
            if position is None:
                raise ValueError(f"unrecoverable move: {token}")
            record = self._place(position[0], position[1])
            if record["win"]:
                self.finished = True
                self.winner = self._player_for(record["piece"])
                self.result_label = "win"
                break
        return self

    # ----- coordinates and validation -----
    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        cleaned = text.strip().upper().replace(" ", "")
        match = re.fullmatch(r"([A-O])(\d{1,2})", cleaned)
        if not match:
            return None
        col = COLUMN_LABELS.index(match.group(1))
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    def _format_position(self, row, col):
        return f"{COLUMN_LABELS[col]}{row + 1}"

    def _is_valid_move(self, row, col):
        return (not self.finished
                and self.board.in_bounds(row, col)
                and self.board.get_piece(row, col) is None)

    def _player_for(self, piece):
        if piece == BLACK_PIECE:
            return self.player1
        if piece == WHITE_PIECE:
            return self.player2
        return None

    # ----- DFS line detection -----
    def _dfs_count(self, row, col, dr, dc, piece):
        nr, nc = row + dr, col + dc
        if not self.board.in_bounds(nr, nc) or self.board.get_piece(nr, nc) != piece:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, piece)

    def _line_length(self, row, col, piece):
        best = 1
        for dr, dc in DIRECTIONS:
            length = (1 + self._dfs_count(row, col, dr, dc, piece)
                      + self._dfs_count(row, col, -dr, -dc, piece))
            best = max(best, length)
        return best

    def _check_win(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        return self._line_length(row, col, piece) >= WIN_LENGTH

    def _check_warning(self, row, col):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        return self._line_length(row, col, piece) == WARNING_LENGTH

    # ----- move execution -----
    def _place(self, row, col):
        piece = self.current_piece
        replaced = self.board.get_piece(row, col)
        self.board.place_piece(row, col, piece)
        win = self._check_win(row, col)
        record = {
            "row": row,
            "col": col,
            "piece": piece,
            "replaced": replaced,
            "win": win,
            "warning": (not win) and self._check_warning(row, col),
        }
        self.moves.append(record)
        self.current_piece = WHITE_PIECE if piece == BLACK_PIECE else BLACK_PIECE
        return record

    def make_move(self, row, col, replace=False):
        if self.finished:
            return False, "对局已结束。"
        if not self.started:
            self.start()
        if not self.board.in_bounds(row, col):
            return False, "坐标超出棋盘范围（A1-O15）。"
        occupied = self.board.get_piece(row, col) is not None
        if occupied and not replace:
            return False, "该位置已有棋子。"
        if not occupied and not self._is_valid_move(row, col):
            return False, "无效落子。"
        color_name = PIECE_COLOR[self.current_piece]
        record = self._place(row, col)
        token = self._format_position(row, col)
        self.recorder.record(token, color_name)
        message = f"{'替换' if record['replaced'] else '落子'} {token}"
        if record["replaced"]:
            self.recorder.log_operation("replace", f"{token} 替换了原有棋子")
        if record["win"]:
            self._finish(record["piece"], "win")
            message += "，形成五连，对局结束！"
        elif record["warning"]:
            message += "  警告：出现四连，注意防守！"
        if not self.finished and len(self.moves) == BOARD_SIZE * BOARD_SIZE:
            self._finish(None, "draw")
            message += "，棋盘已满，平局。"
        return True, message

    def undo(self):
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self.moves:
            return False, "没有可以撤销的落子。"
        record = self.moves.pop()
        self.board.place_piece(record["row"], record["col"], record["replaced"])
        self.current_piece = record["piece"]
        token = self._format_position(record["row"], record["col"])
        self.recorder.retract()
        self.recorder.log_operation("undo", f"悔棋 {token}")
        return True, f"已撤销 {token} 的落子。"

    def forfeit(self):
        if self.finished:
            return False, "对局已结束。"
        if not self.started:
            self.start()
        loser = self.current_piece
        winner = WHITE_PIECE if loser == BLACK_PIECE else BLACK_PIECE
        self.recorder.log_operation("forfeit", f"{PIECE_COLOR[loser]} 认输")
        self._finish(winner, "forfeit")
        return True, "已认输。"

    def _finish(self, winner_piece, label):
        self.finished = True
        self.result_label = label
        self.winner = self._player_for(winner_piece)
        self.recorder.finish(self.winner.player_id if self.winner else None, label)

    def suspend(self):
        if self.started and not self.finished:
            self.recorder.suspend()

    # ----- interactive session -----
    def run(self):
        if not self.started:
            self.start()
        print(f"对局开始：黑方 ● {self.player1.name}（先手）  白方 ○ {self.player2.name}")
        print(HELP_TEXT)
        while not self.finished:
            print(self.board.render(self._style()))
            side_piece = self.current_piece
            mover = self.player1 if side_piece == BLACK_PIECE else self.player2
            side = "黑 ●" if side_piece == BLACK_PIECE else "白 ○"
            try:
                raw = input(f"[{side} {mover.name}] 请输入坐标或命令: ")
            except EOFError:
                return "suspended"
            command = raw.strip().lower()
            if not command:
                continue
            if command in ("q", "quit", "exit", "退出", "save"):
                return "suspended"
            if command in ("u", "undo", "悔棋"):
                ok, message = self.undo()
                print(message)
                continue
            if command in ("h", "help", "帮助"):
                print(HELP_TEXT)
                continue
            if command in ("r", "resign", "forfeit", "认输"):
                answer = input("确认认输？(y/n): ").strip().lower()
                if answer in ("y", "yes", "是"):
                    self.forfeit()
                continue
            position = self._parse_position(raw)
            if position is None:
                print("坐标格式错误，请输入类似 A10 的坐标（列 A-O，行 1-15）。")
                continue
            row, col = position
            replace = False
            if self.board.get_piece(row, col) is not None:
                answer = input("该位置已有棋子，是否替换？(y/n): ").strip().lower()
                if answer not in ("y", "yes", "是"):
                    continue
                replace = True
            _, message = self.make_move(row, col, replace=replace)
            print(message)

        print(self.board.render(self._style()))
        if self.result_label == "forfeit" and self.winner is not None:
            print(f"{self.winner.name} 获胜（对手认输）。")
        elif self.result_label == "win" and self.winner is not None:
            print(f"{self.winner.name} 获胜！")
        else:
            print("对局结束：平局。")
        return "finished"
