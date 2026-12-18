"""Chinese Chess (Xiangqi) battle implementation on a 9x10 board."""
import re

from game.common import BaseBattle, format_grid

ROWS = 10
COLS = 9
COLUMN_LABELS = "ABCDEFGHI"
EMPTY_CELL = "+"
TIP_PIECE_LIMIT = 10
INFINITY = 10 ** 9
MATE_SCORE = 10 ** 6
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
INITIAL_BACK_RANK = "RHEAKAEHR"
_MOVE_RE = re.compile(r"^\s*([A-Ia-i])(\d)\s*-?\s*([A-Ia-i])(\d)\s*$")


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 is Black's back rank, row 9 is Red's.

    Piece codes: uppercase = Red, lowercase = Black.
    K king, A advisor, E elephant, H horse, R chariot, C cannon, P soldier.
    """

    def __init__(self):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial_position()

    def setup_initial_position(self):
        for col, code in enumerate(INITIAL_BACK_RANK):
            self.grid[0][col] = code.lower()
            self.grid[9][col] = code
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def is_inside(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece code, or clear the cell when piece is None."""
        if not self.is_inside(row, col):
            raise IndexError(f"position ({row}, {col}) is outside the board")
        self.grid[row][col] = piece


class XiangqiGame(BaseBattle):
    GAME_TYPE = "xiangqi"
    TITLE = "中国象棋"
    SIDE_NAMES = ("红方", "黑方")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    @property
    def red_to_move(self):
        return len(self.moves) % 2 == 0

    def help_text(self):
        return ("输入走法（如 B2-B4，列 A-I，行 0-9，行 0 为黑方底线）；tip 提示（残局阶段）；"
                "forfeit 认输；quit 暂存对局并返回菜单；help 查看帮助。")

    def render_board(self, style):
        cells = [[piece if piece else EMPTY_CELL for piece in line] for line in self.board.grid]
        row_labels = [str(i) for i in range(ROWS)]
        col_labels = list(COLUMN_LABELS)
        river = "        楚 河              汉 界"
        return format_grid(cells, row_labels, col_labels, style,
                           river_after=4, river_text=river)

    # ----- coordinate handling ----------------------------------------------
    def _token_to_move(self, text):
        match = _MOVE_RE.match(text or "")
        if not match:
            return None
        fc = COLUMN_LABELS.index(match.group(1).upper())
        fr = int(match.group(2))
        tc = COLUMN_LABELS.index(match.group(3).upper())
        tr = int(match.group(4))
        if not (self.board.is_inside(fr, fc) and self.board.is_inside(tr, tc)):
            return None
        return fr, fc, tr, tc

    @staticmethod
    def _format_move(move):
        fr, fc, tr, tc = move
        return f"{COLUMN_LABELS[fc]}{fr}-{COLUMN_LABELS[tc]}{tr}"

    def parse_input(self, text):
        move = self._token_to_move(text)
        if move is None:
            return None
        return self._format_move(move)

    # ----- movement rules ----------------------------------------------------
    def _in_palace(self, row, col, red):
        rows = (7, 8, 9) if red else (0, 1, 2)
        return row in rows and 3 <= col <= 5

    def _own_side(self, row, red):
        """True if the row lies on the side of the river belonging to that colour."""
        return row >= 5 if red else row <= 4

    def _crossed_river(self, row, red):
        return row <= 4 if red else row >= 5

    def _count_between(self, fr, fc, tr, tc):
        """Pieces strictly between two squares on a straight line; -1 if not straight."""
        grid = self.board.grid
        if fr == tr:
            step = 1 if tc > fc else -1
            return sum(1 for c in range(fc + step, tc, step) if grid[fr][c] is not None)
        if fc == tc:
            step = 1 if tr > fr else -1
            return sum(1 for r in range(fr + step, tr, step) if grid[r][fc] is not None)
        return -1

    def _is_pseudo_valid(self, fr, fc, tr, tc):
        """Piece-movement rules only (no check safety)."""
        if not (self.board.is_inside(fr, fc) and self.board.is_inside(tr, tc)):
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
        kind = piece.upper()
        d_row, d_col = tr - fr, tc - fc
        a_row, a_col = abs(d_row), abs(d_col)

        if kind == "K":
            if (target is not None and target.upper() == "K" and fc == tc
                    and self._count_between(fr, fc, tr, tc) == 0):
                return True  # flying general capture
            return self._in_palace(tr, tc, red) and a_row + a_col == 1

        if kind == "A":
            return self._in_palace(tr, tc, red) and a_row == 1 and a_col == 1

        if kind == "E":
            if a_row != 2 or a_col != 2:
                return False
            if not self._own_side(tr, red):
                return False
            return grid[fr + d_row // 2][fc + d_col // 2] is None

        if kind == "H":
            if (a_row, a_col) not in ((2, 1), (1, 2)):
                return False
            if a_row == 2:
                leg = (fr + d_row // 2, fc)
            else:
                leg = (fr, fc + d_col // 2)
            return grid[leg[0]][leg[1]] is None

        if kind == "R":
            if fr != tr and fc != tc:
                return False
            return self._count_between(fr, fc, tr, tc) == 0

        if kind == "C":
            if fr != tr and fc != tc:
                return False
            between = self._count_between(fr, fc, tr, tc)
            if target is None:
                return between == 0
            return between == 1

        if kind == "P":
            forward = -1 if red else 1
            if d_row == forward and d_col == 0:
                return True
            if d_row == 0 and a_col == 1 and self._crossed_river(fr, red):
                return True
            return False

        return False

    def _find_king(self, red):
        code = "K" if red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.board.grid[r][c] == code:
                    return r, c
        return None

    def is_in_check(self, red):
        """True if the general of the given colour is attacked (or missing)."""
        king = self._find_king(red)
        if king is None:
            return True
        kr, kc = king
        enemy = self._find_king(not red)
        if enemy is not None and enemy[1] == kc and self._count_between(enemy[0], enemy[1], kr, kc) == 0:
            return True
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and piece.isupper() != red:
                    if self._is_pseudo_valid(r, c, kr, kc):
                        return True
        return False

    def _leaves_king_in_check(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        try:
            return self.is_in_check(piece.isupper())
        finally:
            grid[fr][fc] = piece
            grid[tr][tc] = captured

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality: piece rules plus not leaving own general in check."""
        if not self._is_pseudo_valid(from_row, from_col, to_row, to_col):
            return False
        return not self._leaves_king_in_check(from_row, from_col, to_row, to_col)

    def legal_moves(self, red):
        moves = []
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or piece.isupper() != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    # ----- move application --------------------------------------------------
    def apply_token(self, token):
        move = self._token_to_move(token)
        if move is None:
            return False
        fr, fc, tr, tc = move
        piece = self.board.get_piece(fr, fc)
        if piece is None or piece.isupper() != self.red_to_move:
            return False
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        return True

    def check_end_after_move(self, mover):
        next_red = self.red_to_move
        if not self.legal_moves(next_red):
            return "checkmate" if self.is_in_check(next_red) else "stalemate"
        if self.is_in_check(next_red):
            print("将军！")
        return None

    def handle_command(self, command):
        if command == "tip":
            self._show_tip()
            return True
        return False

    # ----- minimax tips (endgame only) --------------------------------------
    def _piece_count(self):
        return sum(1 for row in self.board.grid for p in row if p is not None)

    def _evaluate(self):
        """Material evaluation from Red's perspective."""
        score = 0
        for row in self.board.grid:
            for piece in row:
                if piece is None:
                    continue
                value = PIECE_VALUES[piece.upper()]
                score += value if piece.isupper() else -value
        return score

    def _make(self, move):
        fr, fc, tr, tc = move
        grid = self.board.grid
        saved = (grid[fr][fc], grid[tr][tc])
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return saved

    def _unmake(self, move, saved):
        fr, fc, tr, tc = move
        grid = self.board.grid
        grid[fr][fc] = saved[0]
        grid[tr][tc] = saved[1]

    def _minimax(self, depth, red_to_move, alpha, beta):
        if depth == 0:
            return self._evaluate()
        moves = self.legal_moves(red_to_move)
        if not moves:
            return -MATE_SCORE if red_to_move else MATE_SCORE
        if red_to_move:
            value = -INFINITY
            for move in moves:
                saved = self._make(move)
                value = max(value, self._minimax(depth - 1, False, alpha, beta))
                self._unmake(move, saved)
                alpha = max(alpha, value)
                if alpha >= beta:
                    break
            return value
        value = INFINITY
        for move in moves:
            saved = self._make(move)
            value = min(value, self._minimax(depth - 1, True, alpha, beta))
            self._unmake(move, saved)
            beta = min(beta, value)
            if alpha >= beta:
                break
        return value

    def best_move(self, depth=2):
        """Return (move, score) for the side to move using minimax search."""
        red = self.red_to_move
        best, best_score = None, None
        for move in self.legal_moves(red):
            saved = self._make(move)
            score = self._minimax(depth - 1, not red, -INFINITY, INFINITY)
            self._unmake(move, saved)
            if best is None or (red and score > best_score) or (not red and score < best_score):
                best, best_score = move, score
        return best, best_score

    def _show_tip(self):
        if self._piece_count() > TIP_PIECE_LIMIT:
            print("提示功能仅在残局阶段（棋子不超过 10 个）可用。")
            return
        move, score = self.best_move(depth=2)
        if move is None:
            print("当前没有可用的提示。")
            return
        print(f"提示：建议走 {self._format_move(move)}（局面评估 {score}，正值对红方有利）")
