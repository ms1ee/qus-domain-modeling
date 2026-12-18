"""Chinese chess (Xiangqi) board, the 16-piece movement rule engine and battle flow."""

from game.base_game import BaseGame
from game.display import render_grid

XIANGQI_ROWS = 10
XIANGQI_COLS = 9
XIANGQI_FILES = "abcdefghi"
DIGITS = "0123456789"
MAX_MOVES = 300
MATE_SCORE = 100000

# Row 0 is Black's back rank, row 9 is Red's back rank.
INITIAL_LAYOUT = (
    "rheakaehr",
    ".........",
    ".c.....c.",
    "p.p.p.p.p",
    ".........",
    ".........",
    "P.P.P.P.P",
    ".C.....C.",
    ".........",
    "RHEAKAEHR",
)

PIECE_SYMBOLS = {
    "K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵",
    "k": "將", "a": "士", "e": "象", "h": "馬", "r": "車", "c": "砲", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}


def is_red(piece):
    return piece.isupper()


def in_bounds(row, col):
    return 0 <= row < XIANGQI_ROWS and 0 <= col < XIANGQI_COLS


def in_palace(row, col, red):
    rows = (7, 8, 9) if red else (0, 1, 2)
    return row in rows and 3 <= col <= 5


def crossed_river(row, red):
    return row <= 4 if red else row >= 5


def count_between(grid, fr, fc, tr, tc):
    """Count pieces strictly between two squares on the same row or column."""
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


def can_move_pattern(grid, fr, fc, tr, tc):
    """Movement rule engine: whether the piece on (fr, fc) may move to (tr, tc)
    ignoring whether it leaves its own general in check."""
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    if (fr, fc) == (tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    red = is_red(piece)
    if target is not None and is_red(target) == red:
        return False

    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()

    if kind == "K":
        return in_palace(tr, tc, red) and adr + adc == 1
    if kind == "A":
        return in_palace(tr, tc, red) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if red and tr < 5:
            return False
        if not red and tr > 4:
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if (adr, adc) == (2, 1):
            leg_r, leg_c = fr + dr // 2, fc
        elif (adr, adc) == (1, 2):
            leg_r, leg_c = fr, fc + dc // 2
        else:
            return False
        return grid[leg_r][leg_c] is None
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
        forward = -1 if red else 1
        if dr == forward and dc == 0:
            return True
        if dr == 0 and adc == 1:
            return crossed_river(fr, red)
        return False
    return False


def parse_move_text(text):
    """Parse a move such as 'b9c7' into (from_row, from_col, to_row, to_col), or None."""
    if not isinstance(text, str):
        return None
    token = text.strip().lower()
    if len(token) != 4:
        return None
    from_file, from_rank, to_file, to_rank = token[0], token[1], token[2], token[3]
    if from_file not in XIANGQI_FILES or to_file not in XIANGQI_FILES:
        return None
    if from_rank not in DIGITS or to_rank not in DIGITS:
        return None
    return (
        int(from_rank),
        XIANGQI_FILES.index(from_file),
        int(to_rank),
        XIANGQI_FILES.index(to_file),
    )


def format_move(fr, fc, tr, tc):
    return f"{XIANGQI_FILES[fc]}{fr}{XIANGQI_FILES[tc]}{tr}"


class XiangqiBoard:
    def __init__(self):
        self.grid = [[None] * XIANGQI_COLS for _ in range(XIANGQI_ROWS)]
        self.setup_initial_position()

    def setup_initial_position(self):
        for r, line in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def pieces(self):
        for r in range(XIANGQI_ROWS):
            for c in range(XIANGQI_COLS):
                piece = self.grid[r][c]
                if piece is not None:
                    yield r, c, piece

    def find_general(self, red):
        target = "K" if red else "k"
        for r, c, piece in self.pieces():
            if piece == target:
                return r, c
        return None


class XiangqiGame(BaseGame):
    game_type = "xiangqi"
    command_help = (
        "命令: 输入走法如 b9c7（起点列行 终点列行） | undo 撤销上一手 | "
        "forfeit 认输 | tip 局势提示 | save 保存并退出 | help 帮助"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ----------------------------------------------------------- basics
    def side_name(self, side):
        return "红方" if side == 0 else "黑方"

    def render(self):
        cells = [
            [PIECE_SYMBOLS[p] if p is not None else "+" for p in row]
            for row in self.board.grid
        ]
        row_labels = [str(r) for r in range(XIANGQI_ROWS)]
        col_labels = list(XIANGQI_FILES)
        river = "        楚 河                汉 界"
        return render_grid(
            cells,
            row_labels,
            col_labels,
            style=self.display_style,
            after_row={4: river},
        )

    # ------------------------------------------------------ check detection
    def generals_face_each_other(self):
        red_pos = self.board.find_general(True)
        black_pos = self.board.find_general(False)
        if red_pos is None or black_pos is None:
            return False
        if red_pos[1] != black_pos[1]:
            return False
        return count_between(self.board.grid, red_pos[0], red_pos[1], black_pos[0], black_pos[1]) == 0

    def is_in_check(self, red):
        grid = self.board.grid
        general = self.board.find_general(red)
        if general is None:
            # No general on the board means there is nothing to attack.
            return False
        gr, gc = general
        for r, c, piece in self.board.pieces():
            if is_red(piece) != red and can_move_pattern(grid, r, c, gr, gc):
                return True
        return self.generals_face_each_other()

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
            return False
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        if not can_move_pattern(grid, from_row, from_col, to_row, to_col):
            return False
        red = is_red(piece)
        captured = grid[to_row][to_col]
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        try:
            legal = not self.is_in_check(red)
        finally:
            grid[from_row][from_col] = piece
            grid[to_row][to_col] = captured
        return legal

    def generate_legal_moves(self, red):
        moves = []
        for r, c, piece in list(self.board.pieces()):
            if is_red(piece) != red:
                continue
            for tr in range(XIANGQI_ROWS):
                for tc in range(XIANGQI_COLS):
                    if self._is_valid_move(r, c, tr, tc):
                        moves.append((r, c, tr, tc))
        return moves

    def has_legal_move(self, red):
        for r, c, piece in list(self.board.pieces()):
            if is_red(piece) != red:
                continue
            for tr in range(XIANGQI_ROWS):
                for tc in range(XIANGQI_COLS):
                    if self._is_valid_move(r, c, tr, tc):
                        return True
        return False

    # ------------------------------------------------------- evaluation
    def _apply_raw(self, move):
        fr, fc, tr, tc = move
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        return piece, captured

    def _revert_raw(self, move, undo):
        fr, fc, tr, tc = move
        piece, captured = undo
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured

    def evaluate(self):
        """Material and river-crossing evaluation from Red's point of view."""
        score = 0
        for r, c, piece in self.board.pieces():
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P" and crossed_river(r, is_red(piece)):
                value += 15
            score += value if is_red(piece) else -value
        return score

    def minimax(self, depth, red_to_move, alpha, beta):
        if depth == 0:
            return self.evaluate()
        moves = self.generate_legal_moves(red_to_move)
        if not moves:
            return -MATE_SCORE if red_to_move else MATE_SCORE
        if red_to_move:
            best = float("-inf")
            for move in moves:
                undo = self._apply_raw(move)
                value = self.minimax(depth - 1, False, alpha, beta)
                self._revert_raw(move, undo)
                best = max(best, value)
                alpha = max(alpha, best)
                if beta <= alpha:
                    break
            return best
        best = float("inf")
        for move in moves:
            undo = self._apply_raw(move)
            value = self.minimax(depth - 1, True, alpha, beta)
            self._revert_raw(move, undo)
            best = min(best, value)
            beta = min(beta, best)
            if beta <= alpha:
                break
        return best

    def best_move(self, red, depth=2):
        best = None
        best_value = None
        for move in self.generate_legal_moves(red):
            undo = self._apply_raw(move)
            value = self.minimax(depth - 1, not red, float("-inf"), float("inf"))
            self._revert_raw(move, undo)
            if best_value is None or (red and value > best_value) or (not red and value < best_value):
                best, best_value = move, value
        return best, best_value

    def show_tip(self):
        """Minimax-based tip (depth 2) for the side to move; not used for AI play."""
        if self.finished:
            return
        red = self.side == 0
        move, value = self.best_move(red, depth=2)
        if move is None:
            print("当前没有合法走法。")
            return
        text = format_move(*move)
        print(f"提示：建议走法 {text}（红方视角局势评估 {value}）。")

    # ------------------------------------------------------------- moves
    def try_move_text(self, text):
        parsed = parse_move_text(text)
        if parsed is None:
            return False, "走法格式错误，请输入如 b9c7 的走法（列 a-i，行 0-9）。"
        fr, fc, tr, tc = parsed
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False, "起点没有棋子。"
        mover = self.side
        red_mover = mover == 0
        if is_red(piece) != red_mover:
            return False, "这不是你的棋子。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "该走法不符合规则，或会使己方将帅陷入被将军状态。"

        undo = self._apply_raw((fr, fc, tr, tc))
        self._commit_move(format_move(fr, fc, tr, tc), (fr, fc, tr, tc, undo[0], undo[1]), mover)

        opponent_red = not red_mover
        if len(self.history) >= MAX_MOVES:
            self._finish(None, "move_limit")
            return True, "已达到回合上限，和棋。"
        if not self.has_legal_move(opponent_red):
            if self.is_in_check(opponent_red):
                self._finish(mover, "checkmate")
                return True, f"将死！{self.players[mover].name} 获胜。"
            self._finish(mover, "stalemate")
            return True, f"对方无子可动（困毙），{self.players[mover].name} 获胜。"
        if self.is_in_check(opponent_red):
            return True, "将军！"
        return True, ""

    def revert_move(self, undo_data):
        fr, fc, tr, tc, piece, captured = undo_data
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured
