"""Chinese Chess (Xiangqi) battle module with a full move-rule engine."""

import re

from game.base import BattleBase

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COLUMN_LABELS = "abcdefghi"
PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MATE_SCORE = 100000
SEARCH_DEPTH = 2
TIP_MIN_MOVES = 10
RIVER_LINE = "   ───────── 楚 河 ── 汉 界 ─────────"
_RED_GLYPHS = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
_BLACK_GLYPHS = {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"}
_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
_MOVE_RE = re.compile(r"^([a-iA-I])\s*(\d)\s*[-\s>]*\s*([a-iA-I])\s*(\d)$")


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def piece_color(piece):
    return RED if piece.isupper() else BLACK


def opponent(color):
    return BLACK if color == RED else RED


def piece_glyph(piece):
    if piece.isupper():
        return _RED_GLYPHS[piece.upper()]
    return _BLACK_GLYPHS[piece.upper()]


def in_palace(color, row, col):
    if not (3 <= col <= 5):
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def on_home_side(color, row):
    """True when the row lies on the color's own half of the board (before the river)."""
    if color == RED:
        return row >= 5
    return row <= 4


def _count_between(grid, fr, fc, tr, tc):
    """Count pieces strictly between two squares on the same row or column (-1 if not aligned)."""
    if fr == tr:
        step = 1 if tc > fc else -1
        cells = [(fr, c) for c in range(fc + step, tc, step)]
    elif fc == tc:
        step = 1 if tr > fr else -1
        cells = [(r, fc) for r in range(fr + step, tr, step)]
    else:
        return -1
    return sum(1 for r, c in cells if grid[r][c] is not None)


def pattern_allows(grid, fr, fc, tr, tc):
    """Check whether the piece at (fr, fc) may move to (tr, tc) under its movement pattern."""
    piece = grid[fr][fc]
    if piece is None or not in_bounds(tr, tc) or (fr, fc) == (tr, tc):
        return False
    color = piece_color(piece)
    kind = piece.upper()
    target = grid[tr][tc]
    if target is not None and piece_color(target) == color:
        return False
    d_r, d_c = tr - fr, tc - fc
    a_r, a_c = abs(d_r), abs(d_c)

    if kind == "K":
        return a_r + a_c == 1 and in_palace(color, tr, tc)
    if kind == "A":
        return a_r == 1 and a_c == 1 and in_palace(color, tr, tc)
    if kind == "E":
        if a_r != 2 or a_c != 2 or not on_home_side(color, tr):
            return False
        return grid[fr + d_r // 2][fc + d_c // 2] is None
    if kind == "H":
        if a_r == 2 and a_c == 1:
            leg = (fr + d_r // 2, fc)
        elif a_r == 1 and a_c == 2:
            leg = (fr, fc + d_c // 2)
        else:
            return False
        return grid[leg[0]][leg[1]] is None
    if kind == "R":
        if d_r and d_c:
            return False
        return _count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if d_r and d_c:
            return False
        between = _count_between(grid, fr, fc, tr, tc)
        return between == 0 if target is None else between == 1
    if kind == "P":
        if a_r + a_c != 1:
            return False
        forward = -1 if color == RED else 1
        if d_r == forward and d_c == 0:
            return True
        return d_r == 0 and not on_home_side(color, fr)
    return False


def find_king(grid, color):
    symbol = "K" if color == RED else "k"
    for row in range(ROWS):
        for col in range(COLS):
            if grid[row][col] == symbol:
                return (row, col)
    return None


def kings_face_each_other(grid):
    red = find_king(grid, RED)
    black = find_king(grid, BLACK)
    if red is None or black is None or red[1] != black[1]:
        return False
    return _count_between(grid, red[0], red[1], black[0], black[1]) == 0


def is_square_attacked(grid, row, col, by_color):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece_color(piece) == by_color:
                if pattern_allows(grid, r, c, row, col):
                    return True
    return False


def in_check(grid, color):
    king = find_king(grid, color)
    if king is None:
        return False
    if kings_face_each_other(grid):
        return True
    return is_square_attacked(grid, king[0], king[1], opponent(color))


def pseudo_legal_moves(grid, color):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece_color(piece) != color:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if pattern_allows(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def apply_move(grid, move):
    fr, fc, tr, tc = move
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def legal_moves(grid, color):
    return [move for move in pseudo_legal_moves(grid, color)
            if not in_check(apply_move(grid, move), color)]


def evaluate(grid):
    """Material evaluation from Red's point of view."""
    score = 0
    for row in grid:
        for piece in row:
            if piece is None:
                continue
            value = PIECE_VALUES[piece.upper()]
            score += value if piece.isupper() else -value
    return score


def minimax(grid, side, depth):
    if depth == 0:
        return evaluate(grid)
    moves = legal_moves(grid, side)
    if not moves:
        return -MATE_SCORE if side == RED else MATE_SCORE
    scores = [minimax(apply_move(grid, move), opponent(side), depth - 1) for move in moves]
    return max(scores) if side == RED else min(scores)


def best_move(grid, color, depth=SEARCH_DEPTH):
    moves = legal_moves(grid, color)
    if not moves:
        return None, None
    best, best_score = None, None
    for move in moves:
        score = minimax(apply_move(grid, move), opponent(color), depth - 1)
        if best_score is None or (color == RED and score > best_score) or \
                (color == BLACK and score < best_score):
            best, best_score = move, score
    return best, best_score


class XiangqiBoard:
    """10x9 board. grid[row][col] holds a piece code or None.

    Row 0 is Black's back rank, row 9 is Red's back rank.
    Uppercase codes are Red, lowercase are Black.
    """

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def clear(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def setup_initial(self):
        self.clear()
        back_rank = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for col, code in enumerate(back_rank):
            self.grid[9][col] = code
            self.grid[0][col] = code.lower()
        for col in (1, 7):
            self.grid[7][col] = "C"
            self.grid[2][col] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    def get(self, row, col):
        if not in_bounds(row, col):
            return None
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not in_bounds(row, col):
            raise ValueError("坐标超出棋盘范围")
        if piece is not None and piece.upper() not in PIECE_VALUES:
            raise ValueError("未知棋子代码")
        self.grid[row][col] = piece

    def render(self, style="standard"):
        separator = _SEPARATORS.get(style, " ")
        lines = ["   " + separator.join(f"{label} " for label in COLUMN_LABELS)]
        for row in range(ROWS):
            if row == 5:
                lines.append(RIVER_LINE)
            cells = []
            for col in range(COLS):
                piece = self.grid[row][col]
                cells.append("＋" if piece is None else piece_glyph(piece))
            lines.append(f"{row:>2} " + separator.join(cells))
        return "\n".join(lines)


class XiangqiGame(BattleBase):
    GAME_TYPE = "xiangqi"
    HELP_TEXT = ("指令说明：b2-b4 走子（列a-i，行0-9） | U 撤销上一步 | "
                 f"T 提示（至少走满{TIP_MIN_MOVES}步） | F 认输 | Q 暂存退出 | ? 帮助")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    @staticmethod
    def color_for_index(index):
        return RED if index == 0 else BLACK

    @staticmethod
    def format_move(move):
        fr, fc, tr, tc = move
        return f"{COLUMN_LABELS[fc]}{fr}-{COLUMN_LABELS[tc]}{tr}"

    @staticmethod
    def _parse_move(text):
        if not isinstance(text, str):
            return None
        match = _MOVE_RE.match(text.strip())
        if not match:
            return None
        fc = COLUMN_LABELS.index(match.group(1).lower())
        fr = int(match.group(2))
        tc = COLUMN_LABELS.index(match.group(3).lower())
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        if not pattern_allows(grid, from_row, from_col, to_row, to_col):
            return False
        new_grid = apply_move(grid, (from_row, from_col, to_row, to_col))
        return not in_check(new_grid, piece_color(piece))

    def make_move(self, text):
        if self.finished:
            return False, "对局已结束"
        parsed = self._parse_move(text)
        if parsed is None:
            return False, "走法格式错误，请输入如 b2-b4 的走法（列a-i，行0-9）"
        fr, fc, tr, tc = parsed
        mover_index = self.current_index
        color = self.color_for_index(mover_index)
        piece = self.board.get(fr, fc)
        if piece is None:
            return False, "起点没有棋子"
        if piece_color(piece) != color:
            return False, "这不是你的棋子"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "该走法不符合此棋子的走法规则，或会导致己方被将军"

        self._ensure_started()
        captured = self.board.get(tr, tc)
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        position = self.format_move((fr, fc, tr, tc))
        self._push_history(position, mover_index, (fr, fc, tr, tc, piece, captured))
        self.current_index = 1 - mover_index

        mover_name = self.players[mover_index].name
        message = f"{mover_name} 走 {position}"
        if captured is not None:
            message += f"，吃掉对方的{piece_glyph(captured)}"
        other = opponent(color)
        if in_check(self.board.grid, other):
            message += "，将军！"
        if not legal_moves(self.board.grid, other):
            self.finish_battle(mover_index)
            message += f"，对方无棋可走，{mover_name} 获胜"
        return True, message

    def tip(self):
        if self.finished:
            return False, "对局已结束"
        if len(self.history) < TIP_MIN_MOVES:
            return False, f"提示功能需在至少走满 {TIP_MIN_MOVES} 步后使用"
        color = self.color_for_index(self.current_index)
        move, score = best_move(self.board.grid, color, SEARCH_DEPTH)
        if move is None:
            return False, "当前无可行走法"
        return True, (f"提示：建议走法 {self.format_move(move)}"
                      f"（搜索深度{SEARCH_DEPTH}，局面评分 {score}）")

    def handle_move_command(self, text):
        if (text or "").strip().upper() == "T":
            return self.tip()
        return self.make_move(text)

    def on_turn_start(self):
        color = self.color_for_index(self.current_index)
        if not legal_moves(self.board.grid, color):
            self.finish_battle(1 - self.current_index)

    def _apply_position(self, position, index):
        parsed = self._parse_move(position)
        if parsed is None:
            raise ValueError(f"无效的历史走法：{position}")
        fr, fc, tr, tc = parsed
        piece = self.board.get(fr, fc)
        captured = self.board.get(tr, tc)
        if piece is None:
            raise ValueError(f"历史走法与棋盘不一致：{position}")
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        return (fr, fc, tr, tc, piece, captured)

    def _undo_apply(self, entry):
        fr, fc, tr, tc, piece, captured = entry["undo"]
        self.board.place_piece(fr, fc, piece)
        self.board.place_piece(tr, tc, captured)

    def _reset_board(self):
        self.board = XiangqiBoard()

    def render(self):
        return self.board.render(self.display_style())

    def status_text(self):
        index = self.current_index
        side = "红方" if index == 0 else "黑方"
        text = f"当前行棋：{side} {self.current_player().name}  已走 {len(self.history)} 步"
        if in_check(self.board.grid, self.color_for_index(index)):
            text += "（被将军）"
        return text
