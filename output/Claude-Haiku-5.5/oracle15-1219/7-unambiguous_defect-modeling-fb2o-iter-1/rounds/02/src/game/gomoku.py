"""Gomoku (five in a row) rules, interaction and battle recording."""

import time

from data.cache import BattleCache
from game.move_codec import GOMOKU_SIZE, COL_LETTERS_GOMOKU, gomoku_token, parse_gomoku_token
from utils.config import DEFAULT_DISPLAY_STYLE, DISPLAY_SEPARATORS

GAME_TYPE = "gomoku"
BLACK = "B"
WHITE = "W"
PLAYER_COLORS = (BLACK, WHITE)
EMPTY_SYMBOL = "+"
SYMBOLS = {BLACK: "●", WHITE: "○"}
PIECE_ALIASES = {"B": BLACK, "b": BLACK, "●": BLACK, "W": WHITE, "w": WHITE, "○": WHITE}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5

HELP_TEXT = (
    "可用指令:\n"
    "  坐标落子: 列字母A-O + 行号1-15，例如 H8\n"
    "  悔棋    : 撤销上一手棋（仅限一步）\n"
    "  认输    : 当前行动方认输\n"
    "  保存退出: 保存当前进度并返回主菜单\n"
)


class GomokuBoard:
    """15x15 board. grid[row][col] holds 'B', 'W' or None."""

    def __init__(self, size=GOMOKU_SIZE, display_style=DEFAULT_DISPLAY_STYLE):
        self.rows = size
        self.columns = size
        self.display_style = display_style
        self.grid = [[None] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.columns

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place 'B'/'W' (or '●'/'○'); piece None clears the cell. Row/col are 0-based."""
        if not self.in_bounds(row, col):
            raise ValueError(f"position out of bounds: ({row}, {col})")
        if piece is None:
            self.grid[row][col] = None
            return
        if piece not in PIECE_ALIASES:
            raise ValueError(f"unknown piece: {piece!r}")
        self.grid[row][col] = PIECE_ALIASES[piece]

    def render(self):
        separator = DISPLAY_SEPARATORS.get(self.display_style, " ")
        lines = ["   " + separator.join(COL_LETTERS_GOMOKU[: self.columns])]
        for r in range(self.rows):
            cells = [SYMBOLS.get(self.grid[r][c], EMPTY_SYMBOL) for c in range(self.columns)]
            lines.append(f"{r + 1:>2} " + separator.join(cells))
        return "\n".join(lines)


class GomokuGame:
    """A two-player gomoku battle. Constructing the game does not start it."""

    GAME_TYPE = GAME_TYPE

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.players = (player1, player2)
        self.db_manager = db_manager
        self.config_manager = config_manager
        style = getattr(config_manager, "display_style", DEFAULT_DISPLAY_STYLE)
        self.board = GomokuBoard(display_style=style)
        self.current_index = 0          # 0 -> player1 (black), 1 -> player2 (white)
        self.move_history = []          # dicts: row, col, player_index
        self.game_id = None
        self.cache = None
        self.started_at = None
        self.finished = False
        self.winner_index = None
        self.result_detail = ""
        self.forfeited = False
        self.can_undo = False

    # ----- basic state -----
    def current_color(self):
        return PLAYER_COLORS[self.current_index]

    def sequence_string(self):
        return " ".join(gomoku_token(m["row"], m["col"]) for m in self.move_history)

    def _log(self, action, description):
        if self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, action, description)

    # ----- lifecycle -----
    def start(self):
        if self.game_id is not None:
            return
        self.started_at = time.time()
        self.game_id = self.db_manager.create_game_record(
            GAME_TYPE, self.player1.player_id, self.player2.player_id, self.started_at
        )
        self.cache = BattleCache(self.db_manager, self.game_id)
        self._log("start", f"对局开始：{self.player1.name}(黑) vs {self.player2.name}(白)")

    def resume(self, game_id, move_tokens):
        """Restore an unfinished battle by replaying its recorded moves."""
        if self.game_id is not None:
            raise RuntimeError("game already started")
        self.game_id = game_id
        self.started_at = time.time()
        self.cache = BattleCache(self.db_manager, game_id)
        for token in move_tokens:
            position = self._parse_position(token)
            if position is None or not self._is_valid_move(*position):
                raise ValueError(f"非法的历史走法记录: {token}")
            row, col = position
            mover = self._apply_move(row, col)
            if self._check_win(row, col):
                self._finish(mover, "五连珠获胜")
                break
        self._log("resume", f"从缓存恢复对局，已走 {len(self.move_history)} 手")

    def suspend(self):
        """Save current progress (used when leaving or on abnormal exit)."""
        if self.cache is not None and not self.finished:
            self.cache.flush(len(self.move_history), self.sequence_string())

    # ----- rules -----
    def _parse_position(self, text):
        return parse_gomoku_token(text)

    def _is_valid_move(self, row, col):
        if not self.board.in_bounds(row, col):
            return False
        return self.board.get_piece(row, col) is None

    def _count_line(self, row, col, dr, dc):
        """Depth-first search over same-colour stones connected along the direction (dr, dc)."""
        color = self.board.get_piece(row, col)
        if color is None:
            return 0
        visited = set()
        stack = [(row, col)]
        count = 0
        while stack:
            r, c = stack.pop()
            if (r, c) in visited:
                continue
            visited.add((r, c))
            count += 1
            for sign in (1, -1):
                nr, nc = r + sign * dr, c + sign * dc
                if (self.board.in_bounds(nr, nc) and (nr, nc) not in visited
                        and self.board.get_piece(nr, nc) == color):
                    stack.append((nr, nc))
        return count

    def _check_win(self, row, col):
        if not self.board.in_bounds(row, col) or self.board.get_piece(row, col) is None:
            return False
        for dr, dc in DIRECTIONS:
            if self._count_line(row, col, dr, dc) >= WIN_LENGTH:
                return True
        return False

    def _threat_lines(self, row, col):
        """Pre-check threatening lines through (row, col).

        Returns (dr, dc, length, open_ends) for every line of length >= 3.
        """
        color = self.board.get_piece(row, col)
        results = []
        if color is None:
            return results
        for dr, dc in DIRECTIONS:
            length = self._count_line(row, col, dr, dc)
            if length < 3:
                continue
            open_ends = 0
            for sign in (1, -1):
                r, c = row, col
                while (self.board.in_bounds(r + sign * dr, c + sign * dc)
                       and self.board.get_piece(r + sign * dr, c + sign * dc) == color):
                    r += sign * dr
                    c += sign * dc
                nr, nc = r + sign * dr, c + sign * dc
                if self.board.in_bounds(nr, nc) and self.board.get_piece(nr, nc) is None:
                    open_ends += 1
            results.append((dr, dc, length, open_ends))
        return results

    # ----- moves -----
    def _apply_move(self, row, col):
        mover = self.current_index
        self.board.place_piece(row, col, PLAYER_COLORS[mover])
        self.move_history.append({"row": row, "col": col, "player_index": mover})
        self.current_index = 1 - mover
        return mover

    def play_move(self, row, col):
        """Play a stone. Returns (success, message)."""
        if self.finished:
            return False, "对局已经结束。"
        if not self._is_valid_move(row, col):
            if not self.board.in_bounds(row, col):
                return False, "坐标超出棋盘范围。"
            return False, "该位置已有棋子，请选择空位。"

        mover = self._apply_move(row, col)
        self.can_undo = True
        token = gomoku_token(row, col)
        color_name = "黑" if mover == 0 else "白"
        self._log("move", f"{self.players[mover].name}({color_name}) 落子 {token}")
        self.cache.record_move(len(self.move_history), self.sequence_string())

        message = f"{self.players[mover].name} 落子 {token}"
        if self._check_win(row, col):
            self._finish(mover, "五连珠获胜")
            return True, message + f"，五连珠！{self.players[mover].name} 获胜。"

        warnings = set()
        for _dr, _dc, length, open_ends in self._threat_lines(row, col):
            if length >= 4 and open_ends >= 1:
                warnings.add("冲四")
            elif length == 3 and open_ends == 2:
                warnings.add("活三")
        if warnings:
            message += f"（己方形成威胁：{'、'.join(sorted(warnings))}）"
        return True, message

    def undo(self):
        """Undo only the last move."""
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self.can_undo or not self.move_history:
            return False, "只能撤销上一手棋，当前没有可撤销的走法。"
        last = self.move_history.pop()
        self.board.place_piece(last["row"], last["col"], None)
        self.current_index = last["player_index"]
        self.can_undo = False
        token = gomoku_token(last["row"], last["col"])
        self._log("undo", f"撤销 {token}")
        self.cache.flush(len(self.move_history), self.sequence_string())
        return True, f"已撤销 {token}，轮到 {self.players[self.current_index].name} 落子。"

    def forfeit(self, player_index=None):
        if self.finished:
            return False, "对局已结束。"
        if player_index is None:
            player_index = self.current_index
        winner = 1 - player_index
        self._finish(winner, "认输", forfeited=True)
        return True, f"{self.players[player_index].name} 认输，{self.players[winner].name} 获胜。"

    def _finish(self, winner_index, detail, forfeited=False):
        if self.finished:
            return
        self.finished = True
        self.winner_index = winner_index
        self.result_detail = detail
        self.forfeited = forfeited
        winner_id = self.players[winner_index].player_id if winner_index is not None else None
        self.db_manager.finish_game(
            self.game_id, winner_id, time.time(), len(self.move_history), self.sequence_string()
        )
        self.db_manager.set_victory_detail(self.game_id, detail, forfeited)
        self._log("finish", f"对局结束：{detail}")

    # ----- interaction -----
    def _handle_command(self, raw):
        cmd = raw.strip().lower()
        if not cmd:
            return None
        if cmd in ("保存退出", "save", "exit", "quit", "退出"):
            return "suspend"
        if cmd in ("帮助", "help", "h", "?"):
            print(HELP_TEXT)
            return None
        if cmd in ("悔棋", "undo"):
            _, message = self.undo()
            print(message)
            return None
        if cmd in ("认输", "forfeit", "resign"):
            _, message = self.forfeit()
            print(message)
            return None
        position = self._parse_position(raw)
        if position is None:
            print("坐标格式错误：请输入列字母(A-O)加行号(1-15)，例如 H8。")
            return None
        _, message = self.play_move(*position)
        print(message)
        return None

    def run(self):
        """Interactive battle loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start()
        print(f"\n=== 五子棋对局 #{self.game_id} ===")
        print(f"黑(●): {self.player1.name}    白(○): {self.player2.name}")
        print("输入坐标落子，或输入: 悔棋 / 认输 / 帮助 / 保存退出")
        try:
            while not self.finished:
                print(self.board.render())
                player = self.players[self.current_index]
                color_name = "黑(●)" if self.current_index == 0 else "白(○)"
                raw = input(f"[{player.name} {color_name}] 请输入落子坐标: ").strip()
                if self._handle_command(raw) == "suspend":
                    self.suspend()
                    print("对局进度已保存，可在【继续对局】中恢复。")
                    return "suspended"
            print(self.board.render())
            winner = self.players[self.winner_index] if self.winner_index is not None else None
            print(f"对局结束：{self.result_detail}" + (f"，获胜者：{winner.name}" if winner else ""))
        except KeyboardInterrupt:
            self.suspend()
            raise
        except EOFError:
            self.suspend()
            return "suspended"
        return "finished"
