"""Chinese chess (xiangqi) battle module with a rule engine and minimax hints."""

import re

from game.base_battle import BaseBattle

ROWS = 10
COLS = 9
COL_LETTERS = "ABCDEFGHI"
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MOVE_RE = re.compile(r"^\s*([A-Ia-i])\s*(\d)\s*[-\s]?\s*([A-Ia-i])\s*(\d)\s*$")
REPLAY_RE = re.compile(r"^([A-I])(\d)-([A-I])(\d)$")


# ----------------------------------------------------------------------
# rule helpers operating on a grid (list of 10 lists of 9 cells)
# ----------------------------------------------------------------------
def color_of(piece):
    if piece is None:
        return None
    return "red" if piece.isupper() else "black"


def opposite_color(color):
    return "black" if color == "red" else "red"


def inside(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(color, row, col):
    if not (3 <= col <= 5):
        return False
    if color == "red":
        return 7 <= row <= 9
    return 0 <= row <= 2


def count_between(grid, fr, fc, tr, tc):
    """Counts pieces strictly between two squares on the same row or column."""
    count = 0
    if fr == tr:
        step = 1 if tc > fc else -1
        for c in range(fc + step, tc, step):
            if grid[fr][c] is not None:
                count += 1
    elif fc == tc:
        step = 1 if tr > fr else -1
        for r in range(fr + step, tr, step):
            if grid[r][fc] is not None:
                count += 1
    return count


def pattern_ok(grid, fr, fc, tr, tc):
    """Movement-pattern check for one piece (ignores self-check)."""
    if not inside(fr, fc) or not inside(tr, tc):
        return False
    if fr == tr and fc == tc:
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    color = color_of(piece)
    target = grid[tr][tc]
    if target is not None and color_of(target) == color:
        return False
    kind = piece.upper()
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)

    if kind == "K":
        return in_palace(color, tr, tc) and adr + adc == 1
    if kind == "A":
        return in_palace(color, tr, tc) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if color == "red" and tr < 5:
            return False
        if color == "black" and tr > 4:
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if (adr, adc) == (2, 1):
            leg = (fr + dr // 2, fc)
        elif (adr, adc) == (1, 2):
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
        return between == 0 if target is None else between == 1
    if kind == "P":
        forward = -1 if color == "red" else 1
        crossed = fr <= 4 if color == "red" else fr >= 5
        if dr == forward and dc == 0:
            return True
        if crossed and dr == 0 and adc == 1:
            return True
        return False
    return False


def find_king(grid, color):
    target = "K" if color == "red" else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return (r, c)
    return None


def pieces_of(grid, color):
    result = []
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and color_of(piece) == color:
                result.append((r, c, piece))
    return result


def kings_face(grid):
    red = find_king(grid, "red")
    black = find_king(grid, "black")
    if red is None or black is None or red[1] != black[1]:
        return False
    return count_between(grid, red[0], red[1], black[0], black[1]) == 0


def in_check(grid, color):
    king = find_king(grid, color)
    if king is None:
        return True
    if kings_face(grid):
        return True
    kr, kc = king
    for r, c, _ in pieces_of(grid, opposite_color(color)):
        if pattern_ok(grid, r, c, kr, kc):
            return True
    return False


def pseudo_moves(grid, color):
    moves = []
    for r, c, _ in pieces_of(grid, color):
        for tr in range(ROWS):
            for tc in range(COLS):
                if pattern_ok(grid, r, c, tr, tc):
                    moves.append((r, c, tr, tc))
    return moves


def is_legal_move(grid, color, fr, fc, tr, tc):
    if not inside(fr, fc) or not inside(tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None or color_of(piece) != color:
        return False
    if not pattern_ok(grid, fr, fc, tr, tc):
        return False
    captured = grid[tr][tc]
    grid[tr][tc] = piece
    grid[fr][fc] = None
    legal = not in_check(grid, color)
    grid[fr][fc] = piece
    grid[tr][tc] = captured
    return legal


def legal_moves(grid, color):
    result = []
    for fr, fc, tr, tc in pseudo_moves(grid, color):
        if is_legal_move(grid, color, fr, fc, tr, tc):
            result.append((fr, fc, tr, tc))
    return result


def has_legal_moves(grid, color):
    for fr, fc, tr, tc in pseudo_moves(grid, color):
        if is_legal_move(grid, color, fr, fc, tr, tc):
            return True
    return False


def material_balance(grid):
    balance = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or piece.upper() == "K":
                continue
            value = PIECE_VALUES[piece.upper()]
            balance += value if piece.isupper() else -value
    return balance


# ----------------------------------------------------------------------
# board
# ----------------------------------------------------------------------
class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank."""

    def __init__(self):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def is_inside(self, row, col):
        return inside(row, col)

    def get_piece(self, row, col):
        if not inside(row, col):
            return None
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not inside(row, col):
            raise IndexError(f"坐标越界: ({row}, {col})")
        if piece is not None and piece not in PIECE_NAMES:
            raise ValueError(f"未知的棋子代码: {piece}")
        self.grid[row][col] = piece

    def setup_initial(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        back = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for c, piece in enumerate(back):
            self.grid[9][c] = piece
            self.grid[0][c] = piece.lower()
        for c in (1, 7):
            self.grid[7][c] = "C"
            self.grid[2][c] = "c"
        for c in (0, 2, 4, 6, 8):
            self.grid[6][c] = "P"
            self.grid[3][c] = "p"

    def move_piece(self, fr, fc, tr, tc):
        captured = self.grid[tr][tc]
        self.grid[tr][tc] = self.grid[fr][fc]
        self.grid[fr][fc] = None
        return captured

    def find_king(self, color):
        return find_king(self.grid, color)

    def render(self, style="standard"):
        sep = {"compact": "", "standard": " ", "expanded": "  "}.get(style, " ")
        header = "    " + sep.join(COL_LETTERS)
        lines = [header]
        for r in range(ROWS):
            cells = [self.grid[r][c] or "+" for c in range(COLS)]
            lines.append(f"{r:>3} " + sep.join(cells))
            if r == 4:
                lines.append("    ~~~~~~~~ 楚 河 ~~~~~~~~ 漢 界 ~~~~~~~~")
            elif style == "expanded" and r < ROWS - 1:
                lines.append("")
        lines.append(header)
        lines.append("(行 0 为黑方底线，行 9 为红方底线；大写=红方，小写=黑方)")
        return "\n".join(lines)


# ----------------------------------------------------------------------
# minimax evaluation (used only for tips and recent-move review)
# ----------------------------------------------------------------------
class XiangqiEvaluator:
    """Minimax search with alpha-beta pruning; never selects moves for players."""

    INFINITY = 10 ** 6
    KING_VALUE = 100000

    def __init__(self, depth=2):
        self.depth = max(1, int(depth))

    def evaluate(self, grid):
        """Static evaluation from Red's perspective."""
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or piece.upper() == "K":
                    continue
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                centre_bonus = 2 * (4 - abs(c - 4))
                value += centre_bonus
                if kind == "P":
                    crossed = r <= 4 if piece.isupper() else r >= 5
                    if crossed:
                        value += 10
                score += value if piece.isupper() else -value
        return score

    def _search(self, grid, color, depth, alpha, beta):
        if depth == 0:
            return self.evaluate(grid)
        maximizing = color == "red"
        moves = pseudo_moves(grid, color)
        if not moves:
            return -self.KING_VALUE if maximizing else self.KING_VALUE
        best = -self.INFINITY if maximizing else self.INFINITY
        for fr, fc, tr, tc in moves:
            captured = grid[tr][tc]
            if captured is not None and captured.upper() == "K":
                score = self.KING_VALUE if captured.islower() else -self.KING_VALUE
            else:
                piece = grid[fr][fc]
                grid[tr][tc] = piece
                grid[fr][fc] = None
                score = self._search(grid, opposite_color(color), depth - 1, alpha, beta)
                grid[fr][fc] = piece
                grid[tr][tc] = captured
            if maximizing:
                best = max(best, score)
                alpha = max(alpha, best)
            else:
                best = min(best, score)
                beta = min(beta, best)
            if alpha >= beta:
                break
        return best

    def best_move(self, grid, color):
        """Returns ((fr, fc, tr, tc) or None, score from Red's perspective)."""
        maximizing = color == "red"
        best = None
        best_score = None
        for fr, fc, tr, tc in legal_moves(grid, color):
            piece = grid[fr][fc]
            captured = grid[tr][tc]
            grid[tr][tc] = piece
            grid[fr][fc] = None
            score = self._search(grid, opposite_color(color), self.depth - 1,
                                 -self.INFINITY, self.INFINITY)
            grid[fr][fc] = piece
            grid[tr][tc] = captured
            if best_score is None or (score > best_score if maximizing else score < best_score):
                best_score = score
                best = (fr, fc, tr, tc)
        return best, (best_score if best_score is not None else 0)


# ----------------------------------------------------------------------
# game
# ----------------------------------------------------------------------
class XiangqiGame(BaseBattle):
    """Two-player xiangqi battle. player1 plays Red (first), player2 plays Black."""

    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.board.setup_initial()

    # ------------------------------------------------------------------
    # hooks
    # ------------------------------------------------------------------
    def _reset_board(self):
        self.board = XiangqiBoard()
        self.board.setup_initial()

    def render_board(self):
        return self.board.render(self._style())

    def _turn_color(self):
        return "red" if len(self.moves) % 2 == 0 else "black"

    def side_label(self):
        return "红方" if self._turn_color() == "red" else "黑方"

    def get_tip(self):
        turn = self._turn_color()
        move, score = XiangqiEvaluator(depth=2).best_move(self.board.grid, turn)
        if move is None:
            return "当前没有可行走法。"
        fr, fc, tr, tc = move
        view = score if turn == "red" else -score
        return (f"提示（minimax 深度2，仅供参考）：建议 {COL_LETTERS[fc]}{fr}-{COL_LETTERS[tc]}{tr}，"
                f"局面评估 {view:+d}")

    def review_recent_moves(self):
        if not self.moves:
            return "暂无走棋记录。"
        lines = ["最近走法回顾（子力差 = 红方子力 - 黑方子力）："]
        for record in self.moves[-10:]:
            lines.append(f"第 {record['move_index']} 步 {record['coordinate']} "
                         f"子力差 {record.get('material', 0):+d}")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # rules
    # ------------------------------------------------------------------
    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.ended:
            return False
        return is_legal_move(self.board.grid, self._turn_color(), from_row, from_col, to_row, to_col)

    def _parse_move_text(self, text):
        match = MOVE_RE.match(text or "")
        if not match:
            return None
        fc = ord(match.group(1).upper()) - ord("A")
        fr = int(match.group(2))
        tc = ord(match.group(3).upper()) - ord("A")
        tr = int(match.group(4))
        if not (inside(fr, fc) and inside(tr, tc)):
            return None
        return fr, fc, tr, tc

    def _attempt_move(self, text):
        parsed = self._parse_move_text(text)
        if parsed is None:
            return False, "走法格式错误，请输入如 B2 E2 或 B2-E2（列 A-I，行 0-9）。", None
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            return False, "起点没有棋子。", None
        turn = self._turn_color()
        if color_of(piece) != turn:
            return False, f"这不是你的棋子，当前轮到{'红方' if turn == 'red' else '黑方'}。", None
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "该走法不符合规则，或会导致己方被将军 / 将帅照面。", None
        captured = self.board.move_piece(fr, fc, tr, tc)
        record = {
            "coordinate": f"{COL_LETTERS[fc]}{fr}-{COL_LETTERS[tc]}{tr}",
            "from_coordinate": f"{COL_LETTERS[fc]}{fr}",
            "to_coordinate": f"{COL_LETTERS[tc]}{tr}",
            "fr": fr, "fc": fc, "tr": tr, "tc": tc,
            "moved": piece,
            "captured": captured,
        }
        return True, "", record

    def _after_move(self, record):
        grid = self.board.grid
        mover_color = color_of(record["moved"])
        next_color = opposite_color(mover_color)
        record["material"] = material_balance(grid)
        if has_legal_moves(grid, next_color):
            return "将军！" if in_check(grid, next_color) else ""
        mover = self.player_by_id(record["player_id"])
        checked = in_check(grid, next_color)
        self._set_result(mover, "checkmate" if checked else "stalemate")
        return "将死！" if checked else "困毙（对方无子可动）！"

    def _revert_board(self, record):
        self.board.grid[record["fr"]][record["fc"]] = record["moved"]
        self.board.grid[record["tr"]][record["tc"]] = record["captured"]

    def _replay_record(self, record):
        match = REPLAY_RE.match(record["coordinate"])
        if not match:
            raise ValueError(f"损坏的走法记录: {record['coordinate']}")
        fc = ord(match.group(1)) - ord("A")
        fr = int(match.group(2))
        tc = ord(match.group(3)) - ord("A")
        tr = int(match.group(4))
        moved = self.board.get_piece(fr, fc)
        if moved is None:
            raise ValueError(f"回放失败，起点无棋子: {record['coordinate']}")
        captured = self.board.move_piece(fr, fc, tr, tc)
        record.update({
            "fr": fr, "fc": fc, "tr": tr, "tc": tc,
            "moved": moved, "captured": captured,
            "material": material_balance(self.board.grid),
        })
        return record
