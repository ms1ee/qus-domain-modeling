"""Gomoku (five-in-a-row) battle module on a 15x15 board."""

import re
import time

BOARD_SIZE = 15
COL_LETTERS = "ABCDEFGHIJKLMNO"
BLACK_PIECE = "●"
WHITE_PIECE = "○"
EMPTY_MARK = "+"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
SAVE_INTERVAL = 5
CELL_SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "   "}

_COORD_RE = re.compile(r"([A-O])([0-9]{1,2})")


def parse_coordinate(text):
    """Parse a coordinate such as 'A10' into a 0-based (row, col), or None if invalid."""
    if not isinstance(text, str):
        return None
    match = _COORD_RE.fullmatch(text.strip().upper())
    if match is None:
        return None
    row = int(match.group(2)) - 1
    col = COL_LETTERS.index(match.group(1))
    if not 0 <= row < BOARD_SIZE:
        return None
    return row, col


def coordinate_name(row, col):
    return f"{COL_LETTERS[col]}{row + 1}"


def split_move_sequence(text):
    return [token.strip() for token in (text or "").split(",") if token.strip()]


class GomokuBoard:
    """15x15 grid. grid[row][col] is None (empty), BLACK_PIECE or WHITE_PIECE."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError("position out of bounds")
        if piece not in (None, BLACK_PIECE, WHITE_PIECE):
            raise ValueError("invalid piece")
        self.grid[row][col] = piece

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)

    def render(self, style="standard"):
        sep = CELL_SEPARATORS.get(style, CELL_SEPARATORS["standard"])
        lines = []
        if style != "compact":
            lines.append(" " * 3 + sep.join(COL_LETTERS[: self.size]))
        for r in range(self.size):
            cells = [self.grid[r][c] or EMPTY_MARK for c in range(self.size)]
            lines.append(f"{r + 1:>3}" + sep.join(cells))
        return "\n".join(lines)


class GomokuGame:
    """A two-player Gomoku match. Constructing it does not start or read input."""

    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard()
        self.players = {BLACK_PIECE: player1, WHITE_PIECE: player2}
        self.current_piece = BLACK_PIECE
        self.history = []
        self.operation_log = []
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.is_over = False
        self.winner = None
        self.result = None
        self._undo_available = False
        self._unsaved_moves = 0

    # ----- helpers --------------------------------------------------------

    def _log(self, message):
        self.operation_log.append(f"{time.strftime('%H:%M:%S')} {message}")

    def _parse_position(self, text):
        return parse_coordinate(text)

    def _is_valid_move(self, row, col):
        return self.board.in_bounds(row, col) and self.board.get_piece(row, col) is None

    def _line_length(self, row, col, dr, dc):
        """DFS over same-colour stones connected along one line direction."""
        piece = self.board.get_piece(row, col)
        if piece is None:
            return 0
        visited = set()

        def dfs(r, c):
            visited.add((r, c))
            count = 1
            for sr, sc in ((dr, dc), (-dr, -dc)):
                nr, nc = r + sr, c + sc
                if (
                    self.board.in_bounds(nr, nc)
                    and (nr, nc) not in visited
                    and self.board.get_piece(nr, nc) == piece
                ):
                    count += dfs(nr, nc)
            return count

        return dfs(row, col)

    def _check_win(self, row, col):
        if self.board.get_piece(row, col) is None:
            return False
        return any(self._line_length(row, col, dr, dc) >= WIN_LENGTH for dr, dc in DIRECTIONS)

    def _open_ends(self, row, col, dr, dc):
        piece = self.board.get_piece(row, col)
        ends = []
        for sign in (1, -1):
            r, c = row, col
            while (
                self.board.in_bounds(r + sign * dr, c + sign * dc)
                and self.board.get_piece(r + sign * dr, c + sign * dc) == piece
            ):
                r += sign * dr
                c += sign * dc
            nr, nc = r + sign * dr, c + sign * dc
            ends.append(self.board.in_bounds(nr, nc) and self.board.get_piece(nr, nc) is None)
        return all(ends)

    def _threat_level(self, row, col):
        """Pre-check along four directions: 'four' (4-in-a-row), 'open_three' or None."""
        level = None
        for dr, dc in DIRECTIONS:
            length = self._line_length(row, col, dr, dc)
            if length >= WIN_LENGTH:
                return "five"
            if length == 4:
                return "four"
            if length == 3 and self._open_ends(row, col, dr, dc):
                level = "open_three"
        return level

    def move_sequence_text(self):
        return ",".join(entry["notation"] for entry in self.history)

    def ensure_game_record(self):
        if self.start_time is None:
            self.start_time = time.time()
        if self.db_manager is None or self.game_id is not None:
            return self.game_id
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        return self.game_id

    def save_progress(self):
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.save_progress(self.game_id, len(self.history), self.move_sequence_text())
        self._unsaved_moves = 0

    def _finish(self, winner_piece, result):
        self.is_over = True
        self.result = result
        self.winner = self.players[winner_piece] if winner_piece else None
        self.end_time = time.time()
        if winner_piece:
            self._log(f"对局结束：{self.winner.name} 获胜 ({result})")
        else:
            self._log("对局结束：平局")
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.finish_game(
                self.game_id,
                self.winner.player_id if self.winner else None,
                self.end_time,
                len(self.history),
                self.move_sequence_text(),
            )
        self._unsaved_moves = 0

    # ----- game actions ---------------------------------------------------

    def make_move(self, text):
        """Place a piece. Prefix '!' places on an occupied cell, replacing the piece there."""
        if self.is_over:
            return False, "对局已结束。"
        raw = (text or "").strip()
        replace = raw.startswith("!")
        if replace:
            raw = raw[1:].strip()
        pos = self._parse_position(raw)
        if pos is None:
            return False, "坐标格式错误，请输入如 A10 的坐标（字母为列，数字为行）。"
        row, col = pos
        if not replace and not self._is_valid_move(row, col):
            return False, "该位置已有棋子，若要覆盖请使用 !坐标 格式（如 !A10）。"

        piece = self.current_piece
        prev = self.board.get_piece(row, col)
        self.board.place_piece(row, col, piece)
        notation = ("!" if replace else "") + coordinate_name(row, col)
        self.history.append({"row": row, "col": col, "prev": prev, "piece": piece, "notation": notation})
        self._undo_available = True
        self._unsaved_moves += 1

        player = self.players[piece]
        msg = f"{player.name} 落子 {coordinate_name(row, col)}" + (" (覆盖)" if replace else "")
        self._log(msg)

        if self._check_win(row, col):
            self._finish(piece, "win")
            return True, msg + "  五连！对局结束。"
        if self.board.is_full():
            self._finish(None, "draw")
            return True, msg + "  棋盘已满，平局。"

        threat = self._threat_level(row, col)
        self.current_piece = WHITE_PIECE if piece == BLACK_PIECE else BLACK_PIECE
        if threat == "four":
            msg += "  警告：四连！"
        elif threat == "open_three":
            msg += "  提示：活三。"
        if self._unsaved_moves >= SAVE_INTERVAL:
            self.save_progress()
        return True, msg

    def undo(self):
        """Undo only the last move."""
        if self.is_over:
            return False, "对局已结束，无法撤销。"
        if not self._undo_available or not self.history:
            return False, "只能撤销上一步操作。"
        entry = self.history.pop()
        self.board.place_piece(entry["row"], entry["col"], entry["prev"])
        self.current_piece = entry["piece"]
        self._undo_available = False
        coord = coordinate_name(entry["row"], entry["col"])
        self._log(f"撤销上一步 {coord}")
        self.save_progress()
        return True, f"已撤销 {coord}。"

    def forfeit(self):
        """The player to move forfeits; the opponent wins."""
        if self.is_over:
            return False, "对局已结束。"
        loser = self.current_piece
        winner = WHITE_PIECE if loser == BLACK_PIECE else BLACK_PIECE
        self._log(f"{self.players[loser].name} 认输")
        self._finish(winner, "forfeit")
        return True, f"{self.players[loser].name} 认输，{self.players[winner].name} 获胜。"

    def load_moves(self, sequence_text):
        """Replay a stored move sequence (used when continuing a battle)."""
        count = 0
        for token in split_move_sequence(sequence_text):
            ok, _ = self.make_move(token)
            if not ok:
                break
            count += 1
        return count

    # ----- display and loop -----------------------------------------------

    def render_board(self):
        style = self.config_manager.get_board_style() if self.config_manager else "standard"
        return self.board.render(style)

    def _show_board(self):
        player = self.players[self.current_piece]
        piece_name = "黑子●" if self.current_piece == BLACK_PIECE else "白子○"
        print(self.render_board())
        print(f"当前走棋: {player.name} ({piece_name})  已走 {len(self.history)} 步")

    def run(self):
        """Run the interactive loop. Returns 'finished' or 'suspended'."""
        self.ensure_game_record()
        print(f"五子棋对局开始: {self.player1.name} (●) vs {self.player2.name} (○)")
        while not self.is_over:
            self._show_board()
            try:
                raw = input("请输入坐标(如 H8)，!坐标覆盖，u撤销，f认输，h帮助，exit存档返回> ")
            except EOFError:
                raw = "exit"
            cmd = raw.strip().lower()
            if cmd == "exit":
                self.save_progress()
                print("对局已存档，返回主菜单。")
                return "suspended"
            if cmd in ("", ):
                continue
            if cmd in ("h", "help", "?"):
                print("坐标格式: 列字母A-O + 行数字1-15，例如 A10。")
                print("!坐标: 覆盖已有棋子；u: 撤销上一步；f: 认输；exit: 存档返回。")
                continue
            if cmd == "u":
                _, msg = self.undo()
            elif cmd == "f":
                _, msg = self.forfeit()
            else:
                _, msg = self.make_move(raw)
            print(msg)
        self._show_board()
        print(f"对局结束，结果: {self.result}")
        return "finished"
