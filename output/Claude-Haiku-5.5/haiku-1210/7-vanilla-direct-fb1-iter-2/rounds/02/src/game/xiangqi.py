"""Chinese chess (xiangqi) battle module with rule engine and minimax tips."""
import re

from game.base_game import BaseGame

ROWS = 10
COLS = 9
CELL_WIDTH = {"compact": 2, "standard": 3, "expanded": 4}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 50, "P": 10}
CROSSED_BONUS = 15
MATE_SCORE = 100000
_MOVE_RE = re.compile(r"([a-i])([0-9])([a-i])([0-9])")


# ----- board -----
class XiangqiBoard:
    """10 rows x 9 columns. row 0 = Black's back rank, row 9 = Red's back rank.
    Uppercase = Red, lowercase = Black. None = empty."""

    VALID_CODES = "KAEHRCPkaehrcp"

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError(f"坐标越界: ({row}, {col})")
        if piece is not None and piece not in self.VALID_CODES:
            raise ValueError(f"无效的棋子代码: {piece!r}")
        self.grid[row][col] = piece

    def init_standard(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        for col, code in enumerate("rheakaehr"):
            self.grid[0][col] = code
            self.grid[9][col] = code.upper()
        for col in (1, 7):
            self.grid[2][col] = "c"
            self.grid[7][col] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def render(self, style="standard"):
        width = CELL_WIDTH.get(style, CELL_WIDTH["standard"])
        lines = ["   " + "".join(chr(ord("a") + c).center(width) for c in range(COLS))]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                cells.append((piece if piece else "·").center(width))
            lines.append(f"{r:>2} " + "".join(cells))
            if r == 4:
                lines.append("   " + "楚河".center(4 * width) + "汉界".center(5 * width))
        return "\n".join(lines)


# ----- rule helpers (operate on a grid) -----
def _side_of(piece):
    return "red" if piece.isupper() else "black"


def _opposite(side):
    return "black" if side == "red" else "red"


def _in_palace(side, row, col):
    if not (3 <= col <= 5):
        return False
    return (7 <= row <= 9) if side == "red" else (0 <= row <= 2)


def _on_own_side(side, row):
    return row >= 5 if side == "red" else row <= 4


def _crossed_river(side, row):
    return row <= 4 if side == "red" else row >= 5


def _count_between(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two squares on the same row or column."""
    count = 0
    if fr == tr:
        lo, hi = sorted((fc, tc))
        for c in range(lo + 1, hi):
            if grid[fr][c] is not None:
                count += 1
    elif fc == tc:
        lo, hi = sorted((fr, tr))
        for r in range(lo + 1, hi):
            if grid[r][fc] is not None:
                count += 1
    return count


def _pattern_ok(grid, fr, fc, tr, tc):
    """Movement-pattern check for a piece, ignoring whether the own king is left in check."""
    piece = grid[fr][fc]
    if piece is None or (fr, fc) == (tr, tc):
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    side = _side_of(piece)
    kind = piece.upper()
    target = grid[tr][tc]

    if kind == "K":
        return _in_palace(side, tr, tc) and adr + adc == 1
    if kind == "A":
        return _in_palace(side, tr, tc) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2 or not _on_own_side(side, tr):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if (adr, adc) not in ((2, 1), (1, 2)):
            return False
        if adr == 2:
            leg = grid[fr + dr // 2][fc]
        else:
            leg = grid[fr][fc + dc // 2]
        return leg is None
    if kind == "R":
        if dr != 0 and dc != 0:
            return False
        return _count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if dr != 0 and dc != 0:
            return False
        between = _count_between(grid, fr, fc, tr, tc)
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if side == "red" else 1
        if dr == forward and dc == 0:
            return True
        if dr == 0 and adc == 1:
            return _crossed_river(side, fr)
        return False
    return False


def _find_king(grid, side):
    code = "K" if side == "red" else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == code:
                return r, c
    return None


def _kings_face(grid):
    red_king = _find_king(grid, "red")
    black_king = _find_king(grid, "black")
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    return _count_between(grid, red_king[0], red_king[1], black_king[0], black_king[1]) == 0


def _in_check(grid, side):
    king = _find_king(grid, side)
    if king is None:
        return False
    if _kings_face(grid):
        return True
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and _side_of(piece) != side:
                if _pattern_ok(grid, r, c, king[0], king[1]):
                    return True
    return False


def _apply(grid, fr, fc, tr, tc):
    new = [row[:] for row in grid]
    new[tr][tc] = new[fr][fc]
    new[fr][fc] = None
    return new


def legal_moves(grid, side):
    """All fully legal moves (pattern-valid and not leaving own king in check)."""
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or _side_of(piece) != side:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    dst = grid[tr][tc]
                    if dst is not None and _side_of(dst) == side:
                        continue
                    if not _pattern_ok(grid, fr, fc, tr, tc):
                        continue
                    if not _in_check(_apply(grid, fr, fc, tr, tc), side):
                        moves.append((fr, fc, tr, tc))
    return moves


# ----- evaluation and minimax (tips only) -----
def evaluate(grid):
    """Static evaluation from Red's perspective (positive favours Red)."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P" and _crossed_river(_side_of(piece), r):
                value += CROSSED_BONUS
            score += value if piece.isupper() else -value
    return score


def minimax(grid, side, depth, alpha, beta):
    if depth == 0:
        return evaluate(grid)
    moves = legal_moves(grid, side)
    if not moves:
        # Side to move is checkmated or stalemated and loses.
        return -(MATE_SCORE + depth) if side == "red" else (MATE_SCORE + depth)
    if side == "red":
        best = float("-inf")
        for fr, fc, tr, tc in moves:
            value = minimax(_apply(grid, fr, fc, tr, tc), "black", depth - 1, alpha, beta)
            best = max(best, value)
            alpha = max(alpha, best)
            if alpha >= beta:
                break
        return best
    best = float("inf")
    for fr, fc, tr, tc in moves:
        value = minimax(_apply(grid, fr, fc, tr, tc), "red", depth - 1, alpha, beta)
        best = min(best, value)
        beta = min(beta, best)
        if alpha >= beta:
            break
    return best


# ----- game -----
def _label(fr, fc, tr, tc):
    return f"{chr(ord('a') + fc)}{fr}{chr(ord('a') + tc)}{tr}"


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)

    def _create_board(self):
        board = XiangqiBoard()
        board.init_standard()
        return board

    @property
    def current_side(self):
        return "red" if self.current_index == 0 else "black"

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        dst = grid[to_row][to_col]
        if dst is not None and _side_of(dst) == _side_of(piece):
            return False
        if not _pattern_ok(grid, from_row, from_col, to_row, to_col):
            return False
        new_grid = _apply(grid, from_row, from_col, to_row, to_col)
        return not _in_check(new_grid, _side_of(piece))

    @staticmethod
    def _parse_move(text):
        if not isinstance(text, str):
            return None
        compact = text.strip().lower().replace(" ", "")
        match = _MOVE_RE.fullmatch(compact)
        if not match:
            return None
        fc = ord(match.group(1)) - ord("a")
        fr = int(match.group(2))
        tc = ord(match.group(3)) - ord("a")
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def _try_move(self, text):
        if self.finished:
            return False, "对局已经结束。"
        parsed = self._parse_move(text)
        if parsed is None:
            return False, "走法格式错误，请输入如 b9c7 的走法（列 a-i，行 0-9，依次为起点和终点）。"
        fr, fc, tr, tc = parsed
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False, "起点没有棋子。"
        side = _side_of(piece)
        if side != self.current_side:
            return False, "这不是你的棋子，请走己方棋子。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "该走法不符合规则，或会使己方将帅陷入被将军状态。"

        captured = grid[tr][tc]
        mover = self.current_player
        next_side = _opposite(side)
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        label = _label(fr, fc, tr, tc)

        if captured is not None and captured.upper() == "K":
            self.finished = True
            self.winner = mover
        elif not legal_moves(grid, next_side):
            # Checkmate or stalemate: the side to move loses.
            self.finished = True
            self.winner = mover

        self._commit_move(label, (fr, fc, tr, tc, piece, captured))
        if self.finished:
            return True, f"{label} 落子，{mover.name} 获胜。"
        if _in_check(grid, next_side):
            return True, f"{label} 完成。将军！"
        return True, f"{label} 完成。"

    def _revert_move(self, info):
        fr, fc, tr, tc, piece, captured = info
        self.board.place_piece(fr, fc, piece)
        self.board.place_piece(tr, tc, captured)

    def suggest_tip(self, depth=2):
        """Minimax-based suggestion for the side to move. Returns (move_label, score)."""
        side = self.current_side
        grid = self.board.grid
        moves = legal_moves(grid, side)
        if not moves:
            return None, 0
        best_move = None
        best_score = float("-inf") if side == "red" else float("inf")
        for fr, fc, tr, tc in moves:
            score = minimax(_apply(grid, fr, fc, tr, tc), _opposite(side),
                            depth - 1, float("-inf"), float("inf"))
            if side == "red" and score > best_score:
                best_score, best_move = score, (fr, fc, tr, tc)
            elif side == "black" and score < best_score:
                best_score, best_move = score, (fr, fc, tr, tc)
        if best_move is None:
            return None, 0
        return _label(*best_move), best_score

    def tip_text(self):
        move, score = self.suggest_tip()
        if move is None:
            return "当前没有可行走法。"
        return f"提示（极小极大搜索，深度2，仅供参考）：建议走 {move}，评估分 {score}"

    def turn_label(self):
        return "红方(大写)" if self.current_side == "red" else "黑方(小写)"

    def render(self):
        print()
        print(f"=== 中国象棋  {self.player1.name}(红) vs {self.player2.name}(黑) ===")
        print(self.board.render(self._board_style()))
        if self.moves:
            print(f"上一手: {self.moves[-1]}")

    def help_text(self):
        return ("输入走法，如 b9c7（起点列行 + 终点列行，列 a-i，行 0-9，行 0 为黑方底线）；"
                "t 提示；u 撤销最后一步；f 认输；q 保存并返回主菜单。")
