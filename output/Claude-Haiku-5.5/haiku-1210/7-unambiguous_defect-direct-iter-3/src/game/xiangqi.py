"""Chinese chess (xiangqi) battle module."""

import math
import re

from game.base import BaseGame

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COL_LETTERS = "abcdefghi"
MATERIAL = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
WIN_SCORE = 100000
PIECE_SYMBOLS = {
    "K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵",
    "k": "將", "a": "士", "e": "象", "h": "馬", "r": "車", "c": "砲", "p": "卒",
    None: "+",
}
SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "   "}
_MOVE_RE = re.compile(r"\s*([a-iA-I])([0-9])\s*[-\s,]?\s*([a-iA-I])([0-9])\s*")


# ---------------------------------------------------------------------- #
# Rule helpers operating on a 10x9 grid (grid[row][col])
# ---------------------------------------------------------------------- #
def color_of(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def in_palace(color, row, col):
    if not (3 <= col <= 5):
        return False
    return (7 <= row <= 9) if color == RED else (0 <= row <= 2)


def on_own_side(color, row):
    return row >= 5 if color == RED else row <= 4


def count_between(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two aligned squares (-1 if not aligned)."""
    if fr == tr:
        lo, hi = sorted((fc, tc))
        return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
    if fc == tc:
        lo, hi = sorted((fr, tr))
        return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)
    return -1


def pseudo_move_ok(grid, fr, fc, tr, tc):
    """Movement rule check for one piece, ignoring whether own king is left in check."""
    if not (0 <= fr < ROWS and 0 <= fc < COLS and 0 <= tr < ROWS and 0 <= tc < COLS):
        return False
    if (fr, fc) == (tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    color = color_of(piece)
    if target is not None and color_of(target) == color:
        return False
    dr = tr - fr
    dc = tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()

    if kind == "K":
        return in_palace(color, tr, tc) and adr + adc == 1
    if kind == "A":
        return in_palace(color, tr, tc) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if not on_own_side(color, tr):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if adr == 2 and adc == 1:
            leg = (fr + dr // 2, fc)
        elif adr == 1 and adc == 2:
            leg = (fr, fc + dc // 2)
        else:
            return False
        return grid[leg[0]][leg[1]] is None
    if kind == "R":
        if fr != tr and fc != tc:
            return False
        return count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if fr != tr and fc != tc:
            return False
        between = count_between(grid, fr, fc, tr, tc)
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if color == RED else 1
        crossed = fr <= 4 if color == RED else fr >= 5
        if dr == forward and dc == 0:
            return True
        if crossed and dr == 0 and adc == 1:
            return True
        return False
    return False


def find_king(grid, color):
    target = "K" if color == RED else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return (r, c)
    return None


def kings_face(grid):
    """True when the two generals face each other on an open file."""
    red_king = find_king(grid, RED)
    black_king = find_king(grid, BLACK)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    return count_between(grid, red_king[0], red_king[1],
                         black_king[0], black_king[1]) == 0


def is_attacked(grid, row, col, by_color):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and color_of(piece) == by_color:
                if pseudo_move_ok(grid, r, c, row, col):
                    return True
    return False


def legal_move_ok(grid, fr, fc, tr, tc):
    if not pseudo_move_ok(grid, fr, fc, tr, tc):
        return False
    piece = grid[fr][fc]
    color = color_of(piece)
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = piece
    new_grid[fr][fc] = None
    king = find_king(new_grid, color)
    if king is None or kings_face(new_grid):
        return False
    opponent = BLACK if color == RED else RED
    return not is_attacked(new_grid, king[0], king[1], opponent)


def generate_legal_moves(grid, color):
    moves = []
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or color_of(piece) != color:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if legal_move_ok(grid, r, c, tr, tc):
                        moves.append((r, c, tr, tc))
    return moves


def apply_move(grid, move):
    fr, fc, tr, tc = move
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def evaluate(grid):
    """Static evaluation from Red's perspective (positive favours Red)."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            color = color_of(piece)
            kind = piece.upper()
            value = MATERIAL[kind]
            if kind == "P" and ((color == RED and r <= 4) or (color == BLACK and r >= 5)):
                value += 20
            score += value if color == RED else -value
    return score


def minimax(grid, depth, color, alpha, beta):
    """Minimax with alpha-beta pruning; returns evaluation from Red's perspective."""
    if depth <= 0:
        return evaluate(grid)
    moves = generate_legal_moves(grid, color)
    if not moves:
        # Side to move has no legal move: stalemate counts as a loss.
        return -WIN_SCORE if color == RED else WIN_SCORE
    if color == RED:
        value = -math.inf
        for move in moves:
            value = max(value, minimax(apply_move(grid, move), depth - 1, BLACK, alpha, beta))
            alpha = max(alpha, value)
            if alpha >= beta:
                break
        return value
    value = math.inf
    for move in moves:
        value = min(value, minimax(apply_move(grid, move), depth - 1, RED, alpha, beta))
        beta = min(beta, value)
        if alpha >= beta:
            break
    return value


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 is Black's back rank, row 9 is Red's."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        back = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for c, piece in enumerate(back):
            self.grid[9][c] = piece
            self.grid[0][c] = piece.lower()
        self.grid[7][1] = self.grid[7][7] = "C"
        self.grid[2][1] = self.grid[2][7] = "c"
        for c in (0, 2, 4, 6, 8):
            self.grid[6][c] = "P"
            self.grid[3][c] = "p"

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, SEPARATORS["standard"])
        lines = ["    " + sep.join(COL_LETTERS)]
        for r in range(ROWS):
            cells = sep.join(PIECE_SYMBOLS[self.grid[r][c]] for c in range(COLS))
            lines.append(f"{r:>3} {cells}")
            if r == 4:
                lines.append("    ======== 楚 河 ======== 漢 界 ========")
            elif style == "expanded" and r < ROWS - 1:
                lines.append("")
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ------------------------------------------------------------------ #
    # Parsing and validity
    # ------------------------------------------------------------------ #
    @staticmethod
    def _parse_move(text):
        """Parse 'b7 b4' / 'b7-b4' into (from_row, from_col, to_row, to_col)."""
        if not isinstance(text, str):
            return None
        match = _MOVE_RE.fullmatch(text)
        if not match:
            return None
        fc = COL_LETTERS.index(match.group(1).lower())
        fr = int(match.group(2))
        tc = COL_LETTERS.index(match.group(3).lower())
        tr = int(match.group(4))
        return (fr, fc, tr, tc)

    @staticmethod
    def _format_token(fr, fc, tr, tc):
        return f"{COL_LETTERS[fc]}{fr}-{COL_LETTERS[tc]}{tr}"

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return legal_move_ok(self.board.grid, from_row, from_col, to_row, to_col)

    def _current_color(self):
        return RED if self.current_index == 0 else BLACK

    def is_in_check(self, color):
        king = find_king(self.board.grid, color)
        if king is None:
            return False
        opponent = BLACK if color == RED else RED
        return is_attacked(self.board.grid, king[0], king[1], opponent)

    def _depth(self):
        try:
            depth = int(self.config.get("minimax_depth", 2))
        except (TypeError, ValueError):
            depth = 2
        return max(1, min(3, depth))

    # ------------------------------------------------------------------ #
    # Execution
    # ------------------------------------------------------------------ #
    def _execute(self, token):
        move = self._parse_move(token)
        if move is None:
            return False
        fr, fc, tr, tc = move
        piece = self.board.get_piece(fr, fc)
        if piece is None or color_of(piece) != self._current_color():
            return False
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        self._next_turn()
        return True

    # ------------------------------------------------------------------ #
    # Tips (minimax, limited to recent moves review)
    # ------------------------------------------------------------------ #
    def suggest_move(self):
        """Return ((from_row, from_col, to_row, to_col), score) using minimax, or None."""
        color = self._current_color()
        opponent = BLACK if color == RED else RED
        grid = self.board.grid
        moves = generate_legal_moves(grid, color)
        if not moves:
            return None
        depth = self._depth()
        best_move = None
        best_score = None
        for move in moves:
            score = minimax(apply_move(grid, move), depth - 1, opponent, -math.inf, math.inf)
            if best_move is None:
                best_move, best_score = move, score
            elif color == RED and score > best_score:
                best_move, best_score = move, score
            elif color == BLACK and score < best_score:
                best_move, best_score = move, score
        return best_move, best_score

    def review_recent_moves(self, limit=10):
        """Evaluation changes for the most recent moves (up to `limit`)."""
        grid = XiangqiBoard().grid
        scores = [evaluate(grid)]
        tokens = []
        for token in self.move_tokens:
            move = self._parse_move(token)
            if move is None:
                break
            grid = apply_move(grid, move)
            scores.append(evaluate(grid))
            tokens.append(token)
        lines = []
        for i in range(max(0, len(tokens) - limit), len(tokens)):
            side = "红" if i % 2 == 0 else "黑"
            delta = scores[i + 1] - scores[i]
            lines.append(f"第{i + 1}步 {side}方 {tokens[i]}  局面评分 {scores[i + 1]:+d}  变化 {delta:+d}")
        return lines

    def _show_tips(self, output_func):
        suggestion = self.suggest_move()
        if suggestion is None:
            output_func("当前没有合法走法。")
        else:
            move, score = suggestion
            token = self._format_token(*move)
            output_func(f"推荐走法：{token}（搜索评分 {score:+d}）")
        recent = self.review_recent_moves(limit=int(self.config.get("tip_recent_moves", 10) or 10))
        if recent:
            output_func("最近走法评估：")
            for line in recent:
                output_func("  " + line)

    # ------------------------------------------------------------------ #
    # Interactive loop
    # ------------------------------------------------------------------ #
    def run(self, input_func=input, output_func=print, game_id=None):
        """Run the battle loop. Returns 'finished' or 'suspended'."""
        self._begin(game_id)
        style = self.config.get_board_style()
        output_func("中国象棋对局开始！红方先行。走法示例：b7 b4（列a-i，行0-9）。")
        while not self.finished:
            output_func(self.board.render(style))
            color = self._current_color()
            side = "红方" if color == RED else "黑方"
            output_func(f"当前回合：{self.current_player.name}（{side}）已走 {len(self.move_tokens)} 步")
            if self.is_in_check(color):
                output_func("【将军】")
            text = input_func("请输入走法(如 b7 b4)，或 tip(提示) / forfeit(认输) / quit(退出): ").strip()
            cmd = text.lower()

            if cmd in ("quit", "exit", "q", "退出"):
                self.suspend()
                output_func("对局已暂存，可通过“继续对局”恢复。")
                return "suspended"
            if cmd in ("forfeit", "resign", "认输"):
                loser = self.current_player.name
                self._finish(self.current_index ^ 1, f"{loser}认输")
                output_func(f"{loser}认输，{self.winner.name}获胜。")
                break
            if cmd in ("tip", "提示"):
                self._show_tips(output_func)
                continue

            move = self._parse_move(text)
            if move is None:
                output_func("走法格式错误，请使用如 b7 b4 的格式。")
                continue
            fr, fc, tr, tc = move
            piece = self.board.get_piece(fr, fc)
            if piece is None:
                output_func("起点没有棋子。")
                continue
            if color_of(piece) != color:
                output_func("只能移动己方棋子。")
                continue
            if not self._is_valid_move(fr, fc, tr, tc):
                output_func("该走法不符合规则，或会导致己方被将军 / 将帅照面。")
                continue

            mover = self.current_index
            token = self._format_token(fr, fc, tr, tc)
            self._execute(token)
            self._record_move(token)
            self._log("move", token)

            opponent = BLACK if color == RED else RED
            if self.is_in_check(opponent):
                output_func("对方被将军！")
            if not generate_legal_moves(self.board.grid, self._current_color()):
                self._finish(mover, "对方无子可动（困毙）")
                output_func(f"对方无合法走法，{self.winner.name}获胜。")
                break

        return "finished" if self.finished else "suspended"
