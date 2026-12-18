"""Chinese chess (xiangqi) battle module: rule engine, special rules and minimax tips."""

import re

from game.base import BattleBase

ROWS = 10
COLS = 9
ORTHOGONAL = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIAGONAL = ((1, 1), (1, -1), (-1, 1), (-1, -1))
ELEPHANT_JUMPS = ((2, 2), (2, -2), (-2, 2), (-2, -2))
HORSE_MOVES = {
    (-2, -1): (-1, 0), (-2, 1): (-1, 0),
    (2, -1): (1, 0), (2, 1): (1, 0),
    (-1, -2): (0, -1), (1, -2): (0, -1),
    (-1, 2): (0, 1), (1, 2): (0, 1),
}
RED_PALACE_ROWS = (7, 8, 9)
BLACK_PALACE_ROWS = (0, 1, 2)
PALACE_COLS = (3, 4, 5)
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MATE_SCORE = 100000
MOVE_PATTERN = re.compile(r"^([a-i])(\d)\s*-?\s*([a-i])(\d)$")


# ---------- rule engine (pure functions on a 10x9 grid) ----------
def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def same_side(a, b):
    return a is not None and b is not None and a.isupper() == b.isupper()


def in_palace(row, col, red):
    rows = RED_PALACE_ROWS if red else BLACK_PALACE_ROWS
    return row in rows and col in PALACE_COLS


def crossed_river(row, red):
    """True if a piece of the given colour at this row has crossed the river."""
    return row <= 4 if red else row >= 5


def pseudo_moves(grid, row, col):
    """Move targets ignoring whether the mover's own king is left in check."""
    piece = grid[row][col]
    if piece is None:
        return []
    red = piece.isupper()
    kind = piece.upper()
    moves = []

    if kind == "K":
        for dr, dc in ORTHOGONAL:
            nr, nc = row + dr, col + dc
            if in_palace(nr, nc, red) and not same_side(piece, grid[nr][nc]):
                moves.append((nr, nc))

    elif kind == "A":
        for dr, dc in DIAGONAL:
            nr, nc = row + dr, col + dc
            if in_palace(nr, nc, red) and not same_side(piece, grid[nr][nc]):
                moves.append((nr, nc))

    elif kind == "E":
        for dr, dc in ELEPHANT_JUMPS:
            nr, nc = row + dr, col + dc
            eye_r, eye_c = row + dr // 2, col + dc // 2
            if not in_bounds(nr, nc) or crossed_river(nr, red):
                continue
            if grid[eye_r][eye_c] is not None:
                continue
            if same_side(piece, grid[nr][nc]):
                continue
            moves.append((nr, nc))

    elif kind == "H":
        for (dr, dc), (lr, lc) in HORSE_MOVES.items():
            nr, nc = row + dr, col + dc
            if not in_bounds(nr, nc):
                continue
            if grid[row + lr][col + lc] is not None:
                continue
            if same_side(piece, grid[nr][nc]):
                continue
            moves.append((nr, nc))

    elif kind == "R":
        for dr, dc in ORTHOGONAL:
            nr, nc = row + dr, col + dc
            while in_bounds(nr, nc):
                target = grid[nr][nc]
                if target is None:
                    moves.append((nr, nc))
                else:
                    if not same_side(piece, target):
                        moves.append((nr, nc))
                    break
                nr += dr
                nc += dc

    elif kind == "C":
        for dr, dc in ORTHOGONAL:
            nr, nc = row + dr, col + dc
            screen = False
            while in_bounds(nr, nc):
                target = grid[nr][nc]
                if not screen:
                    if target is None:
                        moves.append((nr, nc))
                    else:
                        screen = True
                elif target is not None:
                    if not same_side(piece, target):
                        moves.append((nr, nc))
                    break
                nr += dr
                nc += dc

    elif kind == "P":
        forward = -1 if red else 1
        nr, nc = row + forward, col
        if in_bounds(nr, nc) and not same_side(piece, grid[nr][nc]):
            moves.append((nr, nc))
        if crossed_river(row, red):
            for dc in (-1, 1):
                nc = col + dc
                if in_bounds(row, nc) and not same_side(piece, grid[row][nc]):
                    moves.append((row, nc))
    return moves


def find_king(grid, red):
    target = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def kings_face(grid):
    """Flying-general rule: kings may not face each other on an open file."""
    red_king = find_king(grid, True)
    black_king = find_king(grid, False)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    low, high = sorted((red_king[0], black_king[0]))
    return all(grid[r][col] is None for r in range(low + 1, high))


def is_attacked(grid, row, col, by_red):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece.isupper() == by_red:
                if (row, col) in pseudo_moves(grid, r, c):
                    return True
    return False


def in_check(grid, red):
    king = find_king(grid, red)
    if king is None:
        return False
    return is_attacked(grid, king[0], king[1], not red)


def apply_move(grid, fr, fc, tr, tc):
    trial = [line[:] for line in grid]
    trial[tr][tc] = trial[fr][fc]
    trial[fr][fc] = None
    return trial


def is_legal_move(grid, fr, fc, tr, tc):
    """Piece-movement legality for the piece on (fr, fc), independent of whose turn it is."""
    piece = grid[fr][fc]
    if piece is None or not in_bounds(tr, tc):
        return False
    if (tr, tc) not in pseudo_moves(grid, fr, fc):
        return False
    trial = apply_move(grid, fr, fc, tr, tc)
    red = piece.isupper()
    return not in_check(trial, red) and not kings_face(trial)


def legal_moves(grid, red):
    moves = []
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or piece.isupper() != red:
                continue
            for tr, tc in pseudo_moves(grid, r, c):
                trial = apply_move(grid, r, c, tr, tc)
                if not in_check(trial, red) and not kings_face(trial):
                    moves.append((r, c, tr, tc))
    return moves


def evaluate(grid):
    """Material plus small positional bonuses; positive favours Red."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            red = piece.isupper()
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P" and crossed_river(r, red):
                value += 15
            if kind != "K":
                value += max(0, 3 - abs(c - 4))
            score += value if red else -value
    return score


def minimax(grid, depth, red_to_move, alpha, beta):
    moves = legal_moves(grid, red_to_move)
    if not moves:
        return -MATE_SCORE if red_to_move else MATE_SCORE
    if depth == 0:
        return evaluate(grid)
    if red_to_move:
        best = float("-inf")
        for fr, fc, tr, tc in moves:
            score = minimax(apply_move(grid, fr, fc, tr, tc), depth - 1, False, alpha, beta)
            best = max(best, score)
            alpha = max(alpha, best)
            if beta <= alpha:
                break
        return best
    best = float("inf")
    for fr, fc, tr, tc in moves:
        score = minimax(apply_move(grid, fr, fc, tr, tc), depth - 1, True, alpha, beta)
        best = min(best, score)
        beta = min(beta, best)
        if beta <= alpha:
            break
    return best


def _pad(text, width):
    visible = 2 if any(ord(ch) > 127 for ch in text) else 1
    return text + " " * max(1, width - visible)


class XiangqiBoard:
    """10x9 board. A new board is empty; the standard opening is applied by setup_initial_layout()."""

    def __init__(self, display_style="standard"):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.has_river = True
        self.display_style = display_style

    def setup_initial_layout(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        back_black = ["r", "h", "e", "a", "k", "a", "e", "h", "r"]
        back_red = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for c in range(COLS):
            self.grid[0][c] = back_black[c]
            self.grid[9][c] = back_red[c]
        for c in (1, 7):
            self.grid[2][c] = "c"
            self.grid[7][c] = "C"
        for c in (0, 2, 4, 6, 8):
            self.grid[3][c] = "p"
            self.grid[6][c] = "P"

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    @staticmethod
    def _river_line(style):
        if style == "compact":
            return "   楚河 汉界"
        return "   ---------- 楚河 汉界 ----------"

    def render(self, style=None):
        style = style or self.display_style
        compact = style == "compact"
        cell_width = {"compact": 2, "standard": 3, "expanded": 4}.get(style, 3)
        lines = []
        if not compact:
            lines.append(("   " + "".join(_pad(chr(97 + c), cell_width) for c in range(COLS))).rstrip())
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None:
                    symbol = "+"
                elif compact:
                    symbol = piece
                else:
                    symbol = PIECE_NAMES.get(piece, piece)
                cells.append(_pad(symbol, cell_width))
            prefix = "" if compact else f"{r:>2} "
            lines.append((prefix + "".join(cells)).rstrip())
            if r == 4:
                lines.append(self._river_line(style))
            elif style == "expanded" and r < ROWS - 1:
                lines.append("")
        return "\n".join(lines)


class XiangqiGame(BattleBase):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    HELP_TEXT = (
        "走法：起点+终点，如 b2b9 或 b2 b9（列 a-i，行 0-9，行 0 为黑方底线）\n"
        "指令：u 悔棋（仅可撤销最后一步） | g 认输 | t 提示（最近阶段，minimax） | "
        "q 保存并返回主菜单 | h 帮助"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)

    def create_board(self):
        return XiangqiBoard(self.get_display_style())

    def start_new_record(self):
        self.board.setup_initial_layout()
        super().start_new_record()

    def resume_from_record(self, record):
        self.board.setup_initial_layout()
        super().resume_from_record(record)

    def render_board(self):
        return self.board.render(self.get_display_style())

    def side_label(self, index):
        return "红方" if index == 0 else "黑方"

    @staticmethod
    def _format_move(fr, fc, tr, tc):
        return f"{chr(97 + fc)}{fr}{chr(97 + tc)}{tr}"

    @staticmethod
    def _parse_move(text):
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.match(text.strip().lower())
        if not match:
            return None
        fc = ord(match.group(1)) - 97
        fr = int(match.group(2))
        tc = ord(match.group(3)) - 97
        tr = int(match.group(4))
        return (fr, fc), (tr, tc)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Check that a piece exists at the source and its move obeys the rules.

        Turn order is enforced separately by the move input handling.
        """
        if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
            return False
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    def _belongs_to_side_to_move(self, from_row, from_col):
        piece = self.board.grid[from_row][from_col]
        if piece is None:
            return False
        red_to_move = self.current_index() == 0
        return piece.isupper() == red_to_move

    def _apply(self, fr, fc, tr, tc):
        self.board.grid[tr][tc] = self.board.grid[fr][fc]
        self.board.grid[fr][fc] = None

    def place_coordinate(self, coord):
        parsed = self._parse_move(coord)
        if parsed is None:
            return False
        (fr, fc), (tr, tc) = parsed
        if not self._belongs_to_side_to_move(fr, fc):
            return False
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        self._apply(fr, fc, tr, tc)
        return True

    def handle_move_input(self, text):
        parsed = self._parse_move(text)
        if parsed is None:
            print("走法格式错误！请输入如 b2b9 或 b2 b9 的格式（列 a-i，行 0-9）。")
            return
        (fr, fc), (tr, tc) = parsed
        if not self._belongs_to_side_to_move(fr, fc):
            print("该位置没有属于当前行棋方的棋子，请重新选择。")
            return
        if not self._is_valid_move(fr, fc, tr, tc):
            print("不合法的走法：请检查走法是否符合棋子规则，"
                  "以及是否会导致己方被将军或双王照面。")
            return
        player = self.current_player()
        snapshot = self.snapshot_board()
        coord = self._format_move(fr, fc, tr, tc)
        self._apply(fr, fc, tr, tc)
        self.commit_move(coord, snapshot)

        opponent_red = self.current_index() == 0
        grid = self.board.grid
        if in_check(grid, opponent_red):
            print("将军！")
        if not legal_moves(grid, opponent_red):
            print("对方已无合法走法（被将死或困毙），判负。")
            self.finish(player)

    def handle_extra_command(self, lower):
        if lower in ("t", "tip"):
            self.show_tip()
            return True
        return False

    def best_move(self, depth=2):
        red = self.current_index() == 0
        grid = self.board.grid
        moves = legal_moves(grid, red)
        if not moves:
            return None, 0
        best = None
        best_score = float("-inf") if red else float("inf")
        for fr, fc, tr, tc in moves:
            score = minimax(apply_move(grid, fr, fc, tr, tc), depth - 1, not red,
                            float("-inf"), float("inf"))
            if (red and score > best_score) or (not red and score < best_score):
                best_score = score
                best = (fr, fc, tr, tc)
        return best, best_score

    def show_tip(self):
        """Minimax-based tip; only offered once the game has reached its final phase (10+ moves)."""
        if len(self.move_history) < 10:
            print("提示功能仅在对局进行到至少 10 手后开放。")
            return
        move, score = self.best_move(depth=2)
        if move is None:
            print("当前没有合法走法。")
            return
        print(f"[提示] 建议走法：{self._format_move(*move)}（局面评分 {int(score)}，正数对红方有利）")
