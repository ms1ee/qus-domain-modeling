"""Chinese chess (xiangqi) on a 9x10 board with full piece movement rules."""
import re

from game.base import BaseGame

ROWS = 10
COLS = 9
RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒"}
PIECE_CODES = "KAEHRCP"
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
WIN_SCORE = 100000
SEARCH_DEPTH = 2
FILE_LETTERS = "abcdefghi"
SPACING = {"compact": " ", "standard": "  ", "expanded": "   "}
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
_MOVE_PATTERN = re.compile(r"^([a-iA-I])(\d)[-\s]?([a-iA-I])(\d)$")


class XiangqiBoard:
    """10x9 grid. grid[row][col] is None or a piece code.

    Row 0 is Black's back rank, row 9 is Red's back rank.
    Uppercase codes are Red, lowercase codes are Black.
    """

    def __init__(self, empty=False):
        self.rows = ROWS
        self.cols = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if not empty:
            self.setup_initial_layout()

    def setup_initial_layout(self):
        for row, layout in enumerate(INITIAL_LAYOUT):
            for col, char in enumerate(layout):
                self.grid[row][col] = None if char == "." else char

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError("坐标越界")
        if piece is None:
            self.grid[row][col] = None
            return
        if not isinstance(piece, str) or len(piece) != 1 or piece.upper() not in PIECE_CODES:
            raise ValueError(f"无效棋子代码: {piece!r}")
        self.grid[row][col] = piece

    @staticmethod
    def _cell_text(piece):
        if piece is None:
            return "·"
        if piece.isupper():
            return RED_NAMES[piece]
        return BLACK_NAMES[piece]

    def render(self, style="standard"):
        sep = SPACING.get(style, SPACING["standard"])
        lines = ["   " + sep.join(FILE_LETTERS)]
        river_width = 9 + 8 * len(sep) - 4
        for row in range(ROWS):
            cells = [self._cell_text(self.grid[row][col]) for col in range(COLS)]
            lines.append(f"{row:>2} " + sep.join(cells))
            if row == 4:
                lines.append("   楚河" + " " * river_width + "汉界")
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    TITLE = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ------------------------------------------------------- geometry
    def _in_palace(self, row, col, red):
        if not 3 <= col <= 5:
            return False
        return 7 <= row <= 9 if red else 0 <= row <= 2

    def _own_side(self, row, red):
        return row >= 5 if red else row <= 4

    def _count_between(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        count = 0
        if from_row == to_row:
            step = 1 if to_col > from_col else -1
            for col in range(from_col + step, to_col, step):
                if grid[from_row][col] is not None:
                    count += 1
        elif from_col == to_col:
            step = 1 if to_row > from_row else -1
            for row in range(from_row + step, to_row, step):
                if grid[row][from_col] is not None:
                    count += 1
        else:
            return -1
        return count

    def _find_piece(self, code):
        for row in range(ROWS):
            for col in range(COLS):
                if self.board.grid[row][col] == code:
                    return row, col
        return None

    def _generals_face(self):
        red_general = self._find_piece("K")
        black_general = self._find_piece("k")
        if red_general is None or black_general is None:
            return False
        if red_general[1] != black_general[1]:
            return False
        col = red_general[1]
        low, high = sorted((red_general[0], black_general[0]))
        return all(self.board.grid[row][col] is None for row in range(low + 1, high))

    # ---------------------------------------------------- movement rules
    def _pseudo_legal(self, from_row, from_col, to_row, to_col):
        """Piece movement rules only (no check/flying-general test)."""
        if not (self.board.in_bounds(from_row, from_col)
                and self.board.in_bounds(to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        target = grid[to_row][to_col]
        red = piece.isupper()
        if target is not None and target.isupper() == red:
            return False
        d_row = to_row - from_row
        d_col = to_col - from_col
        abs_row = abs(d_row)
        abs_col = abs(d_col)
        kind = piece.upper()

        if kind == "K":
            return self._in_palace(to_row, to_col, red) and abs_row + abs_col == 1
        if kind == "A":
            return self._in_palace(to_row, to_col, red) and abs_row == 1 and abs_col == 1
        if kind == "E":
            if abs_row != 2 or abs_col != 2:
                return False
            if not self._own_side(to_row, red):
                return False
            return grid[from_row + d_row // 2][from_col + d_col // 2] is None
        if kind == "H":
            if (abs_row, abs_col) == (2, 1):
                leg_row, leg_col = from_row + d_row // 2, from_col
            elif (abs_row, abs_col) == (1, 2):
                leg_row, leg_col = from_row, from_col + d_col // 2
            else:
                return False
            return grid[leg_row][leg_col] is None
        if kind == "R":
            if from_row != to_row and from_col != to_col:
                return False
            return self._count_between(from_row, from_col, to_row, to_col) == 0
        if kind == "C":
            if from_row != to_row and from_col != to_col:
                return False
            between = self._count_between(from_row, from_col, to_row, to_col)
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if red else 1
            if d_row == forward and abs_col == 0:
                return True
            if d_row == 0 and abs_col == 1:
                return from_row <= 4 if red else from_row >= 5
            return False
        return False

    def _in_check(self, red):
        """True if the general of the given color is attacked or the generals face."""
        general = self._find_piece("K" if red else "k")
        if general is None:
            return False
        gen_row, gen_col = general
        grid = self.board.grid
        for row in range(ROWS):
            for col in range(COLS):
                piece = grid[row][col]
                if piece is None or piece.isupper() == red:
                    continue
                if self._pseudo_legal(row, col, gen_row, gen_col):
                    return True
        return self._generals_face()

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Legal move check for one piece (does not check whose turn it is)."""
        if not self._pseudo_legal(from_row, from_col, to_row, to_col):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        captured = grid[to_row][to_col]
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        try:
            legal = not self._in_check(piece.isupper())
        finally:
            grid[from_row][from_col] = piece
            grid[to_row][to_col] = captured
        return legal

    # ------------------------------------------------- search helpers
    def _legal_moves(self, red_turn):
        moves = []
        grid = self.board.grid
        for from_row in range(ROWS):
            for from_col in range(COLS):
                piece = grid[from_row][from_col]
                if piece is None or piece.isupper() != red_turn:
                    continue
                for to_row in range(ROWS):
                    for to_col in range(COLS):
                        if self._is_valid_move(from_row, from_col, to_row, to_col):
                            moves.append((from_row, from_col, to_row, to_col))
        return moves

    def _apply_raw(self, move):
        from_row, from_col, to_row, to_col = move
        grid = self.board.grid
        captured = grid[to_row][to_col]
        grid[to_row][to_col] = grid[from_row][from_col]
        grid[from_row][from_col] = None
        return captured

    def _revert_raw(self, move, captured):
        from_row, from_col, to_row, to_col = move
        grid = self.board.grid
        grid[from_row][from_col] = grid[to_row][to_col]
        grid[to_row][to_col] = captured

    def _evaluate(self, root_red):
        """Material score with a small advancement bonus, from root_red's perspective."""
        score = 0
        for row in range(ROWS):
            for col in range(COLS):
                piece = self.board.grid[row][col]
                if piece is None:
                    continue
                value = PIECE_VALUES[piece.upper()]
                if piece.upper() == "P":
                    crossed = row <= 4 if piece.isupper() else row >= 5
                    if crossed:
                        value += 10
                score += value if piece.isupper() else -value
        return score if root_red else -score

    def _minimax(self, depth, red_turn, root_red, alpha=-WIN_SCORE * 10,
                 beta=WIN_SCORE * 10):
        if self._find_piece("K") is None:
            return -WIN_SCORE if root_red else WIN_SCORE
        if self._find_piece("k") is None:
            return WIN_SCORE if root_red else -WIN_SCORE
        if depth == 0:
            return self._evaluate(root_red)
        moves = self._legal_moves(red_turn)
        if not moves:
            if self._in_check(red_turn):
                return -WIN_SCORE if red_turn == root_red else WIN_SCORE
            return 0
        maximizing = red_turn == root_red
        if maximizing:
            value = -WIN_SCORE * 10
            for move in moves:
                captured = self._apply_raw(move)
                try:
                    score = self._minimax(depth - 1, not red_turn, root_red, alpha, beta)
                finally:
                    self._revert_raw(move, captured)
                value = max(value, score)
                alpha = max(alpha, value)
                if beta <= alpha:
                    break
            return value
        value = WIN_SCORE * 10
        for move in moves:
            captured = self._apply_raw(move)
            try:
                score = self._minimax(depth - 1, not red_turn, root_red, alpha, beta)
            finally:
                self._revert_raw(move, captured)
            value = min(value, score)
            beta = min(beta, value)
            if beta <= alpha:
                break
        return value

    def suggest_move(self):
        """Tip only: minimax search over the current position (never used for AI moves)."""
        red_turn = self._is_player1_turn()
        best_move = None
        best_score = None
        for move in self._legal_moves(red_turn):
            captured = self._apply_raw(move)
            try:
                score = self._minimax(SEARCH_DEPTH - 1, not red_turn, red_turn)
            finally:
                self._revert_raw(move, captured)
            if best_score is None or score > best_score:
                best_score = score
                best_move = move
        if best_move is None:
            return None
        return self.format_move({"fr": best_move[0], "fc": best_move[1],
                                 "tr": best_move[2], "tc": best_move[3]})

    # ---------------------------------------------------- rule hooks
    def parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = _MOVE_PATTERN.match(text.strip())
        if not match:
            return None
        from_col = FILE_LETTERS.index(match.group(1).lower())
        from_row = int(match.group(2))
        to_col = FILE_LETTERS.index(match.group(3).lower())
        to_row = int(match.group(4))
        return from_row, from_col, to_row, to_col

    def validate_and_apply(self, move):
        if move is None:
            return None
        from_row, from_col, to_row, to_col = move
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return None
        if piece.isupper() != self._is_player1_turn():
            return None
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return None
        captured = grid[to_row][to_col]
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        return {"fr": from_row, "fc": from_col, "tr": to_row, "tc": to_col,
                "piece": piece, "captured": captured}

    def revert_move(self, record):
        grid = self.board.grid
        grid[record["fr"]][record["fc"]] = record["piece"]
        grid[record["tr"]][record["tc"]] = record["captured"]

    def format_move(self, record):
        return (f"{FILE_LETTERS[record['fc']]}{record['fr']}"
                f"{FILE_LETTERS[record['tc']]}{record['tr']}")

    def is_win(self, record):
        captured = record["captured"]
        return captured is not None and captured.upper() == "K"

    def side_label(self, player):
        return "红方" if self._is_player1(player) else "黑方"

    def after_move(self, record):
        mover_red = record["piece"].isupper()
        if self._in_check(not mover_red):
            print("将军！")

    def render(self):
        return self.board.render(self._style())
