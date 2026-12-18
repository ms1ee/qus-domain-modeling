"""Chinese Chess (Xiangqi) battle module on a 10x9 board."""
import re

from .base import BaseGame

ROWS = 10
COLS = 9
PIECE_KINDS = "KAEHRCP"
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
PIECE_NAMES = {"K": "帅/将", "A": "仕/士", "E": "相/象", "H": "马", "R": "车", "C": "炮", "P": "兵/卒"}
INITIAL_LAYOUT = {
    0: "rheakaehr",
    2: ".c.....c.",
    3: "p.p.p.p.p",
    6: "P.P.P.P.P",
    7: ".C.....C.",
    9: "RHEAKAEHR",
}
MOVE_PATTERN = re.compile(r"^([a-i])(\d)([a-i])(\d)$")
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
INF = 10 ** 9


def is_red(piece):
    return piece.isupper()


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


class XiangqiBoard:
    """10 rows x 9 columns. grid[row][col] is None or a piece code.

    Row 0 is Black's back rank (top), row 9 is Red's back rank (bottom).
    Uppercase codes are Red, lowercase are Black.
    """

    ROWS = ROWS
    COLS = COLS

    def __init__(self, initial=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if initial:
            self.setup_initial_layout()

    def setup_initial_layout(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        for row, layout in INITIAL_LAYOUT.items():
            for col, code in enumerate(layout):
                if code != ".":
                    self.grid[row][col] = code

    def get_piece(self, row, col):
        return self.grid[row][col] if in_bounds(row, col) else None

    def place_piece(self, row, col, piece):
        if not in_bounds(row, col):
            return False
        if piece is not None:
            if not isinstance(piece, str) or len(piece) != 1 or piece.upper() not in PIECE_KINDS:
                raise ValueError(f"invalid xiangqi piece code: {piece!r}")
        self.grid[row][col] = piece
        return True


class XiangqiGame(BaseGame):
    """Two-player Xiangqi. Player1 plays Red (uppercase) and moves first."""

    GAME_TYPE = "xiangqi"
    DISPLAY_NAME = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)

    def _create_board(self):
        return XiangqiBoard()

    def _red_to_move(self):
        return len(self.move_history) % 2 == 0

    def _current_side_text(self):
        return "红方" if self._red_to_move() else "黑方"

    # ------------------------------------------------------------------ geometry helpers
    @staticmethod
    def _in_palace(row, col, red):
        rows = range(7, 10) if red else range(0, 3)
        return row in rows and 3 <= col <= 5

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        count = 0
        if fr == tr:
            for col in range(min(fc, tc) + 1, max(fc, tc)):
                if grid[fr][col] is not None:
                    count += 1
        elif fc == tc:
            for row in range(min(fr, tr) + 1, max(fr, tr)):
                if grid[row][fc] is not None:
                    count += 1
        return count

    def _pattern_ok(self, fr, fc, tr, tc):
        """Piece movement rules only (no self-check test)."""
        grid = self.board.grid
        if not in_bounds(fr, fc) or not in_bounds(tr, tc):
            return False
        piece = grid[fr][fc]
        if piece is None or (fr, fc) == (tr, tc):
            return False
        target = grid[tr][tc]
        if target is not None and is_red(target) == is_red(piece):
            return False

        red = is_red(piece)
        kind = piece.upper()
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)

        if kind == "K":
            return self._in_palace(tr, tc, red) and adr + adc == 1
        if kind == "A":
            return self._in_palace(tr, tc, red) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if red and tr < 5:
                return False
            if not red and tr > 4:
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
                return False
            if adr == 2:
                leg = (fr + dr // 2, fc)
            else:
                leg = (fr, fc + dc // 2)
            return grid[leg[0]][leg[1]] is None
        if kind == "R":
            if dr != 0 and dc != 0:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(fr, fc, tr, tc)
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

    def _find_king(self, red):
        target = "K" if red else "k"
        for row in range(ROWS):
            for col in range(COLS):
                if self.board.grid[row][col] == target:
                    return row, col
        return None

    def _kings_face(self):
        red_king = self._find_king(True)
        black_king = self._find_king(False)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self._count_between(red_king[0], red_king[1], black_king[0], black_king[1]) == 0

    def _in_check(self, red):
        king = self._find_king(red)
        if king is None:
            return False
        if self._kings_face():
            return True
        kr, kc = king
        grid = self.board.grid
        for row in range(ROWS):
            for col in range(COLS):
                piece = grid[row][col]
                if piece is not None and is_red(piece) != red and self._pattern_ok(row, col, kr, kc):
                    return True
        return False

    def _apply_raw(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        return piece, captured

    def _undo_raw(self, move, state):
        fr, fc, tr, tc = move
        piece, captured = state
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured

    def _keeps_king_safe(self, fr, fc, tr, tc):
        piece = self.board.grid[fr][fc]
        state = self._apply_raw(fr, fc, tr, tc)
        try:
            safe = not self._in_check(is_red(piece))
        finally:
            self._undo_raw((fr, fc, tr, tc), state)
        return safe

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        if not in_bounds(from_row, from_col) or not in_bounds(to_row, to_col):
            return False
        if self.board.grid[from_row][from_col] is None:
            return False
        if not self._pattern_ok(from_row, from_col, to_row, to_col):
            return False
        return self._keeps_king_safe(from_row, from_col, to_row, to_col)

    def _own_squares(self, red):
        squares = []
        for row in range(ROWS):
            for col in range(COLS):
                piece = self.board.grid[row][col]
                if piece is not None and is_red(piece) == red:
                    squares.append((row, col))
        return squares

    def _pseudo_moves(self, red):
        moves = []
        for fr, fc in self._own_squares(red):
            for tr in range(ROWS):
                for tc in range(COLS):
                    if self._pattern_ok(fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
        return moves

    def _legal_moves(self, red):
        return [move for move in self._pseudo_moves(red) if self._keeps_king_safe(*move)]

    def _has_legal_move(self, red):
        return any(self._keeps_king_safe(*move) for move in self._pseudo_moves(red))

    @staticmethod
    def _token(fr, fc, tr, tc):
        return f"{chr(97 + fc)}{fr}{chr(97 + tc)}{tr}"

    # ------------------------------------------------------------------ moves
    def _try_move(self, text):
        clean = text.replace(" ", "").lower()
        match = MOVE_PATTERN.match(clean)
        if not match:
            return False, "走法格式错误，请输入如 b2e2 的格式（列a-i，行0-9）"
        fc = ord(match.group(1)) - 97
        fr = int(match.group(2))
        tc = ord(match.group(3)) - 97
        tr = int(match.group(4))

        piece = self.board.grid[fr][fc]
        if piece is None:
            return False, "起点没有棋子"
        if is_red(piece) != self._red_to_move():
            return False, "这不是当前方的棋子"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "该走法不符合象棋规则或会导致己方被将军"

        mover = self.current_player
        moved_piece, captured = self._apply_raw(fr, fc, tr, tc)
        token = self._token(fr, fc, tr, tc)
        self._commit_move(token, (fr, fc, tr, tc, moved_piece, captured))

        mover_red = is_red(moved_piece)
        opponent_red = not mover_red
        if self._find_king(opponent_red) is None or not self._has_legal_move(opponent_red):
            self._finish(mover, "checkmate")
            return True, f"{mover.name} 走 {token}，将死对方！"

        message = f"{mover.name} 走 {token}"
        if self._in_check(opponent_red):
            message += "，将军！"
        return True, message

    def _undo_last_move(self, undo_info):
        fr, fc, tr, tc, piece, captured = undo_info
        self._undo_raw((fr, fc, tr, tc), (piece, captured))

    # ------------------------------------------------------------------ evaluation & tips (minimax)
    def evaluate(self):
        """Material-based evaluation from Red's point of view."""
        score = 0
        for row in range(ROWS):
            for col in range(COLS):
                piece = self.board.grid[row][col]
                if piece is None:
                    continue
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                red = is_red(piece)
                if kind == "P" and ((red and row <= 4) or (not red and row >= 5)):
                    value += 10
                score += value if red else -value
        return score

    def _minimax(self, depth, red_to_move, alpha, beta):
        if depth == 0:
            return self.evaluate()
        moves = self._pseudo_moves(red_to_move)
        if not moves:
            return -INF if red_to_move else INF
        if red_to_move:
            best = -INF
            for move in moves:
                state = self._apply_raw(*move)
                score = self._minimax(depth - 1, False, alpha, beta)
                self._undo_raw(move, state)
                best = max(best, score)
                alpha = max(alpha, best)
                if beta <= alpha:
                    break
            return best
        best = INF
        for move in moves:
            state = self._apply_raw(*move)
            score = self._minimax(depth - 1, True, alpha, beta)
            self._undo_raw(move, state)
            best = min(best, score)
            beta = min(beta, best)
            if beta <= alpha:
                break
        return best

    def get_tip(self, depth=2):
        """Suggest a move for the side to play using minimax. Returns (move, score) or None.

        Tips only: this is never used to play automatically.
        """
        red = self._red_to_move()
        legal = self._legal_moves(red)
        if not legal:
            return None
        best_move = None
        best_score = -INF if red else INF
        for move in legal:
            state = self._apply_raw(*move)
            score = self._minimax(depth - 1, not red, -INF, INF)
            self._undo_raw(move, state)
            if (red and score > best_score) or (not red and score < best_score):
                best_move, best_score = move, score
        return best_move, best_score

    def _extra_command(self, command):
        if command in ("h", "tip", "提示"):
            result = self.get_tip()
            if result is None:
                print("当前无可行走法。")
            else:
                move, score = result
                print(f"提示(极小极大搜索, 深度2): 建议走 {self._token(*move)}，局面评估 {score}（红方视角）")
            return True
        return False

    # ------------------------------------------------------------------ rendering
    def format_board(self, style=None):
        style = style or self._board_style()
        separator = SEPARATORS.get(style, "")
        lines = ["   " + separator.join("abcdefghi")]
        for row in range(ROWS):
            if row == 5:
                lines.append("   ----- 楚 河 ----- 汉 界 -----")
            cells = [self.board.grid[row][col] or "+" for col in range(COLS)]
            lines.append(f"{row:>2} " + separator.join(cells))
        return "\n".join(lines)

    def render(self):
        print(self.format_board())
        print("红方(大写): K帅 A仕 E相 H马 R车 C炮 P兵   黑方(小写): k将 a士 e象 h马 r车 c炮 p卒")
