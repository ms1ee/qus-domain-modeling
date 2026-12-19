"""Chinese Chess (Xiangqi) battle module."""
from game.base import BaseBoardGame, read_line
from utils.notation import parse_xiangqi_move, xiangqi_move_text

RED = "red"
BLACK = "black"
ROWS, COLS = 10, 9
RIVER_UPPER_ROW = 4   # rows 0-4 are Black's half
RIVER_LOWER_ROW = 5   # rows 5-9 are Red's half
MATE_SCORE = 100000
INF = float("inf")

PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 50, "P": 10}
BACK_RANK = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
ROOK_DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))
HORSE_MOVES = ((-2, -1), (-2, 1), (2, -1), (2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2))
DIAGONALS = ((1, 1), (1, -1), (-1, 1), (-1, -1))
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}


def piece_color(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def in_board(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, color):
    if not (3 <= col <= 5):
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


class XiangqiBoard:
    ROWS = ROWS
    COLS = COLS

    def __init__(self, empty=False):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if not empty:
            self.setup_initial()

    def setup_initial(self):
        for c, piece in enumerate(BACK_RANK):
            self.grid[9][c] = piece
            self.grid[0][c] = piece.lower()
        for c in (1, 7):
            self.grid[7][c] = "C"
            self.grid[2][c] = "c"
        for c in (0, 2, 4, 6, 8):
            self.grid[6][c] = "P"
            self.grid[3][c] = "p"

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not in_board(row, col):
            raise ValueError("position out of bounds")
        if piece is not None and piece not in PIECE_NAMES:
            raise ValueError(f"invalid xiangqi piece: {piece!r}")
        self.grid[row][col] = piece

    def find_king(self, color):
        king = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == king:
                    return r, c
        return None

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        lines = ["   " + sep.join("abcdefghi")]
        for r in range(ROWS):
            cells = [PIECE_NAMES[p] if p else "·" for p in self.grid[r]]
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == RIVER_UPPER_ROW:
                lines.append("   " + "─" * 8 + " 楚 河 ── 汉 界 " + "─" * 8)
            if style == "expanded" and r != ROWS - 1:
                lines.append("")
        return "\n".join(lines)


class XiangqiGame(BaseBoardGame):
    """Xiangqi game. player1 plays Red (moves first), player2 plays Black."""
    game_type = "xiangqi"

    HELP_TEXT = ("命令: 走法(如 b2-e2 或 b2 e2) | t 提示 | g 认输 | "
                 "h 帮助 | q 保存并退出")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.turn = RED

    # ----- movement rules -------------------------------------------------
    def _add_target(self, targets, row, col, color):
        if not in_board(row, col):
            return
        piece = self.board.grid[row][col]
        if piece is None or piece_color(piece) != color:
            targets.append((row, col))

    def pseudo_targets(self, row, col):
        """Destination squares allowed by the piece's movement rule (ignores self-check)."""
        grid = self.board.grid
        piece = grid[row][col]
        if piece is None:
            return []
        color = piece_color(piece)
        kind = piece.upper()
        targets = []

        if kind == "K":
            for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                r, c = row + dr, col + dc
                if in_palace(r, c, color):
                    self._add_target(targets, r, c, color)

        elif kind == "A":
            for dr, dc in DIAGONALS:
                r, c = row + dr, col + dc
                if in_palace(r, c, color):
                    self._add_target(targets, r, c, color)

        elif kind == "E":
            for dr, dc in DIAGONALS:
                r2, c2 = row + 2 * dr, col + 2 * dc
                if not in_board(r2, c2):
                    continue
                if color == RED and r2 < RIVER_LOWER_ROW:
                    continue
                if color == BLACK and r2 > RIVER_UPPER_ROW:
                    continue
                if grid[row + dr][col + dc] is not None:
                    continue
                self._add_target(targets, r2, c2, color)

        elif kind == "H":
            for dr, dc in HORSE_MOVES:
                r2, c2 = row + dr, col + dc
                if not in_board(r2, c2):
                    continue
                if abs(dr) == 2:
                    leg = (row + dr // 2, col)
                else:
                    leg = (row, col + dc // 2)
                if grid[leg[0]][leg[1]] is not None:
                    continue
                self._add_target(targets, r2, c2, color)

        elif kind == "R":
            for dr, dc in ROOK_DIRS:
                r, c = row + dr, col + dc
                while in_board(r, c):
                    target = grid[r][c]
                    if target is None:
                        targets.append((r, c))
                    else:
                        if piece_color(target) != color:
                            targets.append((r, c))
                        break
                    r += dr
                    c += dc

        elif kind == "C":
            for dr, dc in ROOK_DIRS:
                r, c = row + dr, col + dc
                screen = False
                while in_board(r, c):
                    target = grid[r][c]
                    if not screen:
                        if target is None:
                            targets.append((r, c))
                        else:
                            screen = True
                    else:
                        if target is not None:
                            if piece_color(target) != color:
                                targets.append((r, c))
                            break
                    r += dr
                    c += dc

        elif kind == "P":
            forward = -1 if color == RED else 1
            self._add_target(targets, row + forward, col, color)
            crossed = (row <= RIVER_UPPER_ROW) if color == RED else (row >= RIVER_LOWER_ROW)
            if crossed:
                self._add_target(targets, row, col - 1, color)
                self._add_target(targets, row, col + 1, color)

        return targets

    def kings_face(self):
        red_king = self.board.find_king(RED)
        black_king = self.board.find_king(BLACK)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        col = red_king[1]
        low, high = sorted((red_king[0], black_king[0]))
        for r in range(low + 1, high):
            if self.board.grid[r][col] is not None:
                return False
        return True

    def is_in_check(self, color):
        king = self.board.find_king(color)
        if king is None:
            return False
        enemy = opposite(color)
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and piece_color(piece) == enemy:
                    if king in self.pseudo_targets(r, c):
                        return True
        return False

    def _apply_raw(self, fr, fc, tr, tc):
        captured = self.board.grid[tr][tc]
        self.board.grid[tr][tc] = self.board.grid[fr][fc]
        self.board.grid[fr][fc] = None
        return captured

    def _undo_raw(self, fr, fc, tr, tc, captured):
        self.board.grid[fr][fc] = self.board.grid[tr][tc]
        self.board.grid[tr][tc] = captured

    def _is_safe_after(self, fr, fc, tr, tc):
        piece = self.board.grid[fr][fc]
        color = piece_color(piece)
        captured = self._apply_raw(fr, fc, tr, tc)
        try:
            return not self.is_in_check(color) and not self.kings_face()
        finally:
            self._undo_raw(fr, fc, tr, tc, captured)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (in_board(from_row, from_col) and in_board(to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        piece = self.board.grid[from_row][from_col]
        if piece is None:
            return False
        target = self.board.grid[to_row][to_col]
        if target is not None and piece_color(target) == piece_color(piece):
            return False
        if (to_row, to_col) not in self.pseudo_targets(from_row, from_col):
            return False
        return self._is_safe_after(from_row, from_col, to_row, to_col)

    def legal_moves(self, color):
        moves = []
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or piece_color(piece) != color:
                    continue
                for tr, tc in self.pseudo_targets(r, c):
                    if self._is_safe_after(r, c, tr, tc):
                        moves.append(((r, c), (tr, tc)))
        return moves

    def has_legal_move(self, color):
        return bool(self.legal_moves(color))

    # ----- state changes --------------------------------------------------
    def _execute_move(self, move_text):
        parsed = parse_xiangqi_move(move_text)
        if parsed is None:
            return False
        (fr, fc), (tr, tc) = parsed
        piece = self.board.grid[fr][fc]
        if piece is None or piece_color(piece) != self.turn:
            return False
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        self._apply_raw(fr, fc, tr, tc)
        self.turn = opposite(self.turn)
        return True

    def _player_of(self, color):
        return self.player1 if color == RED else self.player2

    # ----- evaluation and minimax (tips only) -----------------------------
    def evaluate(self):
        """Static evaluation from Red's perspective (positive favours Red)."""
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P":
                    if piece.isupper() and r <= RIVER_UPPER_ROW:
                        value += 20
                    if piece.islower() and r >= RIVER_LOWER_ROW:
                        value += 20
                if kind in ("H", "C") and 2 <= c <= 6:
                    value += 5
                score += value if piece.isupper() else -value
        return score

    def _minimax(self, depth, side, alpha, beta):
        """Alpha-beta minimax; returns the score from Red's perspective."""
        if depth == 0:
            return self.evaluate()
        moves = self.legal_moves(side)
        if not moves:
            # No legal move: the side to move loses (checkmate or stalemate).
            return -MATE_SCORE if side == RED else MATE_SCORE
        if side == RED:
            best = -INF
            for (fr, fc), (tr, tc) in moves:
                captured = self._apply_raw(fr, fc, tr, tc)
                score = self._minimax(depth - 1, BLACK, alpha, beta)
                self._undo_raw(fr, fc, tr, tc, captured)
                best = max(best, score)
                alpha = max(alpha, best)
                if alpha >= beta:
                    break
            return best
        best = INF
        for (fr, fc), (tr, tc) in moves:
            captured = self._apply_raw(fr, fc, tr, tc)
            score = self._minimax(depth - 1, RED, alpha, beta)
            self._undo_raw(fr, fc, tr, tc, captured)
            best = min(best, score)
            beta = min(beta, best)
            if alpha >= beta:
                break
        return best

    def get_tip(self, depth=2):
        """Return (move_text, score) of the best move for the side to move, or None."""
        side = self.turn
        best_move = None
        best_score = None
        alpha, beta = -INF, INF
        for (fr, fc), (tr, tc) in self.legal_moves(side):
            captured = self._apply_raw(fr, fc, tr, tc)
            score = self._minimax(depth - 1, opposite(side), alpha, beta)
            self._undo_raw(fr, fc, tr, tc, captured)
            better = (best_score is None or
                      (side == RED and score > best_score) or
                      (side == BLACK and score < best_score))
            if better:
                best_score = score
                best_move = (fr, fc, tr, tc)
                if side == RED:
                    alpha = max(alpha, score)
                else:
                    beta = min(beta, score)
        if best_move is None:
            return None
        return xiangqi_move_text(*best_move), best_score

    # ----- presentation ---------------------------------------------------
    def render_board(self):
        return self.board.render(self._board_style())

    def show_board(self):
        print()
        print(self.render_board())
        side = "红方" if self.turn == RED else "黑方"
        print(f"当前行棋: {self._player_of(self.turn).name}({side})")

    # ----- game loop ------------------------------------------------------
    def run(self):
        """Interactive game loop. Returns the winner Player, None for saved exit."""
        self._ensure_record()
        print(self.HELP_TEXT)
        try:
            while not self.finished:
                self.show_board()
                mover = self.turn
                player = self._player_of(mover)
                if not self.legal_moves(mover):
                    tag = "被将死" if self.is_in_check(mover) else "无子可动(困毙)"
                    print(f"{player.name} 方{tag}，对局结束。")
                    self._finish(self._player_of(opposite(mover)))
                    break
                if self.is_in_check(mover):
                    print("将军！")

                raw = read_line(f"{player.name} 请走棋 (如 b2-e2): ")
                if raw is None:
                    raw = "q"
                cmd = raw.strip().lower()

                if cmd in ("q", "quit", "exit"):
                    self.flush(force=True)
                    print("对局已保存，可通过【继续对局】恢复。")
                    return None
                if cmd in ("g", "forfeit"):
                    self._log(f"{player.name} 认输")
                    self._finish(self._player_of(opposite(mover)))
                    break
                if cmd in ("h", "help"):
                    print(self.HELP_TEXT)
                    continue
                if cmd in ("t", "tip"):
                    print("正在计算提示（极小化极大搜索）...")
                    tip = self.get_tip()
                    if tip is None:
                        print("没有可用走法。")
                    else:
                        text, score = tip
                        print(f"建议走法: {text} (评估 {score / 100:+.2f})")
                    continue

                parsed = parse_xiangqi_move(raw)
                if parsed is None:
                    print("走法格式错误，例如 b2-e2 或 b2 e2。")
                    continue
                text = xiangqi_move_text(parsed[0][0], parsed[0][1], parsed[1][0], parsed[1][1])
                if not self._execute_move(text):
                    print("走法不合法，请重新输入。")
                    continue
                self._record_move(text)
                self._log(f"{player.name} 走棋 {text}")
        finally:
            if not self.finished:
                self.flush(force=True)
        if self.winner is not None:
            print(f"恭喜 {self.winner.name} 获胜！")
        return self.winner
