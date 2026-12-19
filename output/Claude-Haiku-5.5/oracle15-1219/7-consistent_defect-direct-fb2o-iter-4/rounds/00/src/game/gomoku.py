"""Gomoku (five-in-a-row) battle module."""
import re

from game.base import BaseGame

EMPTY = 0
BLACK = 1
WHITE = 2
BOARD_SIZE = 15
WIN_LENGTH = 5
PIECE_SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
HELP_TEXT = (
    "帮助: 输入坐标落子(如 H8，列 A-O，行 1-15)；undo 悔棋(仅最后一步)；"
    "forfeit 认输；save 保存退出。"
)


class GomokuBoard:
    """15x15 Gomoku board. Cells hold EMPTY, BLACK or WHITE."""

    SIZE = BOARD_SIZE

    def __init__(self):
        self.grid = [[EMPTY] * self.SIZE for _ in range(self.SIZE)]

    def in_bounds(self, row, col):
        return 0 <= row < self.SIZE and 0 <= col < self.SIZE

    def place_piece(self, row, col, piece):
        """Place a piece (None or EMPTY clears the cell)."""
        self.grid[row][col] = EMPTY if piece is None else piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        header = "   " + sep.join(chr(ord("A") + c) for c in range(self.SIZE))
        lines = [header]
        for r in range(self.SIZE):
            cells = sep.join(PIECE_SYMBOLS[self.grid[r][c]] for c in range(self.SIZE))
            lines.append(f"{r + 1:>2} {cells}")
            if style == "expanded" and r < self.SIZE - 1:
                lines.append("")
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self.history = []  # (row, col, previous_piece, color)
        self.can_undo = False

    # ---------- rules ----------
    def _current_color(self):
        return BLACK if self.current == 0 else WHITE

    def _parse_position(self, text):
        """Parse 'A10' into 0-based (row, col); None when invalid."""
        if not isinstance(text, str):
            return None
        m = re.fullmatch(r"\s*([A-Oa-o])\s*(\d{1,2})\s*", text)
        if not m:
            return None
        col = ord(m.group(1).upper()) - ord("A")
        row = int(m.group(2)) - 1
        if not self.board.in_bounds(row, col):
            return None
        return (row, col)

    def _format_position(self, row, col):
        return f"{chr(ord('A') + col)}{row + 1}"

    def _is_valid_move(self, row, col):
        """In bounds and not already holding the current player's own piece.

        Placing on an opponent's piece is allowed and replaces it.
        """
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) != self._current_color()

    def _dfs_count(self, row, col, dr, dc, color):
        """Depth-first walk counting consecutive same-colour pieces in one direction."""
        r, c = row + dr, col + dc
        if not self.board.in_bounds(r, c) or self.board.get_piece(r, c) != color:
            return 0
        return 1 + self._dfs_count(r, c, dr, dc, color)

    def _line_length(self, row, col, color):
        best = 1
        for dr, dc in DIRECTIONS:
            length = (1 + self._dfs_count(row, col, dr, dc, color)
                      + self._dfs_count(row, col, -dr, -dc, color))
            best = max(best, length)
        return best

    def _check_win(self, row, col):
        color = self.board.get_piece(row, col)
        if color == EMPTY:
            return False
        return self._line_length(row, col, color) >= WIN_LENGTH

    def _winning_points(self, color):
        """Empty cells where placing `color` would complete five-in-a-row."""
        points = []
        for row in range(BOARD_SIZE):
            for col in range(BOARD_SIZE):
                if self.board.get_piece(row, col) != EMPTY:
                    continue
                self.board.place_piece(row, col, color)
                try:
                    if self._line_length(row, col, color) >= WIN_LENGTH:
                        points.append((row, col))
                finally:
                    self.board.place_piece(row, col, EMPTY)
        return points

    # ---------- state changes ----------
    def _place(self, row, col, color):
        previous = self.board.get_piece(row, col)
        self.board.place_piece(row, col, color)
        self.history.append((row, col, previous, color))

    def _replay_move(self, text):
        pos = self._parse_position(text)
        if pos is None or not self._is_valid_move(*pos):
            return False
        self._place(pos[0], pos[1], self._current_color())
        self.moves.append(self._format_position(*pos))
        self.can_undo = True
        self._switch_turn()
        return True

    def _undo(self):
        if not self.history or not self.can_undo:
            self.message = "当前无法撤销：只能撤销最后一步。"
            return
        row, col, previous, color = self.history.pop()
        self.board.place_piece(row, col, previous)
        removed = self.moves.pop() if self.moves else self._format_position(row, col)
        self.current = 0 if color == BLACK else 1
        self.can_undo = False
        self.log_operation(f"undo {removed}")
        self._record_change()
        self.message = f"已撤销最后一步 ({removed})。"

    def _forfeit(self):
        loser = self.current_player().name
        winner_index = 1 - self.current
        self.message = f"{loser} 认输，{self.players[winner_index].name} 获胜！"
        self.log_operation(f"{loser} forfeited")
        self.finish(winner_index)

    def _announce_threats(self, row, col, color):
        if self._line_length(row, col, color) >= WIN_LENGTH - 1:
            self.message += " 四连警告：已形成四连，对方必须立即防守！"
        opponent_color = self._current_color()
        points = self._winning_points(opponent_color)
        if points:
            shown = ", ".join(self._format_position(r, c) for r, c in points[:3])
            self.message += f" 对方可在 {shown} 形成五连！"

    def handle_input(self, text):
        self.message = ""
        cmd = text.strip().lower()
        if cmd in ("undo", "u"):
            self._undo()
            return
        if cmd in ("forfeit", "resign", "giveup"):
            self._forfeit()
            return
        if cmd in ("save", "quit", "exit"):
            self.quit_requested = True
            self.message = "对局已保存，可稍后通过 Continue Battle 继续。"
            return
        if cmd in ("help", "h", "?"):
            self.message = HELP_TEXT
            return

        pos = self._parse_position(text)
        if pos is None:
            self.message = "坐标格式错误，请输入如 A10 的坐标（列 A-O，行 1-15）。"
            return
        row, col = pos
        if not self._is_valid_move(row, col):
            self.message = "该位置不可落子：已经是你自己的棋子。"
            return

        color = self._current_color()
        mover = self.current
        self._place(row, col, color)
        self.moves.append(self._format_position(row, col))
        self.can_undo = True
        self.log_operation(f"{self.current_player().name} {self._format_position(row, col)}")

        if self._check_win(row, col):
            self.message = f"{self.current_player().name} 连成五子，获得胜利！"
            self.finish(mover)
            return
        if len(self.moves) >= BOARD_SIZE * BOARD_SIZE:
            self.message = "棋盘已满，和棋。"
            self.finish(None)
            return

        self._switch_turn()
        self._announce_threats(row, col, color)
        self._record_change()

    # ---------- display ----------
    def render(self):
        p1, p2 = self.player1, self.player2
        print("\n========== 五子棋 Gomoku ==========")
        print(f"● 黑方: {p1.name} (ID {p1.player_id})    ○ 白方: {p2.name} (ID {p2.player_id})")
        print(self.board.render(self._board_style()))
        if not self.finished:
            symbol = "●" if self.current == 0 else "○"
            print(f"当前回合: {self.current_player().name} ({symbol})  已下 {len(self.moves)} 手")
        if self.message:
            print(self.message)
        if not self.finished:
            print("指令: A10 落子 | undo 悔棋 | forfeit 认输 | save 保存退出 | help 帮助")
