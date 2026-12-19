"""Gomoku (five-in-a-row) battle module."""

import json
import re
import time

BOARD_SIZE = 15
WIN_LENGTH = 5
THREAT_LENGTH = 4
BLACK = "B"
WHITE = "W"
EMPTY_SYMBOL = "+"
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SNAPSHOT_INTERVAL = 5
_POSITION_PATTERN = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")
_SYMBOLS = {"B": "●", "black": "●", "W": "○", "white": "○"}
_STYLE_LAYOUT = {
    "compact": (1, ""),
    "standard": (1, " "),
    "expanded": (3, " "),
}


def piece_symbol(piece):
    if piece is None:
        return EMPTY_SYMBOL
    return _SYMBOLS.get(piece, "?")


def _opposite(color):
    return WHITE if color == BLACK else BLACK


class GomokuBoard:
    """15x15 board. grid[row][col] is None, BLACK or WHITE."""

    def __init__(self, size=BOARD_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        width, gap = _STYLE_LAYOUT.get(style, _STYLE_LAYOUT["standard"])
        header = "   " + gap.join(letter.center(width) for letter in COLUMN_LETTERS[:self.columns])
        lines = [header]
        for row in range(self.rows):
            cells = gap.join(
                piece_symbol(self.grid[row][col]).center(width) for col in range(self.columns)
            )
            lines.append(f"{row + 1:>2} " + cells)
        return "\n".join(lines)


class GomokuGame:
    """Interactive two-player Gomoku game. Black (player1) moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard()
        self.game_id = None
        self.start_time = None
        self.turn = BLACK
        self.moves = []          # notation strings such as "H8"
        self.move_cells = []     # (row, col, color) for each move
        self.undo_available = False
        self.finished = False
        self.winner = None
        self.is_draw = False
        self.end_reason = ""

    # ------------------------------------------------------------------
    # players and coordinates
    # ------------------------------------------------------------------
    def player_of(self, color):
        return self.player1 if color == BLACK else self.player2

    def color_of(self, player):
        return BLACK if player.player_id == self.player1.player_id else WHITE

    @staticmethod
    def _parse_position(text):
        """Parse notation like 'A10' into 0-based (row, col); None when invalid."""
        if not isinstance(text, str):
            return None
        match = _POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not 0 <= row < BOARD_SIZE:
            return None
        return row, col

    @staticmethod
    def _position_label(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return False
        return self.board.grid[row][col] is None

    # ------------------------------------------------------------------
    # DFS-based line analysis
    # ------------------------------------------------------------------
    def _line_length(self, row, col, dr, dc, piece):
        """Length of the straight line of ``piece`` through (row, col) in direction (dr, dc).

        Uses an explicit depth-first search walking outward in both directions.
        The cell itself is counted.
        """
        grid = self.board.grid
        total = 1
        for sign in (1, -1):
            stack = [(row + sign * dr, col + sign * dc)]
            while stack:
                r, c = stack.pop()
                if not (0 <= r < BOARD_SIZE and 0 <= c < BOARD_SIZE):
                    continue
                if grid[r][c] != piece:
                    continue
                total += 1
                stack.append((r + sign * dr, c + sign * dc))
        return total

    def _check_win(self, row, col):
        piece = self.board.grid[row][col]
        if piece is None:
            return False
        return any(self._line_length(row, col, dr, dc, piece) >= WIN_LENGTH
                   for dr, dc in DIRECTIONS)

    def _threat_cells(self, color, length):
        """Pre-check: empty cells where placing ``color`` would form a line of ``length``."""
        grid = self.board.grid
        cells = []
        for row in range(BOARD_SIZE):
            for col in range(BOARD_SIZE):
                if grid[row][col] is not None:
                    continue
                grid[row][col] = color
                try:
                    if any(self._line_length(row, col, dr, dc, color) >= length
                           for dr, dc in DIRECTIONS):
                        cells.append((row, col))
                finally:
                    grid[row][col] = None
        return cells

    # ------------------------------------------------------------------
    # state changes
    # ------------------------------------------------------------------
    def start(self):
        if self.game_id is None:
            self.start_time = time.time()
            self.game_id = self.db_manager.create_game_record(
                "gomoku", self.player1.player_id, self.player2.player_id, self.start_time)
            self.db_manager.add_operation_log(self.game_id, "start", "对局开始")

    def _apply_move(self, row, col):
        color = self.turn
        self.board.place_piece(row, col, color)
        self.moves.append(self._position_label(row, col))
        self.move_cells.append((row, col, color))
        self.turn = _opposite(color)
        return color

    def make_move(self, row, col):
        if self.finished:
            return False, "对局已经结束。"
        if not self._is_valid_move(row, col):
            return False, "无效落子：坐标越界或该位置已有棋子。"
        self.start()
        mover = self.turn
        label = self._position_label(row, col)
        self._apply_move(row, col)
        self.undo_available = True
        mover_player = self.player_of(mover)
        if self._check_win(row, col):
            self._finish(mover_player, "win", f"{mover_player.name} 在 {label} 形成五连获胜")
            return True, f"{mover_player.name} 落子 {label}，五连获胜！"
        if self.board.is_full():
            self._finish(None, "draw", "棋盘已满，和棋")
            return True, "棋盘已满，和棋。"
        messages = [f"{mover_player.name} 落子 {label}。"]
        if self._threat_cells(mover, WIN_LENGTH):
            messages.append("警告：对方可在下一手形成五连，请立即防守！")
        elif self._threat_cells(mover, THREAT_LENGTH):
            messages.append("提示：对方存在四连威胁线，请注意防守。")
        if len(self.moves) % SNAPSHOT_INTERVAL == 0:
            self._save_snapshot()
        else:
            self._update_progress()
        return True, " ".join(messages)

    def undo(self):
        """Undo only the last move."""
        if self.finished:
            return False, "对局已结束，无法撤销。"
        if not self.undo_available or not self.move_cells:
            return False, "只能撤销上一步操作，且每步只能撤销一次。"
        row, col, color = self.move_cells.pop()
        label = self.moves.pop()
        self.board.place_piece(row, col, None)
        self.turn = color
        self.undo_available = False
        if self.game_id is not None:
            self.db_manager.add_operation_log(
                self.game_id, "undo", f"撤销 {self.player_of(color).name} 的落子 {label}")
        self._update_progress()
        return True, f"已撤销 {self.player_of(color).name} 的落子 {label}。"

    def forfeit(self, player=None):
        if self.finished:
            return False, "对局已结束。"
        self.start()
        loser = player or self.player_of(self.turn)
        winner = self.player2 if loser.player_id == self.player1.player_id else self.player1
        self._finish(winner, "forfeit", f"{loser.name} 认输，{winner.name} 获胜")
        return True, f"{loser.name} 认输，{winner.name} 获胜。"

    def _finish(self, winner, result, reason):
        self.finished = True
        self.winner = winner
        self.is_draw = winner is None
        self.end_reason = reason
        if self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, result, reason)
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner else None,
                time.time(),
                len(self.moves),
                " ".join(self.moves),
            )

    def _update_progress(self):
        if self.game_id is not None:
            self.db_manager.update_battle_progress(self.game_id, len(self.moves), " ".join(self.moves))

    def _save_snapshot(self):
        if self.game_id is None:
            return
        state = json.dumps({"moves": self.moves}, ensure_ascii=False)
        self.db_manager.save_recovery_snapshot(self.game_id, len(self.moves), state)
        self._update_progress()

    def pause(self):
        """Save the current state so the battle can be continued later."""
        if self.finished or self.game_id is None:
            return
        self._save_snapshot()
        self.db_manager.add_operation_log(self.game_id, "pause", "暂存对局并退出")

    def resume(self, battle_id, start_time, state_data):
        """Rebuild the game from a recovery snapshot (JSON with a 'moves' list)."""
        self.game_id = battle_id
        self.start_time = start_time
        data = json.loads(state_data) if state_data else {}
        self.board = GomokuBoard()
        self.moves = []
        self.move_cells = []
        self.turn = BLACK
        self.undo_available = False
        for label in data.get("moves", []):
            position = self._parse_position(label)
            if position is None or not self._is_valid_move(*position):
                raise ValueError(f"恢复失败：无效的历史走法 {label}")
            self._apply_move(*position)
        self.db_manager.add_operation_log(battle_id, "resume", "从暂存/异常状态恢复对局")

    # ------------------------------------------------------------------
    # presentation and interaction
    # ------------------------------------------------------------------
    def _display_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    def render_board(self):
        return self.board.render(self._display_style())

    def _status_line(self):
        symbol = "●黑" if self.turn == BLACK else "○白"
        return f"当前回合：{self.player_of(self.turn).name}（{symbol}）  已下 {len(self.moves)} 手"

    def run(self):
        """Interactive loop. Returns 'finished' or 'paused'."""
        self.start()
        print("五子棋对局开始！黑子(●)先手。")
        print("输入坐标落子（如 H8，列A-O，行1-15）；u 撤销上一步；f 认输；s 暂存并退出。")
        while not self.finished:
            print(self.render_board())
            print(self._status_line())
            prompt = f"[{self.player_of(self.turn).name}] 请输入坐标: "
            try:
                text = input(prompt).strip()
            except EOFError:
                self.pause()
                return "paused"
            lowered = text.lower()
            if lowered in ("s", "save", "q"):
                self.pause()
                print("对局已暂存，可通过【继续对局】恢复。")
                return "paused"
            if lowered in ("u", "undo"):
                _, message = self.undo()
                print(message)
                continue
            if lowered in ("f", "forfeit", "resign"):
                confirm = input("确认认输？(y/n): ").strip().lower()
                if confirm == "y":
                    _, message = self.forfeit()
                    print(message)
                continue
            position = self._parse_position(text)
            if position is None:
                print("坐标格式错误，请输入如 A10 的格式（列A-O，行1-15）。")
                continue
            _, message = self.make_move(*position)
            print(message)
        print(self.render_board())
        print(f"对局结束：{self.end_reason}")
        return "finished"
