"""Chinese chess (xiangqi) battle module."""
import re

from game.base import BaseGame, GAP_BY_STYLE, pad_text, render_grid

ROWS = 10
COLS = 9
RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒"}
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
SOLDIER_RIVER_BONUS = 40
MOVE_PATTERN = re.compile(r"\s*([a-iA-I])\s*(\d)\s*-?\s*([a-iA-I])\s*(\d)\s*")
TOKEN_PATTERN = re.compile(r"([a-i])(\d)([a-i])(\d)")
MAX_PLIES = 300
INF = 10 ** 9


class XiangqiBoard:
    """10x9 board. grid[row][col]: None = empty; uppercase = Red, lowercase = Black.
    Row 0 is Black's back rank, row 9 is Red's back rank."""

    def __init__(self, initial=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if initial:
            self.setup_initial_position()

    def setup_initial_position(self):
        back = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for c, piece in enumerate(back):
            self.grid[0][c] = piece.lower()
            self.grid[9][c] = piece
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for c in (0, 2, 4, 6, 8):
            self.grid[3][c] = "p"
            self.grid[6][c] = "P"

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    @staticmethod
    def in_bounds(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    SIDE_LABELS = ("红方", "黑方")
    HELP_TEXT = ("走法格式：起点列行 终点列行，如 b2e2（列a-i，行0-9，行0为黑方底线）；"
                 "tip 提示（至少走满10步后可用），undo 悔棋，giveup 认输，save 保存退出，help 帮助。")

    def __init__(self, player1, player2, db_manager, config_manager,
                 input_func=None, output_func=None):
        super().__init__(player1, player2, db_manager, config_manager, input_func, output_func)
        self.board = XiangqiBoard()

    # ----------------------------------------------------------- helpers
    @staticmethod
    def _side_of(piece):
        return "red" if piece.isupper() else "black"

    @staticmethod
    def _color_of_side(side):
        return "red" if side == 0 else "black"

    @staticmethod
    def _other(color):
        return "black" if color == "red" else "red"

    @staticmethod
    def _format_token(fr, fc, tr, tc):
        return f"{chr(ord('a') + fc)}{fr}{chr(ord('a') + tc)}{tr}"

    @staticmethod
    def _parse_token(token):
        m = TOKEN_PATTERN.fullmatch(token)
        if not m:
            raise ValueError(f"invalid move token: {token}")
        return int(m.group(2)), ord(m.group(1)) - ord("a"), int(m.group(4)), ord(m.group(3)) - ord("a")

    @staticmethod
    def _in_palace(row, col, red):
        if not (3 <= col <= 5):
            return False
        return 7 <= row <= 9 if red else 0 <= row <= 2

    def _count_between(self, fr, fc, tr, tc):
        count = 0
        if fr == tr:
            step = 1 if tc > fc else -1
            for c in range(fc + step, tc, step):
                if self.board.get_piece(fr, c) is not None:
                    count += 1
        elif fc == tc:
            step = 1 if tr > fr else -1
            for r in range(fr + step, tr, step):
                if self.board.get_piece(r, fc) is not None:
                    count += 1
        return count

    # ---------------------------------------------------- movement rules
    def _rule_allows(self, piece, fr, fc, tr, tc):
        """Movement and blocking rules of a single piece (no self-check test)."""
        red = piece.isupper()
        kind = piece.upper()
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        if (dr, dc) == (0, 0):
            return False
        if kind == "K":
            return self._in_palace(tr, tc, red) and adr + adc == 1
        if kind == "A":
            return self._in_palace(tr, tc, red) and adr == 1 and adc == 1
        if kind == "E":
            if (red and tr < 5) or (not red and tr > 4):
                return False
            if adr != 2 or adc != 2:
                return False
            return self.board.get_piece(fr + dr // 2, fc + dc // 2) is None
        if kind == "H":
            if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
                return False
            leg = (fr + dr // 2, fc) if adr == 2 else (fr, fc + dc // 2)
            return self.board.get_piece(*leg) is None
        if kind == "R":
            if fr != tr and fc != tc:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if fr != tr and fc != tc:
                return False
            between = self._count_between(fr, fc, tr, tc)
            if self.board.get_piece(tr, tc) is None:
                return between == 0
            return between == 1
        if kind == "P":
            if red:
                if dr == -1 and dc == 0:
                    return True
                return fr <= 4 and dr == 0 and adc == 1
            if dr == 1 and dc == 0:
                return True
            return fr >= 5 and dr == 0 and adc == 1
        return False

    def _find_piece(self, char):
        for r in range(ROWS):
            for c in range(COLS):
                if self.board.get_piece(r, c) == char:
                    return r, c
        return None

    def _in_check(self, color):
        """True if the king of `color` is attacked or the two generals face each other."""
        king_char = "K" if color == "red" else "k"
        enemy_king_char = "k" if color == "red" else "K"
        king = self._find_piece(king_char)
        if king is None:
            return True
        kr, kc = king
        enemy_king = self._find_piece(enemy_king_char)
        if enemy_king is not None and enemy_king[1] == kc:
            if self._count_between(enemy_king[0], kc, kr, kc) == 0:
                return True
        enemy = self._other(color)
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.get_piece(r, c)
                if piece is not None and self._side_of(piece) == enemy:
                    if self._rule_allows(piece, r, c, kr, kc):
                        return True
        return False

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        piece = self.board.get_piece(from_row, from_col)
        if piece is None:
            return False
        target = self.board.get_piece(to_row, to_col)
        color = self._side_of(piece)
        if target is not None and self._side_of(target) == color:
            return False
        if not self._rule_allows(piece, from_row, from_col, to_row, to_col):
            return False
        self.board.grid[to_row][to_col] = piece
        self.board.grid[from_row][from_col] = None
        try:
            illegal = self._in_check(color)
        finally:
            self.board.grid[from_row][from_col] = piece
            self.board.grid[to_row][to_col] = target
        return not illegal

    def _pseudo_moves(self, color):
        moves = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.get_piece(r, c)
                if piece is None or self._side_of(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        target = self.board.get_piece(tr, tc)
                        if target is not None and self._side_of(target) == color:
                            continue
                        if self._rule_allows(piece, r, c, tr, tc):
                            moves.append((r, c, tr, tc))
        return moves

    def _legal_moves(self, color):
        return [m for m in self._pseudo_moves(color) if self._is_valid_move(*m)]

    def _has_legal_moves(self, color):
        return any(self._is_valid_move(*m) for m in self._pseudo_moves(color))

    # ---------------------------------------------- raw moves for search
    def _do_raw(self, move):
        fr, fc, tr, tc = move
        captured = self.board.get_piece(tr, tc)
        self.board.grid[tr][tc] = self.board.get_piece(fr, fc)
        self.board.grid[fr][fc] = None
        return captured

    def _undo_raw(self, move, captured):
        fr, fc, tr, tc = move
        self.board.grid[fr][fc] = self.board.get_piece(tr, tc)
        self.board.grid[tr][tc] = captured

    # ---------------------------------------------------- evaluation & tips
    def _evaluate(self, perspective):
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.get_piece(r, c)
                if piece is None:
                    continue
                value = PIECE_VALUES[piece.upper()]
                if piece.upper() == "P":
                    if (piece.isupper() and r <= 4) or (piece.islower() and r >= 5):
                        value += SOLDIER_RIVER_BONUS
                score += value if piece.isupper() else -value
        return score if perspective == "red" else -score

    def _minimax(self, depth, color, root):
        """Minimax search on pseudo-legal moves (used only for tips)."""
        if depth == 0:
            return self._evaluate(root)
        moves = self._pseudo_moves(color)
        if not moves:
            return -INF if color == root else INF
        best = None
        for move in moves:
            captured = self._do_raw(move)
            score = self._minimax(depth - 1, self._other(color), root)
            self._undo_raw(move, captured)
            if best is None:
                best = score
            elif color == root:
                best = max(best, score)
            else:
                best = min(best, score)
        return best

    def get_tip(self):
        """Tip based on depth-2 minimax; only offered once at least 10 moves were played."""
        if len(self.history) < 10:
            return "对局需至少进行10步后才提供走法提示。"
        color = self._color_of_side(self.current_side)
        legal = self._legal_moves(color)
        if not legal:
            return "当前无合法走法。"
        best_move, best_score = None, None
        for move in legal:
            captured = self._do_raw(move)
            score = self._minimax(1, self._other(color), color)
            self._undo_raw(move, captured)
            if best_score is None or score > best_score:
                best_move, best_score = move, score
        fr, fc, tr, tc = best_move
        return f"推荐走法：{self._format_token(fr, fc, tr, tc)}（极小极大评估分 {best_score}）"

    def handle_extra_command(self, lowered):
        if lowered in ("tip", "提示"):
            self._out(self.get_tip())
            return True
        return False

    # ------------------------------------------------------------- moves
    def process_input(self, text):
        m = MOVE_PATTERN.fullmatch(text)
        if not m:
            self._out("输入格式错误，请使用如 b2e2 的走法（起点列行 终点列行）。")
            return False
        fc = ord(m.group(1).lower()) - ord("a")
        fr = int(m.group(2))
        tc = ord(m.group(3).lower()) - ord("a")
        tr = int(m.group(4))
        color = self._color_of_side(self.current_side)
        piece = self.board.get_piece(fr, fc)
        if piece is None or self._side_of(piece) != color:
            self._out("该位置没有己方棋子。")
            return False
        if not self._is_valid_move(fr, fc, tr, tc):
            self._out("走法不符合规则，或会使己方将帅陷入被攻击状态。")
            return False
        mover = self.current_side
        captured = self.board.get_piece(tr, tc)
        self.board.grid[tr][tc] = piece
        self.board.grid[fr][fc] = None
        token = self._format_token(fr, fc, tr, tc)
        self._commit_move(token, (fr, fc, tr, tc, piece, captured))

        if captured is not None and captured.upper() == "K":
            self._finish(mover, "吃掉对方将帅")
            return True
        next_color = self._color_of_side(self.current_side)
        if self._in_check(next_color):
            self._out("将军！")
        if not self._has_legal_moves(next_color):
            self._finish(mover, "困毙：对方无棋可走")
            return True
        if len(self.history) >= MAX_PLIES:
            self._finish(None, "和棋：达到最大步数")
        return True

    def _apply_token(self, token):
        fr, fc, tr, tc = self._parse_token(token)
        piece = self.board.get_piece(fr, fc)
        captured = self.board.get_piece(tr, tc)
        self.board.grid[tr][tc] = piece
        self.board.grid[fr][fc] = None
        return fr, fc, tr, tc, piece, captured

    def _revert_move(self, info):
        fr, fc, tr, tc, moved, captured = info
        self.board.grid[fr][fc] = moved
        self.board.grid[tr][tc] = captured

    # ------------------------------------------------------------- render
    def render_board(self):
        cells = []
        for r in range(ROWS):
            row_cells = []
            for c in range(COLS):
                piece = self.board.get_piece(r, c)
                if piece is None:
                    text = "+"
                elif piece.isupper():
                    text = RED_NAMES[piece]
                else:
                    text = BLACK_NAMES[piece]
                row_cells.append(pad_text(text))
            cells.append(row_cells)
        row_labels = [str(r) for r in range(ROWS)]
        col_labels = [chr(ord("a") + c) for c in range(COLS)]
        river = "      楚 河        汉 界"
        return render_grid(cells, row_labels, col_labels,
                           GAP_BY_STYLE.get(self._style(), 1), {4: river})
