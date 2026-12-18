"""Chinese chess (xiangqi) battle module with rule engine and minimax tips."""
import re

from game.base import BaseGame

ROWS = 10
COLS = 9
COL_LETTERS = "ABCDEFGHI"
RIVER_LINE = "   ~~~~~~~~~ 楚 河 ~~~~~~~ 汉 界 ~~~~~~~~~"
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
CELL_WIDTH = {"compact": 2, "standard": 3, "expanded": 4}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 45, "R": 90, "C": 50, "P": 10}
MATE_SCORE = 100000
INFINITY = 10 ** 9
TIP_MIN_MOVES = 10
_POSITION_RE = re.compile(r"\s*([A-Ia-i])(\d)\s*")
_MOVE_RE = re.compile(r"\s*([A-Ia-i]\d)\s*[-,\s]?\s*([A-Ia-i]\d)\s*")
_TOKEN_RE = re.compile(r"([A-I])(\d)-([A-I])(\d)")


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black back rank, row 9 = Red back rank.
    Uppercase = Red, lowercase = Black, None = empty."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        back = "rheakaehr"
        for c, piece in enumerate(back):
            self.grid[0][c] = piece
            self.grid[9][c] = piece.upper()
        for c in (1, 7):
            self.grid[2][c] = "c"
            self.grid[7][c] = "C"
        for c in (0, 2, 4, 6, 8):
            self.grid[3][c] = "p"
            self.grid[6][c] = "P"

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece; piece None clears the cell. Returns success flag."""
        if not self.in_bounds(row, col):
            return False
        self.grid[row][col] = piece
        return True

    def in_palace(self, row, col, red):
        if not (3 <= col <= 5):
            return False
        return 7 <= row <= 9 if red else 0 <= row <= 2

    def find_king(self, red):
        target = "K" if red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return r, c
        return None

    def _count_between(self, fr, fc, tr, tc):
        count = 0
        if fr == tr:
            for c in range(min(fc, tc) + 1, max(fc, tc)):
                if self.grid[fr][c] is not None:
                    count += 1
        elif fc == tc:
            for r in range(min(fr, tr) + 1, max(fr, tr)):
                if self.grid[r][fc] is not None:
                    count += 1
        return count

    def _pseudo_ok(self, fr, fc, tr, tc):
        """Movement-pattern check only (ignores whose turn and check status)."""
        if not (self.in_bounds(fr, fc) and self.in_bounds(tr, tc)):
            return False
        if fr == tr and fc == tc:
            return False
        piece = self.grid[fr][fc]
        if piece is None:
            return False
        target = self.grid[tr][tc]
        red = piece.isupper()
        if target is not None and target.isupper() == red:
            return False
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()

        if kind == "K":
            return self.in_palace(tr, tc, red) and adr + adc == 1
        if kind == "A":
            return self.in_palace(tr, tc, red) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if red and tr < 5:
                return False
            if not red and tr > 4:
                return False
            return self.grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
                return False
            if adr == 2:
                leg = (fr + dr // 2, fc)
            else:
                leg = (fr, fc + dc // 2)
            return self.grid[leg[0]][leg[1]] is None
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

    def kings_facing(self):
        red_king = self.find_king(True)
        black_king = self.find_king(False)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self._count_between(red_king[0], red_king[1],
                                   black_king[0], black_king[1]) == 0

    def is_in_check(self, red):
        king = self.find_king(red)
        if king is None:
            return True
        kr, kc = king
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is not None and piece.isupper() != red:
                    if self._pseudo_ok(r, c, kr, kc):
                        return True
        return self.kings_facing()

    def make_move(self, fr, fc, tr, tc):
        piece = self.grid[fr][fc]
        captured = self.grid[tr][tc]
        self.grid[tr][tc] = piece
        self.grid[fr][fc] = None
        return captured

    def undo_move(self, fr, fc, tr, tc, captured):
        piece = self.grid[tr][tc]
        self.grid[fr][fc] = piece
        self.grid[tr][tc] = captured

    def is_valid_move(self, fr, fc, tr, tc, red_turn):
        if not (self.in_bounds(fr, fc) and self.in_bounds(tr, tc)):
            return False
        piece = self.grid[fr][fc]
        if piece is None or piece.isupper() != red_turn:
            return False
        if not self._pseudo_ok(fr, fc, tr, tc):
            return False
        captured = self.make_move(fr, fc, tr, tc)
        legal = not self.is_in_check(red_turn)
        self.undo_move(fr, fc, tr, tc, captured)
        return legal

    def legal_moves(self, red):
        moves = []
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = self.grid[fr][fc]
                if piece is None or piece.isupper() != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self.is_valid_move(fr, fc, tr, tc, red):
                            moves.append((fr, fc, tr, tc))
        return moves

    def has_legal_move(self, red):
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = self.grid[fr][fc]
                if piece is None or piece.isupper() != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self.is_valid_move(fr, fc, tr, tc, red):
                            return True
        return False


def evaluate(board):
    """Static evaluation from Red's perspective (positive favours Red)."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = board.grid[r][c]
            if piece is None:
                continue
            kind = piece.upper()
            red = piece.isupper()
            value = PIECE_VALUES[kind]
            if kind == "P":
                if (red and r <= 4) or (not red and r >= 5):
                    value += 15
            elif kind in ("H", "C") and 3 <= c <= 5:
                value += 5
            score += value if red else -value
    return score


def _search(board, red_to_move, depth, alpha, beta):
    if depth <= 0:
        return evaluate(board)
    moves = board.legal_moves(red_to_move)
    if not moves:
        return -MATE_SCORE if red_to_move else MATE_SCORE
    if red_to_move:
        value = -INFINITY
        for fr, fc, tr, tc in moves:
            captured = board.make_move(fr, fc, tr, tc)
            value = max(value, _search(board, False, depth - 1, alpha, beta))
            board.undo_move(fr, fc, tr, tc, captured)
            alpha = max(alpha, value)
            if alpha >= beta:
                break
        return value
    value = INFINITY
    for fr, fc, tr, tc in moves:
        captured = board.make_move(fr, fc, tr, tc)
        value = min(value, _search(board, True, depth - 1, alpha, beta))
        board.undo_move(fr, fc, tr, tc, captured)
        beta = min(beta, value)
        if alpha >= beta:
            break
    return value


def get_best_move(board, red_to_move, depth=2):
    """Minimax with alpha-beta pruning. Returns ((fr, fc, tr, tc), score) or (None, 0)."""
    best_move = None
    best_score = -INFINITY if red_to_move else INFINITY
    alpha, beta = -INFINITY, INFINITY
    for fr, fc, tr, tc in board.legal_moves(red_to_move):
        captured = board.make_move(fr, fc, tr, tc)
        score = _search(board, not red_to_move, depth - 1, alpha, beta)
        board.undo_move(fr, fc, tr, tc, captured)
        if red_to_move:
            if score > best_score:
                best_score, best_move = score, (fr, fc, tr, tc)
            alpha = max(alpha, best_score)
        else:
            if score < best_score:
                best_score, best_move = score, (fr, fc, tr, tc)
            beta = min(beta, best_score)
    if best_move is None:
        return None, 0
    return best_move, best_score


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    INPUT_HINT = "例如 B2-B9 或 B2 B9"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)

    # ----- board hooks -----
    def _create_board(self):
        return XiangqiBoard()

    def _side_text(self, index):
        return "红方" if index == 0 else "黑方"

    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        match = _POSITION_RE.fullmatch(text)
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2))
        if not (0 <= row < ROWS and 0 <= col < COLS):
            return None
        return row, col

    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = _MOVE_RE.fullmatch(text)
        if not match:
            return None
        start = self._parse_position(match.group(1))
        end = self._parse_position(match.group(2))
        if start is None or end is None:
            return None
        return start[0], start[1], end[0], end[1]

    def _parse_token(self, token):
        match = _TOKEN_RE.fullmatch(token or "")
        if not match:
            return None
        fc = ord(match.group(1)) - ord("A")
        fr = int(match.group(2))
        tc = ord(match.group(3)) - ord("A")
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def _token(self, move):
        fr, fc, tr, tc = move
        return f"{COL_LETTERS[fc]}{fr}-{COL_LETTERS[tc]}{tr}"

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (self.board.in_bounds(from_row, from_col)
                and self.board.in_bounds(to_row, to_col)):
            return False
        piece = self.board.get_piece(from_row, from_col)
        if piece is None:
            return False
        red_turn = (self.current == 0)
        if piece.isupper() != red_turn:
            return False
        return self.board.is_valid_move(from_row, from_col, to_row, to_col, red_turn)

    def _is_valid_move_obj(self, move):
        return self._is_valid_move(*move)

    def _invalid_message(self, move):
        fr, fc, tr, tc = move
        piece = self.board.get_piece(fr, fc)
        if piece is None or piece.isupper() != (self.current == 0):
            return "起点没有属于您的棋子，请重新输入。"
        return "该走法不符合棋子走法规则，或会使己方将/帅被将军。"

    def _apply(self, move):
        fr, fc, tr, tc = move
        return self.board.make_move(fr, fc, tr, tc)

    def _revert(self, move, undo_info):
        fr, fc, tr, tc = move
        self.board.undo_move(fr, fc, tr, tc, undo_info)

    def _check_end(self, move, mover):
        opponent_red = (mover == 1)
        if self.board.find_king(opponent_red) is None:
            return mover, "吃掉对方将/帅"
        if not self.board.has_legal_move(opponent_red):
            return mover, "对方无合法走法（将死或困毙）"
        return None

    def _extra_message(self, move):
        if self.board.is_in_check(self.current == 0):
            return "将军！"
        return ""

    def get_tip(self):
        if self.finished:
            return "对局已结束。"
        if len(self.history) < TIP_MIN_MOVES:
            return f"提示功能仅在对局进入后期（第{TIP_MIN_MOVES}手之后）提供。"
        move, score = get_best_move(self.board, self.current == 0, depth=2)
        if move is None:
            return "当前没有可行走法。"
        return (f"提示（极小化极大搜索，深度2）：建议走 {self._token(move)}，"
                f"局面评分 {score:+d}（红方视角）")

    # ----- rendering -----
    def render(self):
        style = self._style()
        width = CELL_WIDTH.get(style, 3)
        lines = ["   " + "".join(COL_LETTERS[c].center(width) for c in range(COLS))]
        for r in range(ROWS):
            if r == 5:
                lines.append(RIVER_LINE)
            cells = []
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is None:
                    symbol = "+"
                elif style == "compact":
                    symbol = piece
                else:
                    symbol = PIECE_NAMES[piece]
                cells.append(symbol.center(width))
            lines.append(f"{r:>2} " + "".join(cells))
            if style == "expanded":
                lines.append("")
        return "\n".join(lines)
