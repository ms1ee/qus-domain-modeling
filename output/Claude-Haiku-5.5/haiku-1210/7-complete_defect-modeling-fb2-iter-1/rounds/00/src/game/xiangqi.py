"""Chinese Chess (Xiangqi): 9x10 board, full movement rules, minimax tips."""

import re

from game.base import BaseGame, STYLE_WIDTHS, render_grid

ROWS = 10
COLS = 9
PIECE_NAMES = {
    "K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵",
    "k": "將", "a": "士", "e": "象", "h": "馬", "r": "車", "c": "砲", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MATE_SCORE = 100000
TIP_MIN_MOVES = 10
TIP_DEPTH = 2
_NOTATION_RE = re.compile(r"^([a-iA-I])([0-9])([a-iA-I])([0-9])$")


def parse_xiangqi_notation(text):
    """Parse 'b2e2' (from column b row 2 to column e row 2) into (fr, fc, tr, tc)."""
    if not isinstance(text, str):
        return None
    match = _NOTATION_RE.match(text.strip())
    if not match:
        return None
    fc = ord(match.group(1).lower()) - 97
    fr = int(match.group(2))
    tc = ord(match.group(3).lower()) - 97
    tr = int(match.group(4))
    if not (0 <= fr < ROWS and 0 <= tr < ROWS and 0 <= fc < COLS and 0 <= tc < COLS):
        return None
    return fr, fc, tr, tc


def format_xiangqi_notation(fr, fc, tr, tc):
    return f"{chr(97 + fc)}{fr}{chr(97 + tc)}{tr}"


def initial_layout():
    """Return the standard starting position as (row, col, piece) tuples."""
    layout = []
    back_rank = "RHEAKAEHR"
    for col, piece in enumerate(back_rank):
        layout.append((9, col, piece))
        layout.append((0, col, piece.lower()))
    for col in (1, 7):
        layout.append((7, col, "C"))
        layout.append((2, col, "c"))
    for col in (0, 2, 4, 6, 8):
        layout.append((6, col, "P"))
        layout.append((3, col, "p"))
    return layout


class XiangqiBoard:
    def __init__(self):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of board: ({row}, {col})")
        if piece is not None and (not isinstance(piece, str) or piece not in PIECE_NAMES):
            raise ValueError(f"unknown xiangqi piece: {piece!r}")
        self.grid[row][col] = piece

    def setup_initial_position(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        for row, col, piece in initial_layout():
            self.grid[row][col] = piece


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    SUPPORTS_TIPS = True
    MOVE_HINT = "如 b2e2"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.board.setup_initial_position()
        self._history = []

    # ------------------------------------------------------------------
    # Rule helpers
    @staticmethod
    def _in_palace(row, col, red):
        if not 3 <= col <= 5:
            return False
        return 7 <= row <= 9 if red else 0 <= row <= 2

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        if fr == tr:
            lo, hi = sorted((fc, tc))
            return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
        if fc == tc:
            lo, hi = sorted((fr, tr))
            return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)
        return 0

    def _pseudo_legal(self, fr, fc, tr, tc):
        """Movement rule of each piece, ignoring whether own king is left in check."""
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None or (fr, fc) == (tr, tc):
            return False
        target = grid[tr][tc]
        red = piece.isupper()
        if target is not None and target.isupper() == red:
            return False
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()

        if kind == "K":
            return self._in_palace(tr, tc, red) and adr + adc == 1
        if kind == "A":
            return self._in_palace(tr, tc, red) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if (red and tr < 5) or (not red and tr > 4):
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
            return (dr == 0 or dc == 0) and self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(fr, fc, tr, tc)
            return between == 0 if target is None else between == 1
        if kind == "P":
            forward = -1 if red else 1
            if dr == forward and dc == 0:
                return True
            crossed = fr <= 4 if red else fr >= 5
            return dr == 0 and adc == 1 and crossed
        return False

    def is_in_check(self, red):
        grid = self.board.grid
        own_king = "K" if red else "k"
        enemy_king = "k" if red else "K"
        king_pos = None
        enemy_pos = None
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece == own_king:
                    king_pos = (r, c)
                elif piece == enemy_king:
                    enemy_pos = (r, c)
        if king_pos is None:
            return False
        kr, kc = king_pos
        # Flying general: kings facing each other on an open file
        if enemy_pos is not None and enemy_pos[1] == kc:
            if self._count_between(kr, kc, enemy_pos[0], kc) == 0:
                return True
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and piece.isupper() != red and self._pseudo_legal(r, c, kr, kc):
                    return True
        return False

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        if not self._pseudo_legal(from_row, from_col, to_row, to_col):
            return False
        red = piece.isupper()
        captured = grid[to_row][to_col]
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        try:
            return not self.is_in_check(red)
        finally:
            grid[from_row][from_col] = piece
            grid[to_row][to_col] = captured

    def _legal_moves(self, red):
        grid = self.board.grid
        moves = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or piece.isupper() != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(r, c, tr, tc):
                            moves.append((r, c, tr, tc))
        return moves

    def _has_legal_moves(self, red):
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or piece.isupper() != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(r, c, tr, tc):
                            return True
        return False

    # ------------------------------------------------------------------
    # Search for tips (not used for AI play)
    def _make(self, fr, fc, tr, tc):
        grid = self.board.grid
        moved = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = moved
        grid[fr][fc] = None
        return moved, captured

    def _unmake(self, fr, fc, tr, tc, moved, captured):
        grid = self.board.grid
        grid[fr][fc] = moved
        grid[tr][tc] = captured

    def _evaluate(self):
        score = 0
        for row in self.board.grid:
            for piece in row:
                if piece is None:
                    continue
                value = PIECE_VALUES[piece.upper()]
                score += value if piece.isupper() else -value
        return score

    def _minimax(self, depth, red_to_move):
        moves = self._legal_moves(red_to_move)
        if not moves:
            return (-MATE_SCORE if red_to_move else MATE_SCORE), None
        if depth == 0:
            return self._evaluate(), None
        best_move = None
        if red_to_move:
            best = float("-inf")
            for move in moves:
                moved, captured = self._make(*move)
                score, _ = self._minimax(depth - 1, False)
                self._unmake(*move, moved, captured)
                if score > best:
                    best, best_move = score, move
        else:
            best = float("inf")
            for move in moves:
                moved, captured = self._make(*move)
                score, _ = self._minimax(depth - 1, True)
                self._unmake(*move, moved, captured)
                if score < best:
                    best, best_move = score, move
        return best, best_move

    def get_tip(self):
        """Return (notation, evaluation) for the suggested move, or None."""
        if len(self.moves) < TIP_MIN_MOVES:
            return None
        red_to_move = len(self.moves) % 2 == 0
        score, move = self._minimax(TIP_DEPTH, red_to_move)
        if move is None:
            return None
        return format_xiangqi_notation(*move), score

    def show_tip(self):
        if len(self.moves) < TIP_MIN_MOVES:
            print(f"提示功能在对局进行到第 {TIP_MIN_MOVES} 步及以后开放。")
            return
        tip = self.get_tip()
        if tip is None:
            print("当前没有可推荐的走法。")
            return
        notation, score = tip
        print(f"提示：建议走法 {notation}（评估分：{score}，正值对红方有利）")

    # ------------------------------------------------------------------
    def _apply_token(self, token):
        parsed = parse_xiangqi_notation(token)
        if parsed is None:
            return None
        fr, fc, tr, tc = parsed
        red = len(self.moves) % 2 == 0
        piece = self.board.grid[fr][fc]
        if piece is None or piece.isupper() != red:
            return None
        if not self._is_valid_move(fr, fc, tr, tc):
            return None
        moved, captured = self._make(fr, fc, tr, tc)
        self._history.append((fr, fc, tr, tc, moved, captured))
        notation = format_xiangqi_notation(fr, fc, tr, tc)
        self.moves.append(notation)
        return notation

    def _undo_last(self):
        fr, fc, tr, tc, moved, captured = self._history.pop()
        self._unmake(fr, fc, tr, tc, moved, captured)

    def _invalid_reason(self, text):
        parsed = parse_xiangqi_notation(text)
        if parsed is None:
            return "走法格式错误，请输入起点+终点坐标，如 b2e2（列a-i，行0-9）。"
        fr, fc, _, _ = parsed
        piece = self.board.grid[fr][fc]
        if piece is None:
            return "起点没有棋子。"
        if piece.isupper() != (len(self.moves) % 2 == 0):
            return "这不是你的棋子。"
        return "该走法不符合该棋子的走法规则，或会导致己方将帅被将军。"

    def _check_game_over(self, mover):
        mover_red = (len(self.moves) - 1) % 2 == 0
        next_red = not mover_red
        if not self._has_legal_moves(next_red):
            return True, mover
        if self.is_in_check(next_red):
            print("将军！")
        return False, None

    def render_board(self, style):
        grid = self.board.grid

        def cell(r, c):
            piece = grid[r][c]
            if piece is None:
                return "+"
            return piece if style == "compact" else PIECE_NAMES[piece]

        width = STYLE_WIDTHS.get(style, STYLE_WIDTHS["standard"])
        spaces = max(4, width * COLS - 12)
        river = "   楚河" + " " * spaces + "漢界"
        return render_grid(
            ROWS, COLS, cell,
            lambda r: str(r),
            lambda c: chr(97 + c),
            style,
            river_after=4,
            river_text=river,
        )
