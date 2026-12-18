"""Gomoku (five-in-a-row) battle module."""

import re
import time

SIZE = 15
WIN_LENGTH = 5
BLACK = "B"
WHITE = "W"
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
PIECE_SYMBOLS = {BLACK: "●", WHITE: "○", None: "+"}
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
FLUSH_INTERVAL = 5
POSITION_PATTERN = re.compile(r"([A-O])(\d{1,2})")
RESULT_TEXT = {"win": "五连获胜", "forfeit": "认输", "draw": "平局"}

HELP_TEXT = (
    "坐标格式：字母(A-O)+数字(1-15)，例如 H8。\n"
    "命令：悔棋（仅可撤销上一步）、认输、退出（保存并返回主菜单）、帮助"
)


class GomokuBoard:
    """15x15 board. Cells hold None (empty), BLACK or WHITE markers."""

    def __init__(self, size=SIZE):
        self.size = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_full(self):
        return all(cell is not None for row in self.grid for cell in row)


class GomokuGame:
    """Two-player gomoku match. Black (player1) moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard()
        self.moves = []              # list of (row, col)
        self.game_id = None
        self.finished = False
        self.winner = None
        self.result_type = None
        self.can_undo = False
        self.operation_log = []
        self.start_time = None

    # ----- players and turn -----
    def current_color(self):
        return BLACK if len(self.moves) % 2 == 0 else WHITE

    def _player_of(self, color):
        return self.player1 if color == BLACK else self.player2

    def current_player(self):
        return self._player_of(self.current_color())

    def _opposite(self, color):
        return WHITE if color == BLACK else BLACK

    # ----- lifecycle -----
    def start(self, game_id=None):
        """Create a new record, or load and replay an unfinished one."""
        if game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, self.start_time
            )
            self._log("开始对局")
            return self.game_id

        record = self.db.get_game(game_id)
        if record is None:
            raise ValueError(f"对局 {game_id} 不存在")
        if record["game_type"] != "gomoku":
            raise ValueError("该对局不是五子棋")
        self.game_id = game_id
        self.start_time = record["start_time"]
        for text in self.db.get_moves(game_id):
            pos = self._parse_position(text)
            if pos is None or not self._is_valid_move(*pos):
                break
            self._apply_move(*pos)
        self.can_undo = False
        self._log("恢复对局")
        return game_id

    def _apply_move(self, row, col):
        color = self.current_color()
        self.board.place_piece(row, col, color)
        self.moves.append((row, col))
        return color

    def _format_position(self, row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _move_texts(self):
        return [self._format_position(r, c) for r, c in self.moves]

    def _log(self, action):
        self.operation_log.append(f"{time.strftime('%H:%M:%S')} {action}")
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, action)

    def _flush(self):
        if self.game_id is not None:
            self.db.save_moves(self.game_id, self._move_texts())

    def save_progress(self):
        """Cache pending moves so the game can be resumed later."""
        if self.game_id is not None and not self.finished:
            self._flush()
            self._log("保存并退出")

    def undo_last_move(self):
        """Undo only the most recent move."""
        if not self.can_undo or not self.moves or self.finished:
            return False
        row, col = self.moves.pop()
        self.board.place_piece(row, col, None)
        self.can_undo = False
        self._flush()
        self._log(f"悔棋 {self._format_position(row, col)}")
        return True

    def forfeit(self):
        """Current player resigns; the opponent wins."""
        winner = self._player_of(self._opposite(self.current_color()))
        self._log(f"{self.current_player().name} 认输")
        self._finish(winner, "forfeit")
        return winner

    def _finish(self, winner, result_type):
        self.finished = True
        self.winner = winner
        self.result_type = result_type
        if self.game_id is not None:
            texts = self._move_texts()
            self.db.save_moves(self.game_id, texts)
            self.db.finish_game(
                self.game_id,
                winner.player_id if winner else None,
                int(time.time()),
                len(texts),
                " ".join(texts),
                result_type,
            )
            self._log(f"对局结束({result_type})")

    def _after_move(self, row, col, color):
        if self._check_win(row, col):
            self._finish(self._player_of(color), "win")
        elif self.board.is_full():
            self._finish(None, "draw")

    # ----- rules -----
    def _parse_position(self, text):
        """Parse 'A10' style text into 0-based (row, col), or None if invalid."""
        if not isinstance(text, str):
            return None
        cleaned = text.strip().upper().replace(" ", "")
        match = POSITION_PATTERN.fullmatch(cleaned)
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1))
        row = int(match.group(2)) - 1
        if not (0 <= row < SIZE):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) is None

    def _connected_count(self, row, col, dr, dc, color):
        """Iterative DFS over same-colour stones along one line direction."""
        visited = {(row, col)}
        stack = [(row, col)]
        while stack:
            r, c = stack.pop()
            for sign in (1, -1):
                nr, nc = r + sign * dr, c + sign * dc
                if (self.board.in_bounds(nr, nc) and (nr, nc) not in visited
                        and self.board.get_piece(nr, nc) == color):
                    visited.add((nr, nc))
                    stack.append((nr, nc))
        return len(visited)

    def _check_win(self, row, col):
        color = self.board.get_piece(row, col)
        if color is None:
            return False
        for dr, dc in DIRECTIONS:
            if self._connected_count(row, col, dr, dc, color) >= WIN_LENGTH:
                return True
        return False

    def _find_winning_points(self, color):
        """Pre-check: empty cells where `color` would complete five in a row."""
        if not self.moves:
            return []
        candidates = set()
        for r, c in self.moves:
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    nr, nc = r + dr, c + dc
                    if self.board.in_bounds(nr, nc) and self.board.get_piece(nr, nc) is None:
                        candidates.add((nr, nc))
        points = []
        for r, c in sorted(candidates):
            self.board.place_piece(r, c, color)
            if self._check_win(r, c):
                points.append((r, c))
            self.board.place_piece(r, c, None)
        return points

    # ----- display -----
    def render_board(self):
        style = self.config.get("board_style", "standard") if self.config else "standard"
        sep = STYLE_SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COLUMN_LETTERS)]
        for r in range(SIZE):
            cells = [PIECE_SYMBOLS[self.board.get_piece(r, c)] for c in range(SIZE)]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
        return "\n".join(lines)

    def _print_board(self):
        print(self.render_board())

    def _print_threat_hints(self):
        own = self._find_winning_points(self.current_color())
        if own:
            spots = ", ".join(self._format_position(r, c) for r, c in own)
            print(f"己方必胜点: {spots}")
        threats = self._find_winning_points(self._opposite(self.current_color()))
        if threats:
            spots = ", ".join(self._format_position(r, c) for r, c in threats)
            print(f"⚠ 对方威胁点（需立即防守）: {spots}")

    # ----- main loop -----
    def play(self):
        """Run the interactive match. Returns the winning Player, or None."""
        if self.game_id is None:
            self.start()
        print(f"五子棋对局：{self.player1.name}(●) 对 {self.player2.name}(○)")
        while not self.finished:
            self._print_board()
            self._print_threat_hints()
            player = self.current_player()
            symbol = PIECE_SYMBOLS[self.current_color()]
            try:
                raw = input(f"轮到 {player.name} ({symbol})，请输入坐标或命令 "
                            f"(悔棋/认输/退出/帮助): ")
            except EOFError:
                self.save_progress()
                return None
            command = raw.strip()
            if not command:
                print("输入不能为空。")
                continue
            if command in ("悔棋", "undo"):
                if self.undo_last_move():
                    print("已悔棋（撤销上一步）。")
                else:
                    print("当前无法悔棋：只能撤销刚刚下的一步。")
                continue
            if command in ("认输", "forfeit"):
                self.forfeit()
                break
            if command in ("退出", "exit"):
                self.save_progress()
                print("对局已保存，可在『继续对局』中恢复。")
                return None
            if command in ("帮助", "help"):
                print(HELP_TEXT)
                continue
            pos = self._parse_position(command)
            if pos is None:
                print("坐标格式错误，请使用 字母+数字，例如 H8（字母A-O，数字1-15）。")
                continue
            row, col = pos
            if not self._is_valid_move(row, col):
                print("该位置不可落子（已有棋子）。")
                continue
            color = self._apply_move(row, col)
            self.can_undo = True
            self._log(f"{player.name} 落子 {self._format_position(row, col)}")
            if len(self.moves) % FLUSH_INTERVAL == 0:
                self._flush()
            self._after_move(row, col, color)

        if self.finished:
            self._print_board()
            if self.winner is not None:
                print(f"对局结束，胜者：{self.winner.name}（{RESULT_TEXT.get(self.result_type, '')}）")
            else:
                print("对局结束，平局。")
        return self.winner
