"""Chinese chess (xiangqi) board and battle flow. player1 plays Red (moves first), player2 Black."""

import re
import time

from .xiangqi_rules import (
    ROWS,
    COLS,
    PIECE_KINDS,
    can_move_piece,
    is_in_check,
    legal_moves,
    apply_move,
    find_king,
    minimax,
    in_board,
)

COLUMN_LETTERS = "abcdefghi"

INITIAL_LAYOUT = (
    ("r", "h", "e", "a", "k", "a", "e", "h", "r"),
    (None, None, None, None, None, None, None, None, None),
    (None, "c", None, None, None, None, None, "c", None),
    ("p", None, "p", None, "p", None, "p", None, "p"),
    (None, None, None, None, None, None, None, None, None),
    (None, None, None, None, None, None, None, None, None),
    ("P", None, "P", None, "P", None, "P", None, "P"),
    (None, "C", None, None, None, None, None, "C", None),
    (None, None, None, None, None, None, None, None, None),
    ("R", "H", "E", "A", "K", "A", "E", "H", "R"),
)


class XiangqiBoard:
    """10x9 xiangqi board. grid[row][col] is a piece code or None."""

    STYLE_GAP = {"compact": 1, "standard": 2, "expanded": 3}
    RIVER_ROW = 4  # the river lies between rows 4 and 5

    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        self.grid = [list(row) for row in INITIAL_LAYOUT]

    def in_bounds(self, row, col):
        return in_board(row, col)

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of board: ({row}, {col})")
        if piece is not None:
            if not isinstance(piece, str) or len(piece) != 1 or piece.upper() not in PIECE_KINDS:
                raise ValueError(f"invalid xiangqi piece: {piece!r}")
        self.grid[row][col] = piece

    def render(self, style="standard"):
        gap = self.STYLE_GAP.get(style, self.STYLE_GAP["standard"])
        lines = ["    " + "".join(COLUMN_LETTERS[c].ljust(gap) for c in range(COLS)).rstrip()]
        for r in range(ROWS):
            cells = "".join((self.grid[r][c] or "+").ljust(gap) for c in range(COLS))
            lines.append(f"{r:>3} " + cells.rstrip())
            if r == self.RIVER_ROW:
                river_width = max(1, COLS * gap - 4)
                lines.append("    楚河" + " " * river_width + "汉界")
        return "\n".join(lines)


class XiangqiGame:
    """A two-player xiangqi battle with move validation, check detection and hints."""

    CACHE_INTERVAL = 5
    MAX_MOVES = 300
    # Minimax hints are only offered in the late phase of a game.
    HINT_MIN_MOVES = 40
    HINT_DEPTH = 2

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.history = []  # (fr, fc, tr, tc, moved_piece, captured_piece)
        self.red_to_move = True
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.result = None
        self._undo_available = False

    # ------------------------------------------------------------------ helpers
    def player_of(self, red):
        return self.player1 if red else self.player2

    @staticmethod
    def _side_label(red):
        return "红方" if red else "黑方"

    @staticmethod
    def format_move(fr, fc, tr, tc):
        return f"{COLUMN_LETTERS[fc]}{fr}{COLUMN_LETTERS[tc]}{tr}"

    @staticmethod
    def parse_move(text):
        """Parse text like 'h2e2' or 'h2 e2' into (fr, fc, tr, tc). Returns None when invalid."""
        if not isinstance(text, str):
            return None
        match = re.fullmatch(r"([a-i])(\d)\s*-?\s*([a-i])(\d)", text.strip().lower())
        if not match:
            return None
        fc = COLUMN_LETTERS.index(match.group(1))
        fr = int(match.group(2))
        tc = COLUMN_LETTERS.index(match.group(3))
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Check piece movement rules and that the move does not leave own king in check."""
        grid = self.board.grid
        if not (in_board(from_row, from_col) and in_board(to_row, to_col)):
            return False
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        if not can_move_piece(grid, from_row, from_col, to_row, to_col):
            return False
        red = piece.isupper()
        after = apply_move(grid, from_row, from_col, to_row, to_col)
        if find_king(after, red) is None:
            return True
        return not is_in_check(after, red)

    def _style(self):
        if self.config is not None and hasattr(self.config, "get_board_style"):
            return self.config.get_board_style()
        return "standard"

    def _log_op(self, action, detail=""):
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, action, detail)

    def _move_tokens(self):
        return [self.format_move(fr, fc, tr, tc) for fr, fc, tr, tc, _, _ in self.history]

    def _flush_logs(self):
        if self.game_id is None:
            return
        entries = []
        for fr, fc, tr, tc, moved, _ in self.history:
            red = moved.isupper()
            entries.append((self.player_of(red).player_id, self.format_move(fr, fc, tr, tc)))
        self.db.replace_battle_logs(self.game_id, entries)

    def _apply(self, fr, fc, tr, tc):
        """Apply a validated move and flip the turn. Returns the captured piece."""
        grid = self.board.grid
        moved = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = moved
        grid[fr][fc] = None
        self.history.append((fr, fc, tr, tc, moved, captured))
        self.red_to_move = not self.red_to_move
        return captured

    # ------------------------------------------------------------------ lifecycle
    def start(self):
        if self.game_id is not None:
            return self.game_id
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time
        )
        self._log_op("开始对局", f"{self.player1.name}(红) vs {self.player2.name}(黑)")
        return self.game_id

    def restore(self, game_id, start_time, log_entries):
        """Rebuild the battle from cached logs after an abnormal exit."""
        self.game_id = game_id
        self.start_time = start_time
        self.board = XiangqiBoard()
        self.history = []
        self.red_to_move = True
        for step, _player_id, token in sorted(log_entries, key=lambda e: e[0]):
            parsed = self.parse_move(token)
            if parsed is None:
                raise ValueError(f"第{step}步记录无效: {token}")
            piece = self.board.get_piece(parsed[0], parsed[1])
            if piece is None or piece.isupper() != self.red_to_move \
                    or not self._is_valid_move(*parsed):
                raise ValueError(f"第{step}步记录无效: {token}")
            self._apply(*parsed)
        self._undo_available = False
        self._log_op("恢复对局", f"从第{len(self.history)}步恢复")

    def make_move(self, from_row, from_col, to_row, to_col):
        """Move a piece. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束。"
        if not (in_board(from_row, from_col) and in_board(to_row, to_col)):
            return False, "坐标超出棋盘范围。"
        piece = self.board.get_piece(from_row, from_col)
        if piece is None:
            return False, "起点没有棋子。"
        if piece.isupper() != self.red_to_move:
            return False, "这不是当前执手方的棋子。"
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False, "走法不符合规则，或该走法会使己方将帅被将军。"

        mover_red = self.red_to_move
        token = self.format_move(from_row, from_col, to_row, to_col)
        captured = self._apply(from_row, from_col, to_row, to_col)
        self._undo_available = True
        self._log_op("走子", f"{token} ({self._side_label(mover_red)})")

        if captured is not None and captured.upper() == "K":
            self._finish(self.player_of(mover_red), "win")
            return True, f"{token} 吃掉将帅，{self.player_of(mover_red).name} 获胜！"
        if not legal_moves(self.board.grid, self.red_to_move):
            self._finish(self.player_of(mover_red), "win")
            return True, f"{token} 将死对方，{self.player_of(mover_red).name} 获胜！"
        if len(self.history) >= self.MAX_MOVES:
            self._finish(None, "draw")
            return True, "达到最大回合数，和棋。"

        if len(self.history) % self.CACHE_INTERVAL == 0:
            self._flush_logs()
        message = f"{token} 走子成功。"
        if is_in_check(self.board.grid, self.red_to_move):
            message += f"{self._side_label(self.red_to_move)}被将军！"
        return True, message

    def undo(self):
        """Undo only the most recent move. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self._undo_available or not self.history:
            return False, "只能撤销最近一步走子，且只能撤销一次。"
        fr, fc, tr, tc, moved, captured = self.history.pop()
        grid = self.board.grid
        grid[fr][fc] = moved
        grid[tr][tc] = captured
        self.red_to_move = moved.isupper()
        self._undo_available = False
        self._flush_logs()
        self._log_op("悔棋", self.format_move(fr, fc, tr, tc))
        return True, "已撤销最近一步走子。"

    def get_hint(self):
        """Minimax-based tip. Returns (move text or None, message)."""
        if self.finished:
            return None, "对局已结束。"
        if len(self.history) < self.HINT_MIN_MOVES:
            return None, f"提示功能仅在对局后期（第{self.HINT_MIN_MOVES}回合之后）开放。"
        _, move = minimax(self.board.grid, self.HINT_DEPTH, self.red_to_move)
        if move is None:
            return None, "暂无可用提示。"
        text = self.format_move(*move)
        return text, f"建议走法：{text}"

    def forfeit(self, red=None):
        if self.finished:
            return False, "对局已结束。"
        loser = self.red_to_move if red is None else red
        winner = self.player_of(not loser)
        self._finish(winner, "forfeit")
        return True, f"{self._side_label(loser)}认输，{winner.name} 获胜。"

    def _finish(self, winner, result):
        if self.finished:
            return
        self.finished = True
        self.winner = winner
        self.result = result
        if self.game_id is not None:
            self._flush_logs()
            self.db.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                int(time.time()),
                len(self.history),
                self._move_tokens(),
                result=result,
            )
            self._log_op("对局结束", result)

    def _suspend(self):
        if self.game_id is not None and not self.finished:
            self._flush_logs()
            self._log_op("暂存退出", f"已走 {len(self.history)} 步")

    # ------------------------------------------------------------------ interaction
    def play(self):
        """Interactive battle loop. Returns the result string."""
        if self.finished:
            return self.result
        if self.game_id is None:
            self.start()
        print("\n=== 中国象棋对局 ===")
        print(f"红方: {self.player1.name}    黑方: {self.player2.name}")
        print("指令: 走子如 h2e2 | u 悔棋 | f 认输 | h 提示(后期) | q 保存并退出")
        try:
            while not self.finished:
                print(self.board.render(self._style()))
                side = self._side_label(self.red_to_move)
                try:
                    text = input(f"[{self.player_of(self.red_to_move).name} / {side}] 请输入: ").strip()
                except EOFError:
                    text = "q"
                lowered = text.lower()
                if lowered in ("q", "quit", "exit"):
                    self._suspend()
                    print("对局已保存，可在“继续对局”中恢复。")
                    return "suspended"
                if lowered == "u":
                    print(self.undo()[1])
                    continue
                if lowered == "f":
                    print(self.forfeit()[1])
                    continue
                if lowered == "h":
                    print(self.get_hint()[1])
                    continue
                parsed = self.parse_move(text)
                if parsed is None:
                    print("输入格式错误，请输入如 h2e2 的走法（列 a-i，行 0-9）。")
                    continue
                print(self.make_move(*parsed)[1])
        except KeyboardInterrupt:
            self._suspend()
            raise
        print(self.board.render(self._style()))
        print(f"对局结束：{self.result}")
        return self.result
