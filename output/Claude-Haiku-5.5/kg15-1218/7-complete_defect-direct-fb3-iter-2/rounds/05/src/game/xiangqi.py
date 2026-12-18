"""Chinese Chess (Xiangqi) board, 16-piece movement rules and battle loop."""

import re

from game.base import BoardGame

ROWS = 10
COLS = 9
COLUMN_LABELS = "abcdefghi"
PIECE_VALUES = {"K": 10000, "R": 900, "C": 450, "H": 400, "E": 200, "A": 200, "P": 100}
KING_CAPTURE_SCORE = 1000000
CHECK_TEXT = "将军！"
SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
_MOVE_RE = re.compile(r"^([a-i])(\d)-?([a-i])(\d)$")
_BLACK_BACK_RANK = "rheakaehr"
_RED_BACK_RANK = "RHEAKAEHR"


def is_red(piece):
    return piece is not None and piece.isupper()


class XiangqiBoard:
    """10x9 board. grid[row][col] is a piece code or None.

    Row 0 is Black's back rank, row 9 is Red's back rank.
    Uppercase = Red, lowercase = Black.
    K/k king, A/a advisor, E/e elephant, H/h horse, R/r chariot, C/c cannon, P/p soldier.
    """

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError(f"坐标越界: ({row}, {col})")
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def setup_initial(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        for col, piece in enumerate(_BLACK_BACK_RANK):
            self.grid[0][col] = piece
        self.grid[2][1] = "c"
        self.grid[2][7] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"
        self.grid[7][1] = "C"
        self.grid[7][7] = "C"
        for col, piece in enumerate(_RED_BACK_RANK):
            self.grid[9][col] = piece

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        span = len(sep.join(COLUMN_LABELS))
        lines = ["   " + sep.join(COLUMN_LABELS)]
        for r in range(ROWS):
            symbols = [piece if piece is not None else "+" for piece in self.grid[r]]
            lines.append(f"{r:>2} " + sep.join(symbols))
            if r == 4:
                lines.append("   楚河" + " " * max(1, span - 8) + "汉界")
        return lines


class XiangqiGame(BoardGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.board.setup_initial()
        self._last_info = None

    # ------------------------------------------------------ geometry helpers
    @staticmethod
    def _in_palace(row, col, red):
        if not (3 <= col <= 5):
            return False
        return 7 <= row <= 9 if red else 0 <= row <= 2

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        count = 0
        if fr == tr:
            step = 1 if tc > fc else -1
            for col in range(fc + step, tc, step):
                if grid[fr][col] is not None:
                    count += 1
        elif fc == tc:
            step = 1 if tr > fr else -1
            for row in range(fr + step, tr, step):
                if grid[row][fc] is not None:
                    count += 1
        return count

    def _find_king(self, red):
        target = "K" if red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.board.grid[r][c] == target:
                    return (r, c)
        return None

    def _pieces_of(self, red):
        result = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is not None and is_red(piece) == red:
                    result.append((r, c, piece))
        return result

    # --------------------------------------------------------- movement rules
    def _is_pseudo_legal(self, fr, fc, tr, tc):
        """Movement rule check for one piece, without the self-check test."""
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
        dr = tr - fr
        dc = tc - fc
        adr = abs(dr)
        adc = abs(dc)
        kind = piece.upper()

        if kind == "K":
            return self._in_palace(tr, tc, red) and adr + adc == 1
        if kind == "A":
            return self._in_palace(tr, tc, red) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if (red and tr < 5) or ((not red) and tr > 4):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if adr == 2 and adc == 1:
                leg_row, leg_col = fr + dr // 2, fc
            elif adr == 1 and adc == 2:
                leg_row, leg_col = fr, fc + dc // 2
            else:
                return False
            return grid[leg_row][leg_col] is None
        if kind == "R":
            if dr != 0 and dc != 0:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(fr, fc, tr, tc)
            return between == (1 if target is not None else 0)
        if kind == "P":
            forward = -1 if red else 1
            if dr == forward and dc == 0:
                return True
            crossed = fr <= 4 if red else fr >= 5
            return crossed and dr == 0 and adc == 1
        return False

    def _kings_face(self):
        red_king = self._find_king(True)
        black_king = self._find_king(False)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        col = red_king[1]
        low, high = sorted((red_king[0], black_king[0]))
        for row in range(low + 1, high):
            if self.board.grid[row][col] is not None:
                return False
        return True

    def _in_check(self, red):
        king = self._find_king(red)
        if king is None:
            return False
        kr, kc = king
        for r, c, _ in self._pieces_of(not red):
            if self._is_pseudo_legal(r, c, kr, kc):
                return True
        return False

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality: movement rule plus not leaving own king in check / facing."""
        if not self._is_pseudo_legal(from_row, from_col, to_row, to_col):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        captured = grid[to_row][to_col]
        red = piece.isupper()
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        try:
            legal = not self._kings_face() and not self._in_check(red)
        finally:
            grid[from_row][from_col] = piece
            grid[to_row][to_col] = captured
        return legal

    def _pseudo_moves(self, red):
        moves = []
        for r, c, _ in self._pieces_of(red):
            for tr in range(ROWS):
                for tc in range(COLS):
                    if self._is_pseudo_legal(r, c, tr, tc):
                        moves.append((r, c, tr, tc))
        return moves

    def _has_legal_moves(self, red):
        for r, c, _ in self._pieces_of(red):
            for tr in range(ROWS):
                for tc in range(COLS):
                    if self._is_valid_move(r, c, tr, tc):
                        return True
        return False

    # ----------------------------------------------- raw make/unmake helpers
    def _apply_raw(self, fr, fc, tr, tc):
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def _undo_raw(self, fr, fc, tr, tc, captured):
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured

    # ------------------------------------------------------- minimax tips
    def _evaluate(self):
        """Material evaluation from Red's perspective."""
        score = 0
        for row in self.board.grid:
            for piece in row:
                if piece is not None:
                    value = PIECE_VALUES[piece.upper()]
                    score += value if piece.isupper() else -value
        return score

    def _search(self, red, depth):
        """Plain minimax over pseudo-legal moves. Returns score from Red's view."""
        if depth == 0:
            return self._evaluate()
        moves = self._pseudo_moves(red)
        if not moves:
            return -KING_CAPTURE_SCORE if red else KING_CAPTURE_SCORE
        best = None
        for fr, fc, tr, tc in moves:
            captured = self._apply_raw(fr, fc, tr, tc)
            if captured is not None and captured.upper() == "K":
                score = KING_CAPTURE_SCORE if red else -KING_CAPTURE_SCORE
            else:
                score = self._search(not red, depth - 1)
            self._undo_raw(fr, fc, tr, tc, captured)
            if best is None or (red and score > best) or ((not red) and score < best):
                best = score
        return best

    def _best_move(self, red, depth=2):
        best_move = None
        best_score = None
        for fr, fc, tr, tc in self._pseudo_moves(red):
            if not self._is_valid_move(fr, fc, tr, tc):
                continue
            captured = self._apply_raw(fr, fc, tr, tc)
            if captured is not None and captured.upper() == "K":
                score = KING_CAPTURE_SCORE if red else -KING_CAPTURE_SCORE
            else:
                score = self._search(not red, depth - 1)
            self._undo_raw(fr, fc, tr, tc, captured)
            if best_score is None or (red and score > best_score) or ((not red) and score < best_score):
                best_move = (fr, fc, tr, tc)
                best_score = score
        return best_move, best_score

    def _tip_text(self):
        red = self.turn == 0
        move, score = self._best_move(red, depth=2)
        if move is None:
            return "提示：当前没有可用的合法走法。"
        fr, fc, tr, tc = move
        mover_score = score if red else -score
        return f"提示：建议走 {self._token(fr, fc, tr, tc)}（局面评估 {mover_score}，基于2层极小化极大搜索）"

    # ------------------------------------------------------- BoardGame hooks
    @staticmethod
    def _token(fr, fc, tr, tc):
        return f"{COLUMN_LABELS[fc]}{fr}{COLUMN_LABELS[tc]}{tr}"

    @staticmethod
    def _parse_move(text):
        if not isinstance(text, str):
            return None
        normalized = text.strip().lower().replace(" ", "")
        match = _MOVE_RE.match(normalized)
        if not match:
            return None
        fc = COLUMN_LABELS.index(match.group(1))
        fr = int(match.group(2))
        tc = COLUMN_LABELS.index(match.group(3))
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def _reset_board(self):
        self.board = XiangqiBoard()
        self.board.setup_initial()
        self._last_info = None

    def _render_board(self):
        lines = self.board.render(self.config.display_style)
        lines.append("红方: 大写字母    黑方: 小写字母    行 0 为黑方底线，行 9 为红方底线")
        return lines

    def _side_label(self, index):
        return "红方" if index == 0 else "黑方"

    def _input_hint(self):
        return "走法示例: b7e7 或 b7 e7（列 a-i，行 0-9）"

    def _make_move(self, text):
        parsed = self._parse_move(text)
        if parsed is None:
            return None, "走法格式错误，例如 b7e7（列 a-i，行 0-9）。"
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            return None, "起点没有棋子。"
        if is_red(piece) != (self.turn == 0):
            return None, "这不是你的棋子。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return None, "该走法不符合规则，或会导致己方被将军/王帅照面。"
        captured = self._apply_raw(fr, fc, tr, tc)
        self._last_info = (fr, fc, tr, tc, captured)
        return self._token(fr, fc, tr, tc), None

    def _replay_token(self, token):
        parsed = self._parse_move(token)
        if parsed is None:
            return False
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(fr, fc)
        if piece is None or not self._is_valid_move(fr, fc, tr, tc):
            return False
        if is_red(piece) != (self.turn == 0):
            return False
        captured = self._apply_raw(fr, fc, tr, tc)
        self._last_info = (fr, fc, tr, tc, captured)
        return True

    def _undo_move(self):
        if self._last_info is None:
            return
        fr, fc, tr, tc, captured = self._last_info
        self._undo_raw(fr, fc, tr, tc, captured)
        self._last_info = None

    def _after_move(self):
        mover_red = self.turn == 0
        if not self._has_legal_moves(not mover_red):
            return "win"
        return None

    def _warning_text(self):
        opponent_red = self.turn == 1
        if self._in_check(opponent_red):
            return CHECK_TEXT
        return ""
