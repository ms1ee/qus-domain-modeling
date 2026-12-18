"""Chinese Chess (Xiangqi) battle module: 16 piece rule engine and minimax tips."""

import re

from game.base import BattleGame

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
FILES = "ABCDEFGHI"
SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "   "}
PIECE_VALUES = {"K": 10000, "R": 900, "C": 450, "H": 400, "E": 200, "A": 200, "P": 100}
PIECE_NAMES = {
    "K": "帅/将 (King)", "A": "仕/士 (Advisor)", "E": "相/象 (Elephant)",
    "H": "马 (Horse)", "R": "车 (Chariot)", "C": "炮 (Cannon)", "P": "兵/卒 (Soldier)",
}
INITIAL_LAYOUT = [
    "rheakaehr",   # row 0: Black back rank
    ".........",
    ".c.....c.",
    "p.p.p.p.p",
    ".........",   # river (rows 4 and 5)
    ".........",
    "P.P.P.P.P",
    ".C.....C.",
    ".........",
    "RHEAKAEHR",   # row 9: Red back rank
]
BIG = 10 ** 6


def piece_color(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, color):
    if col < 3 or col > 5:
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def crossed_river(row, color):
    return row <= 4 if color == RED else row >= 5


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black back rank, row 9 = Red back rank.
    Piece codes: uppercase = Red, lowercase = Black. None = empty."""

    def __init__(self, initial=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if initial:
            for r, line in enumerate(INITIAL_LAYOUT):
                for c, ch in enumerate(line):
                    if ch != ".":
                        self.grid[r][c] = ch

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece if piece else None

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, "  ")
        lines = ["   " + sep.join(FILES)]
        for r in range(ROWS):
            cells = sep.join(self.grid[r][c] or "." for c in range(COLS))
            lines.append(f"{9 - r:>2} {cells}")
            if r == 4:
                lines.append("   ~~~~~~~ 楚 河 ~~~~~~~ 汉 界 ~~~~~~~")
        return "\n".join(lines)


class XiangqiGame(BattleGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"

    def create_board(self):
        return XiangqiBoard(initial=True)

    def color_for_turn(self, turn):
        return RED if turn == 0 else BLACK

    def side_label(self, turn):
        return "红方" if turn == 0 else "黑方"

    def format_error_message(self):
        return "走法格式错误，请输入起点+终点，如 B2E2（列 A-I，行 0-9）。"

    def help_text(self):
        pieces = "，".join(PIECE_NAMES.values())
        return ("指令: 输入走法(如 B2E2) | undo/悔棋(仅撤销上一步) | forfeit/认输 | "
                "tip/提示 | save/保存退出 | help/帮助\n棋子: " + pieces)

    # ------------------------------------------------------------ parsing
    def parse_input(self, text):
        if not isinstance(text, str):
            return None
        match = re.fullmatch(r"\s*([A-Ia-i])(\d)[\s,\-]*([A-Ia-i])(\d)\s*", text)
        if not match:
            return None
        fc = ord(match.group(1).upper()) - ord("A")
        frank = int(match.group(2))
        tc = ord(match.group(3).upper()) - ord("A")
        trank = int(match.group(4))
        return (9 - frank, fc, 9 - trank, tc)

    def move_token(self, move):
        fr, fc, tr, tc = move
        return f"{FILES[fc]}{9 - fr}{FILES[tc]}{9 - tr}"

    # ------------------------------------------------------------ rule engine
    @staticmethod
    def _opposite(color):
        return BLACK if color == RED else RED

    def _pieces(self, color=None):
        result = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is not None and (color is None or piece_color(piece) == color):
                    result.append((r, c, piece))
        return result

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        if fr == tr:
            step = 1 if tc > fc else -1
            return sum(1 for c in range(fc + step, tc, step) if grid[fr][c] is not None)
        if fc == tc:
            step = 1 if tr > fr else -1
            return sum(1 for r in range(fr + step, tr, step) if grid[r][fc] is not None)
        return -1

    def _pattern_ok(self, fr, fc, tr, tc):
        """Movement rule for the piece at (fr, fc) reaching (tr, tc); ignores self-check."""
        if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
            return False
        if fr == tr and fc == tc:
            return False
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        color = piece_color(piece)
        kind = piece.upper()
        target = grid[tr][tc]
        if target is not None and piece_color(target) == color:
            return False
        dr = tr - fr
        dc = tc - fc
        adr = abs(dr)
        adc = abs(dc)

        if kind == "K":
            return in_palace(tr, tc, color) and adr + adc == 1
        if kind == "A":
            return in_palace(tr, tc, color) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if (color == RED and tr < 5) or (color == BLACK and tr > 4):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if (adr, adc) == (2, 1):
                return grid[fr + dr // 2][fc] is None
            if (adr, adc) == (1, 2):
                return grid[fr][fc + dc // 2] is None
            return False
        if kind == "R":
            if dr != 0 and dc != 0:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(fr, fc, tr, tc)
            return between == 0 if target is None else between == 1
        if kind == "P":
            forward = -1 if color == RED else 1
            if dr == forward and dc == 0:
                return True
            return dr == 0 and adc == 1 and crossed_river(fr, color)
        return False

    def _find_king(self, color):
        code = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.board.grid[r][c] == code:
                    return (r, c)
        return None

    def _kings_face(self):
        red_king = self._find_king(RED)
        black_king = self._find_king(BLACK)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        return self._count_between(black_king[0], black_king[1],
                                   red_king[0], red_king[1]) == 0

    def _in_check(self, color):
        king = self._find_king(color)
        if king is None or self._kings_face():
            return True
        kr, kc = king
        return any(self._pattern_ok(r, c, kr, kc) for r, c, _ in self._pieces(self._opposite(color)))

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality of moving the piece at from to to, including not leaving own king in check."""
        if not self._pattern_ok(from_row, from_col, to_row, to_col):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        captured = grid[to_row][to_col]
        color = piece_color(piece)
        self.board.place_piece(to_row, to_col, piece)
        self.board.place_piece(from_row, from_col, None)
        try:
            safe = not self._in_check(color)
        finally:
            self.board.place_piece(from_row, from_col, piece)
            self.board.place_piece(to_row, to_col, captured)
        return safe

    def _pseudo_moves(self, color):
        moves = []
        for r, c, _ in self._pieces(color):
            for tr in range(ROWS):
                for tc in range(COLS):
                    if self._pattern_ok(r, c, tr, tc):
                        moves.append((r, c, tr, tc))
        return moves

    def is_legal(self, move):
        fr, fc, tr, tc = move
        piece = self.board.grid[fr][fc]
        if piece is None or piece_color(piece) != self.color_for_turn(self.turn):
            return False
        return self._is_valid_move(fr, fc, tr, tc)

    def apply_move(self, move):
        fr, fc, tr, tc = move
        piece = self.board.grid[fr][fc]
        captured = self.board.grid[tr][tc]
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        return captured

    def revert_move(self, move, info):
        fr, fc, tr, tc = move
        piece = self.board.grid[tr][tc]
        self.board.place_piece(fr, fc, piece)
        self.board.place_piece(tr, tc, info)

    def player_has_moves(self, turn):
        color = self.color_for_turn(turn)
        return any(self._is_valid_move(*m) for m in self._pseudo_moves(color))

    def warnings(self, move):
        if self._in_check(self.color_for_turn(self.turn)):
            return ["⚠ 将军！"]
        return []

    # ------------------------------------------------------------ minimax tips
    def _evaluate(self, root):
        score = 0
        for r, c, piece in self._pieces():
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P" and crossed_river(r, piece_color(piece)):
                value += 30
            score += value if piece_color(piece) == root else -value
        return score

    def _minimax(self, depth, color, root):
        if depth == 0:
            return self._evaluate(root)
        moves = [m for m in self._pseudo_moves(color) if self._is_valid_move(*m)]
        if not moves:
            return -BIG if color == root else BIG
        maximizing = color == root
        best = None
        for move in moves:
            captured = self.apply_move(move)
            value = self._minimax(depth - 1, self._opposite(color), root)
            self.revert_move(move, captured)
            if best is None or (maximizing and value > best) or (not maximizing and value < best):
                best = value
        return best

    def tip(self):
        """Suggest the best move using a two-ply minimax search with material evaluation."""
        color = self.color_for_turn(self.turn)
        moves = [m for m in self._pseudo_moves(color) if self._is_valid_move(*m)]
        if not moves:
            return None
        best_move = None
        best_value = None
        for move in moves:
            captured = self.apply_move(move)
            value = self._minimax(1, self._opposite(color), color)
            self.revert_move(move, captured)
            if best_value is None or value > best_value:
                best_value = value
                best_move = move
        return f"提示：建议走 {self.move_token(best_move)}（两步搜索评估 {best_value:+d}）"
