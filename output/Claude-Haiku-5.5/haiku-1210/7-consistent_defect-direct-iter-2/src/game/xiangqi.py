"""Chinese chess (xiangqi) battle module: move rule engine, special rules and minimax tips."""

import math
import re

from game.base import BaseGame, FORFEIT_COMMANDS, HELP_COMMANDS, PAUSE_COMMANDS

ROWS, COLS = 10, 9
RED, BLACK = "red", "black"
FILE_LETTERS = "abcdefghi"
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 50, "P": 10}
RED_GLYPHS = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_GLYPHS = {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"}
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
MOVE_PATTERN = re.compile(r"^\s*([a-iA-I])\s*(\d)\s*[-\s]*\s*([a-iA-I])\s*(\d)\s*$")
TIP_COMMANDS = ("tip", "t", "提示")
HELP_TEXT = (
    "走法格式: 起点+终点，例如 b2e2 或 b2 e2 (列a-i 行0-9，行0为黑方底线)\n"
    "指令: tip/提示(残局阶段) | forfeit/认输 | pause/暂停 保存退出 | help/帮助"
)


def color_of(piece):
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def square_label(row, col):
    return f"{FILE_LETTERS[col]}{row}"


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank.
    Uppercase = Red, lowercase = Black. None = empty."""

    def __init__(self, empty=False):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if not empty:
            self.setup_initial()

    def setup_initial(self):
        back = "RHEAKAEHR"
        for col, piece in enumerate(back):
            self.grid[9][col] = piece
            self.grid[0][col] = piece.lower()
        for col in (1, 7):
            self.grid[7][col] = "C"
            self.grid[2][col] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    @staticmethod
    def in_bounds(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get(self, row, col):
        return self.grid[row][col] if self.in_bounds(row, col) else None

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError(f"position out of range: {row}, {col}")
        self.grid[row][col] = piece

    def pieces(self, color):
        result = []
        for r in range(ROWS):
            for c in range(COLS):
                p = self.grid[r][c]
                if p is not None and color_of(p) == color:
                    result.append((r, c, p))
        return result

    def find_king(self, color):
        target = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return r, c
        return None

    @staticmethod
    def _glyph(piece):
        names = RED_GLYPHS if piece.isupper() else BLACK_GLYPHS
        return names[piece.upper()]

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        lines = ["    " + sep.join(FILE_LETTERS)]
        for r in range(ROWS):
            cells = [self._glyph(p) if p else "+" for p in self.grid[r]]
            lines.append(f"{r:>2}  " + sep.join(cells))
            if r == 4:
                lines.append("    楚 河" + " " * 8 + "汉 界")
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    ENDGAME_PIECE_LIMIT = 10   # tips are only offered in the endgame
    MINIMAX_DEPTH = 2
    MATE_SCORE = 100000

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ------------------------------------------------------------ helpers
    def turn_color(self):
        return RED if len(self.moves) % 2 == 0 else BLACK

    def _in_palace(self, row, col, red):
        if not (3 <= col <= 5):
            return False
        return 7 <= row <= 9 if red else 0 <= row <= 2

    def _count_between(self, fr, fc, tr, tc):
        count = 0
        if fr == tr:
            lo, hi = sorted((fc, tc))
            for c in range(lo + 1, hi):
                if self.board.get(fr, c) is not None:
                    count += 1
        elif fc == tc:
            lo, hi = sorted((fr, tr))
            for r in range(lo + 1, hi):
                if self.board.get(r, fc) is not None:
                    count += 1
        return count

    def _pattern_ok(self, fr, fc, tr, tc):
        """Movement pattern check only (no check-safety test)."""
        piece = self.board.get(fr, fc)
        if piece is None or not self.board.in_bounds(tr, tc) or (fr, fc) == (tr, tc):
            return False
        target = self.board.get(tr, tc)
        if target is not None and color_of(target) == color_of(piece):
            return False
        red = piece.isupper()
        kind = piece.upper()
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        if kind == "K":
            return self._in_palace(tr, tc, red) and adr + adc == 1
        if kind == "A":
            return self._in_palace(tr, tc, red) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if red and tr < 5:
                return False
            if not red and tr > 4:
                return False
            return self.board.get(fr + dr // 2, fc + dc // 2) is None
        if kind == "H":
            if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
                return False
            leg = (fr + dr // 2, fc) if adr == 2 else (fr, fc + dc // 2)
            return self.board.get(*leg) is None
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
            crossed = fr <= 4 if red else fr >= 5
            if dr == forward and dc == 0:
                return True
            return crossed and dr == 0 and adc == 1
        return False

    def _is_attacked(self, row, col, by_color):
        for r, c, _ in self.board.pieces(by_color):
            if self._pattern_ok(r, c, row, col):
                return True
        return False

    def _kings_face(self):
        rk = self.board.find_king(RED)
        bk = self.board.find_king(BLACK)
        if rk is None or bk is None or rk[1] != bk[1]:
            return False
        return self._count_between(rk[0], rk[1], bk[0], bk[1]) == 0

    def _in_check(self, color):
        king = self.board.find_king(color)
        if king is None:
            return False
        if self._is_attacked(king[0], king[1], opposite(color)):
            return True
        return self._kings_face()

    def _make(self, move):
        fr, fc, tr, tc = move
        piece = self.board.get(fr, fc)
        captured = self.board.get(tr, tc)
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        return piece, captured

    def _unmake(self, move, piece, captured):
        fr, fc, tr, tc = move
        self.board.place_piece(fr, fc, piece)
        self.board.place_piece(tr, tc, captured)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality: movement pattern plus not leaving own king in check or facing."""
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return False
        piece = self.board.get(from_row, from_col)
        if piece is None or not self._pattern_ok(from_row, from_col, to_row, to_col):
            return False
        move = (from_row, from_col, to_row, to_col)
        color = color_of(piece)
        p, captured = self._make(move)
        try:
            return not self._in_check(color)
        finally:
            self._unmake(move, p, captured)

    def legal_moves(self, color):
        moves = []
        for r, c, _ in self.board.pieces(color):
            for tr in range(ROWS):
                for tc in range(COLS):
                    if self._is_valid_move(r, c, tr, tc):
                        moves.append((r, c, tr, tc))
        return moves

    def _piece_count(self):
        return sum(1 for r in range(ROWS) for c in range(COLS) if self.board.grid[r][c])

    # ------------------------------------------------------- evaluation
    def evaluate(self):
        """Material and river-crossing evaluation from Red's perspective."""
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                p = self.board.grid[r][c]
                if p is None:
                    continue
                value = PIECE_VALUES[p.upper()]
                if p.upper() == "P" and ((p.isupper() and r <= 4) or (p.islower() and r >= 5)):
                    value += 15
                score += value if p.isupper() else -value
        return score

    def _minimax(self, depth, alpha, beta, color):
        if depth == 0:
            return self.evaluate()
        moves = self.legal_moves(color)
        if not moves:
            return -(self.MATE_SCORE + depth) if color == RED else (self.MATE_SCORE + depth)
        enemy = opposite(color)
        if color == RED:
            best = -math.inf
            for m in moves:
                piece, cap = self._make(m)
                score = self._minimax(depth - 1, alpha, beta, enemy)
                self._unmake(m, piece, cap)
                best = max(best, score)
                alpha = max(alpha, best)
                if alpha >= beta:
                    break
            return best
        best = math.inf
        for m in moves:
            piece, cap = self._make(m)
            score = self._minimax(depth - 1, alpha, beta, enemy)
            self._unmake(m, piece, cap)
            best = min(best, score)
            beta = min(beta, best)
            if alpha >= beta:
                break
        return best

    def best_move(self, color, depth=None):
        depth = self.MINIMAX_DEPTH if depth is None else depth
        moves = self.legal_moves(color)
        if not moves:
            return None
        enemy = opposite(color)
        best, best_score = None, (-math.inf if color == RED else math.inf)
        for m in moves:
            piece, cap = self._make(m)
            score = self._minimax(depth - 1, -math.inf, math.inf, enemy)
            self._unmake(m, piece, cap)
            if (color == RED and score > best_score) or (color == BLACK and score < best_score):
                best, best_score = m, score
        return best

    def tip(self):
        if self._piece_count() > self.ENDGAME_PIECE_LIMIT:
            return "提示功能仅在残局阶段开放（棋盘剩余棋子不超过10枚）。"
        move = self.best_move(self.turn_color())
        if move is None:
            return "当前没有可行走法。"
        fr, fc, tr, tc = move
        return f"提示：建议走 {square_label(fr, fc)} -> {square_label(tr, tc)}"

    # ------------------------------------------------------------ actions
    @staticmethod
    def parse_move(text):
        if not isinstance(text, str):
            return None
        m = MOVE_PATTERN.match(text)
        if not m:
            return None
        fc = FILE_LETTERS.index(m.group(1).lower())
        fr = int(m.group(2))
        tc = FILE_LETTERS.index(m.group(3).lower())
        tr = int(m.group(4))
        return fr, fc, tr, tc

    def make_move(self, fr, fc, tr, tc):
        """Applies a move for the side to move. Returns (ok, message)."""
        if self.finished:
            return False, "对战已结束。"
        piece = self.board.get(fr, fc)
        if piece is None:
            return False, "起点没有棋子。"
        mover_color = color_of(piece)
        if mover_color != self.turn_color():
            return False, "这不是该轮到的一方的棋子。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "走法不合规。"
        self.ensure_record()
        mover = self.current_player()
        enemy = opposite(mover_color)
        self._make((fr, fc, tr, tc))
        self._record_move(f"{fr},{fc},{tr},{tc}")
        text = f"{mover.name} 走子 {square_label(fr, fc)}->{square_label(tr, tc)}"
        self._log(text)
        if not self.legal_moves(enemy):
            self.finish(mover)
            if self._in_check(enemy):
                return True, text + "\n将死！" + f" {mover.name} 获胜。"
            return True, text + "\n对方无子可动（困毙），" + f"{mover.name} 获胜。"
        if self._in_check(enemy):
            text += "\n对方被将军！"
        return True, text

    def forfeit(self, player):
        if self.finished:
            return False
        self._log(f"{player.name} 认输")
        self.finish(self.opponent_of(player))
        return True

    def replay(self, tokens):
        for token in tokens:
            fr, fc, tr, tc = (int(x) for x in token.split(","))
            self._make((fr, fc, tr, tc))
            self.moves.append(token)

    # ------------------------------------------------------------ interaction
    def _status_text(self):
        side = "红方" if self.turn_color() == RED else "黑方"
        mover = self.current_player()
        return f"第 {len(self.moves) + 1} 手 | 轮到 {mover.name} ({side}) | 已走 {len(self.moves)} 手"

    def handle_input(self, raw):
        cmd = raw.strip().lower()
        if not cmd:
            return True
        if cmd in PAUSE_COMMANDS:
            return False
        if cmd in FORFEIT_COMMANDS:
            self.forfeit(self.current_player())
            return True
        if cmd in TIP_COMMANDS:
            print(self.tip())
            return True
        if cmd in HELP_COMMANDS:
            print(HELP_TEXT)
            return True
        move = self.parse_move(raw)
        if move is None:
            print("走法格式错误，示例: b2e2 或 b2 e2")
            return True
        _, msg = self.make_move(*move)
        print(msg)
        return True

    def run(self):
        """Interactive loop. Returns True if finished, False if paused."""
        self.ensure_record()
        print("对战开始！" + HELP_TEXT)
        try:
            while not self.finished:
                print(self.board.render(self.board_style))
                print(self._status_text())
                raw = input("> ")
                if not self.handle_input(raw):
                    self.suspend()
                    return False
        except (EOFError, KeyboardInterrupt):
            print()
            self.suspend()
            return False
        self._announce_result()
        return True
