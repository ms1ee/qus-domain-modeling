"""Gomoku (five-in-a-row) battle module: board, rules and interactive play loop."""

import re
import time

BOARD_SIZE = 15
EMPTY = 0
BLACK = 1
WHITE = 2
PIECE_SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
WARNING_LENGTH = 4
ADVANCED_LENGTH = 3
FLUSH_INTERVAL = 5
UNDO_COMMANDS = ("undo", "悔棋")
FORFEIT_COMMANDS = ("forfeit", "认输")
PAUSE_COMMANDS = ("quit", "exit", "pause", "暂停")
HELP_COMMANDS = ("help", "?", "帮助")
LOG_COMMANDS = ("log", "日志")
SPACING = {"compact": "", "standard": " ", "expanded": "   "}
_POSITION_RE = re.compile(r"^([A-Oa-o])(\d{1,2})$")


def normalize_piece(piece):
    """Accept 0/1/2, 'B'/'W', '●'/'○' or None and return EMPTY, BLACK or WHITE."""
    if piece is None:
        return EMPTY
    if isinstance(piece, bool):
        raise ValueError(f"invalid piece: {piece!r}")
    if isinstance(piece, int):
        if piece in (EMPTY, BLACK, WHITE):
            return piece
        raise ValueError(f"invalid piece: {piece!r}")
    if isinstance(piece, str):
        text = piece.strip()
        upper = text.upper()
        if text in ("", "+", ".", "0") or upper == "EMPTY":
            return EMPTY
        if upper in ("1", "B", "BLACK", "●"):
            return BLACK
        if upper in ("2", "W", "WHITE", "○"):
            return WHITE
    raise ValueError(f"invalid piece: {piece!r}")


def _opponent(color):
    return WHITE if color == BLACK else BLACK


class GomokuBoard:
    """15x15 board. grid[row][col] holds EMPTY, BLACK or WHITE."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of board: ({row}, {col})")
        self.grid[row][col] = normalize_piece(piece)

    def is_full(self):
        return all(cell != EMPTY for line in self.grid for cell in line)

    def _dfs_count(self, row, col, dr, dc, color):
        """Depth-first walk counting consecutive stones of `color` along a direction."""
        if not self.in_bounds(row, col) or self.grid[row][col] != color:
            return 0
        return 1 + self._dfs_count(row + dr, col + dc, dr, dc, color)

    def line_length(self, row, col):
        """Longest line through (row, col) in any of the four directions."""
        color = self.grid[row][col]
        if color == EMPTY:
            return 0
        best = 1
        for dr, dc in DIRECTIONS:
            forward = self._dfs_count(row + dr, col + dc, dr, dc, color)
            backward = self._dfs_count(row - dr, col - dc, -dr, -dc, color)
            best = max(best, 1 + forward + backward)
        return best

    def render(self, style="standard"):
        spacing = SPACING.get(style, SPACING["standard"])
        header = "   " + spacing.join(chr(ord("A") + c) for c in range(self.size))
        lines = [header]
        for r in range(self.size):
            symbols = [PIECE_SYMBOLS[self.grid[r][c]] for c in range(self.size)]
            lines.append(f"{r + 1:>2} " + spacing.join(symbols))
            if style == "expanded" and r < self.size - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame:
    """One gomoku match. Player1 plays black and moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard()
        self.moves = []            # list of (row, col)
        self.current_color = BLACK
        self.game_id = None
        self.finished = False
        self.winner = None
        self.operation_log = []
        self._last_move = None     # (row, col, previous_piece, color) for undo
        self._last_warning = ""
        self._unsaved_moves = 0

    # ----- helpers -----
    def player_for_color(self, color):
        return self.player1 if color == BLACK else self.player2

    def move_sequence(self):
        return ";".join(f"{row},{col}" for row, col in self.moves)

    def _coord(self, row, col):
        return f"{chr(ord('A') + col)}{row + 1}"

    def _style(self):
        if self.config is None:
            return "standard"
        return self.config.get_board_style()

    def _log(self, action, detail, persist=True):
        self.operation_log.append(f"第{len(self.moves)}手 {action}: {detail}")
        if persist and self.game_id is not None:
            self.db.log_operation(self.game_id, len(self.moves), f"{action}: {detail}")

    # ----- lifecycle -----
    def start(self):
        if self.game_id is None:
            self.game_id = self.db.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, int(time.time())
            )
            self._log("开局", "对局开始")
        return self.game_id

    def resume(self, game_id, move_sequence):
        """Rebuild the board from a stored move sequence (crash recovery)."""
        self.game_id = game_id
        for token in [t for t in (move_sequence or "").split(";") if t]:
            try:
                row_text, col_text = token.split(",")
                row, col = int(row_text), int(col_text)
            except ValueError as exc:
                raise ValueError(f"无法解析的落子记录: {token}") from exc
            if not self.make_move(row, col, persist=False):
                raise ValueError(f"落子记录不合法: {token}")
        self._unsaved_moves = 0
        self._last_move = self._last_move  # keep last move for undo after resume
        self._log("恢复", "对局从存档恢复", persist=False)

    def save_progress(self):
        """Flush the in-memory move cache to the database."""
        if self.game_id is None or self.finished:
            return
        self.db.save_progress(self.game_id, len(self.moves), self.move_sequence())
        self._unsaved_moves = 0

    def _after_move_persist(self):
        self._unsaved_moves += 1
        if self._unsaved_moves >= FLUSH_INTERVAL:
            self.save_progress()

    def _finish(self, winner, persist=True):
        self.finished = True
        self.winner = winner
        if persist and self.game_id is not None:
            self.db.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                int(time.time()),
                len(self.moves),
                self.move_sequence(),
            )
            self._unsaved_moves = 0

    # ----- rules -----
    def _parse_position(self, text):
        if text is None:
            return None
        match = _POSITION_RE.match(text.strip())
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not self.board.in_bounds(row, col):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        """Bounds check; the same colour may not be placed twice on one point.

        Placing on an opponent's stone is allowed and replaces that stone.
        """
        if self.finished or not self.board.in_bounds(row, col):
            return False
        return self.board.get(row, col) != self.current_color

    def _check_win(self, row, col):
        return self.board.line_length(row, col) >= WIN_LENGTH

    def _warning_for(self, length):
        if WARNING_LENGTH <= length < WIN_LENGTH:
            return "四连警告：再落一子即可形成五连！"
        if length == ADVANCED_LENGTH:
            return "活三提示：注意防守。"
        return ""

    def make_move(self, row, col, persist=True):
        if not self._is_valid_move(row, col):
            return False
        color = self.current_color
        previous = self.board.get(row, col)
        self.board.place_piece(row, col, color)
        self.moves.append((row, col))
        self._last_move = (row, col, previous, color)
        symbol = PIECE_SYMBOLS[color]
        self._log("落子", f"{symbol}{self._coord(row, col)}", persist)
        self._last_warning = self._warning_for(self.board.line_length(row, col))
        if self._check_win(row, col):
            self._finish(self.player_for_color(color), persist)
        elif self.board.is_full():
            self._finish(None, persist)
        else:
            self.current_color = _opponent(color)
            if persist:
                self._after_move_persist()
        return True

    def undo(self):
        """Undo only the last move."""
        if self.finished or self._last_move is None:
            return False
        row, col, previous, color = self._last_move
        self.board.place_piece(row, col, previous)
        self.moves.pop()
        self.current_color = color
        self._last_move = None
        self._last_warning = ""
        self._log("悔棋", f"撤销{self._coord(row, col)}")
        self.save_progress()
        return True

    def forfeit(self):
        if self.finished:
            return False
        loser = self.current_color
        self._log("认输", f"{self.player_for_color(loser).name}认输")
        self._finish(self.player_for_color(_opponent(loser)), True)
        return True

    # ----- interaction -----
    def play(self):
        """Run the interactive loop. Returns the winner, or None if paused or drawn."""
        self.start()
        style = self._style()
        print(f"五子棋对局：● {self.player1.name}（黑，先手） vs ○ {self.player2.name}（白）")
        print("输入坐标落子（如 H8）；undo 悔棋（仅一步），forfeit 认输，quit 暂停保存，"
              "help 帮助，log 查看操作日志。")
        try:
            while not self.finished:
                print(self.board.render(style))
                side = self.player_for_color(self.current_color)
                print(f"当前回合：{side.name}（{PIECE_SYMBOLS[self.current_color]}）")
                if self._last_warning:
                    print(self._last_warning)
                raw = input("请输入落子坐标，或命令: ").strip()
                command = raw.lower()
                if command in PAUSE_COMMANDS:
                    self.save_progress()
                    print("对局已暂停，进度已保存。")
                    return None
                if command in UNDO_COMMANDS:
                    if not self.undo():
                        print("当前无法悔棋（只能撤销上一步）。")
                    continue
                if command in FORFEIT_COMMANDS:
                    self.forfeit()
                    continue
                if command in HELP_COMMANDS:
                    print("坐标示例：H8（列 A-O，行 1-15）。")
                    continue
                if command in LOG_COMMANDS:
                    for entry in self.operation_log[-10:]:
                        print(entry)
                    continue
                position = self._parse_position(raw)
                if position is None:
                    print("坐标格式错误或超出棋盘，请输入如 H8 的坐标。")
                    continue
                if not self._is_valid_move(*position):
                    print("该位置已有同色棋子，不能重复落子。")
                    continue
                self.make_move(*position)
        except (EOFError, KeyboardInterrupt):
            self.save_progress()
            print("\n输入中断，对局已暂停保存。")
            return None
        print(self.board.render(style))
        if self.winner is not None:
            print(f"对局结束！胜者：{self.winner.name}")
        else:
            print("对局结束：平局。")
        return self.winner
