"""Chinese Chess (Xiangqi) battle module: piece rule engine, special rules and minimax tips."""
import re

from game.base import BattleBase

ROWS = 10
COLS = 9
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
SOLDIER_CROSSED_BONUS = 60
MATE_SCORE = 100000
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
HORSE_MOVES = (
    ((2, 1), (1, 0)),
    ((2, -1), (1, 0)),
    ((-2, 1), (-1, 0)),
    ((-2, -1), (-1, 0)),
    ((1, 2), (0, 1)),
    ((-1, 2), (0, 1)),
    ((1, -2), (0, -1)),
    ((-1, -2), (0, -1)),
)
MOVE_PATTERN = re.compile(r"([a-i])\s*([0-9])\s*([a-i])\s*([0-9])")
SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}


def in_board(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, red):
    rows = (7, 8, 9) if red else (0, 1, 2)
    return row in rows and 3 <= col <= 5


def own_half(row, red):
    return row >= 5 if red else row <= 4


def crossed_river(row, red):
    return row <= 4 if red else row >= 5


def parse_move(text):
    """Parse a move such as 'b2e2' (columns a-i, rows 0-9) into (from_row, from_col, to_row, to_col)."""
    if not isinstance(text, str):
        return None
    match = MOVE_PATTERN.fullmatch(text.strip().lower())
    if match is None:
        return None
    from_col = ord(match.group(1)) - ord("a")
    from_row = int(match.group(2))
    to_col = ord(match.group(3)) - ord("a")
    to_row = int(match.group(4))
    return from_row, from_col, to_row, to_col


def move_to_text(from_row, from_col, to_row, to_col):
    return f"{chr(ord('a') + from_col)}{from_row}{chr(ord('a') + to_col)}{to_row}"


class XiangqiBoard:
    """10 rows x 9 columns; grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank.
    Uppercase codes are Red, lowercase codes are Black, None is empty."""

    def __init__(self):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def setup_initial(self):
        for r, line in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if piece is not None:
            if not isinstance(piece, str) or len(piece) != 1 or piece.upper() not in PIECE_VALUES:
                raise ValueError(f"unknown xiangqi piece: {piece!r}")
        self.grid[row][col] = piece

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        lines = ["    " + sep.join("abcdefghi")]
        for r in range(self.rows):
            cells = [self.grid[r][c] or "." for c in range(self.columns)]
            lines.append(f"{r:>2}  " + sep.join(cells))
            if r == 4:
                lines.append("    楚 河" + " " * (len(sep) * 4 + 5) + "汉 界")
        return "\n".join(lines)


class XiangqiGame(BattleBase):
    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.board.setup_initial()

    # ---------- movement rule engine ----------
    def _pattern_targets(self, from_row, from_col):
        """Destinations allowed by the piece's own movement pattern (no check safety)."""
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return []
        kind = piece.upper()
        red = piece.isupper()
        targets = []

        def can_land(r, c):
            if not in_board(r, c):
                return False
            target = grid[r][c]
            return target is None or target.isupper() != red

        if kind == "K":
            for dr, dc in ORTHOGONAL:
                r, c = from_row + dr, from_col + dc
                if in_palace(r, c, red) and can_land(r, c):
                    targets.append((r, c))
        elif kind == "A":
            for dr, dc in DIAGONAL:
                r, c = from_row + dr, from_col + dc
                if in_palace(r, c, red) and can_land(r, c):
                    targets.append((r, c))
        elif kind == "E":
            for dr, dc in DIAGONAL:
                r, c = from_row + 2 * dr, from_col + 2 * dc
                eye_r, eye_c = from_row + dr, from_col + dc
                if (
                    in_board(r, c)
                    and own_half(r, red)
                    and grid[eye_r][eye_c] is None
                    and can_land(r, c)
                ):
                    targets.append((r, c))
        elif kind == "H":
            for (dr, dc), (lr, lc) in HORSE_MOVES:
                leg_r, leg_c = from_row + lr, from_col + lc
                r, c = from_row + dr, from_col + dc
                if in_board(leg_r, leg_c) and grid[leg_r][leg_c] is None and can_land(r, c):
                    targets.append((r, c))
        elif kind == "R":
            for dr, dc in ORTHOGONAL:
                r, c = from_row + dr, from_col + dc
                while in_board(r, c):
                    target = grid[r][c]
                    if target is None:
                        targets.append((r, c))
                    else:
                        if target.isupper() != red:
                            targets.append((r, c))
                        break
                    r += dr
                    c += dc
        elif kind == "C":
            for dr, dc in ORTHOGONAL:
                r, c = from_row + dr, from_col + dc
                screened = False
                while in_board(r, c):
                    target = grid[r][c]
                    if not screened:
                        if target is None:
                            targets.append((r, c))
                        else:
                            screened = True
                    elif target is not None:
                        if target.isupper() != red:
                            targets.append((r, c))
                        break
                    r += dr
                    c += dc
        elif kind == "P":
            forward = -1 if red else 1
            steps = [(forward, 0)]
            if crossed_river(from_row, red):
                steps += [(0, -1), (0, 1)]
            for dr, dc in steps:
                r, c = from_row + dr, from_col + dc
                if can_land(r, c):
                    targets.append((r, c))
        return targets

    def _pieces_of(self, red):
        cells = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is not None and piece.isupper() == red:
                    cells.append((r, c))
        return cells

    def _find_king(self, red):
        target = "K" if red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.board.grid[r][c] == target:
                    return (r, c)
        return None

    def _kings_face(self):
        red_king = self._find_king(True)
        black_king = self._find_king(False)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        col = red_king[1]
        low, high = sorted((red_king[0], black_king[0]))
        for r in range(low + 1, high):
            if self.board.grid[r][col] is not None:
                return False
        return True

    def _in_check(self, red):
        king = self._find_king(red)
        if king is None:
            return True
        for r, c in self._pieces_of(not red):
            if king in self._pattern_targets(r, c):
                return True
        return False

    def _leaves_king_safe(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        piece = grid[from_row][from_col]
        captured = grid[to_row][to_col]
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        try:
            return not self._in_check(piece.isupper()) and not self._kings_face()
        finally:
            grid[from_row][from_col] = piece
            grid[to_row][to_col] = captured

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        if not (in_board(from_row, from_col) and in_board(to_row, to_col)):
            return False
        if self.board.get_piece(from_row, from_col) is None:
            return False
        if (to_row, to_col) not in self._pattern_targets(from_row, from_col):
            return False
        return self._leaves_king_safe(from_row, from_col, to_row, to_col)

    def legal_moves(self, red):
        moves = []
        for r, c in self._pieces_of(red):
            for tr, tc in self._pattern_targets(r, c):
                if self._leaves_king_safe(r, c, tr, tc):
                    moves.append((r, c, tr, tc))
        return moves

    def _apply_raw(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        captured = grid[to_row][to_col]
        grid[to_row][to_col] = grid[from_row][from_col]
        grid[from_row][from_col] = None
        return captured

    def _undo_raw(self, from_row, from_col, to_row, to_col, captured):
        grid = self.board.grid
        grid[from_row][from_col] = grid[to_row][to_col]
        grid[to_row][to_col] = captured

    # ---------- evaluation and minimax (tips only) ----------
    def evaluate(self):
        """Material and river-crossing evaluation from Red's perspective."""
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is None:
                    continue
                red = piece.isupper()
                value = PIECE_VALUES[piece.upper()]
                if piece.upper() == "P" and crossed_river(r, red):
                    value += SOLDIER_CROSSED_BONUS
                score += value if red else -value
        return score

    def _search(self, depth, red_to_move, alpha, beta):
        moves = self.legal_moves(red_to_move)
        if not moves:
            return -MATE_SCORE if red_to_move else MATE_SCORE
        if depth == 0:
            return self.evaluate()
        if red_to_move:
            best = float("-inf")
            for fr, fc, tr, tc in moves:
                captured = self._apply_raw(fr, fc, tr, tc)
                score = self._search(depth - 1, False, alpha, beta)
                self._undo_raw(fr, fc, tr, tc, captured)
                best = max(best, score)
                alpha = max(alpha, score)
                if alpha >= beta:
                    break
            return best
        best = float("inf")
        for fr, fc, tr, tc in moves:
            captured = self._apply_raw(fr, fc, tr, tc)
            score = self._search(depth - 1, True, alpha, beta)
            self._undo_raw(fr, fc, tr, tc, captured)
            best = min(best, score)
            beta = min(beta, score)
            if alpha >= beta:
                break
        return best

    def best_move(self, depth=2):
        """Minimax suggestion for the side to move. Returns ((fr, fc, tr, tc), score) or (None, None)."""
        red = self.turn == 0
        best = None
        best_score = None
        for fr, fc, tr, tc in self.legal_moves(red):
            captured = self._apply_raw(fr, fc, tr, tc)
            score = self._search(depth - 1, not red, float("-inf"), float("inf"))
            self._undo_raw(fr, fc, tr, tc, captured)
            if best_score is None or (red and score > best_score) or (not red and score < best_score):
                best = (fr, fc, tr, tc)
                best_score = score
        return best, best_score

    def get_tip(self):
        move, score = self.best_move(2)
        if move is None:
            return "当前无合法走法"
        return f"提示：建议走 {move_to_text(*move)}（局面评估 {score / 100:+.1f}，红方视角）"

    # ---------- actions ----------
    def play_move(self, text):
        if self.finished:
            return False, "对局已结束"
        parsed = parse_move(text)
        if parsed is None:
            return False, "走法格式错误，请输入如 b2e2 的格式（列 a-i，行 0-9）"
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(fr, fc)
        if piece is None or piece.isupper() != (self.turn == 0):
            return False, "请选择己方棋子"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "该走法不符合棋子走法规则，或会导致己方被将军/王帅照面"
        mover = self.current_player
        self._apply_raw(fr, fc, tr, tc)
        token = move_to_text(fr, fc, tr, tc)
        self._record_move(token, f"{mover.name} 走 {token}")
        self.turn = 1 - self.turn
        opponent_red = self.turn == 0
        if not self.legal_moves(opponent_red):
            checked = self._in_check(opponent_red)
            self._finish(mover, "win")
            reason = "将死" if checked else "困毙（无子可动）"
            return True, f"{reason}！{mover.name} 获胜"
        message = f"{mover.name} 走 {token}"
        if self._in_check(opponent_red):
            message += "，将军！"
        return True, message

    def handle_command(self, text):
        if text.strip().upper() == "H":
            return True, self.get_tip()
        return super().handle_command(text)

    def load_moves(self, tokens):
        """Replay stored moves to restore an unfinished game (no database writes)."""
        for token in tokens:
            parsed = parse_move(token)
            if parsed is None or not self._is_valid_move(*parsed):
                raise ValueError(f"无法恢复走法 {token}")
            mover_turn = self.turn
            self._apply_raw(*parsed)
            self.moves.append(move_to_text(*parsed))
            self.turn = 1 - self.turn
            if not self.legal_moves(self.turn == 0):
                self.finished = True
                self.winner = self.player_for_turn(mover_turn)
                self.result = "win"
                return

    # ---------- display ----------
    def render_board(self):
        return self.board.render(self.board_style())

    def title(self):
        return f"=== 中国象棋 Chinese Chess ===  红方(大写): {self.player1.name}   黑方(小写): {self.player2.name}"

    def status_text(self):
        side = "红方" if self.turn == 0 else "黑方"
        return f"轮到 {self.current_player.name}（{side}）走棋"

    def help_text(self):
        return "走法示例 b2e2 | H 提示 | F 认输 | Q 保存并返回"
