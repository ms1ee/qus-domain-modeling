"""Chinese chess (Xiangqi) battle module with rule engine, special rules and minimax tips."""
import re

from game.base import BoardGame

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COL_LETTERS = "abcdefghi"
MATE_SCORE = 100000
INF = float("inf")

ORTHOGONAL = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIAGONAL = ((1, 1), (1, -1), (-1, 1), (-1, -1))
ELEPHANT_STEPS = ((2, 2), (2, -2), (-2, 2), (-2, -2))
HORSE_STEPS = (
    (-2, -1, -1, 0), (-2, 1, -1, 0), (2, -1, 1, 0), (2, 1, 1, 0),
    (-1, -2, 0, -1), (-1, 2, 0, 1), (1, -2, 0, -1), (1, 2, 0, 1),
)
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 45, "R": 90, "C": 50, "P": 10}
RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒"}
VALID_PIECES = set("KAEHRCPkaehrcp")
_MOVE_RE = re.compile(r"^([a-i])(\d)([a-i])(\d)$")


def side_of(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opposite(side):
    return BLACK if side == RED else RED


def in_board(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, side):
    if not (3 <= col <= 5):
        return False
    return 7 <= row <= 9 if side == RED else 0 <= row <= 2


def on_own_side(row, side):
    """True if the row lies on the side's own half of the board (not yet across the river)."""
    return row >= 5 if side == RED else row <= 4


def crossed_river(row, side):
    return not on_own_side(row, side)


def pseudo_moves(grid, row, col):
    """Pseudo-legal destinations for the piece at (row, col): geometry and blocking only."""
    piece = grid[row][col]
    if piece is None:
        return []
    side = side_of(piece)
    kind = piece.upper()
    targets = []

    def usable(r, c):
        if not in_board(r, c):
            return False
        target = grid[r][c]
        return target is None or side_of(target) != side

    if kind == "K":
        for dr, dc in ORTHOGONAL:
            nr, nc = row + dr, col + dc
            if in_palace(nr, nc, side) and usable(nr, nc):
                targets.append((nr, nc))
    elif kind == "A":
        for dr, dc in DIAGONAL:
            nr, nc = row + dr, col + dc
            if in_palace(nr, nc, side) and usable(nr, nc):
                targets.append((nr, nc))
    elif kind == "E":
        for dr, dc in ELEPHANT_STEPS:
            nr, nc = row + dr, col + dc
            eye_r, eye_c = row + dr // 2, col + dc // 2
            if in_board(nr, nc) and on_own_side(nr, side) and grid[eye_r][eye_c] is None and usable(nr, nc):
                targets.append((nr, nc))
    elif kind == "H":
        for dr, dc, ldr, ldc in HORSE_STEPS:
            nr, nc = row + dr, col + dc
            leg_r, leg_c = row + ldr, col + ldc
            if in_board(nr, nc) and grid[leg_r][leg_c] is None and usable(nr, nc):
                targets.append((nr, nc))
    elif kind == "R":
        for dr, dc in ORTHOGONAL:
            nr, nc = row + dr, col + dc
            while in_board(nr, nc):
                target = grid[nr][nc]
                if target is None:
                    targets.append((nr, nc))
                else:
                    if side_of(target) != side:
                        targets.append((nr, nc))
                    break
                nr += dr
                nc += dc
    elif kind == "C":
        for dr, dc in ORTHOGONAL:
            nr, nc = row + dr, col + dc
            screen = False
            while in_board(nr, nc):
                target = grid[nr][nc]
                if not screen:
                    if target is None:
                        targets.append((nr, nc))
                    else:
                        screen = True
                else:
                    if target is not None:
                        if side_of(target) != side:
                            targets.append((nr, nc))
                        break
                nr += dr
                nc += dc
    elif kind == "P":
        forward = -1 if side == RED else 1
        nr, nc = row + forward, col
        if usable(nr, nc):
            targets.append((nr, nc))
        if crossed_river(row, side):
            for dc in (-1, 1):
                nr, nc = row, col + dc
                if usable(nr, nc):
                    targets.append((nr, nc))
    return targets


def find_king(grid, side):
    target = "K" if side == RED else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return (r, c)
    return None


def kings_face(grid):
    red_king = find_king(grid, RED)
    black_king = find_king(grid, BLACK)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    low, high = sorted((red_king[0], black_king[0]))
    for r in range(low + 1, high):
        if grid[r][col] is not None:
            return False
    return True


def is_attacked(grid, row, col, by_side):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and side_of(piece) == by_side and (row, col) in pseudo_moves(grid, r, c):
                return True
    return False


def in_check(grid, side):
    king = find_king(grid, side)
    if king is None:
        return False
    if is_attacked(grid, king[0], king[1], opposite(side)):
        return True
    return kings_face(grid)


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def place_piece(self, row, col, piece):
        if not in_board(row, col):
            raise ValueError("坐标超出棋盘范围")
        if piece is not None and piece not in VALID_PIECES:
            raise ValueError(f"非法棋子编码: {piece}")
        self.grid[row][col] = piece

    def init_standard(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        back = "rheakaehr"
        for c, piece in enumerate(back):
            self.grid[0][c] = piece
            self.grid[9][c] = piece.upper()
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for c in (0, 2, 4, 6, 8):
            self.grid[3][c] = "p"
            self.grid[6][c] = "P"

    def render(self, style="standard"):
        lines = ["  " + "".join(f"{c} " for c in COL_LETTERS)]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None:
                    cells.append("+ ")
                elif piece.isupper():
                    cells.append(RED_NAMES[piece])
                else:
                    cells.append(BLACK_NAMES[piece])
            lines.append(f"{r} " + "".join(cells))
            if r == 4:
                lines.append("  ~~~~ 楚 河 ~~~~ 汉 界 ~~~~")
            elif style == "expanded" and r < ROWS - 1:
                lines.append("")
        return "\n".join(lines)


class XiangqiGame(BoardGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    DRAW_PLIES = 120  # consecutive plies without capture before the game is drawn

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.board.init_standard()
        self.no_capture_plies = 0

    # ------------------------------------------------------------ side helpers
    def side_of_player(self, player):
        return RED if player.player_id == self.player1.player_id else BLACK

    def legal_moves(self, side):
        moves = []
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or side_of(piece) != side:
                    continue
                for tr, tc in pseudo_moves(grid, r, c):
                    if self._is_valid_move(r, c, tr, tc):
                        moves.append((r, c, tr, tc))
        return moves

    def _has_legal_moves(self, side):
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or side_of(piece) != side:
                    continue
                for tr, tc in pseudo_moves(grid, r, c):
                    if self._is_valid_move(r, c, tr, tc):
                        return True
        return False

    # ------------------------------------------------------------ rule engine
    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (in_board(from_row, from_col) and in_board(to_row, to_col)):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None or (from_row, from_col) == (to_row, to_col):
            return False
        side = side_of(piece)
        target = grid[to_row][to_col]
        if target is not None and (side_of(target) == side or target.upper() == "K"):
            return False
        if (to_row, to_col) not in pseudo_moves(grid, from_row, from_col):
            return False
        # Simulate the move and make sure the mover's king is safe and kings do not face each other.
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        try:
            return not in_check(grid, side)
        finally:
            grid[from_row][from_col] = piece
            grid[to_row][to_col] = target

    def _explain_illegal(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        target = grid[tr][tc]
        if target is not None and side_of(target) == side_of(piece):
            return "目标位置有己方棋子"
        if target is not None and target.upper() == "K":
            return "不能直接吃掉对方的将帅"
        if (tr, tc) not in pseudo_moves(grid, fr, fc):
            return "该棋子不能这样走（走法或阻挡不符合规则）"
        return "此走法会导致己方将帅被将军，或双方将帅面对面"

    # ------------------------------------------------------------ rule hooks
    def check_move(self, text):
        if not isinstance(text, str):
            return None, "走法格式错误"
        norm = re.sub(r"[\s\-]", "", text.lower())
        match = _MOVE_RE.match(norm)
        if not match:
            return None, "走法格式错误，请输入如 b2e2 的走法（列 a-i，行 0-9）"
        fc = COL_LETTERS.index(match.group(1))
        fr = int(match.group(2))
        tc = COL_LETTERS.index(match.group(3))
        tr = int(match.group(4))
        piece = self.board.grid[fr][fc]
        if piece is None:
            return None, "起点没有棋子"
        mover_side = self.side_of_player(self.current_player)
        if side_of(piece) != mover_side:
            return None, "这不是你的棋子（未轮到该方走棋）"
        if not self._is_valid_move(fr, fc, tr, tc):
            return None, self._explain_illegal(fr, fc, tr, tc)
        return (fr, fc, tr, tc), None

    def apply_move(self, move):
        fr, fc, tr, tc = move
        grid = self.board.grid
        captured = grid[tr][tc]
        prev_plies = self.no_capture_plies
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        self.no_capture_plies = 0 if captured is not None else prev_plies + 1
        return (captured, prev_plies)

    def revert_move(self, record):
        fr, fc, tr, tc = record.move
        captured, prev_plies = record.undo_info
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured
        self.no_capture_plies = prev_plies

    def format_move(self, move):
        fr, fc, tr, tc = move
        return f"{COL_LETTERS[fc]}{fr}{COL_LETTERS[tc]}{tr}"

    def check_outcome(self, move):
        mover = self.side_of_player(self.current_player)
        opp = opposite(mover)
        if not self._has_legal_moves(opp):
            reason = "将死" if in_check(self.board.grid, opp) else "困毙（无子可动判负）"
            return (self.current_player, reason)
        if self.no_capture_plies >= self.DRAW_PLIES:
            return (None, "长时间无吃子，和棋")
        return None

    def describe_move_effects(self, move):
        mover = self.side_of_player(self.current_player)
        if in_check(self.board.grid, opposite(mover)):
            return "将军！"
        return ""

    def handle_extra_command(self, command):
        if command in ("tip", "提示"):
            if len(self.history) < 10:
                return "提示功能在对局进行到第10手之后（最后阶段）开放。"
            return self.get_tip()
        return None

    # ------------------------------------------------------------ minimax (tips only)
    def evaluate(self):
        """Static evaluation from Red's perspective: material plus soldier river-crossing bonus."""
        score = 0
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None:
                    continue
                side = side_of(piece)
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P" and crossed_river(r, side):
                    value += 15
                score += value if side == RED else -value
        return score

    def _minimax(self, side, depth, alpha, beta):
        if depth == 0:
            return self.evaluate()
        moves = self.legal_moves(side)
        if not moves:
            return -MATE_SCORE if side == RED else MATE_SCORE
        grid = self.board.grid
        if side == RED:
            value = -INF
            for fr, fc, tr, tc in moves:
                piece = grid[fr][fc]
                captured = grid[tr][tc]
                grid[tr][tc] = piece
                grid[fr][fc] = None
                try:
                    score = self._minimax(BLACK, depth - 1, alpha, beta)
                finally:
                    grid[fr][fc] = piece
                    grid[tr][tc] = captured
                value = max(value, score)
                alpha = max(alpha, value)
                if alpha >= beta:
                    break
            return value
        value = INF
        for fr, fc, tr, tc in moves:
            piece = grid[fr][fc]
            captured = grid[tr][tc]
            grid[tr][tc] = piece
            grid[fr][fc] = None
            try:
                score = self._minimax(RED, depth - 1, alpha, beta)
            finally:
                grid[fr][fc] = piece
                grid[tr][tc] = captured
            value = min(value, score)
            beta = min(beta, value)
            if alpha >= beta:
                break
        return value

    def get_tip(self):
        """Suggest a move using minimax (depth 2 plies). Used only for tips, never for AI play."""
        side = self.side_of_player(self.current_player)
        moves = self.legal_moves(side)
        if not moves:
            return "当前没有合法走法。"
        grid = self.board.grid
        best_move = None
        best_score = None
        for fr, fc, tr, tc in moves:
            piece = grid[fr][fc]
            captured = grid[tr][tc]
            grid[tr][tc] = piece
            grid[fr][fc] = None
            try:
                score = self._minimax(opposite(side), 1, -INF, INF)
            finally:
                grid[fr][fc] = piece
                grid[tr][tc] = captured
            if best_score is None or (side == RED and score > best_score) or (side == BLACK and score < best_score):
                best_score = score
                best_move = (fr, fc, tr, tc)
        fr, fc, tr, tc = best_move
        name = (RED_NAMES if side == RED else BLACK_NAMES)[grid[fr][fc].upper() if side == RED else grid[fr][fc]]
        return (f"提示（极小化极大算法，深度2）: 推荐 {name} {self.format_move(best_move)}，"
                f"局面评估(红方视角) {best_score}")

    # ------------------------------------------------------------ rendering
    def render(self):
        style = self.board_style()
        header = (f"{self.GAME_NAME} 对局 #{self.game_id}  "
                  f"红方(先手): {self.player1.name}  黑方: {self.player2.name}")
        side = self.side_of_player(self.current_player)
        side_label = "红方" if side == RED else "黑方"
        return (f"{header}\n{self.board.render(style)}\n"
                f"当前走棋: {self.current_player.name}（{side_label}，第 {len(self.history) + 1} 手）")
