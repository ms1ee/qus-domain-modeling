"""Gomoku (five-in-a-row) battle module on a 15x15 board."""
import re

from game.battle_base import BattleBase

BOARD_SIZE = 15
BLACK_STONE = "●"
WHITE_STONE = "○"
EMPTY_CELL = "+"
WIN_LENGTH = 5
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
_POSITION_PATTERN = re.compile(r"^\s*([A-Oa-o])\s*(\d{1,2})\s*$")
_BLACK_ALIASES = ("B", "b", "black", "BLACK", "●", 1)
_WHITE_ALIASES = ("W", "w", "white", "WHITE", "○", 2)


def normalize_piece(piece):
    """Map common piece representations onto the display stones."""
    if piece is None:
        return None
    if piece in _BLACK_ALIASES:
        return BLACK_STONE
    if piece in _WHITE_ALIASES:
        return WHITE_STONE
    return piece


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece (replacing any existing one). Returns the previous content."""
        if not self.in_bounds(row, col):
            raise ValueError(f"position out of bounds: {row}, {col}")
        previous = self.grid[row][col]
        self.grid[row][col] = normalize_piece(piece)
        return previous

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        separator = STYLE_SEPARATORS.get(style, " ")
        letters = [chr(ord("A") + i) for i in range(self.size)]
        lines = ["    " + separator.join(letters)]
        for r in range(self.size):
            cells = [EMPTY_CELL if self.grid[r][c] is None else self.grid[r][c]
                     for c in range(self.size)]
            suffix = f" {r + 1}" if style == "expanded" else ""
            lines.append(f"{r + 1:>3} " + separator.join(cells) + suffix)
        return "\n".join(lines)


class GomokuGame(BattleBase):
    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)
        self.moves = []
        self.current = player1
        self.last_move = None
        self.last_move_undoable = False
        self.win_length = WIN_LENGTH

    @property
    def current_piece(self):
        if self.current.player_id == self.player1.player_id:
            return BLACK_STONE
        return WHITE_STONE

    # ----- coordinates and validation -----------------------------------------
    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        match = _POSITION_PATTERN.match(text)
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if not self.board.in_bounds(row, col):
            return None
        return row, col

    def _is_valid_move(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        existing = self.board.get_piece(row, col)
        if existing is not None and existing == self.current_piece:
            return False
        return True

    def _to_notation(self, row, col):
        return f"{chr(ord('A') + col)}{row + 1}"

    # ----- victory detection (DFS) ----------------------------------------------
    def _dfs_count(self, row, col, d_row, d_col, piece):
        next_row, next_col = row + d_row, col + d_col
        if not self.board.in_bounds(next_row, next_col):
            return 0
        if self.board.get_piece(next_row, next_col) != piece:
            return 0
        return 1 + self._dfs_count(next_row, next_col, d_row, d_col, piece)

    def _line_length(self, row, col, d_row, d_col, piece):
        return (1 + self._dfs_count(row, col, d_row, d_col, piece)
                + self._dfs_count(row, col, -d_row, -d_col, piece))

    def _check_win(self, row, col):
        piece = self.board.get_piece(row, col) if self.board.in_bounds(row, col) else None
        if piece is None:
            return False
        return any(self._line_length(row, col, dr, dc, piece) >= self.win_length
                   for dr, dc in DIRECTIONS)

    def _is_empty(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    def _line_info(self, row, col, d_row, d_col, piece):
        forward = self._dfs_count(row, col, d_row, d_col, piece)
        backward = self._dfs_count(row, col, -d_row, -d_col, piece)
        length = 1 + forward + backward
        end_a = (row + d_row * (forward + 1), col + d_col * (forward + 1))
        end_b = (row - d_row * (backward + 1), col - d_col * (backward + 1))
        return length, self._is_empty(*end_a), self._is_empty(*end_b)

    def check_threats(self, row, col):
        """Pre-check warnings: open three (advance warning) and four (one move from five)."""
        piece = self.board.get_piece(row, col)
        warnings = []
        if piece is None:
            return warnings
        for d_row, d_col in DIRECTIONS:
            length, open_a, open_b = self._line_info(row, col, d_row, d_col, piece)
            if length >= self.win_length:
                continue
            if length == self.win_length - 1 and (open_a or open_b):
                warnings.append("[冲四预警] 一步即可形成五连，请注意防守！")
            elif length == self.win_length - 2 and open_a and open_b:
                warnings.append("[活三预警] 对手可能形成活四。")
        return warnings

    # ----- moves --------------------------------------------------------------
    def make_move(self, row, col):
        if self.finished:
            return False, "对局已结束。"
        if not self._is_valid_move(row, col):
            return False, "非法落子：坐标越界或重复落子。"
        self.ensure_record()
        player = self.current
        piece = self.current_piece
        previous = self.board.place_piece(row, col, piece)
        self.moves.append({"row": row, "col": col, "previous": previous,
                           "piece": piece, "player": player})
        notation = self._to_notation(row, col)
        self.last_move = (row, col)
        self.after_move(notation)
        self.last_move_undoable = True
        messages = [f"{player.name} 落子 {notation}"]
        if self._check_win(row, col):
            self.finish(player, "five_in_row")
            messages.append(f"{player.name} 五连获胜！")
            return True, "\n".join(messages)
        if self.board.is_full():
            self.finish(None, "draw")
            messages.append("棋盘已满，平局。")
            return True, "\n".join(messages)
        messages.extend(self.check_threats(row, col))
        self.current = self.other_player(player)
        return True, "\n".join(messages)

    def undo(self):
        if self.finished:
            return False, "对局已结束，无法撤销。"
        if not self.moves:
            return False, "没有可撤销的落子。"
        if not self.last_move_undoable:
            return False, "只能撤销最后一步。"
        record = self.moves.pop()
        self.board.place_piece(record["row"], record["col"], record["previous"])
        if self.move_history:
            self.move_history.pop()
        self.current = record["player"]
        self.last_move_undoable = False
        self.last_move = None
        self.op_log.add("undo", f"{record['player'].name} undid the last move")
        self.flush()
        return True, "已撤销最后一步。"

    def forfeit(self, player=None):
        player = player or self.current
        if self.finished:
            return False
        winner = self.other_player(player)
        self.op_log.add("forfeit", f"{player.name} forfeited")
        self.finish(winner, "forfeit")
        return True

    def apply_notation(self, token):
        position = self._parse_position(token)
        if position is None:
            return False
        ok, _ = self.make_move(*position)
        return ok

    # ----- interactive play ---------------------------------------------------
    def play(self):
        self.ensure_record()
        print(f"五子棋对局 #{self.game_id}: {self.player1.name}(●) vs {self.player2.name}(○)")
        while not self.finished:
            print(self.board.render(self.display_style()))
            print(f"轮到 {self.current.name} ({self.current_piece})")
            text = self.read_input(
                "请输入落子坐标(如 H8)，u=撤销 f=认输 q=保存退出: ").strip()
            command = text.lower()
            if command == "q":
                self.flush()
                print("对局已保存，可通过 Continue Battle 继续。")
                return None
            if command == "u":
                _, message = self.undo()
                print(message)
                continue
            if command == "f":
                loser = self.current
                self.forfeit(loser)
                print(f"{loser.name} 认输，{self.winner.name} 获胜。")
                break
            position = self._parse_position(text)
            if position is None:
                print("坐标格式错误，请输入类似 A10 的坐标（列 A-O，行 1-15）。")
                continue
            _, message = self.make_move(*position)
            print(message)
        print(self.board.render(self.display_style()))
        return self.winner
