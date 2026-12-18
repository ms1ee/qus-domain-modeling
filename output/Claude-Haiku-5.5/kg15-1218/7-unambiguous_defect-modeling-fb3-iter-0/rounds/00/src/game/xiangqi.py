"""Chinese Chess (Xiangqi) game: 9x10 board, full move rules, minimax tips."""

import re

from game.base import BaseGame
from game.minimax import MinimaxEvaluator

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
MOVE_PATTERN = re.compile(r"^([a-i])(\d)([a-i])(\d)$")
ORTHOGONAL = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIAGONAL = ((1, 1), (1, -1), (-1, 1), (-1, -1))
# Row 0 = Black's back rank, row 9 = Red's back rank. Uppercase = Red, lowercase = Black.
INITIAL_LAYOUT = {
    0: "rheakaehr",
    2: " c     c ",
    3: "p p p p p",
    6: "P P P P P",
    7: " C     C ",
    9: "RHEAKAEHR",
}
RIVER_LINE = "   ~~~~~~~~~ 楚 河 ~~~~~~~~~~ 汉 界 ~~~~~~~~~"
LEGEND = "红方(大写): K帅 A仕 E相 H马 R车 C炮 P兵 | 黑方(小写): k将 a士 e象 h马 r车 c炮 p卒"


def color_of(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opponent_of(color):
    return BLACK if color == RED else RED


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(color, row, col):
    if not (3 <= col <= 5):
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def crossed_river(color, row):
    """True when a piece of `color` on `row` is on the opponent's half."""
    if color == RED:
        return row <= 4
    return row >= 5


def pseudo_targets(grid, row, col):
    """Squares reachable by the piece's movement rules (ignores self-check)."""
    piece = grid[row][col]
    if piece is None:
        return []
    color = color_of(piece)
    kind = piece.upper()
    targets = []

    def add(tr, tc):
        if in_bounds(tr, tc):
            target = grid[tr][tc]
            if target is None or color_of(target) != color:
                targets.append((tr, tc))

    def slide(dr, dc):
        nr, nc = row + dr, col + dc
        while in_bounds(nr, nc):
            target = grid[nr][nc]
            if target is None:
                targets.append((nr, nc))
            else:
                if color_of(target) != color:
                    targets.append((nr, nc))
                break
            nr += dr
            nc += dc

    if kind == "K":
        for dr, dc in ORTHOGONAL:
            if in_palace(color, row + dr, col + dc):
                add(row + dr, col + dc)
    elif kind == "A":
        for dr, dc in DIAGONAL:
            if in_palace(color, row + dr, col + dc):
                add(row + dr, col + dc)
    elif kind == "E":
        for dr, dc in DIAGONAL:
            tr, tc = row + 2 * dr, col + 2 * dc
            eye_r, eye_c = row + dr, col + dc
            if not in_bounds(tr, tc) or crossed_river(color, tr):
                continue
            if grid[eye_r][eye_c] is not None:
                continue
            add(tr, tc)
    elif kind == "H":
        for dr, dc in ORTHOGONAL:
            leg_r, leg_c = row + dr, col + dc
            if not in_bounds(leg_r, leg_c) or grid[leg_r][leg_c] is not None:
                continue
            if dr != 0:
                add(row + 2 * dr, col + 1)
                add(row + 2 * dr, col - 1)
            else:
                add(row + 1, col + 2 * dc)
                add(row - 1, col + 2 * dc)
    elif kind == "R":
        for dr, dc in ORTHOGONAL:
            slide(dr, dc)
    elif kind == "C":
        for dr, dc in ORTHOGONAL:
            nr, nc = row + dr, col + dc
            while in_bounds(nr, nc) and grid[nr][nc] is None:
                targets.append((nr, nc))
                nr += dr
                nc += dc
            nr, nc = nr + dr, nc + dc
            while in_bounds(nr, nc):
                if grid[nr][nc] is not None:
                    if color_of(grid[nr][nc]) != color:
                        targets.append((nr, nc))
                    break
                nr += dr
                nc += dc
    elif kind == "P":
        forward = -1 if color == RED else 1
        add(row + forward, col)
        if crossed_river(color, row):
            add(row, col - 1)
            add(row, col + 1)
    return targets


def find_general(grid, color):
    symbol = "K" if color == RED else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == symbol:
                return r, c
    return None


def is_attacked(grid, row, col, by_color):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and color_of(piece) == by_color:
                if (row, col) in pseudo_targets(grid, r, c):
                    return True
    return False


def generals_face(grid):
    """Flying-general rule: the two generals may not face each other on an open file."""
    red = find_general(grid, RED)
    black = find_general(grid, BLACK)
    if red is None or black is None or red[1] != black[1]:
        return False
    col = red[1]
    low, high = sorted((red[0], black[0]))
    for r in range(low + 1, high):
        if grid[r][col] is not None:
            return False
    return True


def in_check(grid, color):
    general = find_general(grid, color)
    if general is None:
        return True
    return is_attacked(grid, general[0], general[1], opponent_of(color))


def apply_move_grid(grid, fr, fc, tr, tc):
    new_grid = [list(row) for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def is_legal_move(grid, fr, fc, tr, tc):
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    if (tr, tc) not in pseudo_targets(grid, fr, fc):
        return False
    new_grid = apply_move_grid(grid, fr, fc, tr, tc)
    return not in_check(new_grid, color_of(piece)) and not generals_face(new_grid)


def legal_moves(grid, color):
    moves = []
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or color_of(piece) != color:
                continue
            for tr, tc in pseudo_targets(grid, r, c):
                new_grid = apply_move_grid(grid, r, c, tr, tc)
                if not in_check(new_grid, color) and not generals_face(new_grid):
                    moves.append((r, c, tr, tc))
    return moves


def render_board(grid, style="standard"):
    sep = {"compact": "", "standard": " ", "expanded": "  "}.get(style, " ")
    lines = ["   " + sep.join("abcdefghi")]
    for r in range(ROWS):
        cells = ["." if grid[r][c] is None else grid[r][c] for c in range(COLS)]
        lines.append(f"{r:>2} " + sep.join(cells))
        if r == 4:
            lines.append(RIVER_LINE)
        if style == "expanded" and r < ROWS - 1:
            lines.append("")
    return "\n".join(lines)


class XiangqiBoard:
    def __init__(self):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        for row, layout in INITIAL_LAYOUT.items():
            for col, ch in enumerate(layout):
                if ch != " ":
                    self.grid[row][col] = ch

    def place_piece(self, row, col, piece):
        """Place a piece code at (row, col); None clears the cell."""
        self.grid[row][col] = piece

    def render(self, style="standard"):
        return render_board(self.grid, style)


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    HELP_TEXT = (
        "指令: 走法为 起点列行 终点列行, 如 b2b4 或 b2 b4 (列a-i, 行0-9, 0为黑方底线) | "
        "tip/提示 (极小化极大分析) | undo/悔棋 (仅可悔最后一步) | forfeit/认输 | save/退出 | help/帮助"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        self.snapshots = []
        self.evaluator = MinimaxEvaluator(search_depth=2, tip_window_moves=10)
        super().__init__(player1, player2, db_manager, config_manager)

    def _create_board(self):
        return XiangqiBoard()

    def render(self):
        return self.board.render(self._display_style()) + "\n" + LEGEND

    def _side_color(self, index):
        return RED if index == 1 else BLACK

    def _side_label(self, index):
        return "红方" if index == 1 else "黑方"

    @staticmethod
    def _notation(fr, fc, tr, tc):
        return f"{chr(ord('a') + fc)}{fr}{chr(ord('a') + tc)}{tr}"

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    # ----- BaseGame hooks -----
    def _parse_move(self, text):
        compact = (text or "").replace(" ", "").lower()
        match = MOVE_PATTERN.match(compact)
        if not match:
            return "走法格式错误，请输入如 b2b4 或 b2 b4", None
        fc = ord(match.group(1)) - ord("a")
        fr = int(match.group(2))
        tc = ord(match.group(3)) - ord("a")
        tr = int(match.group(4))
        piece = self.board.grid[fr][fc]
        if piece is None:
            return "起点没有棋子", None
        if color_of(piece) != self._side_color(self.current_index()):
            return "该棋子不属于当前行棋方", None
        if not self._is_valid_move(fr, fc, tr, tc):
            return "走法不合规（棋子走法/阻挡/将帅照面/使己方被将军）", None
        return None, (fr, fc, tr, tc)

    def _apply(self, payload):
        fr, fc, tr, tc = payload
        grid = self.board.grid
        moved = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = moved
        grid[fr][fc] = None
        self.snapshots.append([list(row) for row in grid])
        return self._notation(fr, fc, tr, tc), (fr, fc, tr, tc, moved, captured)

    def _revert(self, undo_info):
        fr, fc, tr, tc, moved, captured = undo_info
        grid = self.board.grid
        grid[fr][fc] = moved
        grid[tr][tc] = captured
        if self.snapshots:
            self.snapshots.pop()

    def _check_outcome(self, payload, mover):
        grid = self.board.grid
        opponent_color = self._side_color(3 - mover)
        if not legal_moves(grid, opponent_color):
            if in_check(grid, opponent_color):
                return mover, "将死"
            return mover, "困毙(无子可动)"
        if in_check(grid, opponent_color):
            print("[将军] 对方被将军!")
        return None

    def _extra_command(self, cmd):
        if cmd in ("tip", "提示"):
            self._show_tip()
            return True
        return False

    def _show_tip(self):
        if not self.history:
            print("暂无走棋记录，无法提供提示。")
            return
        grid = self.board.grid
        color = self._side_color(self.current_index())
        suggestion = self.evaluator.suggest(grid, color, legal_moves, apply_move_grid)
        print(f"[提示] 极小化极大搜索 (深度 {suggestion['depth']}):")
        best = suggestion["best_move"]
        if best is None:
            print("  当前行棋方没有合法走法。")
        else:
            fr, fc, tr, tc = best
            print(f"  建议走法: {self._notation(fr, fc, tr, tc)} (评估分 {suggestion['score']})")
        print(f"[回顾] 最近{self.evaluator.tip_window_moves}步局面评估 (正数有利红方):")
        for step, score in self.evaluator.review_recent(self.snapshots):
            notation = self.history[step - 1][0]
            print(f"  第{step}步 {notation}: {score}")
        self.db.add_operation_log(
            self.game_id, self.current_player().player_id, "tip", "minimax tip"
        )
