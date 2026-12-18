"""Gomoku (five-in-a-row) battle module on a 15x15 board."""
import re

from game.base import BaseGame

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
SYMBOLS = {BLACK: "●", WHITE: "○", None: "+"}
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
COORD_RE = re.compile(r"^([A-O])\s*(\d{1,2})$")
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
HELP_TEXT = (
    "命令说明:\n"
    "  坐标落子   输入如 H8（字母A-O为列，数字1-15为行）\n"
    "  *坐标      覆盖已有棋子，例如 *H8\n"
    "  undo/u     悔棋（仅可撤销上一手，且只能撤销一次）\n"
    "  forfeit/f  认输\n"
    "  quit/q     保存并返回主菜单\n"
    "  help/h     显示帮助"
)


class GomokuBoard:
    """15x15 Gomoku board. grid[row][col] holds 'B', 'W' or None."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_inside(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        header = "   " + sep.join(chr(ord("A") + c) for c in range(self.size))
        lines = [header]
        for r in range(self.size):
            cells = sep.join(SYMBOLS[self.grid[r][c]] for c in range(self.size))
            lines.append(f"{r + 1:>2} {cells}")
        return "\n".join(lines)


class GomokuGame(BaseGame):
    """Two-player Gomoku battle. Player1 plays black (first), player2 plays white."""

    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)
        self.history = []  # (row, col, color, replaced_piece)
        self.can_undo = False

    # ----- turn helpers -----
    def current_color(self):
        return BLACK if len(self.move_tokens) % 2 == 0 else WHITE

    def current_player(self):
        return self.player1 if self.current_color() == BLACK else self.player2

    @staticmethod
    def _coord_text(row, col):
        return f"{chr(ord('A') + col)}{row + 1}"

    # ----- validation -----
    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into 0-based (row, col); None if invalid."""
        if not isinstance(text, str):
            return None
        match = COORD_RE.match(text.strip().upper())
        if not match:
            return None
        row = int(match.group(2)) - 1
        col = ord(match.group(1)) - ord("A")
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col, allow_replace=False):
        if not self.board.is_inside(row, col):
            return False
        if self.board.get_piece(row, col) is None:
            return True
        return bool(allow_replace)

    # ----- win / threat detection (DFS) -----
    def _dfs_run(self, row, col, dr, dc, color, remaining):
        """Count consecutive same-colour stones from (row, col) in one direction via DFS."""
        r, c = row + dr, col + dc
        if remaining == 0 or not self.board.is_inside(r, c):
            return 0
        if self.board.get_piece(r, c) != color:
            return 0
        return 1 + self._dfs_run(r, c, dr, dc, color, remaining - 1)

    def _line_length(self, row, col, dr, dc, color):
        return 1 + self._dfs_run(row, col, dr, dc, color, 4) + self._dfs_run(row, col, -dr, -dc, color, 4)

    def _check_win(self, row, col):
        color = self.board.get_piece(row, col)
        if color is None:
            return False
        return any(self._line_length(row, col, dr, dc, color) >= 5 for dr, dc in DIRECTIONS)

    def _threat_message(self, row, col):
        """Advanced warning: four-in-a-row (one move from winning) or open three."""
        color = self.board.get_piece(row, col)
        if color is None:
            return None
        for dr, dc in DIRECTIONS:
            fwd = self._dfs_run(row, col, dr, dc, color, 4)
            bwd = self._dfs_run(row, col, -dr, -dc, color, 4)
            length = 1 + fwd + bwd
            if length >= 4:
                return "【警告】已形成四连，对手下一手可能五连获胜！"
            if length == 3:
                end_a = (row + (fwd + 1) * dr, col + (fwd + 1) * dc)
                end_b = (row - (bwd + 1) * dr, col - (bwd + 1) * dc)
                if all(self.board.is_inside(*e) and self.board.get_piece(*e) is None
                       for e in (end_a, end_b)):
                    return "【提示】出现活三，注意防守。"
        return None

    # ----- moves -----
    def apply_coordinate(self, row, col, allow_replace=False, record=True):
        if not self._is_valid_move(row, col, allow_replace):
            return False
        color = self.current_color()
        player = self.current_player()
        replaced = self.board.get_piece(row, col)
        self.board.place_piece(row, col, color)
        self.history.append((row, col, color, replaced))
        self.move_tokens.append(self._coord_text(row, col))
        self.can_undo = True
        if self._check_win(row, col):
            self._finish(player, "五连获胜")
        elif record:
            self._cache_if_due()
        return True

    def undo(self):
        """Undo only the last move, and only once."""
        if not self.can_undo or not self.history:
            return False
        row, col, _color, replaced = self.history.pop()
        self.board.place_piece(row, col, replaced)
        self.move_tokens.pop()
        self.can_undo = False
        self._log("undo", f"撤销落子 {self._coord_text(row, col)}")
        self._cache()
        return True

    def forfeit(self):
        loser = self.current_player()
        winner = self.opponent_of(loser)
        self._log("forfeit", f"{loser.name} 认输")
        self._finish(winner, "认输")
        return winner

    # ----- game flow -----
    def start(self):
        self._start_record()
        return self._run()

    def resume(self, game_id, move_tokens):
        """Restore an unfinished battle by replaying its stored move sequence."""
        self.game_id = game_id
        for token in move_tokens:
            pos = self._parse_position(token)
            if pos is None or not self.apply_coordinate(pos[0], pos[1], True, record=False):
                raise ValueError(f"无法恢复对局，非法走法: {token}")
        self.can_undo = False
        self._log("resume", "对局已恢复")
        return self._run()

    def _run(self):
        result = self._play_loop()
        if result == "finished":
            print(self.board.render(self._display_style()))
            self._announce_winner()
        return result

    def _play_loop(self):
        while not self.finished:
            print(self.board.render(self._display_style()))
            color_label = "●黑" if self.current_color() == BLACK else "○白"
            print(f"第 {len(self.move_tokens) + 1} 手  执子：{color_label}  {self.current_player().name}")
            text = input("请输入落子坐标(如 H8)，或输入 help 查看命令: ").strip()
            if self._handle_command(text) == "suspend":
                return "suspended"
        return "finished"

    def _handle_command(self, text):
        lowered = text.lower()
        if lowered in ("q", "quit", "exit", "save"):
            self._cache()
            self._log("suspend", "玩家暂停对局")
            print("对局已保存，可通过「继续对局」恢复。")
            return "suspend"
        if lowered in ("u", "undo"):
            print("已悔棋。" if self.undo() else "无法悔棋：只能撤销上一手，且只能撤销一次。")
            return None
        if lowered in ("f", "forfeit", "resign"):
            self.forfeit()
            return None
        if lowered in ("h", "help"):
            print(HELP_TEXT)
            return None

        allow_replace = text.startswith("*")
        pos = self._parse_position(text[1:] if allow_replace else text)
        if pos is None:
            print("坐标格式错误：请输入如 H8 的坐标（字母A-O，数字1-15）。")
            return None
        row, col = pos
        if not self._is_valid_move(row, col, allow_replace):
            print("该位置已有棋子。若要覆盖请输入 *坐标，例如 *H8。")
            return None
        self.apply_coordinate(row, col, allow_replace)
        if not self.finished:
            warning = self._threat_message(row, col)
            if warning:
                print(warning)
        return None
