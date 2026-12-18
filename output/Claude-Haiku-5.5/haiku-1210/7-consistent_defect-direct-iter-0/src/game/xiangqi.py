"""Chinese Chess (Xiangqi) battle module: 9x10 board, full move rules and minimax tips."""

import re
import time

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
KINDS = "KAEHRCP"
INITIAL_LAYOUT = (
    "rheakaehr",
    ".........",
    ".c.....c.",
    "p.p.p.p.p",
    ".........",
    ".........",
    "P.P.P.P.P",
    ".C.....C.",
    ".........",
    "RHEAKAEHR",
)
ORTHOGONAL = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIAGONAL = ((1, 1), (1, -1), (-1, 1), (-1, -1))
VALUES = {"K": 10000, "A": 200, "E": 200, "H": 420, "R": 900, "C": 450, "P": 100}
INF = 10 ** 9
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
TIP_HISTORY_LENGTH = 10
_MOVE_PATTERN = re.compile(r"^\s*([a-iA-I])(\d)\s*[-\s]?\s*([a-iA-I])(\d)\s*$")


def color_of(piece):
    return RED if piece.isupper() else BLACK


def opponent_of(color):
    return BLACK if color == RED else RED


def palace_rows(color):
    return (7, 9) if color == RED else (0, 2)


def crossed_river(color, row):
    return row <= 4 if color == RED else row >= 5


def forward_step(color):
    return -1 if color == RED else 1


def kings_face(board):
    """True when both generals stand on one file with no piece between them."""
    red_king = board.find_king(RED)
    black_king = board.find_king(BLACK)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    low, high = sorted((red_king[0], black_king[0]))
    for r in range(low + 1, high):
        if board.get(r, col) is not None:
            return False
    return True


def evaluate(board):
    """Static evaluation from Red's perspective (positive favours Red)."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = board.get(r, c)
            if piece is None:
                continue
            color = color_of(piece)
            kind = piece.upper()
            value = VALUES[kind]
            if kind == "P" and crossed_river(color, r):
                value += 60
            if kind in ("H", "C", "R"):
                value += (4 - abs(c - 4)) * 5
            score += value if color == RED else -value
    return score


class XiangqiBoard:
    """9 columns x 10 rows. grid[row][col] holds a piece code or None.

    Row 0 is Black's back rank, row 9 is Red's back rank. Uppercase = Red, lowercase = Black.
    """

    ROWS = ROWS
    COLS = COLS

    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        for r, line in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece code; None clears the cell."""
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of board: ({row}, {col})")
        if piece is not None and (not isinstance(piece, str) or len(piece) != 1
                                  or piece.upper() not in KINDS):
            raise ValueError(f"invalid xiangqi piece: {piece!r}")
        self.grid[row][col] = piece

    def find_king(self, color):
        target = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return (r, c)
        return None

    def copy(self):
        clone = XiangqiBoard(setup=False)
        clone.grid = [row[:] for row in self.grid]
        return clone

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        lines = ["   " + "".join(chr(ord("a") + c) + sep for c in range(COLS))]
        for r in range(ROWS):
            cells = "".join((self.grid[r][c] or "+") + sep for c in range(COLS))
            lines.append(f"{r:>2} " + cells.rstrip())
            if r == 4:
                lines.append("   ~~~~~~~~~~  楚 河      汉 界  ~~~~~~~~~~")
        return "\n".join(lines)


def position_label(row, col):
    return f"{chr(ord('a') + col)}{row}"


class XiangqiGame:
    """A two-player Xiangqi match. Player1 plays Red and moves first."""

    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.current_turn = RED
        self.history = []
        self.eval_history = []
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.operation_log = []
        self._can_undo = False

    # ------------------------------------------------------------------ state helpers
    @property
    def total_moves(self):
        return len(self.history)

    def player_for_color(self, color):
        return self.player1 if color == RED else self.player2

    def current_player(self):
        return self.player_for_color(self.current_turn)

    def move_sequence_text(self):
        return ",".join(
            f"{h['from'][0]}{h['from'][1]}{h['to'][0]}{h['to'][1]}" for h in self.history
        )

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def _parse_move(self, text):
        match = _MOVE_PATTERN.match(text or "")
        if not match:
            return None
        fc = ord(match.group(1).lower()) - ord("a")
        fr = int(match.group(2))
        tc = ord(match.group(3).lower()) - ord("a")
        tr = int(match.group(4))
        return fr, fc, tr, tc

    # ------------------------------------------------------------------ rule engine
    def pseudo_targets(self, board, row, col):
        """Destinations allowed by the piece's movement pattern (ignores check safety)."""
        piece = board.get(row, col)
        if piece is None:
            return []
        color = color_of(piece)
        kind = piece.upper()
        targets = []

        def add(r, c):
            if board.in_bounds(r, c):
                occupant = board.get(r, c)
                if occupant is None or color_of(occupant) != color:
                    targets.append((r, c))

        if kind in ("K", "A"):
            low, high = palace_rows(color)
            steps = ORTHOGONAL if kind == "K" else DIAGONAL
            for dr, dc in steps:
                nr, nc = row + dr, col + dc
                if low <= nr <= high and 3 <= nc <= 5:
                    add(nr, nc)
        elif kind == "E":
            for dr, dc in DIAGONAL:
                eye_r, eye_c = row + dr, col + dc
                nr, nc = row + 2 * dr, col + 2 * dc
                if not board.in_bounds(nr, nc) or board.get(eye_r, eye_c) is not None:
                    continue
                if (color == RED and nr < 5) or (color == BLACK and nr > 4):
                    continue
                add(nr, nc)
        elif kind == "H":
            for dr, dc in ORTHOGONAL:
                leg_r, leg_c = row + dr, col + dc
                if not board.in_bounds(leg_r, leg_c) or board.get(leg_r, leg_c) is not None:
                    continue
                if dr != 0:
                    add(row + 2 * dr, col + 1)
                    add(row + 2 * dr, col - 1)
                else:
                    add(row + 1, col + 2 * dc)
                    add(row - 1, col + 2 * dc)
        elif kind == "R":
            for dr, dc in ORTHOGONAL:
                nr, nc = row + dr, col + dc
                while board.in_bounds(nr, nc):
                    occupant = board.get(nr, nc)
                    if occupant is None:
                        targets.append((nr, nc))
                    else:
                        if color_of(occupant) != color:
                            targets.append((nr, nc))
                        break
                    nr += dr
                    nc += dc
        elif kind == "C":
            for dr, dc in ORTHOGONAL:
                nr, nc = row + dr, col + dc
                screened = False
                while board.in_bounds(nr, nc):
                    occupant = board.get(nr, nc)
                    if not screened:
                        if occupant is None:
                            targets.append((nr, nc))
                        else:
                            screened = True
                    elif occupant is not None:
                        if color_of(occupant) != color:
                            targets.append((nr, nc))
                        break
                    nr += dr
                    nc += dc
        elif kind == "P":
            add(row + forward_step(color), col)
            if crossed_river(color, row):
                add(row, col - 1)
                add(row, col + 1)
        return targets

    def _attacked(self, board, row, col, by_color):
        for r in range(ROWS):
            for c in range(COLS):
                piece = board.get(r, c)
                if piece is not None and color_of(piece) == by_color:
                    if (row, col) in self.pseudo_targets(board, r, c):
                        return True
        return False

    def in_check(self, board, color):
        king = board.find_king(color)
        if king is None:
            return True
        return self._attacked(board, king[0], king[1], opponent_of(color))

    def _is_safe_after(self, board, fr, fc, tr, tc):
        piece = board.get(fr, fc)
        color = color_of(piece)
        simulated = board.copy()
        simulated.place_piece(tr, tc, piece)
        simulated.place_piece(fr, fc, None)
        return not self.in_check(simulated, color) and not kings_face(simulated)

    def legal_moves(self, board=None, color=None):
        """All legal (from_row, from_col, to_row, to_col) moves for a side."""
        board = self.board if board is None else board
        color = self.current_turn if color is None else color
        moves = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = board.get(r, c)
                if piece is None or color_of(piece) != color:
                    continue
                for tr, tc in self.pseudo_targets(board, r, c):
                    if self._is_safe_after(board, r, c, tr, tc):
                        moves.append((r, c, tr, tc))
        return moves

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return False
        piece = self.board.get(from_row, from_col)
        if piece is None or color_of(piece) != self.current_turn:
            return False
        if (to_row, to_col) not in self.pseudo_targets(self.board, from_row, from_col):
            return False
        return self._is_safe_after(self.board, from_row, from_col, to_row, to_col)

    def _explain_invalid(self, fr, fc, tr, tc):
        if not (self.board.in_bounds(fr, fc) and self.board.in_bounds(tr, tc)):
            return "坐标超出棋盘范围（列 a-i，行 0-9）。"
        piece = self.board.get(fr, fc)
        if piece is None:
            return "起点没有棋子。"
        if color_of(piece) != self.current_turn:
            return "这不是你的棋子。"
        if (tr, tc) not in self.pseudo_targets(self.board, fr, fc):
            return "该棋子不能这样移动，或目标位置被己方棋子占据。"
        return "此走法会导致己方老将被将军或双方老将照面。"

    # ------------------------------------------------------------------ move handling
    def start(self):
        if self.game_id is None:
            self.start_time = time.time()
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
            )
        return self.game_id

    def _apply_move(self, fr, fc, tr, tc):
        piece = self.board.get(fr, fc)
        captured = self.board.get(tr, tc)
        mover = color_of(piece)
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        self.history.append({"from": (fr, fc), "to": (tr, tc), "piece": piece,
                             "captured": captured, "mover": mover})
        self.current_turn = opponent_of(mover)
        return mover, captured

    def make_move(self, from_row, from_col, to_row, to_col):
        """Play a move for the side to move. Returns (success, message)."""
        if self.finished:
            return False, "对局已经结束。"
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False, "非法走子：" + self._explain_invalid(from_row, from_col, to_row, to_col)
        self.start()
        mover_player = self.current_player()
        mover, captured = self._apply_move(from_row, from_col, to_row, to_col)
        self._can_undo = True
        move_text = f"{position_label(from_row, from_col)}->{position_label(to_row, to_col)}"
        self.operation_log.append(f"第{len(self.history)}手 {mover_player.name} {move_text}")
        message = f"{mover_player.name} 走 {move_text}"
        if captured is not None:
            message += f"，吃掉 {captured}"
        self.eval_history.append(evaluate(self.board))
        del self.eval_history[:-TIP_HISTORY_LENGTH]

        if captured is not None and captured.upper() == "K":
            self._finish(mover_player)
            return True, message + "，擒获老将，获胜！"

        if not self.legal_moves():
            self._finish(mover_player)
            if self.in_check(self.board, self.current_turn):
                return True, message + "，对方被将死，获胜！"
            return True, message + "，对方无子可动（困毙判负），获胜！"

        if self.in_check(self.board, self.current_turn):
            message += "，将军！"
        self._checkpoint()
        return True, message

    def undo(self):
        """Undo only the most recent move. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self._can_undo or not self.history:
            return False, "只能撤销上一手棋。"
        entry = self.history.pop()
        fr, fc = entry["from"]
        tr, tc = entry["to"]
        self.board.place_piece(fr, fc, entry["piece"])
        self.board.place_piece(tr, tc, entry["captured"])
        self.current_turn = entry["mover"]
        if self.eval_history:
            self.eval_history.pop()
        self._can_undo = False
        self.operation_log.append(f"悔棋：撤销 {position_label(fr, fc)}->{position_label(tr, tc)}")
        self._checkpoint(force=True)
        return True, "已撤销上一手棋。"

    def forfeit(self, player=None):
        """Forfeit (default: current player). The opponent wins."""
        if self.finished:
            return None
        loser = player or self.current_player()
        winner = self.player2 if loser.player_id == self.player1.player_id else self.player1
        self.operation_log.append(f"{loser.name} 认输")
        self._finish(winner)
        return winner

    def _finish(self, winner):
        self.finished = True
        self.winner = winner
        self.start()
        self.db_manager.finish_game(
            self.game_id,
            winner.player_id if winner is not None else None,
            time.time(),
            len(self.history),
            self.move_sequence_text(),
        )

    def _checkpoint(self, force=False):
        if self.game_id is None:
            return
        if force or (self.history and len(self.history) % 5 == 0):
            self.db_manager.update_game_progress(
                self.game_id, len(self.history), self.move_sequence_text()
            )

    def restore(self, game_id, sequence_text, start_time=None):
        """Recover an unfinished game by replaying its stored moves. Returns moves restored."""
        self.game_id = game_id
        self.start_time = start_time if start_time is not None else time.time()
        restored = 0
        for token in [t for t in (sequence_text or "").split(",") if t.strip()]:
            token = token.strip()
            if len(token) != 4 or not token.isdigit():
                break
            fr, fc, tr, tc = (int(ch) for ch in token)
            if not self._is_valid_move(fr, fc, tr, tc):
                break
            mover, _ = self._apply_move(fr, fc, tr, tc)
            restored += 1
            self.eval_history.append(evaluate(self.board))
            del self.eval_history[:-TIP_HISTORY_LENGTH]
            if not self.legal_moves():
                self._finish(self.player_for_color(mover))
                break
        self._can_undo = False
        return restored

    # ------------------------------------------------------------------ minimax tips
    def _minimax(self, board, depth, turn):
        """Minimax search returning the Red-perspective score."""
        if depth == 0:
            return evaluate(board)
        moves = self.legal_moves(board, turn)
        if not moves:
            return -INF if turn == RED else INF
        if turn == RED:
            best = -INF
            for fr, fc, tr, tc in moves:
                child = self._simulate(board, fr, fc, tr, tc)
                best = max(best, self._minimax(child, depth - 1, BLACK))
            return best
        best = INF
        for fr, fc, tr, tc in moves:
            child = self._simulate(board, fr, fc, tr, tc)
            best = min(best, self._minimax(child, depth - 1, RED))
        return best

    @staticmethod
    def _simulate(board, fr, fc, tr, tc):
        child = board.copy()
        piece = child.get(fr, fc)
        child.place_piece(tr, tc, piece)
        child.place_piece(fr, fc, None)
        return child

    def get_tip(self, depth=2):
        """Best move for the side to move via minimax. Returns ((fr, fc, tr, tc), score) or None."""
        moves = self.legal_moves()
        if not moves:
            return None
        maximizing = self.current_turn == RED
        best_move = None
        best_score = None
        for fr, fc, tr, tc in moves:
            child = self._simulate(self.board, fr, fc, tr, tc)
            score = self._minimax(child, depth - 1, opponent_of(self.current_turn))
            if best_score is None or (maximizing and score > best_score) \
                    or (not maximizing and score < best_score):
                best_move = (fr, fc, tr, tc)
                best_score = score
        return best_move, best_score

    # ------------------------------------------------------------------ interaction
    def show(self):
        print(self.board.render(self._style()))
        side = "红方" if self.current_turn == RED else "黑方"
        last = self.history[-1] if self.history else None
        last_text = "上一手: 无"
        if last:
            last_text = (f"上一手: {position_label(*last['from'])}->"
                         f"{position_label(*last['to'])}")
        print(f"第 {len(self.history) + 1} 手 | 轮到: {self.current_player().name}({side}) | {last_text}")
        if not self.finished and self.in_check(self.board, self.current_turn):
            print("当前处于被将军状态！")

    def _print_tip(self):
        tip = self.get_tip()
        if tip is None:
            print("当前无可行走法。")
            return
        (fr, fc, tr, tc), score = tip
        print(f"提示：建议走 {position_label(fr, fc)}->{position_label(tr, tc)}（红方视角评估 {score:+d}）")
        if self.eval_history:
            trend = ", ".join(f"{s:+d}" for s in self.eval_history)
            print(f"最近 {len(self.eval_history)} 手局势评估（红方视角）: {trend}")

    def run(self):
        """Interactive loop. Returns the winner Player (None for a suspended game)."""
        self.start()
        print("中国象棋对局开始。红方(大写)先行。走子格式: 列a-i + 行0-9 + 列 + 行，例如 b2e2")
        print("指令: undo 悔棋 | tip 提示 | forfeit 认输 | save 保存退出")
        while not self.finished:
            self.show()
            side = "红方" if self.current_turn == RED else "黑方"
            try:
                text = input(f"{self.current_player().name}({side})> ").strip()
            except EOFError:
                text = "save"
            if not text:
                continue
            command = text.lower()
            if command in ("save", "quit", "exit"):
                self._checkpoint(force=True)
                print("对局已保存，可通过【继续对局】恢复。")
                return None
            if command == "undo":
                print(self.undo()[1])
                continue
            if command in ("tip", "hint"):
                self._print_tip()
                continue
            if command == "forfeit":
                self.forfeit()
                print("已认输。")
                break
            move = self._parse_move(text)
            if move is None:
                print("走子格式错误，请输入类似 b2e2 的格式（列a-i，行0-9）。")
                continue
            _, message = self.make_move(*move)
            print(message)
        self.show()
        return self.winner
