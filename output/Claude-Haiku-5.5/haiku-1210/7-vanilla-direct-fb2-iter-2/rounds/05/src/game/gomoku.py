"""Gomoku (five-in-a-row) battle module."""
import re
import time

BOARD_SIZE = 15
BLACK = 1
WHITE = 2
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○", None: "+"}
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SPACING = {"compact": 1, "standard": 2, "expanded": 3}
POSITION_PATTERN = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        spacing = SPACING.get(style, SPACING["standard"])
        header = "".join(COLUMN_LETTERS[c].ljust(spacing) for c in range(self.size))
        lines = ["   " + header.rstrip()]
        for r in range(self.size):
            cells = "".join(PIECE_SYMBOLS[self.grid[r][c]].ljust(spacing) for c in range(self.size))
            lines.append("%2d " % (r + 1) + cells.rstrip())
        return "\n".join(lines)


class GomokuGame:
    WIN_LENGTH = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1  # plays black, moves first
        self.player2 = player2  # plays white
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard()
        self.history = []  # list of (row, col, piece)
        self.move_strings = []
        self.game_id = None
        self.operation_log = []
        self.finished = False
        self.winner = None
        self.can_undo = False

    # ----- basic helpers -----
    @property
    def total_moves(self):
        return len(self.history)

    def current_piece(self):
        return BLACK if len(self.history) % 2 == 0 else WHITE

    def player_for_piece(self, piece):
        return self.player1 if piece == BLACK else self.player2

    def _style(self):
        if self.config is None:
            return "standard"
        return getattr(self.config, "board_style", "standard")

    def _format_coord(self, row, col):
        return "%s%d" % (COLUMN_LETTERS[col], row + 1)

    def _log(self, text):
        self.operation_log.append("%s %s" % (time.strftime("%H:%M:%S"), text))

    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not self.board.in_bounds(row, col):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        return self.board.grid[row][col] is None

    # ----- victory detection (DFS along each line) -----
    def _dfs_count(self, row, col, dr, dc, piece):
        r, c = row + dr, col + dc
        if not self.board.in_bounds(r, c) or self.board.grid[r][c] != piece:
            return 0
        return 1 + self._dfs_count(r, c, dr, dc, piece)

    def _line_info(self, row, col, dr, dc):
        piece = self.board.grid[row][col]
        forward = self._dfs_count(row, col, dr, dc, piece)
        backward = self._dfs_count(row, col, -dr, -dc, piece)
        count = 1 + forward + backward
        open_ends = 0
        fr, fc = row + dr * (forward + 1), col + dc * (forward + 1)
        if self.board.in_bounds(fr, fc) and self.board.grid[fr][fc] is None:
            open_ends += 1
        br, bc = row - dr * (backward + 1), col - dc * (backward + 1)
        if self.board.in_bounds(br, bc) and self.board.grid[br][bc] is None:
            open_ends += 1
        return count, open_ends

    def _check_win(self, row, col):
        if self.board.grid[row][col] is None:
            return False
        for dr, dc in DIRECTIONS:
            count, _ = self._line_info(row, col, dr, dc)
            if count >= self.WIN_LENGTH:
                return True
        return False

    def threat_warnings(self, row, col):
        """Pre-check for fours and open threes created by the piece at (row, col)."""
        messages = []
        if self.board.grid[row][col] is None:
            return messages
        for dr, dc in DIRECTIONS:
            count, open_ends = self._line_info(row, col, dr, dc)
            if count == 4 and open_ends == 2:
                messages.append("警告：形成活四，下一手即可五连，必须立即防守！")
            elif count == 4 and open_ends == 1:
                messages.append("提示：形成冲四，对方需立即应对。")
            elif count == 3 and open_ends == 2:
                messages.append("注意：形成活三，可能发展为活四。")
        return messages

    # ----- move handling -----
    def make_move(self, row, col):
        if self.finished or not self._is_valid_move(row, col):
            return False
        piece = self.current_piece()
        player = self.player_for_piece(piece)
        self.board.place_piece(row, col, piece)
        self.history.append((row, col, piece))
        self.move_strings.append(self._format_coord(row, col))
        self.can_undo = True
        self._log("%s 落子 %s" % (player.name, self._format_coord(row, col)))
        return True

    def undo_last(self):
        """Undo only the most recent move."""
        if not self.history or not self.can_undo or self.finished:
            return False
        row, col, piece = self.history.pop()
        self.board.place_piece(row, col, None)
        coord = self.move_strings.pop()
        self.can_undo = False
        self._log("悔棋 撤销 %s" % coord)
        return True

    def forfeit(self):
        opponent_piece = WHITE if self.current_piece() == BLACK else BLACK
        winner = self.player_for_piece(opponent_piece)
        self._log("%s 认输" % self.player_for_piece(self.current_piece()).name)
        self._finish(winner, "forfeit")
        return winner

    def _finish(self, winner, result):
        self.finished = True
        self.winner = winner
        self._log("对局结束: %s" % result)
        if self.game_id is not None:
            winner_id = winner.player_id if winner is not None else None
            self.db.finish_game(
                self.game_id,
                winner_id,
                time.time(),
                len(self.history),
                ";".join(self.move_strings),
                result,
            )

    # ----- persistence -----
    def start(self):
        if self.game_id is None:
            self.game_id = self.db.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, time.time()
            )
        return self.game_id

    def save_progress(self):
        if self.game_id is not None and not self.finished:
            self.db.save_progress(self.game_id, len(self.history), ";".join(self.move_strings))

    def restore(self, game_id, move_strings):
        """Rebuild an unfinished game from its stored move list."""
        self.game_id = game_id
        for text in move_strings:
            pos = self._parse_position(text)
            if pos is None or not self._is_valid_move(*pos):
                raise ValueError("无效走法: %s" % text)
            self.make_move(*pos)
        self.can_undo = False

    # ----- interaction loop -----
    def _show_status(self, output_func):
        output_func(self.board.render(self._style()))
        piece = self.current_piece()
        player = self.player_for_piece(piece)
        symbol = "●黑方" if piece == BLACK else "○白方"
        output_func("第 %d 手 | 当前回合: %s（%s）" % (len(self.history) + 1, player.name, symbol))

    def run(self, input_func=input, output_func=print):
        """Runs the interactive loop. Returns 'finished' or 'suspended'."""
        self.start()
        while not self.finished:
            self._show_status(output_func)
            text = input_func("请输入落子坐标(如 A10)，u=悔棋，q=认输，b=暂存并返回菜单: ").strip()
            cmd = text.lower()
            if cmd == "b":
                self.save_progress()
                output_func("对局已暂存，可在'继续对局'中恢复。")
                return "suspended"
            if cmd == "q":
                forfeiter = self.player_for_piece(self.current_piece())
                self.forfeit()
                output_func("%s 认输，对方获胜。" % forfeiter.name)
                return "finished"
            if cmd == "u":
                if self.undo_last():
                    output_func("已悔棋。")
                else:
                    output_func("当前无法悔棋（只能撤销上一步）。")
                continue
            pos = self._parse_position(text)
            if pos is None:
                output_func("坐标格式错误，请输入如 A10 的格式（列A-O，行1-15）。")
                continue
            row, col = pos
            if not self._is_valid_move(row, col):
                output_func("该位置已有棋子，不能重复落子。")
                continue
            piece = self.current_piece()
            player = self.player_for_piece(piece)
            self.make_move(row, col)
            if self._check_win(row, col):
                self._finish(player, "win")
                output_func("%s 连成五子，获胜！" % player.name)
                break
            if self.board.is_full():
                self._finish(None, "draw")
                output_func("棋盘已满，本局平局。")
                break
            if len(self.history) % 5 == 0:
                self.save_progress()
            for message in self.threat_warnings(row, col):
                output_func(message)
        return "finished"
