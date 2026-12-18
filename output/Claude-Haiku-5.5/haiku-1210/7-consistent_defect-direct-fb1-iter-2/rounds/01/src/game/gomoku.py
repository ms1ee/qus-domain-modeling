"""Gomoku (five in a row) battle on a 15x15 board."""
import re

from game.base import BaseGame

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SYMBOLS = {BLACK: "●", WHITE: "○", None: "+"}
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
POSITION_RE = re.compile(r"^\s*([A-Oa-o])\s*(\d{1,2})\s*$")

HELP_TEXT = (
    "命令说明:\n"
    "  坐标落子: 输入如 H8 的坐标（列字母 A-O，行号 1-15）；若该位置已有棋子则替换\n"
    "  R 坐标:   同上，显式替换该位置上的棋子（如 R H8）\n"
    "  undo:     撤销上一步（仅一步）\n"
    "  forfeit:  认输\n"
    "  quit:     保存并返回主菜单"
)


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COLUMN_LETTERS[:self.size])]
        for r in range(self.size):
            cells = sep.join(SYMBOLS[self.grid[r][c]] for c in range(self.size))
            lines.append(f"{r + 1:>2} {cells}")
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    GAME_NAME = "五子棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()

    # ------------------------------------------------------------ helpers
    def _color_of(self, player):
        return BLACK if player.player_id == self.player1.player_id else WHITE

    @staticmethod
    def _format_position(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        match = POSITION_RE.match(text)
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        """A move is valid when it lands on the board; occupied cells are replaced."""
        return self.board.in_bounds(row, col)

    def _dfs_count(self, row, col, dr, dc, color):
        """Depth-first search counting consecutive same-colour stones in one direction."""
        r, c = row + dr, col + dc
        if not self.board.in_bounds(r, c) or self.board.get_piece(r, c) != color:
            return 0
        return 1 + self._dfs_count(r, c, dr, dc, color)

    def _check_win(self, row, col):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return False
        for dr, dc in DIRECTIONS:
            total = 1 + self._dfs_count(row, col, dr, dc, piece) + self._dfs_count(row, col, -dr, -dc, piece)
            if total >= 5:
                return True
        return False

    def _threat_warning(self, row, col):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return None
        for dr, dc in DIRECTIONS:
            forward = self._dfs_count(row, col, dr, dc, piece)
            backward = self._dfs_count(row, col, -dr, -dc, piece)
            length = forward + backward + 1
            end_a = (row + (forward + 1) * dr, col + (forward + 1) * dc)
            end_b = (row - (backward + 1) * dr, col - (backward + 1) * dc)
            open_a = self.board.in_bounds(*end_a) and self.board.get_piece(*end_a) is None
            open_b = self.board.in_bounds(*end_b) and self.board.get_piece(*end_b) is None
            if length == 4 and (open_a or open_b):
                return "警告：四子连线形成威胁，下一手可能五连，请立即防守！"
            if length == 3 and open_a and open_b:
                return "提示：出现活三，请注意防守。"
        return None

    def _place(self, row, col):
        color = self._color_of(self.current_player)
        previous = self.board.get_piece(row, col)
        self.board.place_piece(row, col, color)
        entry = {
            "player_id": self.current_player.player_id,
            "position": self._format_position(row, col),
            "row": row,
            "col": col,
            "previous": previous,
        }
        self.history.append(entry)
        return entry

    # ----------------------------------------------------------- actions
    def make_move(self, row, col, replace=False):
        if self.finished:
            return "对局已结束。"
        if not self._is_valid_move(row, col):
            return "坐标超出棋盘范围。"
        replaced = self.board.get_piece(row, col) is not None
        mover = self.current_player
        pos = self._format_position(row, col)
        self._place(row, col)
        self.current_player = self._opponent(mover)
        self._undo_available = True
        suffix = "（替换）" if replaced else ""
        self._record_operation(f"{mover.name} 落子 {pos}{suffix}")
        messages = [f"{mover.name} 落子于 {pos}{suffix}"]
        if self._check_win(row, col):
            self._finish(mover, "五子连珠")
            messages.append(f"{mover.name} 五子连珠，获得胜利！")
        else:
            warning = self._threat_warning(row, col)
            if warning:
                messages.append(warning)
        self._after_change()
        self._sync_config()
        return "\n".join(messages)

    def _revert(self, entry):
        self.board.place_piece(entry["row"], entry["col"], entry["previous"])

    def _replay_move(self, player_id, position):
        parsed = self._parse_position(position)
        if parsed is None:
            return
        self.current_player = self._player_by_id(player_id)
        self._place(*parsed)
        self.current_player = self._opponent(self.current_player)

    # ----------------------------------------------------------- display
    def show(self):
        style = self.config.get_board_style()
        print()
        print(self.board.render(style))
        color = self._color_of(self.current_player)
        print(f"第 {len(self.history) + 1} 手 | 当前回合: {self.current_player.name} ({SYMBOLS[color]})")

    def _prompt(self):
        return "落子坐标 > "

    def handle_command(self, text):
        text = (text or "").strip()
        if not text:
            return ""
        lowered = text.lower()
        if lowered in ("quit", "q", "exit", "save"):
            self.suspended = True
            self._sync_config()
            return "对局已保存，返回主菜单。"
        if lowered in ("undo", "u"):
            return self.undo()
        if lowered in ("forfeit", "giveup", "resign"):
            return self.forfeit()
        if lowered in ("help", "h", "?"):
            return HELP_TEXT
        if lowered.startswith("r ") or lowered.startswith("replace "):
            parts = text.split(maxsplit=1)
            parsed = self._parse_position(parts[1]) if len(parts) > 1 else None
            if parsed is None:
                return "坐标格式错误，请使用如 R H8 的格式。"
            return self.make_move(parsed[0], parsed[1], replace=True)
        parsed = self._parse_position(text)
        if parsed is None:
            return "输入无效：请使用如 H8 的坐标格式，或输入 help 查看命令。"
        return self.make_move(parsed[0], parsed[1])
