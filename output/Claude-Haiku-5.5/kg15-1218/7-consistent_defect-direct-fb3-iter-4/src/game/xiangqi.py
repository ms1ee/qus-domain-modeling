"""Chinese Chess (Xiangqi) battle module."""
import re
import time

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 45, "R": 90, "C": 50, "P": 10}
SQUARE_PATTERN = re.compile(r"\s*([a-iA-I])\s*([0-9])\s*[-, ]?\s*([a-iA-I])\s*([0-9])\s*")
COL_LETTERS = "abcdefghi"
MATE_SCORE = 100000
INF = 10 ** 9
CACHE_INTERVAL = 5
STYLE_SPACING = {"compact": 1, "standard": 2, "expanded": 3}


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 is Black's back rank, row 9 is Red's."""

    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial_position()

    def setup_initial_position(self):
        back_rank = "rheakaehr"
        for col, piece in enumerate(back_rank):
            self.grid[0][col] = piece
            self.grid[9][col] = piece.upper()
        for col in (1, 7):
            self.grid[2][col] = "c"
            self.grid[7][col] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    @staticmethod
    def in_bounds(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece code; None clears the cell."""
        if not self.in_bounds(row, col):
            raise ValueError("position out of board")
        if piece is not None and piece not in PIECE_NAMES:
            raise ValueError(f"unknown piece code: {piece!r}")
        self.grid[row][col] = piece

    def find_king(self, red):
        target = "K" if red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return (r, c)
        return None

    def pieces(self, red):
        result = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is not None and piece.isupper() == red:
                    result.append((r, c, piece))
        return result

    def render(self, style="standard"):
        width = STYLE_SPACING.get(style, 2)
        lines = ["    " + "".join(COL_LETTERS[c].ljust(width) for c in range(COLS)).rstrip()]
        for r in range(ROWS):
            cells = "".join((PIECE_NAMES[self.grid[r][c]] if self.grid[r][c] else "+").ljust(width)
                            for c in range(COLS))
            lines.append(f"{r:>2}  " + cells.rstrip())
            if r == 4:
                lines.append("    楚 河" + " " * (COLS * width - 4) + "汉 界")
            elif style == "expanded" and r < ROWS - 1:
                lines.append("")
        return "\n".join(lines)


class XiangqiGame:
    """Xiangqi match. Red (player1) moves first. Constructing does not start or read input."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.colors = {RED: player1, BLACK: player2}
        self.current = RED
        self.move_history = []
        self.operation_log = []
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.finished = False
        self.winner = None
        self.winner_side = None

    # ------------------------------------------------------------ utilities
    def current_player(self):
        return self.colors[self.current]

    @staticmethod
    def _token(fr, fc, tr, tc):
        return f"{COL_LETTERS[fc]}{fr}{COL_LETTERS[tc]}{tr}"

    @staticmethod
    def _parse_move(text):
        if not isinstance(text, str):
            return None
        match = SQUARE_PATTERN.fullmatch(text)
        if not match:
            return None
        fc = COL_LETTERS.index(match.group(1).lower())
        fr = int(match.group(2))
        tc = COL_LETTERS.index(match.group(3).lower())
        tr = int(match.group(4))
        return (fr, fc, tr, tc)

    @staticmethod
    def _in_palace(row, col, red):
        if not (3 <= col <= 5):
            return False
        return 7 <= row <= 9 if red else 0 <= row <= 2

    @staticmethod
    def _on_own_side(row, red):
        return row >= 5 if red else row <= 4

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        count = 0
        if fr == tr:
            step = 1 if tc > fc else -1
            for c in range(fc + step, tc, step):
                if grid[fr][c] is not None:
                    count += 1
        else:
            step = 1 if tr > fr else -1
            for r in range(fr + step, tr, step):
                if grid[r][fc] is not None:
                    count += 1
        return count

    # ----------------------------------------------------------- rule engine
    def _pattern_ok(self, fr, fc, tr, tc):
        """Movement pattern, blocking and friendly-capture rules for one piece."""
        grid = self.board.grid
        if not (self.board.in_bounds(fr, fc) and self.board.in_bounds(tr, tc)):
            return False
        if fr == tr and fc == tc:
            return False
        piece = grid[fr][fc]
        if piece is None:
            return False
        target = grid[tr][tc]
        red = piece.isupper()
        if target is not None and target.isupper() == red:
            return False
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()
        if kind == "K":
            return (self._in_palace(fr, fc, red) and self._in_palace(tr, tc, red)
                    and adr + adc == 1)
        if kind == "A":
            return (self._in_palace(fr, fc, red) and self._in_palace(tr, tc, red)
                    and adr == 1 and adc == 1)
        if kind == "E":
            if adr != 2 or adc != 2 or not self._on_own_side(tr, red):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if adr == 2 and adc == 1:
                leg = (fr + dr // 2, fc)
            elif adr == 1 and adc == 2:
                leg = (fr, fc + dc // 2)
            else:
                return False
            return grid[leg[0]][leg[1]] is None
        if kind in ("R", "C"):
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(fr, fc, tr, tc)
            if kind == "R":
                return between == 0
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if red else 1
            if dr == forward and dc == 0:
                return True
            crossed = fr <= 4 if red else fr >= 5
            return crossed and dr == 0 and adc == 1
        return False

    def _kings_face(self):
        red_king = self.board.find_king(True)
        black_king = self.board.find_king(False)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        return self._count_between(red_king[0], red_king[1], black_king[0], black_king[1]) == 0

    def is_in_check(self, red):
        """True if the given side's general is attacked or the two generals face each other."""
        king = self.board.find_king(red)
        if king is None:
            return False
        if self._kings_face():
            return True
        kr, kc = king
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is None or piece.isupper() == red:
                    continue
                if self._pattern_ok(r, c, kr, kc):
                    return True
        return False

    def _leaves_in_check(self, fr, fc, tr, tc, red):
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        try:
            return self.is_in_check(red)
        finally:
            grid[fr][fc] = grid[tr][tc]
            grid[tr][tc] = captured

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality: movement pattern plus the move must not expose one's own general."""
        if not self._pattern_ok(from_row, from_col, to_row, to_col):
            return False
        red = self.board.grid[from_row][from_col].isupper()
        return not self._leaves_in_check(from_row, from_col, to_row, to_col, red)

    def legal_moves(self, red):
        moves = []
        for r, c, _ in self.board.pieces(red):
            for tr in range(ROWS):
                for tc in range(COLS):
                    if self._is_valid_move(r, c, tr, tc):
                        moves.append((r, c, tr, tc))
        return moves

    def has_legal_move(self, red):
        for r, c, _ in self.board.pieces(red):
            for tr in range(ROWS):
                for tc in range(COLS):
                    if self._is_valid_move(r, c, tr, tc):
                        return True
        return False

    # ----------------------------------------------------- minimax (tips only)
    def _apply_raw(self, move):
        fr, fc, tr, tc = move
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def _undo_raw(self, move, captured):
        fr, fc, tr, tc = move
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured

    def _evaluate(self, root_red):
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is None:
                    continue
                value = PIECE_VALUES[piece.upper()]
                if piece.upper() == "P" and (r <= 4 if piece.isupper() else r >= 5):
                    value += 10
                score += value if piece.isupper() == root_red else -value
        return score

    def _minimax(self, depth, red_turn, root_red, alpha, beta):
        if depth == 0:
            return self._evaluate(root_red)
        moves = self.legal_moves(red_turn)
        if not moves:
            return -MATE_SCORE if red_turn == root_red else MATE_SCORE
        maximizing = red_turn == root_red
        value = -INF if maximizing else INF
        for move in moves:
            captured = self._apply_raw(move)
            score = self._minimax(depth - 1, not red_turn, root_red, alpha, beta)
            self._undo_raw(move, captured)
            if maximizing:
                value = max(value, score)
                alpha = max(alpha, value)
            else:
                value = min(value, score)
                beta = min(beta, value)
            if beta <= alpha:
                break
        return value

    def get_hint(self, depth=2):
        """Minimax tip for the side to move. Only suggests a move; never plays it."""
        if self.finished:
            return None
        red = self.current == RED
        best_move, best_score = None, -INF
        for move in self.legal_moves(red):
            captured = self._apply_raw(move)
            score = self._minimax(depth - 1, not red, red, -INF, INF)
            self._undo_raw(move, captured)
            if score > best_score:
                best_score, best_move = score, move
        if best_move is None:
            return None
        return self._token(*best_move)

    # ------------------------------------------------------------ operations
    def start_game(self):
        if self.game_id is None and self.db is not None:
            self.start_time = time.time()
            self.game_id = self.db.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time)
            self._log("对局开始，红方先行")
        self.save_progress()

    def _log(self, text):
        self.operation_log.append(f"[{time.strftime('%H:%M:%S')}] {text}")

    def move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False, "对局已结束。"
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return False, "坐标越界。"
        piece = self.board.get(from_row, from_col)
        if piece is None:
            return False, "起点没有棋子。"
        mover_red = piece.isupper()
        if mover_red != (self.current == RED):
            return False, "这不是你的棋子，请选择当前方的棋子。"
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False, "非法走法：该棋子不能这样走，或会导致己方被将军/王帅照面。"
        move = (from_row, from_col, to_row, to_col)
        captured = self._apply_raw(move)
        token = self._token(*move)
        self.move_history.append({"token": token, "piece": piece, "captured": captured,
                                  "from": [from_row, from_col], "to": [to_row, to_col]})
        mover = RED if mover_red else BLACK
        self._log(f"{self.colors[mover].name}({PIECE_NAMES[piece]}) 走子 {token}")
        self.current = BLACK if mover == RED else RED
        message = f"走子成功：{token}"
        if captured is not None and captured.upper() == "K":
            self._finish(mover)
            return True, f"吃掉将帅，{self.colors[mover].name} 获胜！"
        if not self.has_legal_move(self.current == RED):
            self._finish(mover)
            return True, f"对方无子可动（困毙），{self.colors[mover].name} 获胜！"
        if self.is_in_check(self.current == RED):
            message += "，将军！"
        if len(self.move_history) % CACHE_INTERVAL == 0:
            self.save_progress()
        return True, message

    def forfeit(self, side=None):
        if self.finished:
            return False, "对局已结束。"
        loser = side or self.current
        winner = BLACK if loser == RED else RED
        self._log(f"{self.colors[loser].name} 认输")
        self._finish(winner)
        return True, f"{self.colors[loser].name} 认输，{self.colors[winner].name} 获胜。"

    def _finish(self, winner_side):
        self.finished = True
        self.end_time = time.time()
        self.winner_side = winner_side
        self.winner = self.colors[winner_side] if winner_side else None
        if self.db is not None and self.game_id is not None:
            winner_id = self.winner.player_id if self.winner else None
            self.db.finish_game(self.game_id, winner_id, self.end_time,
                                len(self.move_history),
                                [entry["token"] for entry in self.move_history])

    # ----------------------------------------------------------- persistence
    def save_progress(self):
        if self.finished or self.db is None or self.game_id is None:
            return
        self.db.save_snapshot(self.game_id, self.to_state())

    def to_state(self):
        return {
            "game_type": "xiangqi",
            "grid": [[cell if cell is not None else "." for cell in row] for row in self.board.grid],
            "current": self.current,
            "history": [dict(entry) for entry in self.move_history],
            "operation_log": self.operation_log[-200:],
            "start_time": self.start_time,
        }

    @classmethod
    def from_state(cls, state, player1, player2, db_manager, config_manager, game_id=None):
        game = cls(player1, player2, db_manager, config_manager)
        game.board.grid = [[None if cell == "." else cell for cell in row] for row in state["grid"]]
        game.current = state.get("current", RED)
        game.move_history = [dict(entry) for entry in state.get("history", [])]
        game.operation_log = list(state.get("operation_log", []))
        game.start_time = state.get("start_time")
        game.game_id = game_id
        return game

    # ---------------------------------------------------------- interaction
    def _show(self):
        style = self.config.get_display_style() if self.config else "standard"
        print(self.board.render(style))
        side = "红方" if self.current == RED else "黑方"
        print(f"当前走棋: {side} {self.current_player().name}")
        if self.is_in_check(self.current == RED):
            print("提示：己方正被将军！")

    def _print_result(self):
        if self.winner is not None:
            print(f"对局结束，{self.winner.name} 获胜！")
        else:
            print("对局结束。")

    def run(self):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        self.start_game()
        print("\n========== 中国象棋对战 ==========")
        print(f"红方: {self.player1.name}    黑方: {self.player2.name}")
        print("走法格式: 起点+终点, 如 b2 b4 (列a-i, 行0-9, 0为黑方底线)")
        print("命令: 认输(forfeit) | 提示(hint) | 存档(save) | 退出(exit)")
        while not self.finished:
            self._show()
            try:
                text = input("请输入走法或命令: ").strip()
            except (EOFError, KeyboardInterrupt):
                self.save_progress()
                print("\n对局已自动保存，可稍后通过『继续对局』恢复。")
                return "suspended"
            command = text.lower()
            if command in ("save", "存档", "exit", "退出"):
                self.save_progress()
                print("对局已保存，可通过『继续对局』恢复。")
                return "suspended"
            if command in ("forfeit", "认输"):
                print(self.forfeit()[1])
                continue
            if command in ("hint", "提示"):
                token = self.get_hint()
                print(f"提示走法: {token}" if token else "暂无可用提示。")
                continue
            parsed = self._parse_move(text)
            if parsed is None:
                print("走法格式错误，请输入如 b2 b4 的格式（列a-i，行0-9）。")
                continue
            print(self.move(*parsed)[1])
        self._show()
        self._print_result()
        return "finished"
