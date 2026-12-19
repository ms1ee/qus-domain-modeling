"""Chinese Chess (xiangqi) battle module with a full move rule engine."""

import re

from game.base import BaseGame, MoveError

ROWS = 10
COLS = 9
PIECE_NAMES = {
    "K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵",
    "k": "將", "a": "士", "e": "象", "h": "馬", "r": "車", "c": "砲", "p": "卒",
}
_MOVE_RE = re.compile(r"([a-iA-I])(\d)[\s\-]*([a-iA-I])(\d)")
_INITIAL_BACK_RANK = ("R", "H", "E", "A", "K", "A", "E", "H", "R")


class XiangqiBoard:
    """10x9 grid. Row 0 = Black's back rank, row 9 = Red's back rank.

    Uppercase pieces are Red, lowercase pieces are Black.
    """

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self._setup_initial()

    def _setup_initial(self):
        for col, piece in enumerate(_INITIAL_BACK_RANK):
            self.grid[9][col] = piece
            self.grid[0][col] = piece.lower()
        self.grid[7][1] = self.grid[7][7] = "C"
        self.grid[2][1] = self.grid[2][7] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Set a cell; piece None clears it."""
        self.grid[row][col] = piece

    def render(self, style="standard"):
        sep = {"compact": "", "expanded": "  "}.get(style, " ")
        letters = sep.join(chr(ord("a") + c) for c in range(COLS))
        lines = ["  " + letters]
        for r in range(ROWS):
            cells = sep.join("+" if self.grid[r][c] is None else PIECE_NAMES[self.grid[r][c]]
                             for c in range(COLS))
            lines.append(f"{r} {cells}")
            if r == 4:
                lines.append("  ~~~~~~ 楚 河 ~~~~~~ 漢 界 ~~~~~~")
        lines.append("  " + letters)
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    """Xiangqi battle: player1 plays Red (moves first), player2 plays Black."""

    GAME_TYPE = "xiangqi"
    RED = "red"
    BLACK = "black"
    PIECE_VALUES = {"A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
    MATE_SCORE = 100000
    TIP_DEPTH = 2
    MIN_TIP_MOVES = 10

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    def render(self):
        return self.board.render(self.board_style())

    # ------------------------------------------------------------ piece helpers
    @staticmethod
    def _side_of_piece(piece):
        return XiangqiGame.RED if piece.isupper() else XiangqiGame.BLACK

    @staticmethod
    def _opponent(side):
        return XiangqiGame.BLACK if side == XiangqiGame.RED else XiangqiGame.RED

    def _side_of_current(self):
        return self.RED if self.current_player is self.player1 else self.BLACK

    def _in_palace(self, row, col, side):
        if not (3 <= col <= 5):
            return False
        return 7 <= row <= 9 if side == self.RED else 0 <= row <= 2

    def _count_between(self, fr, fc, tr, tc):
        count = 0
        if fr == tr:
            step = 1 if tc > fc else -1
            for col in range(fc + step, tc, step):
                if self.board.get_piece(fr, col) is not None:
                    count += 1
        else:
            step = 1 if tr > fr else -1
            for row in range(fr + step, tr, step):
                if self.board.get_piece(row, fc) is not None:
                    count += 1
        return count

    def _pattern_ok(self, fr, fc, tr, tc):
        """Movement rule of the piece at (fr, fc) for a move to (tr, tc).

        Does not check the target's colour, board bounds or check safety.
        """
        board = self.board
        piece = board.get_piece(fr, fc)
        if piece is None:
            return False
        red = piece.isupper()
        side = self.RED if red else self.BLACK
        kind = piece.upper()
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)

        if kind == "K":
            return self._in_palace(tr, tc, side) and adr + adc == 1
        if kind == "A":
            return self._in_palace(tr, tc, side) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if (red and tr < 5) or (not red and tr > 4):
                return False  # elephants may not cross the river
            return board.get_piece(fr + dr // 2, fc + dc // 2) is None  # blocked eye
        if kind == "H":
            if (adr, adc) not in ((2, 1), (1, 2)):
                return False
            if adr == 2:
                leg = (fr + dr // 2, fc)
            else:
                leg = (fr, fc + dc // 2)
            return board.get_piece(*leg) is None  # hobbled leg
        if kind == "R":
            if dr != 0 and dc != 0:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(fr, fc, tr, tc)
            target = board.get_piece(tr, tc)
            return between == (0 if target is None else 1)
        if kind == "P":
            forward = -1 if red else 1
            if dc == 0 and dr == forward:
                return True
            crossed = fr <= 4 if red else fr >= 5
            return crossed and dr == 0 and adc == 1
        return False

    def _find_king(self, side):
        letter = "K" if side == self.RED else "k"
        for row in range(ROWS):
            for col in range(COLS):
                if self.board.get_piece(row, col) == letter:
                    return row, col
        return None

    def _kings_face(self):
        red_king = self._find_king(self.RED)
        black_king = self._find_king(self.BLACK)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        col = red_king[1]
        low, high = sorted((red_king[0], black_king[0]))
        for row in range(low + 1, high):
            if self.board.get_piece(row, col) is not None:
                return False
        return True

    def _is_attacked(self, side):
        king = self._find_king(side)
        if king is None:
            return False
        kr, kc = king
        enemy = self._opponent(side)
        for row in range(ROWS):
            for col in range(COLS):
                piece = self.board.get_piece(row, col)
                if piece is not None and self._side_of_piece(piece) == enemy:
                    if self._pattern_ok(row, col, kr, kc):
                        return True
        return False

    def _pseudo_moves(self, side):
        """Yield moves that follow each piece's movement pattern (check not considered)."""
        board = self.board
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = board.get_piece(fr, fc)
                if piece is None or self._side_of_piece(piece) != side:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if (tr, tc) == (fr, fc):
                            continue
                        target = board.get_piece(tr, tc)
                        if target is not None and self._side_of_piece(target) == side:
                            continue
                        if self._pattern_ok(fr, fc, tr, tc):
                            yield (fr, fc, tr, tc)

    def _move_error(self, fr, fc, tr, tc):
        """Return a Chinese error message for an illegal move, or None if legal."""
        board = self.board
        if not (board.in_bounds(fr, fc) and board.in_bounds(tr, tc)):
            return "坐标越界"
        if (fr, fc) == (tr, tc):
            return "起点与终点相同"
        piece = board.get_piece(fr, fc)
        if piece is None:
            return "起点没有棋子"
        target = board.get_piece(tr, tc)
        side = self._side_of_piece(piece)
        if target is not None and self._side_of_piece(target) == side:
            return "不能吃掉己方棋子"
        if not self._pattern_ok(fr, fc, tr, tc):
            return "该棋子不能这样走"
        board.place_piece(tr, tc, piece)
        board.place_piece(fr, fc, None)
        try:
            if self._is_attacked(side):
                return "走后己方将帅会被将军"
            if self._kings_face():
                return "王不能照面"
        finally:
            board.place_piece(fr, fc, piece)
            board.place_piece(tr, tc, target)
        return None

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return self._move_error(from_row, from_col, to_row, to_col) is None

    def _legal_moves(self, side):
        return [m for m in self._pseudo_moves(side) if self._move_error(*m) is None]

    def _has_legal_move(self, side):
        return any(self._move_error(*m) is None for m in self._pseudo_moves(side))

    # ------------------------------------------------------------ notation
    @staticmethod
    def _format_move(fr, fc, tr, tc):
        return f"{chr(ord('a') + fc)}{fr}{chr(ord('a') + tc)}{tr}"

    @staticmethod
    def _parse_move(text):
        if not isinstance(text, str):
            return None
        match = _MOVE_RE.fullmatch(text.strip())
        if not match:
            return None
        fc = ord(match.group(1).lower()) - ord("a")
        fr = int(match.group(2))
        tc = ord(match.group(3).lower()) - ord("a")
        tr = int(match.group(4))
        return fr, fc, tr, tc

    # ------------------------------------------------------------ BaseGame hooks
    def _apply_move(self, text):
        parsed = self._parse_move(text)
        if parsed is None:
            raise MoveError("走法格式错误，请输入类似 h2e2 的坐标（列 a-i，行 0-9）")
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(fr, fc) if self.board.in_bounds(fr, fc) else None
        if piece is None:
            raise MoveError("起点没有棋子")
        side = self._side_of_current()
        if self._side_of_piece(piece) != side:
            raise MoveError("该棋子不属于当前走棋方")
        error = self._move_error(fr, fc, tr, tc)
        if error:
            raise MoveError(error)
        captured = self.board.get_piece(tr, tc)
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        return self._format_move(fr, fc, tr, tc), (fr, fc, tr, tc, piece, captured)

    def _revert_move(self, record):
        fr, fc, tr, tc, piece, captured = record
        self.board.place_piece(fr, fc, piece)
        self.board.place_piece(tr, tc, captured)

    def _is_winning_move(self, record):
        _, _, _, _, piece, _ = record
        opponent = self._opponent(self._side_of_piece(piece))
        if not self._has_legal_move(opponent):
            if self._is_attacked(opponent):
                self._say("将死！")
            else:
                self._say("困毙：对方无子可动，按规则判负。")
            return True
        if self._is_attacked(opponent):
            self._say("将军！")
        return False

    # ------------------------------------------------------------ evaluation and tips
    def _evaluate(self):
        """Material score from Red's perspective (positive favours Red)."""
        score = 0
        for row in range(ROWS):
            for col in range(COLS):
                piece = self.board.get_piece(row, col)
                if piece is None or piece.upper() == "K":
                    continue
                value = self.PIECE_VALUES[piece.upper()]
                if piece.upper() == "P":
                    if (piece.isupper() and row <= 4) or (piece.islower() and row >= 5):
                        value += 10
                score += value if piece.isupper() else -value
        return score

    def _score_after_move(self, move, mover, depth):
        fr, fc, tr, tc = move
        board = self.board
        piece = board.get_piece(fr, fc)
        captured = board.get_piece(tr, tc)
        if captured in ("K", "k"):
            return self.MATE_SCORE if mover == self.RED else -self.MATE_SCORE
        board.place_piece(tr, tc, piece)
        board.place_piece(fr, fc, None)
        try:
            return self._minimax(depth - 1, self._opponent(mover))
        finally:
            board.place_piece(fr, fc, piece)
            board.place_piece(tr, tc, captured)

    def _minimax(self, depth, side):
        """Plain minimax over pattern-legal moves; used only for tips."""
        if depth <= 0:
            return self._evaluate()
        moves = list(self._pseudo_moves(side))
        if not moves:
            return -self.MATE_SCORE if side == self.RED else self.MATE_SCORE
        scores = [self._score_after_move(m, side, depth) for m in moves]
        return max(scores) if side == self.RED else min(scores)

    def show_tip(self):
        if len(self.moves) < self.MIN_TIP_MOVES:
            self._say(f"提示功能在对局走满 {self.MIN_TIP_MOVES} 步后开放。")
            return
        side = self._side_of_current()
        best_move = None
        best_score = None
        for move in self._legal_moves(side):
            score = self._score_after_move(move, side, self.TIP_DEPTH)
            better = best_score is None or (
                score > best_score if side == self.RED else score < best_score
            )
            if better:
                best_move, best_score = move, score
        if best_move is None:
            self._say("当前没有可行走法。")
            return
        self._say(
            f"提示: 建议走 {self._format_move(*best_move)} "
            f"(极小化极大评估 {best_score:+d}，红方视角)"
        )
