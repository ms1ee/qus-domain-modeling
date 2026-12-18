"""Gomoku (five-in-a-row) battle module."""
import re
import string

from game.base import BattleSession

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
EMPTY_SYMBOL = "+"
STONE_SYMBOLS = {BLACK: "●", WHITE: "○"}
COLUMN_LETTERS = string.ascii_uppercase[:BOARD_SIZE]
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
_POSITION_PATTERN = re.compile(r"\s*([A-Za-z])\s*(\d{1,2})\s*")


def parse_gomoku_position(text):
    """Parses 'A10' style coordinates into 0-based (row, col). Returns None if invalid."""
    if not isinstance(text, str):
        return None
    match = _POSITION_PATTERN.fullmatch(text)
    if not match:
        return None
    col = ord(match.group(1).upper()) - ord("A")
    row = int(match.group(2)) - 1
    if not (0 <= col < BOARD_SIZE and 0 <= row < BOARD_SIZE):
        return None
    return row, col


def normalize_piece(piece):
    if piece is None:
        return None
    if isinstance(piece, str):
        token = piece.strip()
        if token in ("", EMPTY_SYMBOL):
            return None
        if token in ("B", "b", "●", "black", "BLACK", "Black"):
            return BLACK
        if token in ("W", "w", "○", "white", "WHITE", "White"):
            return WHITE
    raise ValueError(f"无效的棋子: {piece!r}")


class GomokuBoard:
    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError("坐标超出棋盘范围")
        self.grid[row][col] = normalize_piece(piece)

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        lines = [" " * 3 + sep.join(COLUMN_LETTERS[:self.size])]
        for r in range(self.size):
            cells = [STONE_SYMBOLS.get(self.grid[r][c], EMPTY_SYMBOL) for c in range(self.size)]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
        return "\n".join(lines)


class GomokuGame(BattleSession):
    game_type = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard(BOARD_SIZE)

    # ----- rules -----
    def _parse_position(self, text):
        return parse_gomoku_position(text)

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    def _dfs_line(self, row, col, dr, dc, color, visited):
        """Depth-first walk along one direction counting consecutive same-colour stones."""
        visited.add((row, col))
        count = 1
        nr, nc = row + dr, col + dc
        if (self.board.in_bounds(nr, nc) and (nr, nc) not in visited
                and self.board.get_piece(nr, nc) == color):
            count += self._dfs_line(nr, nc, dr, dc, color, visited)
        return count

    def _line_length(self, row, col, dr, dc):
        color = self.board.get_piece(row, col)
        if color is None:
            return 0
        forward = self._dfs_line(row, col, dr, dc, color, set())
        backward = self._dfs_line(row, col, -dr, -dc, color, set())
        return forward + backward - 1

    def _check_win(self, row, col):
        if self.board.get_piece(row, col) is None:
            return False
        return any(self._line_length(row, col, dr, dc) >= WIN_LENGTH for dr, dc in DIRECTIONS)

    def _line_status(self, row, col, dr, dc):
        color = self.board.get_piece(row, col)
        length = self._line_length(row, col, dr, dc)
        open_ends = 0
        for sign in (1, -1):
            r, c = row + sign * dr, col + sign * dc
            while self.board.in_bounds(r, c) and self.board.get_piece(r, c) == color:
                r += sign * dr
                c += sign * dc
            if self.board.in_bounds(r, c) and self.board.get_piece(r, c) is None:
                open_ends += 1
        return length, open_ends

    def _threat_messages(self, row, col):
        """Pre-checks lines through the last stone: fours and open threes (advance warning)."""
        messages = []
        for dr, dc in DIRECTIONS:
            length, open_ends = self._line_status(row, col, dr, dc)
            if length >= WIN_LENGTH:
                continue
            if length == 4 and open_ends == 2:
                messages.append("活四：下一手即可成五，必须立即防守")
            elif length == 4 and open_ends == 1:
                messages.append("冲四：需要立即防守")
            elif length == 3 and open_ends == 2:
                messages.append("活三：存在形成活四的风险，请注意防守")
        return messages

    # ----- hooks -----
    def _build_entry(self, row, col):
        color = BLACK if len(self.history) % 2 == 0 else WHITE
        return {
            "player_id": self.current_player.player_id,
            "player_name": self.current_player.name,
            "coord": f"{COLUMN_LETTERS[col]}{row + 1}",
            "row": row,
            "col": col,
            "color": color,
        }

    def _entry_from_coordinate(self, coordinate):
        position = parse_gomoku_position(coordinate)
        if position is None or not self._is_valid_move(*position):
            return None
        return self._build_entry(*position)

    def _apply_entry(self, entry):
        self.board.place_piece(entry["row"], entry["col"], entry["color"])

    def _revert_entry(self, entry):
        self.board.place_piece(entry["row"], entry["col"], None)

    # ----- actions -----
    def make_move(self, row, col):
        """Places a stone for the current player. Returns 'win', 'draw' or 'continue'."""
        entry = self._build_entry(row, col)
        self._commit_move(entry)
        if self._check_win(row, col):
            self._finish(self.history and self._opponent(self.current_player))
            return "win"
        if self.board.is_full():
            self._finish(None)
            return "draw"
        return "continue"

    # ----- interaction -----
    def play(self):
        if self.finished:
            return self.winner
        if self.game_id is None:
            self._begin_record()
        try:
            self._loop()
        except (KeyboardInterrupt, EOFError):
            self._suspend()
            print("\n对局已自动暂存，可在【继续对局】中恢复。")
        except Exception:
            self._suspend()
            raise
        return self.winner

    def _loop(self):
        while not self.finished:
            print(self.board.render(self.config.get_display_style()))
            stone = STONE_SYMBOLS[BLACK] if len(self.history) % 2 == 0 else STONE_SYMBOLS[WHITE]
            print(f"当前回合：{self.current_player.name} 执 {stone}（已下 {len(self.history)} 手）")
            text = input("请输入落子坐标（如 H8），或输入 悔棋/undo、认输/forfeit、"
                         "暂存退出/quit: ").strip()
            command = text.lower()
            if command in ("undo", "悔棋"):
                _, message = self.undo()
                print(message)
                continue
            if command in ("forfeit", "认输"):
                self.forfeit()
                continue
            if command in ("quit", "exit", "退出", "暂存退出"):
                self._suspend()
                print("对局已暂存，可在【继续对局】中恢复。")
                return
            position = self._parse_position(text)
            if position is None:
                print("坐标格式错误，请使用字母加数字的形式，例如 H8。")
                continue
            row, col = position
            if not self._is_valid_move(row, col):
                print("该位置超出棋盘或已有棋子，请重新选择。")
                continue
            result = self.make_move(row, col)
            if result == "continue":
                for message in self._threat_messages(row, col):
                    print(f"【威胁提示】{message}")
        print(self.board.render(self.config.get_display_style()))
        print(f"对局结束：{self.result_text()}")
