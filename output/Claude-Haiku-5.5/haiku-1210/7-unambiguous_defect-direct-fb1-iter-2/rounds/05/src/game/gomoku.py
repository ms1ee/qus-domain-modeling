"""Gomoku (five-in-a-row) battle module with DFS-based win and threat detection."""
import re
import time

from utils.console import prompt_text

BOARD_SIZE = 15
EMPTY, BLACK, WHITE = 0, 1, 2
SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
COLOR_LABELS = {BLACK: "黑子●", WHITE: "白子○"}
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
THREAT_LENGTH = 4
FLUSH_INTERVAL = 5
GAP_BY_STYLE = {"compact": " ", "standard": "  ", "expanded": "   "}
POSITION_PATTERN = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")
HELP_TEXT = (
    "命令: 坐标落子(如 H8) | undo/悔棋 (只能悔上一步) | forfeit/认输 | "
    "save/暂存退出 | help/帮助"
)


def normalize_piece(piece):
    """Map piece representations to EMPTY / BLACK / WHITE.

    Empty values (None, 0, '', '+', '.') clear the cell. White is recognised by
    2, '2', '○', 'W', 'O', 'white'. Any other non-empty value is treated as black.
    """
    if piece is None or piece is False:
        return EMPTY
    if isinstance(piece, str):
        stripped = piece.strip()
        if stripped in ("", "+", ".", "0"):
            return EMPTY
        if stripped in ("2", "○", "W", "w", "O", "o", "white", "WHITE"):
            return WHITE
        return BLACK
    if isinstance(piece, int):
        if piece == EMPTY:
            return EMPTY
        if piece == WHITE:
            return WHITE
        return BLACK
    return BLACK


def format_position(row, col):
    return f"{COLUMN_LETTERS[col]}{row + 1}"


def _opposite(color):
    return WHITE if color == BLACK else BLACK


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece (0-based row, col). None or 0 clears the cell."""
        self.grid[row][col] = normalize_piece(piece)

    def is_full(self):
        return all(cell != EMPTY for row in self.grid for cell in row)

    def render(self, style="standard"):
        gap = GAP_BY_STYLE.get(style, GAP_BY_STYLE["standard"])
        lines = ["    " + gap.join(COLUMN_LETTERS[:self.size])]
        for r in range(self.size):
            cells = gap.join(SYMBOLS[self.grid[r][c]] for c in range(self.size))
            lines.append(f"{r + 1:>3} {cells}")
            if style == "expanded" and r < self.size - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame:
    """A two-player gomoku match. Player1 plays black, player2 plays white."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard(BOARD_SIZE)
        self.moves = []              # list of (row, col, color)
        self.current_color = BLACK
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.result_reason = ""
        self._flushed_count = 0
        self._undo_allowed = False

    # ----- basic helpers -----------------------------------------------------
    def players_by_color(self):
        return {BLACK: self.player1, WHITE: self.player2}

    def current_player(self):
        return self.players_by_color()[self.current_color]

    def _style(self):
        return self.config.get_board_style() if self.config else "standard"

    def _parse_position(self, text):
        """Parse a coordinate like 'A10' into 0-based (row, col), or None."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.grid[row][col] == EMPTY

    def _collect_line(self, row, col, dr, dc, color):
        """DFS over same-colour stones connected to (row, col) along one line."""
        visited = {(row, col)}
        stack = [(row, col)]
        while stack:
            r, c = stack.pop()
            for sr, sc in ((dr, dc), (-dr, -dc)):
                nr, nc = r + sr, c + sc
                if (nr, nc) not in visited and self.board.in_bounds(nr, nc) \
                        and self.board.grid[nr][nc] == color:
                    visited.add((nr, nc))
                    stack.append((nr, nc))
        return visited

    def _check_win(self, row, col):
        color = self.board.get(row, col)
        if color in (None, EMPTY):
            return False
        for dr, dc in DIRECTIONS:
            if len(self._collect_line(row, col, dr, dc, color)) >= WIN_LENGTH:
                return True
        return False

    def find_threats(self, color):
        """Pre-check: lines of length >= 4 with an open end.

        Returns a list of (line_length, blocking_cells).
        """
        threats = []
        seen = set()
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                if self.board.grid[r][c] != color:
                    continue
                for dr, dc in DIRECTIONS:
                    if (r, c, dr, dc) in seen:
                        continue
                    line = self._collect_line(r, c, dr, dc, color)
                    for lr, lc in line:
                        seen.add((lr, lc, dr, dc))
                    if len(line) < THREAT_LENGTH:
                        continue
                    top = max(line, key=lambda p: p[0] * dr + p[1] * dc)
                    bottom = min(line, key=lambda p: p[0] * dr + p[1] * dc)
                    blocks = []
                    for cell in ((top[0] + dr, top[1] + dc), (bottom[0] - dr, bottom[1] - dc)):
                        if self._is_valid_move(*cell):
                            blocks.append(cell)
                    if blocks:
                        threats.append((len(line), blocks))
        return threats

    # ----- game lifecycle ----------------------------------------------------
    def start(self):
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, self.start_time
            )
            self._log("start", f"{self.player1.name}(黑) vs {self.player2.name}(白)")
        return self.game_id

    def restore(self, game_id, tokens, start_time=None):
        """Rebuild an unfinished game from cached move tokens (data recovery)."""
        self.game_id = game_id
        self.start_time = start_time
        for token in tokens:
            pos = self._parse_position(token)
            if pos is None or not self._is_valid_move(*pos):
                raise ValueError(f"无法恢复的走法记录: {token}")
            color = self.current_color
            self.board.place_piece(pos[0], pos[1], color)
            self.moves.append((pos[0], pos[1], color))
            self.current_color = _opposite(color)
        self._flushed_count = len(self.moves)
        self._undo_allowed = False

    def move_sequence(self):
        return ";".join(format_position(r, c) for r, c, _ in self.moves)

    def _log(self, operation, detail=""):
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, operation, detail)

    def _flush_pending(self):
        if self.game_id is None or self._flushed_count >= len(self.moves):
            return
        tokens = [format_position(r, c) for r, c, _ in self.moves[self._flushed_count:]]
        self.db.save_move_tokens(self.game_id, self._flushed_count, tokens)
        self._flushed_count = len(self.moves)

    def _finish(self, winner_color, reason):
        self.finished = True
        self.result_reason = reason
        self.winner = self.players_by_color()[winner_color] if winner_color is not None else None
        if self.game_id is not None:
            self._flush_pending()
            winner_id = self.winner.player_id if self.winner else None
            self.db.finish_game(
                self.game_id, winner_id, int(time.time()), len(self.moves),
                self.move_sequence(), reason,
            )
            self._log("finish", reason)

    # ----- actions -----------------------------------------------------------
    def make_move(self, row, col):
        if self.finished:
            return False, "对局已结束"
        if not self.board.in_bounds(row, col):
            return False, "坐标超出棋盘范围"
        if not self._is_valid_move(row, col):
            return False, "该位置已有棋子"
        self.start()
        color = self.current_color
        self.board.place_piece(row, col, color)
        self.moves.append((row, col, color))
        self._undo_allowed = True
        self._log("move", format_position(row, col))
        if self._check_win(row, col):
            self._finish(color, "five_in_a_row")
            return True, f"{self.players_by_color()[color].name} 五连获胜！"
        if self.board.is_full():
            self._finish(None, "draw")
            return True, "棋盘已满，和棋"
        self.current_color = _opposite(color)
        if len(self.moves) - self._flushed_count >= FLUSH_INTERVAL:
            self._flush_pending()
        return True, f"已落子 {format_position(row, col)}"

    def undo(self):
        """Undo only the last move, and only once per move."""
        if self.finished:
            return False, "对局已结束"
        if not self.moves:
            return False, "当前没有可以悔的棋"
        if not self._undo_allowed:
            return False, "只能悔上一步棋，且每步只能悔一次"
        row, col, color = self.moves.pop()
        self.board.place_piece(row, col, None)
        self.current_color = color
        self._undo_allowed = False
        if self._flushed_count > len(self.moves):
            self._flushed_count = len(self.moves)
            if self.game_id is not None:
                self.db.delete_moves_from(self.game_id, len(self.moves))
        self._log("undo", format_position(row, col))
        return True, f"已悔棋，撤销 {format_position(row, col)}"

    def forfeit(self, color=None):
        """Forfeit for the given colour (default: the side to move)."""
        if self.finished:
            return False, "对局已结束"
        loser = color if color is not None else self.current_color
        self._finish(_opposite(loser), "forfeit")
        return True, f"{self.players_by_color()[loser].name} 认输"

    def handle_command(self, text):
        """Process one line of user input. Returns (status, message)."""
        cmd = text.strip().lower()
        if not cmd:
            return "error", "请输入坐标（如 H8）或命令，输入 help 查看帮助"
        if cmd in ("undo", "悔棋", "u"):
            ok, msg = self.undo()
        elif cmd in ("forfeit", "resign", "认输"):
            ok, msg = self.forfeit()
        elif cmd in ("save", "exit", "暂存", "退出"):
            self._flush_pending()
            return "suspend", "对局已暂存，可在主菜单选择“继续对局”恢复。"
        elif cmd in ("help", "帮助", "h", "?"):
            return "ok", HELP_TEXT
        else:
            pos = self._parse_position(text)
            if pos is None:
                return "error", "坐标格式错误：请输入类似 A10 的坐标（列 A-O，行 1-15）"
            ok, msg = self.make_move(*pos)
        return ("ok" if ok else "error"), msg

    # ----- console loop ------------------------------------------------------
    def _print_status(self):
        if self.moves:
            row, col, color = self.moves[-1]
            print(f"上一步: {COLOR_LABELS[color]} {format_position(row, col)} (第{len(self.moves)}手)")
        opponent = _opposite(self.current_color)
        threats = self.find_threats(opponent)
        if threats:
            cells = sorted({format_position(r, c) for _, blocks in threats for r, c in blocks})
            print("!! 警告：对方存在活四/冲四威胁，需立即防守的位置: " + ", ".join(cells))

    def play(self):
        """Interactive console loop. Returns 'finished' or 'suspended'."""
        self.start()
        print(f"\n五子棋对局开始：{self.player1.name}(黑●) vs {self.player2.name}(白○)")
        print(HELP_TEXT)
        try:
            while not self.finished:
                print(self.board.render(self._style()))
                self._print_status()
                player = self.current_player()
                text = prompt_text(f"[{player.name}] {COLOR_LABELS[self.current_color]} 请落子> ")
                status, message = self.handle_command(text)
                print(message)
                if status == "suspend":
                    return "suspended"
        finally:
            self._flush_pending()
        print(self.board.render(self._style()))
        return "finished"
