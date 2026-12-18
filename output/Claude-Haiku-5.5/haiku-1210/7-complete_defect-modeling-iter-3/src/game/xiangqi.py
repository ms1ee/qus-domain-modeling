"""Chinese chess (xiangqi): 9x10 board, 16 piece types of movement rules, minimax tips."""

import re

from game.base_game import BaseGame, render_grid

ROWS = 10
COLS = 9
RED = "R"
BLACK = "B"
RIVER_AFTER = 4
COL_LETTERS = "abcdefghi"
POSITION_PATTERN = re.compile(r"([a-i])(\d)[\s\-]*([a-i])(\d)")
RIVER_TEXT = "    楚 河             汉 界"
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 50, "P": 10}
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
SEARCH_DEPTH = 2
MATE_SCORE = 100000
INF = float("inf")


def piece_color(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opponent(color):
    return BLACK if color == RED else RED


def initial_layout():
    grid = [[None] * COLS for _ in range(ROWS)]
    back_rank = "RHEAKAEHR"
    for col, code in enumerate(back_rank):
        grid[9][col] = code
        grid[0][col] = code.lower()
    for col in (1, 7):
        grid[7][col] = "C"
        grid[2][col] = "c"
    for col in (0, 2, 4, 6, 8):
        grid[6][col] = "P"
        grid[3][col] = "p"
    return grid


class XiangqiBoard:
    def __init__(self):
        self.rows = ROWS
        self.columns = COLS
        # row 0 = Black's back rank, row 9 = Red's back rank
        self.grid = initial_layout()

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """piece None clears the cell. Uppercase = Red, lowercase = Black."""
        self.grid[row][col] = piece if piece else None

    def find_piece(self, code):
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == code:
                    return r, c
        return None


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    EXAMPLE_MOVE = "b2e2"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self._move_stack = []

    # ----- geometry helpers ------------------------------------------------------
    @staticmethod
    def _in_palace(row, col, color):
        if not 3 <= col <= 5:
            return False
        if color == RED:
            return 7 <= row <= 9
        return 0 <= row <= 2

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        if fr == tr:
            lo, hi = sorted((fc, tc))
            return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
        if fc == tc:
            lo, hi = sorted((fr, tr))
            return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)
        return -1

    # ----- movement rules ----------------------------------------------------------
    def _is_basic_move(self, fr, fc, tr, tc):
        """Movement rules of the 16 pieces without checking self-check."""
        if not all(self.board.in_bounds(r, c) for r, c in ((fr, fc), (tr, tc))):
            return False
        if (fr, fc) == (tr, tc):
            return False
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        target = grid[tr][tc]
        color = piece_color(piece)
        if target is not None and piece_color(target) == color:
            return False
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()
        if kind == "K":
            return self._in_palace(tr, tc, color) and adr + adc == 1
        if kind == "A":
            return self._in_palace(tr, tc, color) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if (color == RED and tr < 5) or (color == BLACK and tr > 4):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if (adr, adc) not in ((2, 1), (1, 2)):
                return False
            if adr == 2:
                leg = (fr + dr // 2, fc)
            else:
                leg = (fr, fc + dc // 2)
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
            forward = -1 if color == RED else 1
            crossed = fr <= RIVER_AFTER if color == RED else fr > RIVER_AFTER
            if dr == forward and adc == 0:
                return True
            return crossed and dr == 0 and adc == 1
        return False

    def _find_king(self, color):
        return self.board.find_piece("K" if color == RED else "k")

    def _in_check(self, color):
        king = self._find_king(color)
        if king is None:
            return False
        kr, kc = king
        enemy = opponent(color)
        enemy_king = self._find_king(enemy)
        if enemy_king is not None and enemy_king[1] == kc:
            if self._count_between(enemy_king[0], kc, kr, kc) == 0:
                return True  # flying general
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and piece_color(piece) == enemy \
                        and self._is_basic_move(r, c, kr, kc):
                    return True
        return False

    def _is_safe_after(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        try:
            return not self._in_check(piece_color(piece))
        finally:
            grid[fr][fc] = piece
            grid[tr][tc] = captured

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality: piece rules plus not leaving own general in check."""
        if not self._is_basic_move(from_row, from_col, to_row, to_col):
            return False
        return self._is_safe_after(from_row, from_col, to_row, to_col)

    def _legal_moves(self, color, pseudo=False):
        moves = []
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or piece_color(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if not self._is_basic_move(fr, fc, tr, tc):
                            continue
                        if pseudo or self._is_safe_after(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    # ----- BaseGame hooks ----------------------------------------------------------
    def _current_color(self):
        return RED if self.turn_index == 0 else BLACK

    def _parse(self, text):
        match = POSITION_PATTERN.fullmatch(text.strip().lower())
        if match is None:
            return None
        fc = COL_LETTERS.index(match.group(1))
        fr = int(match.group(2))
        tc = COL_LETTERS.index(match.group(3))
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def _check_move(self, move):
        if move is None:
            return "坐标格式无效，请输入如 b2e2 的走法（列 a-i，行 0-9）。"
        fr, fc, tr, tc = move
        if not all(self.board.in_bounds(r, c) for r, c in ((fr, fc), (tr, tc))):
            return "坐标超出棋盘范围。"
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            return "起点没有棋子。"
        if piece_color(piece) != self._current_color():
            return "这不是你的棋子。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return "该走法不符合象棋规则，或会导致己方被将军。"
        return None

    def _make(self, move):
        fr, fc, tr, tc = move
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def _unmake(self, move, captured):
        fr, fc, tr, tc = move
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured

    def _apply(self, move):
        mover = self._current_color()
        captured = self._make(move)
        self._move_stack.append((move, captured))
        if captured is not None and captured.upper() == "K":
            return "win"
        waiting = opponent(mover)
        if self._in_check(waiting):
            self.pending_messages.append("【将军】" + ("黑方" if waiting == BLACK else "红方") + "被将军！")
        if not self._legal_moves(waiting):
            return "win"
        return None

    def _undo(self):
        move, captured = self._move_stack.pop()
        self._unmake(move, captured)
        return True

    def _notation(self, move):
        fr, fc, tr, tc = move
        return f"{COL_LETTERS[fc]}{fr}{COL_LETTERS[tc]}{tr}"

    def _side_label(self, index):
        return "红方" if index == 0 else "黑方"

    def _render(self):
        cells = []
        for r in range(ROWS):
            row_cells = []
            for c in range(COLS):
                piece = self.board.grid[r][c]
                row_cells.append(piece if piece else "+")
            cells.append(row_cells)
        board_text = render_grid(list(COL_LETTERS), [str(i) for i in range(ROWS)], cells,
                                 self._style(), river_after=RIVER_AFTER, river_text=RIVER_TEXT)
        legend = ("图例 红方(大写): K帅 A仕 E相 H马 R车 C炮 P兵    "
                  "黑方(小写): k将 a士 e象 h马 r车 c炮 p卒")
        return board_text + "\n" + legend

    # ----- minimax (used only for tips) -------------------------------------------
    def _evaluate(self, root):
        score = 0
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P":
                    crossed = (piece.isupper() and r <= RIVER_AFTER) or \
                              (piece.islower() and r > RIVER_AFTER)
                    if crossed:
                        value += 10
                score += value if piece_color(piece) == root else -value
        return score

    def _search(self, depth, to_move, root, alpha, beta):
        if depth == 0:
            return self._evaluate(root)
        moves = self._legal_moves(to_move, pseudo=True)
        if not moves:
            return -MATE_SCORE if to_move == root else MATE_SCORE
        maximizing = to_move == root
        best = -INF if maximizing else INF
        for move in moves:
            captured = self._make(move)
            try:
                value = self._search(depth - 1, opponent(to_move), root, alpha, beta)
            finally:
                self._unmake(move, captured)
            if maximizing:
                best = max(best, value)
                alpha = max(alpha, best)
            else:
                best = min(best, value)
                beta = min(beta, best)
            if beta <= alpha:
                break
        return best

    def _tip(self):
        color = self._current_color()
        moves = self._legal_moves(color)
        if not moves:
            return "当前没有合法走法。"
        best_move = None
        best_score = None
        for move in moves:
            captured = self._make(move)
            try:
                score = self._search(SEARCH_DEPTH - 1, opponent(color), color, -INF, INF)
            finally:
                self._unmake(move, captured)
            if best_score is None or score > best_score:
                best_move, best_score = move, score
        return (f"建议走法 {self._notation(best_move)}（评估分 {best_score:+.0f}，"
                f"{SEARCH_DEPTH} 层极小化极大搜索）")
