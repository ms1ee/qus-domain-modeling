"""Chinese chess (Xiangqi) rules: 9x10 board, 16 piece movement rules, check detection and tips."""
import re

from game.base import BaseGame, parse_int_tuple

ROWS = 10
COLS = 9
RED_SIDE = 0
BLACK_SIDE = 1
COLUMN_LETTERS = "ABCDEFGHI"
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
INITIAL_BACK_RANK = "rheakaehr"
TIP_MIN_MOVES = 10
SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "   "}
MOVE_PATTERN = re.compile(r"^\s*([A-Ia-i])\s*(\d)\s*-?\s*([A-Ia-i])\s*(\d)\s*$")


def _in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def move_label(move):
    """Label such as 'C4-C5' for a (from_row, from_col, to_row, to_col) move."""
    fr, fc, tr, tc = move
    return f"{COLUMN_LETTERS[fc]}{fr}-{COLUMN_LETTERS[tc]}{tr}"


def format_move_text(move):
    return move_label(move)


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 is Black's back rank, row 9 is Red's back rank."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        for col, code in enumerate(INITIAL_BACK_RANK):
            self.grid[0][col] = code
            self.grid[9][col] = code.upper()
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def find_king(self, red):
        target = "K" if red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return (r, c)
        return None

    def render(self, style="standard"):
        separator = SEPARATORS.get(style, "  ")
        lines = ["   " + separator.join(COLUMN_LETTERS)]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                cells.append(PIECE_NAMES[piece] if piece else "·")
            lines.append(f"{r:>2} " + separator.join(cells))
            if r == 4:
                lines.append("   楚  河" + "        " + "汉  界")
            elif style == "expanded" and r < ROWS - 1:
                lines.append("")
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    """Xiangqi battle. Player 1 plays Red (moves first), player 2 plays Black."""

    GAME_TYPE = "xiangqi"
    SIDE_LABELS = ("红方", "黑方")

    def _create_board(self):
        return XiangqiBoard()

    # ------------------------------------------------------------------
    # Geometry helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _in_palace(red, row, col):
        if not 3 <= col <= 5:
            return False
        return 7 <= row <= 9 if red else 0 <= row <= 2

    @staticmethod
    def _on_own_side(red, row):
        return row >= 5 if red else row <= 4

    def _count_between(self, fr, fc, tr, tc):
        """Number of pieces strictly between two aligned squares."""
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

    # ------------------------------------------------------------------
    # Movement rules
    # ------------------------------------------------------------------
    def _is_pseudo_legal(self, fr, fc, tr, tc):
        """Piece movement rule only (does not consider exposing own king)."""
        if not (_in_bounds(fr, fc) and _in_bounds(tr, tc)):
            return False
        if fr == tr and fc == tc:
            return False
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        target = grid[tr][tc]
        red = piece.isupper()
        if target is not None and target.isupper() == red:
            return False
        dr = tr - fr
        dc = tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()

        if kind == "K":
            return self._in_palace(red, tr, tc) and adr + adc == 1
        if kind == "A":
            return self._in_palace(red, tr, tc) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if not self._on_own_side(red, tr):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if (adr, adc) == (2, 1):
                leg = (fr + dr // 2, fc)
            elif (adr, adc) == (1, 2):
                leg = (fr, fc + dc // 2)
            else:
                return False
            return grid[leg[0]][leg[1]] is None
        if kind == "R":
            if fr != tr and fc != tc:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if fr != tr and fc != tc:
                return False
            between = self._count_between(fr, fc, tr, tc)
            return between == 0 if target is None else between == 1
        if kind == "P":
            forward = -1 if red else 1
            if dr == forward and dc == 0:
                return True
            crossed = fr <= 4 if red else fr >= 5
            return crossed and dr == 0 and adc == 1
        return False

    def _is_in_check(self, red):
        """True when the king of the given colour is attacked (including flying generals)."""
        king = self.board.find_king(red)
        if king is None:
            return False
        kr, kc = king
        opponent_king = self.board.find_king(not red)
        if opponent_king is not None and opponent_king[1] == kc:
            if self._count_between(opponent_king[0], kc, kr, kc) == 0:
                return True
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and piece.isupper() != red:
                    if self._is_pseudo_legal(r, c, kr, kc):
                        return True
        return False

    def _leaves_king_in_check(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        try:
            return self._is_in_check(piece.isupper())
        finally:
            grid[fr][fc] = piece
            grid[tr][tc] = captured

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality: movement rule plus not leaving own king in check."""
        if not self._is_pseudo_legal(from_row, from_col, to_row, to_col):
            return False
        return not self._leaves_king_in_check(from_row, from_col, to_row, to_col)

    def _pseudo_moves(self, red, captures_only=False):
        grid = self.board.grid
        moves = []
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or piece.isupper() != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if captures_only and grid[tr][tc] is None:
                            continue
                        if self._is_pseudo_legal(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def _legal_moves(self, red):
        return [m for m in self._pseudo_moves(red) if not self._leaves_king_in_check(*m)]

    def _has_legal_move(self, red):
        for move in self._pseudo_moves(red):
            if not self._leaves_king_in_check(*move):
                return True
        return False

    # ------------------------------------------------------------------
    # Evaluation and tips (minimax, used only for tips)
    # ------------------------------------------------------------------
    def _evaluate(self):
        """Material balance from Red's perspective."""
        score = 0
        for row in self.board.grid:
            for piece in row:
                if piece is None:
                    continue
                value = PIECE_VALUES[piece.upper()]
                score += value if piece.isupper() else -value
        return score

    def _search_score(self, move, red):
        """Depth-2 minimax: our move, then the opponent's best capture reply (or no capture)."""
        captured = self._apply_on_board(move, None)
        try:
            best = self._evaluate()
            for reply in self._pseudo_moves(not red, captures_only=True):
                if not self._is_valid_move(*reply):
                    continue
                info = self._apply_on_board(reply, None)
                value = self._evaluate()
                self._revert_on_board(reply, info, None)
                best = min(best, value) if red else max(best, value)
            return best
        finally:
            self._revert_on_board(move, captured, None)

    def tip(self):
        """Suggest the best move for the side to play; only available in the late phase of a game."""
        if self.finished:
            return "对局已结束，无需提示。"
        if len(self.moves) < TIP_MIN_MOVES:
            return f"提示功能仅在对局后期开放（至少完成 {TIP_MIN_MOVES} 步后可用）。"
        red = self.current_side == RED_SIDE
        best_move = None
        best_score = None
        for move in self._legal_moves(red):
            score = self._search_score(move, red)
            if best_score is None or (red and score > best_score) or (not red and score < best_score):
                best_move, best_score = move, score
        if best_move is None:
            return "当前没有可行走法。"
        return f"推荐走法: {move_label(best_move)} (局面评估 {best_score:+d}，正值有利于红方)"

    # ------------------------------------------------------------------
    # BaseGame hooks
    # ------------------------------------------------------------------
    def _validate_move(self, move):
        fr, fc, tr, tc = move
        if not (_in_bounds(fr, fc) and _in_bounds(tr, tc)):
            return False, "坐标超出棋盘范围"
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            return False, "起点没有棋子"
        if piece.isupper() != (self.current_side == RED_SIDE):
            return False, "这不是你的棋子"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "该走法不符合象棋规则或会导致己方被将军"
        return True, ""

    def _apply_on_board(self, move, mover):
        fr, fc, tr, tc = move
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def _revert_on_board(self, move, info, mover):
        fr, fc, tr, tc = move
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = info

    def _is_winning_move(self, move, mover):
        opponent_red = mover != RED_SIDE
        if self.board.find_king(opponent_red) is None:
            return True
        return self._is_in_check(opponent_red) and not self._has_legal_move(opponent_red)

    def _after_move_message(self, move, mover):
        opponent_red = mover != RED_SIDE
        if self._is_in_check(opponent_red):
            return "将军！"
        return ""

    def parse_input(self, text):
        match = MOVE_PATTERN.match(text or "")
        if not match:
            return None
        from_col = COLUMN_LETTERS.index(match.group(1).upper())
        from_row = int(match.group(2))
        to_col = COLUMN_LETTERS.index(match.group(3).upper())
        to_row = int(match.group(4))
        if not (_in_bounds(from_row, from_col) and _in_bounds(to_row, to_col)):
            return None
        return (from_row, from_col, to_row, to_col)

    def parse_move_text(self, text):
        return parse_int_tuple(text, 4)

    def format_move(self, move):
        return ",".join(str(value) for value in move)
