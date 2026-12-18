"""Chinese chess (xiangqi) board, movement rule engine and battle flow."""

import re

from game.base_battle import BaseBattle

ROWS = 10
COLUMNS = 9
RED = "red"
BLACK = "black"
COLUMN_LABELS = "abcdefghi"
RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒"}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
SOLDIER_CROSSED_BONUS = 15
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
MOVE_PATTERN = re.compile(r"^\s*([a-iA-I])\s*([0-9])\s*-?\s*([a-iA-I])\s*([0-9])\s*$")


def piece_color(piece):
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def in_palace(row, col, color):
    if not (3 <= col <= 5):
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def crossed_river(row, color):
    if color == RED:
        return row <= 4
    return row >= 5


def piece_symbol(piece):
    if piece is None:
        return "+"
    if piece.isupper():
        return RED_NAMES.get(piece, piece)
    return BLACK_NAMES.get(piece, piece)


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank."""

    def __init__(self):
        self.grid = [[None] * COLUMNS for _ in range(ROWS)]

    def setup_initial(self):
        self.grid = [[None] * COLUMNS for _ in range(ROWS)]
        back = "rheakaehr"
        for c, piece in enumerate(back):
            self.grid[0][c] = piece
            self.grid[9][c] = piece.upper()
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for c in (0, 2, 4, 6, 8):
            self.grid[3][c] = "p"
            self.grid[6][c] = "P"

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece if piece else None

    def get_piece(self, row, col):
        return self.grid[row][col]

    def find_king(self, color):
        symbol = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLUMNS):
                if self.grid[r][c] == symbol:
                    return r, c
        return None

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COLUMN_LABELS)]
        for r in range(ROWS):
            cells = [piece_symbol(p) for p in self.grid[r]]
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("   " + "-" * 8 + " 楚 河          汉 界 " + "-" * 8)
        return lines


class XiangqiGame(BaseBattle):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    ENDGAME_PIECE_LIMIT = 12

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.board.setup_initial()

    @property
    def current_color(self):
        return RED if self.current_index == 0 else BLACK

    # ------------------------------------------------------------------
    # Geometry helpers
    # ------------------------------------------------------------------
    def _count_between(self, fr, fc, tr, tc):
        g = self.board.grid
        count = 0
        if fr == tr and fc != tc:
            step = 1 if tc > fc else -1
            for c in range(fc + step, tc, step):
                if g[fr][c] is not None:
                    count += 1
        elif fc == tc and fr != tr:
            step = 1 if tr > fr else -1
            for r in range(fr + step, tr, step):
                if g[r][fc] is not None:
                    count += 1
        return count

    def _geometry_ok(self, piece, fr, fc, tr, tc):
        """Movement rule for one piece, ignoring whether the own king is left in check."""
        g = self.board.grid
        kind = piece.upper()
        color = piece_color(piece)
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)

        if kind == "K":
            target = g[tr][tc]
            if target is not None and target.upper() == "K" and fc == tc:
                return self._count_between(fr, fc, tr, tc) == 0
            return in_palace(tr, tc, color) and adr + adc == 1
        if kind == "A":
            return in_palace(tr, tc, color) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if color == RED and tr < 5:
                return False
            if color == BLACK and tr > 4:
                return False
            return g[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
                return False
            if adr == 2:
                leg_r, leg_c = fr + dr // 2, fc
            else:
                leg_r, leg_c = fr, fc + dc // 2
            return g[leg_r][leg_c] is None
        if kind == "R":
            if dr != 0 and dc != 0:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(fr, fc, tr, tc)
            if g[tr][tc] is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if color == RED else 1
            if dr == forward and dc == 0:
                return True
            if dr == 0 and adc == 1 and crossed_river(fr, color):
                return True
            return False
        return False

    def _in_check(self, color):
        king = self.board.find_king(color)
        if king is None:
            return True
        kr, kc = king
        g = self.board.grid
        enemy = opposite(color)
        for r in range(ROWS):
            for c in range(COLUMNS):
                p = g[r][c]
                if p is not None and piece_color(p) == enemy:
                    if self._geometry_ok(p, r, c, kr, kc):
                        return True
        return False

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not all(0 <= v < ROWS for v in (from_row, to_row)):
            return False
        if not all(0 <= v < COLUMNS for v in (from_col, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        g = self.board.grid
        piece = g[from_row][from_col]
        if piece is None:
            return False
        color = piece_color(piece)
        target = g[to_row][to_col]
        if target is not None and piece_color(target) == color:
            return False
        if not self._geometry_ok(piece, from_row, from_col, to_row, to_col):
            return False
        # Simulate the move and reject it if the own king is attacked (includes flying generals).
        g[to_row][to_col] = piece
        g[from_row][from_col] = None
        try:
            safe = not self._in_check(color)
        finally:
            g[from_row][from_col] = piece
            g[to_row][to_col] = target
        return safe

    # ------------------------------------------------------------------
    # Move generation
    # ------------------------------------------------------------------
    def _pseudo_moves(self, color):
        g = self.board.grid
        moves = []
        for fr in range(ROWS):
            for fc in range(COLUMNS):
                piece = g[fr][fc]
                if piece is None or piece_color(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLUMNS):
                        if (tr, tc) == (fr, fc):
                            continue
                        target = g[tr][tc]
                        if target is not None and piece_color(target) == color:
                            continue
                        if self._geometry_ok(piece, fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def _legal_moves(self, color):
        return [m for m in self._pseudo_moves(color) if self._is_valid_move(*m)]

    def has_legal_move(self, color):
        return any(self._is_valid_move(*m) for m in self._pseudo_moves(color))

    def _make(self, fr, fc, tr, tc):
        g = self.board.grid
        captured = g[tr][tc]
        g[tr][tc] = g[fr][fc]
        g[fr][fc] = None
        return fr, fc, tr, tc, captured

    # ------------------------------------------------------------------
    # Situation evaluation and minimax tips
    # ------------------------------------------------------------------
    def _evaluate(self, root_color):
        score = 0
        g = self.board.grid
        for r in range(ROWS):
            for c in range(COLUMNS):
                p = g[r][c]
                if p is None:
                    continue
                color = piece_color(p)
                kind = p.upper()
                value = PIECE_VALUES[kind]
                if kind == "P" and crossed_river(r, color):
                    value += SOLDIER_CROSSED_BONUS
                score += value if color == root_color else -value
        return score

    def _minimax(self, depth, to_move, root_color):
        if depth == 0:
            return self._evaluate(root_color)
        moves = self._pseudo_moves(to_move)
        if not moves:
            return -100000 if to_move == root_color else 100000
        maximizing = to_move == root_color
        best = None
        for fr, fc, tr, tc in moves:
            undo = self._make(fr, fc, tr, tc)
            score = self._minimax(depth - 1, opposite(to_move), root_color)
            self._revert(undo)
            if best is None or (maximizing and score > best) or (not maximizing and score < best):
                best = score
        return best

    def suggest_move(self, depth=2):
        """Minimax suggestion for the side to move (tips only; not used for AI play)."""
        color = self.current_color
        best_move = None
        best_score = None
        for fr, fc, tr, tc in self._legal_moves(color):
            undo = self._make(fr, fc, tr, tc)
            score = self._minimax(depth - 1, opposite(color), color)
            self._revert(undo)
            if best_score is None or score > best_score:
                best_score = score
                best_move = (fr, fc, tr, tc)
        if best_move is None:
            return None
        fr, fc, tr, tc = best_move
        return f"{COLUMN_LABELS[fc]}{fr}{COLUMN_LABELS[tc]}{tr}"

    def _piece_count(self):
        return sum(1 for row in self.board.grid for p in row if p is not None)

    def handle_extra_command(self, text):
        if text.strip().lower() not in ("tip", "提示"):
            return None
        if self.finished:
            return "对局已结束"
        count = self._piece_count()
        if count > self.ENDGAME_PIECE_LIMIT:
            return (f"提示功能仅在残局阶段开放（当前棋子数 {count}，需不超过 "
                    f"{self.ENDGAME_PIECE_LIMIT}）")
        suggestion = self.suggest_move()
        if suggestion is None:
            return "当前没有可行走法"
        return f"建议走法（minimax 参考）: {suggestion}"

    # ------------------------------------------------------------------
    # BaseBattle hooks
    # ------------------------------------------------------------------
    @staticmethod
    def _parse_move(text):
        match = MOVE_PATTERN.match(text or "")
        if not match:
            return None
        fc = ord(match.group(1).lower()) - ord("a")
        fr = int(match.group(2))
        tc = ord(match.group(3).lower()) - ord("a")
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def _try_move(self, text):
        parsed = self._parse_move(text)
        if parsed is None:
            raise ValueError("走法格式错误，请输入起点列行+终点列行，例如 b7b0")
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(fr, fc) if 0 <= fr < ROWS and 0 <= fc < COLUMNS else None
        if piece is None:
            raise ValueError("起点没有棋子")
        if piece_color(piece) != self.current_color:
            raise ValueError("这不是你的棋子")
        if not self._is_valid_move(fr, fc, tr, tc):
            raise ValueError("该走法不符合象棋规则，或会导致己方将帅被照")
        captured = self.board.get_piece(tr, tc)
        undo = self._make(fr, fc, tr, tc)
        if captured:
            self.notice = f"吃掉{piece_symbol(captured)}。"
        if self._in_check(opposite(self.current_color)):
            self.notice = (self.notice + " 将军！").strip()
        coordinate = f"{COLUMN_LABELS[fc]}{fr}{COLUMN_LABELS[tc]}{tr}"
        return coordinate, undo

    def _revert(self, undo):
        fr, fc, tr, tc, captured = undo
        g = self.board.grid
        g[fr][fc] = g[tr][tc]
        g[tr][tc] = captured

    def _outcome(self, record):
        mover = record["player_index"]
        if not self.has_legal_move(opposite(RED if mover == 0 else BLACK)):
            return True, mover
        return False, None

    def render(self):
        style = self._style()
        header = (f"中国象棋  红方(先手): {self.player1.name}  黑方: {self.player2.name}  "
                  f"步数: {len(self.history)}")
        turn = f"当前行动: {'红方' if self.current_color == RED else '黑方'}"
        return "\n".join([header] + self.board.render(style) + [turn])
