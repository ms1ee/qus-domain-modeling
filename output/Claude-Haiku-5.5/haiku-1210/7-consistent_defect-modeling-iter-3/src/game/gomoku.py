"""Gomoku (five-in-a-row) battle module."""

import re

from game.base import BattleRecorder, current_display_style

BOARD_SIZE = 15
WIN_LENGTH = 5
WARNING_LENGTH = 4
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
BLACK = "B"
WHITE = "W"
SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
GAPS = {"compact": 1, "standard": 2, "expanded": 3}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SAVE_COMMANDS = ("save", "quit", "exit", "q", "保存退出")
UNDO_COMMANDS = ("undo", "u", "悔棋")
FORFEIT_COMMANDS = ("forfeit", "resign", "认输")
HELP_COMMANDS = ("help", "h", "?", "帮助")
BOARD_COMMANDS = ("board", "show")


class GomokuBoard:
    """15x15 board. grid[row][col] holds 'B', 'W' or None."""

    def __init__(self, size=BOARD_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_inside(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.columns

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        gap = " " * GAPS.get(style, 2)
        lines = []
        if style != "compact":
            lines.append("    " + gap.join(COLUMN_LABELS[:self.columns]))
        for r in range(self.rows):
            cells = gap.join(SYMBOLS[self.grid[r][c]] for c in range(self.columns))
            prefix = "" if style == "compact" else f"{r + 1:>3} "
            lines.append(prefix + cells)
            if style == "expanded" and r < self.rows - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame:
    """Runs one gomoku battle between two players."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard(BOARD_SIZE)
        self.recorder = BattleRecorder(db_manager, "gomoku", player1, player2)
        self.history = []
        self.winner = None
        self.finished = False
        self.can_undo = False
        self.result_text = ""

    @classmethod
    def resume(cls, player1, player2, db_manager, config_manager, game_id, start_time, moves):
        """Rebuild an unfinished battle from its stored moves."""
        game = cls(player1, player2, db_manager, config_manager)
        game.recorder.attach(game_id, start_time, moves)
        for move in moves:
            position = game._parse_position(move["notation"])
            if position is None:
                raise ValueError(f"corrupt move record: {move['notation']}")
            game._place_stone(position[0], position[1], move["side"])
        game.can_undo = bool(game.history)
        return game

    # ----- coordinates and rules -----
    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into a 0-based (row, col) tuple."""
        if not isinstance(text, str):
            return None
        match = re.fullmatch(r"\s*([A-Oa-o])\s*(\d{1,2})\s*", text)
        if not match:
            return None
        col = COLUMN_LABELS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    @staticmethod
    def _notation(row, col):
        return f"{COLUMN_LABELS[col]}{row + 1}"

    def _side_to_move(self):
        return BLACK if len(self.history) % 2 == 0 else WHITE

    def _player_for_side(self, side):
        return self.player1 if side == BLACK else self.player2

    @staticmethod
    def _opponent_side(side):
        return WHITE if side == BLACK else BLACK

    def _is_valid_move(self, row, col, side=None):
        """A move is valid when it is on the board and does not repeat the mover's own stone.

        Placing on an opponent's stone is allowed and replaces that stone.
        """
        side = side or self._side_to_move()
        if not self.board.is_inside(row, col):
            return False
        return self.board.get_piece(row, col) != side

    def _place_stone(self, row, col, side):
        replaced = self.board.get_piece(row, col)
        self.board.place_piece(row, col, side)
        self.history.append({"row": row, "col": col, "side": side, "replaced": replaced})

    def _undo_last(self):
        entry = self.history.pop()
        self.board.place_piece(entry["row"], entry["col"], entry["replaced"])
        return entry

    def _dfs_count(self, row, col, dr, dc, piece):
        """DFS along one direction: count consecutive stones of the same side."""
        next_row, next_col = row + dr, col + dc
        if not self.board.is_inside(next_row, next_col):
            return 0
        if self.board.get_piece(next_row, next_col) != piece:
            return 0
        return 1 + self._dfs_count(next_row, next_col, dr, dc, piece)

    def _run_length(self, row, col, dr, dc, piece):
        return 1 + self._dfs_count(row, col, dr, dc, piece) + self._dfs_count(row, col, -dr, -dc, piece)

    def _check_win(self, row, col):
        """Five-in-a-row endgame check for the stone at (row, col)."""
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        return any(self._run_length(row, col, dr, dc, piece) >= WIN_LENGTH
                   for dr, dc in DIRECTIONS)

    def _threat_warning(self, row, col):
        """Four-in-a-row pre-check: warn when a four still has an open end."""
        piece = self.board.get_piece(row, col)
        if piece is None:
            return None
        for dr, dc in DIRECTIONS:
            forward = self._dfs_count(row, col, dr, dc, piece)
            backward = self._dfs_count(row, col, -dr, -dc, piece)
            length = forward + backward + 1
            if length < WARNING_LENGTH or length >= WIN_LENGTH:
                continue
            open_ends = 0
            for step, sign in ((forward + 1, 1), (backward + 1, -1)):
                end_row, end_col = row + dr * step * sign, col + dc * step * sign
                if self.board.is_inside(end_row, end_col) and self.board.get_piece(end_row, end_col) is None:
                    open_ends += 1
            if open_ends:
                return "警告：已形成四连，再成一线即可获胜！"
        return None

    # ----- display -----
    def _style(self):
        return current_display_style(self.config_manager)

    def _show_status(self):
        print()
        print(self.board.render(self._style()))
        mover = self._side_to_move()
        symbol = SYMBOLS[mover]
        print(f"第 {len(self.history) + 1} 手 - 轮到 {self._player_for_side(mover).name} ({symbol})")

    def _print_help(self):
        print("指令：坐标落子（如 A10）| undo 悔棋（仅限最近一步）| forfeit 认输 | save 保存退出 | board 显示棋盘 | help 帮助")

    # ----- game flow -----
    def run(self):
        """Play the battle. Returns 'finished' or 'suspended'."""
        if self.recorder.game_id is None:
            self.recorder.start()
        else:
            self.recorder.log("resume", f"moves={len(self.history)}")
        self._print_help()
        while not self.finished:
            try:
                self._show_status()
                raw = input("> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                self._suspend()
                return "suspended"
            if self._handle_input(raw) == "suspended":
                return "suspended"
        return "finished"

    def _handle_input(self, raw):
        command = raw.lower()
        if command in SAVE_COMMANDS:
            self._suspend()
            return "suspended"
        if command in HELP_COMMANDS:
            self._print_help()
            return None
        if command in BOARD_COMMANDS:
            return None
        if command in UNDO_COMMANDS:
            self._undo()
            return None
        if command in FORFEIT_COMMANDS:
            self._forfeit()
            return None

        position = self._parse_position(raw)
        if position is None:
            print("坐标格式错误，请输入列字母加行号，例如 A10（列 A-O，行 1-15）。")
            return None
        row, col = position
        if not self._is_valid_move(row, col):
            print("非法落子：坐标超出棋盘范围，或该位置已是你自己的棋子。")
            return None

        side = self._side_to_move()
        self._place_stone(row, col, side)
        self.can_undo = True
        self.recorder.add_move(side, self._notation(row, col))

        if self._check_win(row, col):
            self._conclude(self._player_for_side(side), "五连获胜")
        elif self.board.is_full():
            self._conclude(None, "棋盘已满，和棋")
        else:
            warning = self._threat_warning(row, col)
            if warning:
                print(warning)
        return None

    def _undo(self):
        if not self.history:
            print("当前没有可以悔的棋。")
            return
        if not self.can_undo:
            print("只能撤销最近一步棋。")
            return
        entry = self._undo_last()
        self.recorder.undo_last_move()
        self.can_undo = False
        notation = self._notation(entry["row"], entry["col"])
        self.recorder.log("undo", f"{notation} by {entry['side']}")
        print(f"已撤销最近一步：{notation}")

    def _forfeit(self):
        mover = self._side_to_move()
        answer = input("确认认输？(y/n): ").strip().lower()
        if answer not in ("y", "yes"):
            print("已取消认输。")
            return
        loser = self._player_for_side(mover)
        self.recorder.log("forfeit", f"{loser.name} forfeited")
        self._conclude(self._player_for_side(self._opponent_side(mover)), "认输")

    def _suspend(self):
        self.recorder.flush()
        self.recorder.log("suspend", f"moves={len(self.history)}")
        print("对局已保存为未完成状态，可在「Continue Battle」中恢复。")

    def _conclude(self, winner, reason):
        self.winner = winner
        self.finished = True
        self.result_text = reason
        self.recorder.finish(winner.player_id if winner else None)
        print()
        print(self.board.render(self._style()))
        if winner:
            print(f"对局结束：{winner.name} 获胜（{reason}）")
        else:
            print(f"对局结束：{reason}")
