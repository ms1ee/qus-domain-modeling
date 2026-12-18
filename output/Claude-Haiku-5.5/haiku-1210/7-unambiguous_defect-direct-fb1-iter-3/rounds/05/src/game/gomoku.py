"""Gomoku (five-in-a-row) battle module."""

import re
import time

BOARD_SIZE = 15
EMPTY = 0
BLACK = 1
WHITE = 2
PIECE_SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
SAVE_INTERVAL = 5
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
POSITION_PATTERN = re.compile(r"^([A-Oa-o])(\d{1,2})$")
RESULT_FINISHED = "finished"
RESULT_SUSPENDED = "suspended"


def _is_empty(value):
    """A cell is empty when it holds None or the EMPTY marker."""
    return value is None or value == EMPTY


class GomokuBoard:
    """15x15 board. grid[row][col] holds EMPTY (or None), BLACK or WHITE."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_full(self):
        return all(not _is_empty(cell) for line in self.grid for cell in line)

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        lines = ["    " + sep.join(COLUMN_LETTERS[:self.size])]
        for r in range(self.size):
            cells = [
                PIECE_SYMBOLS.get(self.grid[r][c], "●" if self.grid[r][c] else "+")
                if not _is_empty(self.grid[r][c]) else "+"
                for c in range(self.size)
            ]
            lines.append(f"{r + 1:>3} " + sep.join(cells))
            if style == "expanded":
                lines.append("")
        return "\n".join(lines)


class GomokuGame:
    """Two-player Gomoku match. Black (player1) moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard(BOARD_SIZE)
        self.moves = []            # list of (row, col, color)
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.message = ""
        self._undo_available = False

    # ------------------------------------------------------------------
    # Turn helpers
    # ------------------------------------------------------------------
    def current_color(self):
        return BLACK if len(self.moves) % 2 == 0 else WHITE

    def current_player(self):
        return self.player1 if self.current_color() == BLACK else self.player2

    def _player_of_color(self, color):
        return self.player1 if color == BLACK else self.player2

    # ------------------------------------------------------------------
    # Coordinates and validation
    # ------------------------------------------------------------------
    def _parse_position(self, text):
        """Parse a coordinate such as 'H8' into 0-based (row, col)."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return (row, col)

    @staticmethod
    def _format_position(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _is_valid_move(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        return _is_empty(self.board.get_piece(row, col))

    # ------------------------------------------------------------------
    # Victory detection (DFS along each line direction)
    # ------------------------------------------------------------------
    def _dfs_count(self, row, col, dr, dc, color):
        nr, nc = row + dr, col + dc
        if self.board.in_bounds(nr, nc) and self.board.get_piece(nr, nc) == color:
            return 1 + self._dfs_count(nr, nc, dr, dc, color)
        return 0

    def _line_lengths(self, row, col, color):
        lengths = []
        for dr, dc in DIRECTIONS:
            forward = self._dfs_count(row, col, dr, dc, color)
            backward = self._dfs_count(row, col, -dr, -dc, color)
            lengths.append(1 + forward + backward)
        return lengths

    def _check_win(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        color = self.board.get_piece(row, col)
        if _is_empty(color):
            return False
        return max(self._line_lengths(row, col, color)) >= WIN_LENGTH

    def _winning_points(self, color):
        """Pre-check: empty points where `color` would complete five in a row."""
        points = []
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                if not self._is_valid_move(r, c):
                    continue
                self.board.place_piece(r, c, color)
                won = self._check_win(r, c)
                self.board.place_piece(r, c, EMPTY)
                if won:
                    points.append((r, c))
        return points

    # ------------------------------------------------------------------
    # Persistence helpers
    # ------------------------------------------------------------------
    def move_sequence(self):
        return " ".join(self._format_position(r, c) for r, c, _ in self.moves)

    def _log(self, action, detail=""):
        if self.game_id is not None:
            self.db_manager.log_operation(self.game_id, action, detail)

    def start_new(self):
        self.start_time = int(time.time())
        self.game_id = self.db_manager.create_game_record(
            "gomoku", self.player1.player_id, self.player2.player_id, self.start_time
        )
        self._log("start", f"{self.player1.name}(黑) vs {self.player2.name}(白)")
        self.config_manager.add_active_game(self.game_id)

    def restore(self, game_id, start_time, move_tokens):
        """Rebuild an unfinished battle from stored move tokens."""
        self.game_id = game_id
        self.start_time = start_time
        self.board = GomokuBoard(BOARD_SIZE)
        self.moves = []
        self.finished = False
        self.winner = None
        for token in move_tokens:
            pos = self._parse_position(token)
            if pos is None or not self._is_valid_move(*pos):
                raise ValueError(f"Invalid stored move: {token}")
            self._apply_move(*pos)
        self._undo_available = False
        self._log("restore", f"resumed after {len(self.moves)} moves")

    def save_progress(self):
        if self.game_id is None or self.finished:
            return
        self.db_manager.update_game_progress(self.game_id, len(self.moves), self.move_sequence())

    def _finish(self, winner):
        self.finished = True
        self.winner = winner
        if self.game_id is None:
            return
        winner_id = winner.player_id if winner is not None else None
        end_time = int(time.time())
        self.db_manager.finish_game(
            self.game_id, winner_id, end_time, len(self.moves), self.move_sequence()
        )
        result = winner.name if winner is not None else "平局"
        self._log("finish", f"result={result}")
        self.config_manager.remove_active_game(self.game_id)

    # ------------------------------------------------------------------
    # Move operations
    # ------------------------------------------------------------------
    def _apply_move(self, row, col):
        color = self.current_color()
        self.board.place_piece(row, col, color)
        self.moves.append((row, col, color))

    def make_move(self, row, col):
        """Place the current player's piece. Returns True if the move was accepted."""
        if self.finished:
            self.message = "对局已结束。"
            return False
        if not self._is_valid_move(row, col):
            self.message = "该位置无效或已有棋子。"
            return False
        if self.game_id is None:
            self.start_new()
        mover = self.current_player()
        color = self.current_color()
        self._apply_move(row, col)
        self._undo_available = True
        pos_text = self._format_position(row, col)
        self._log("move", f"{mover.name} {pos_text}")
        self.message = f"{mover.name} 落子 {pos_text}。"

        if self._check_win(row, col):
            self._finish(mover)
            self.message = f"五连成功！{mover.name} 获胜。"
            return True
        if self.board.is_full():
            self._finish(None)
            self.message = "棋盘已满，本局平局。"
            return True

        opponent_color = WHITE if color == BLACK else BLACK
        threats = self._winning_points(opponent_color)
        if threats:
            points = ", ".join(self._format_position(r, c) for r, c in threats[:5])
            self.message += f" ⚠ 对手下一手可在 {points} 形成五连，请注意防守！"
        if len(self.moves) % SAVE_INTERVAL == 0:
            self.save_progress()
        return True

    def undo(self):
        """Undo only the last move. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self.moves or not self._undo_available:
            return False, "只能撤销上一步棋，且每步只能撤销一次。"
        row, col, _ = self.moves.pop()
        self.board.place_piece(row, col, EMPTY)
        self._undo_available = False
        pos_text = self._format_position(row, col)
        self._log("undo", pos_text)
        self.save_progress()
        return True, f"已撤销上一步 {pos_text}。"

    def forfeit(self):
        """The player to move gives up; the opponent wins."""
        if self.finished:
            return
        loser = self.current_player()
        winner = self.player2 if loser is self.player1 else self.player1
        self._log("forfeit", f"{loser.name} forfeited")
        self.message = f"{loser.name} 认输，{winner.name} 获胜。"
        self._finish(winner)

    # ------------------------------------------------------------------
    # Interactive loop
    # ------------------------------------------------------------------
    def _show(self):
        style = self.config_manager.get_board_style()
        print()
        print(f"●黑：{self.player1.name}    ○白：{self.player2.name}    已下 {len(self.moves)} 手")
        print(self.board.render(style))
        if not self.finished:
            symbol = "●" if self.current_color() == BLACK else "○"
            print(f"轮到：{self.current_player().name}（{symbol}）")

    def _print_help(self):
        print("指令：坐标(如 H8, 列A-O, 行1-15) | undo 撤销上一步 | forfeit 认输 | quit 保存并返回菜单 | help 帮助")

    def run(self):
        if self.game_id is None:
            self.start_new()
        print("五子棋对局开始！输入 help 查看指令。")
        while not self.finished:
            self._show()
            prompt = f"[{self.current_player().name}] 请输入坐标: "
            try:
                text = input(prompt).strip()
            except (EOFError, KeyboardInterrupt):
                print()
                self.save_progress()
                print("对局已自动保存，可稍后通过“继续对局”恢复。")
                return RESULT_SUSPENDED
            if not text:
                continue
            lowered = text.lower()
            if lowered in ("quit", "exit", "q", "menu"):
                self.save_progress()
                print("对局已保存，可稍后通过“继续对局”恢复。")
                return RESULT_SUSPENDED
            if lowered in ("undo", "u"):
                _, msg = self.undo()
                print(msg)
                continue
            if lowered in ("forfeit", "resign", "giveup"):
                self.forfeit()
                print(self.message)
                continue
            if lowered in ("help", "h", "?"):
                self._print_help()
                continue
            pos = self._parse_position(text)
            if pos is None:
                print("坐标格式错误，请输入类似 H8 的坐标（列 A-O，行 1-15）。")
                continue
            if not self._is_valid_move(*pos):
                print("该位置无效或已有棋子，请重新选择。")
                continue
            self.make_move(*pos)
            print(self.message)

        self._show()
        if self.winner is not None:
            print(f"对局结束：{self.winner.name} 获胜！")
        else:
            print("对局结束：平局。")
        return RESULT_FINISHED
