"""Gomoku (five-in-a-row) battle module."""

import re
import time

BOARD_SIZE = 15
EMPTY = 0
BLACK = 1
WHITE = 2
PIECE_SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
CELL_GAPS = {"compact": 0, "standard": 1, "expanded": 2}
POSITION_PATTERN = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")

HELP_TEXT = (
    "命令说明：\n"
    "  坐标落子：输入列字母+行号，例如 H8（列 A-O，行 1-15）\n"
    "  undo    ：悔棋（仅可撤销上一手）\n"
    "  forfeit ：认输\n"
    "  pause   ：暂存对局并返回主菜单（可在“继续对局”中恢复）\n"
    "  help    ：显示本帮助"
)


class GomokuBoard:
    """15x15 Gomoku board. grid[row][col] holds EMPTY, BLACK or WHITE."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece (None clears the cell). Returns the previous cell value."""
        previous = self.grid[row][col]
        self.grid[row][col] = EMPTY if piece is None else piece
        return previous

    def is_full(self):
        return all(cell != EMPTY for line in self.grid for cell in line)

    def render(self, style="standard"):
        gap = " " * CELL_GAPS.get(style, 1)
        lines = ["   " + gap.join(chr(ord("A") + c) for c in range(self.size))]
        for r in range(self.size):
            cells = [PIECE_SYMBOLS[self.grid[r][c]] for c in range(self.size)]
            lines.append("%2d " % (r + 1) + gap.join(cells))
        return "\n".join(lines)


class GomokuGame:
    """Two-player Gomoku match. Player1 plays black (moves first), player2 plays white."""

    GAME_TYPE = "gomoku"
    SAVE_INTERVAL = 5
    WIN_LENGTH = 5

    def __init__(self, player1, player2, db_manager, config_manager, game_id=None):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard(BOARD_SIZE)
        self.game_id = game_id
        self.history = []
        self.operations = []
        self.winner = None
        self.result = None
        self.finished = False
        self._can_undo = False

    # ------------------------------------------------------------------
    # state helpers
    # ------------------------------------------------------------------
    def current_piece(self):
        return BLACK if len(self.history) % 2 == 0 else WHITE

    def current_player(self):
        return self.player1 if self.current_piece() == BLACK else self.player2

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def _show_board(self):
        print(self.board.render(self._style()))

    def _log(self, text):
        self.operations.append(text)
        if self.game_id is not None:
            self.db_manager.log_operation(self.game_id, text)

    def _notation_of(self, row, col):
        return "%s%d" % (chr(ord("A") + col), row + 1)

    # ------------------------------------------------------------------
    # coordinate and validity checks
    # ------------------------------------------------------------------
    def _parse_position(self, text):
        """Parse 'A10' style text into 0-based (row, col). Returns None if invalid."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        """Bounds check plus non-repeated move check: the target cell must be empty."""
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get(row, col) == EMPTY

    def _is_placeable(self, row, col):
        """Bounds check plus repeat check. Replacing an opponent's piece is allowed,
        placing the same colour piece again is not."""
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get(row, col) != self.current_piece()

    # ------------------------------------------------------------------
    # DFS based line analysis
    # ------------------------------------------------------------------
    def _dfs_walk(self, row, col, dr, dc, piece):
        """Walk along a direction counting consecutive same pieces.

        Returns (count, (end_row, end_col)) where end is the first cell not matching.
        """
        nr, nc = row + dr, col + dc
        if self.board.in_bounds(nr, nc) and self.board.get(nr, nc) == piece:
            count, end = self._dfs_walk(nr, nc, dr, dc, piece)
            return count + 1, end
        return 0, (nr, nc)

    def _check_win(self, row, col):
        """True if the piece at (row, col) forms a five-or-longer line."""
        piece = self.board.get(row, col)
        if piece == EMPTY:
            return False
        for dr, dc in DIRECTIONS:
            forward, _ = self._dfs_walk(row, col, dr, dc, piece)
            backward, _ = self._dfs_walk(row, col, -dr, -dc, piece)
            if 1 + forward + backward >= self.WIN_LENGTH:
                return True
        return False

    def _threat_warning(self, row, col):
        """Pre-check for four-in-a-row (advanced warning) and open three."""
        piece = self.board.get(row, col)
        for dr, dc in DIRECTIONS:
            forward, fend = self._dfs_walk(row, col, dr, dc, piece)
            backward, bend = self._dfs_walk(row, col, -dr, -dc, piece)
            count = 1 + forward + backward
            open_ends = 0
            for r, c in (fend, bend):
                if self.board.in_bounds(r, c) and self.board.get(r, c) == EMPTY:
                    open_ends += 1
            if count >= 4 and open_ends >= 1:
                return "警告：已形成四连，下一手有可能连成五子！"
            if count == 3 and open_ends == 2:
                return "提示：出现活三，注意防守。"
        return None

    # ------------------------------------------------------------------
    # moves
    # ------------------------------------------------------------------
    def _apply_move(self, row, col):
        piece = self.current_piece()
        player = self.current_player()
        previous = self.board.place_piece(row, col, piece)
        entry = {
            "row": row,
            "col": col,
            "piece": piece,
            "previous": previous,
            "notation": self._notation_of(row, col),
            "player": player,
        }
        self.history.append(entry)
        self._can_undo = True
        return entry

    def _save_moves(self):
        if self.game_id is None:
            return
        self.db_manager.save_moves(self.game_id, [e["notation"] for e in self.history])

    def _create_record(self):
        start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, start_time
        )
        self._log("开始对局：黑方 %s，白方 %s" % (self.player1.name, self.player2.name))

    def replay(self, notations):
        """Rebuild the board from stored move notations (used when resuming a game)."""
        for text in notations:
            position = self._parse_position(text)
            if position is None or not self._is_placeable(*position):
                continue
            self._apply_move(*position)

    def make_move(self, row, col):
        """Apply a validated move, checking win/draw and threats. Returns True."""
        entry = self._apply_move(row, col)
        player = entry["player"]
        self._log("%s 落子 %s" % (player.name, entry["notation"]))
        if self._check_win(row, col):
            self._show_board()
            print("恭喜 %s 连成五子获胜！" % player.name)
            self._finish(player, "win")
            return True
        if self.board.is_full():
            self._show_board()
            print("棋盘已满，对局平局。")
            self._finish(None, "draw")
            return True
        if len(self.history) % self.SAVE_INTERVAL == 0:
            self._save_moves()
        self._show_board()
        warning = self._threat_warning(row, col)
        if warning:
            print(warning)
        return True

    def undo(self):
        """Undo only the last move."""
        if not self._can_undo or not self.history:
            print("当前无法悔棋：仅可撤销上一手。")
            return False
        entry = self.history.pop()
        self.board.place_piece(entry["row"], entry["col"], entry["previous"])
        self._can_undo = False
        self._log("撤销 %s 的落子 %s" % (entry["player"].name, entry["notation"]))
        self._save_moves()
        self._show_board()
        return True

    def forfeit(self):
        loser = self.current_player()
        winner = self.player2 if loser.player_id == self.player1.player_id else self.player1
        self._log("%s 认输" % loser.name)
        print("%s 认输，%s 获胜。" % (loser.name, winner.name))
        self._finish(winner, "forfeit")
        return winner

    def _finish(self, winner, result):
        self.finished = True
        self.winner = winner
        self.result = result
        self._log("对局结束，结果：%s" % result)
        if self.game_id is not None:
            notations = [e["notation"] for e in self.history]
            self._save_moves()
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                time.time(),
                len(notations),
                notations,
                result=result,
            )

    def pause(self):
        """Store the unfinished game so it can be resumed later."""
        if self.game_id is not None and not self.finished:
            self._log("暂停对局")
            self._save_moves()
            print("对局已暂存，可在【继续对局】中恢复。")

    # ------------------------------------------------------------------
    # interactive loop
    # ------------------------------------------------------------------
    def play(self):
        if self.game_id is None:
            self._create_record()
        else:
            print("继续未完成的五子棋对局。")
        print("五子棋对局：黑方 %s  vs  白方 %s" % (self.player1.name, self.player2.name))
        self._show_board()
        while not self.finished:
            player = self.current_player()
            color = "黑" if self.current_piece() == BLACK else "白"
            try:
                raw = input("[%s方 %s] 请落子(如 H8)或输入命令: " % (color, player.name))
            except (EOFError, KeyboardInterrupt):
                print()
                self.pause()
                return None
            text = raw.strip()
            command = text.lower()
            if not command:
                continue
            if command == "help":
                print(HELP_TEXT)
                continue
            if command in ("pause", "exit", "quit"):
                self.pause()
                return None
            if command == "undo":
                self.undo()
                continue
            if command in ("forfeit", "giveup", "surrender"):
                self.forfeit()
                continue
            position = self._parse_position(text)
            if position is None:
                print("坐标格式错误！请使用“字母+数字”，如 H8，范围 A1-O15。")
                continue
            if not self._is_placeable(*position):
                print("无效落子：该位置已是同色棋子。")
                continue
            self.make_move(*position)
        return self.winner
