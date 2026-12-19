"""Chinese Chess (Xiangqi) battle module with full move rules."""
import re

from game.base import BaseGame

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"}
PIECE_VALUES = {"K": 10000, "R": 900, "C": 450, "H": 400, "A": 200, "E": 200, "P": 100}
VALID_PIECES = set("KAEHRCPkaehrcp")
INITIAL_BACK_RANK = "RHEAKAEHR"
WIN_SCORE = 100000
TOKEN_PATTERN = re.compile(r"^([a-i])([0-9])([a-i])([0-9])$")
SPACING = {"compact": 1, "standard": 2, "expanded": 3}


def parse_xiangqi_token(token):
    """Parse a move such as 'b2b4' into (from_row, from_col, to_row, to_col)."""
    if not isinstance(token, str):
        return None
    cleaned = re.sub(r"[\s\-,]", "", token.lower())
    match = TOKEN_PATTERN.match(cleaned)
    if not match:
        return None
    from_col = ord(match.group(1)) - ord("a")
    from_row = int(match.group(2))
    to_col = ord(match.group(3)) - ord("a")
    to_row = int(match.group(4))
    return from_row, from_col, to_row, to_col


def format_xiangqi_token(from_row, from_col, to_row, to_col):
    return f"{chr(ord('a') + from_col)}{from_row}{chr(ord('a') + to_col)}{to_row}"


def color_of(piece):
    return RED if piece.isupper() else BLACK


def opponent_of(color):
    return BLACK if color == RED else RED


def piece_name(piece):
    if piece.isupper():
        return RED_NAMES[piece]
    return BLACK_NAMES[piece.upper()]


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, color):
    if not (3 <= col <= 5):
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def has_crossed_river(row, color):
    if color == RED:
        return row <= 4
    return row >= 5


def apply_copy(grid, from_row, from_col, to_row, to_col):
    new_grid = [row[:] for row in grid]
    new_grid[to_row][to_col] = new_grid[from_row][from_col]
    new_grid[from_row][from_col] = None
    return new_grid


class XiangqiBoard:
    def __init__(self, setup=True):
        self.rows = ROWS
        self.cols = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial_position()

    def setup_initial_position(self):
        for col, piece in enumerate(INITIAL_BACK_RANK):
            self.grid[0][col] = piece.lower()
            self.grid[9][col] = piece
        for col in (1, 7):
            self.grid[2][col] = "c"
            self.grid[7][col] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def is_inside(self, row, col):
        return in_bounds(row, col)

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if piece is not None and piece not in VALID_PIECES:
            raise ValueError(f"Invalid xiangqi piece: {piece}")
        self.grid[row][col] = piece

    def render(self, style="standard"):
        spacing = " " * SPACING.get(style, 2)
        lines = ["    " + "".join(chr(ord("a") + c) + spacing for c in range(COLS)).rstrip()]
        for row in range(ROWS):
            cells = []
            for col in range(COLS):
                piece = self.grid[row][col]
                text = piece_name(piece) if piece else "+"
                cells.append(text + spacing)
            lines.append(f"{row:>3} " + "".join(cells).rstrip())
            if row == 4:
                lines.append("      楚 河" + " " * 10 + "汉 界")
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    DISPLAY_NAME = "中国象棋"
    INPUT_HINT = "走法格式错误，请输入起点和终点，例如 b2b4。"

    def create_board(self):
        return XiangqiBoard()

    # ----- turn helpers -----------------------------------------------------
    def _turn_color(self):
        return RED if self.turn == 0 else BLACK

    # ----- movement rules ----------------------------------------------------
    @staticmethod
    def _count_between(grid, from_row, from_col, to_row, to_col):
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
        return count

    def _pseudo_legal(self, grid, from_row, from_col, to_row, to_col):
        """Movement pattern check only (no self-check test)."""
        if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
            return False
        if from_row == to_row and from_col == to_col:
            return False
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        target = grid[to_row][to_col]
        color = color_of(piece)
        if target is not None and color_of(target) == color:
            return False
        d_row = to_row - from_row
        d_col = to_col - from_col
        kind = piece.upper()
        if kind == "K":
            return in_palace(to_row, to_col, color) and abs(d_row) + abs(d_col) == 1
        if kind == "A":
            return in_palace(to_row, to_col, color) and abs(d_row) == 1 and abs(d_col) == 1
        if kind == "E":
            if abs(d_row) != 2 or abs(d_col) != 2:
                return False
            if (color == RED and to_row <= 4) or (color == BLACK and to_row >= 5):
                return False
            return grid[from_row + d_row // 2][from_col + d_col // 2] is None
        if kind == "H":
            if abs(d_row) == 2 and abs(d_col) == 1:
                leg_row, leg_col = from_row + d_row // 2, from_col
            elif abs(d_row) == 1 and abs(d_col) == 2:
                leg_row, leg_col = from_row, from_col + d_col // 2
            else:
                return False
            return grid[leg_row][leg_col] is None
        if kind == "R":
            if from_row != to_row and from_col != to_col:
                return False
            return self._count_between(grid, from_row, from_col, to_row, to_col) == 0
        if kind == "C":
            if from_row != to_row and from_col != to_col:
                return False
            between = self._count_between(grid, from_row, from_col, to_row, to_col)
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if color == RED else 1
            if d_row == forward and d_col == 0:
                return True
            if d_row == 0 and abs(d_col) == 1:
                return has_crossed_river(from_row, color)
            return False
        return False

    # ----- king and check logic ----------------------------------------------
    @staticmethod
    def _find_king(grid, color):
        target = "K" if color == RED else "k"
        for row in range(ROWS):
            for col in range(COLS):
                if grid[row][col] == target:
                    return row, col
        return None

    def _kings_facing(self, grid):
        red_king = self._find_king(grid, RED)
        black_king = self._find_king(grid, BLACK)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self._count_between(grid, black_king[0], black_king[1],
                                   red_king[0], red_king[1]) == 0

    def _in_check(self, grid, color):
        king = self._find_king(grid, color)
        if king is None:
            return False
        king_row, king_col = king
        for row in range(ROWS):
            for col in range(COLS):
                piece = grid[row][col]
                if piece is None or color_of(piece) == color:
                    continue
                if self._pseudo_legal(grid, row, col, king_row, king_col):
                    return True
        return self._kings_facing(grid)

    def _is_legal_on_grid(self, grid, from_row, from_col, to_row, to_col):
        if not self._pseudo_legal(grid, from_row, from_col, to_row, to_col):
            return False
        color = color_of(grid[from_row][from_col])
        new_grid = apply_copy(grid, from_row, from_col, to_row, to_col)
        return not self._in_check(new_grid, color)

    def _iter_legal_moves(self, grid, color):
        for from_row in range(ROWS):
            for from_col in range(COLS):
                piece = grid[from_row][from_col]
                if piece is None or color_of(piece) != color:
                    continue
                for to_row in range(ROWS):
                    for to_col in range(COLS):
                        if self._is_legal_on_grid(grid, from_row, from_col, to_row, to_col):
                            yield (from_row, from_col, to_row, to_col)

    def _legal_moves(self, grid, color):
        return list(self._iter_legal_moves(grid, color))

    def _has_legal_moves(self, grid, color):
        return any(True for _ in self._iter_legal_moves(grid, color))

    # ----- validation --------------------------------------------------------
    def _validation_error(self, from_row, from_col, to_row, to_col):
        if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
            return "坐标超出棋盘范围。"
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return "起点没有棋子。"
        if color_of(piece) != self._turn_color():
            return "这不是你的棋子（或不是当前行动方）。"
        target = grid[to_row][to_col]
        if target is not None and color_of(target) == color_of(piece):
            return "不能吃自己的棋子。"
        if not self._pseudo_legal(grid, from_row, from_col, to_row, to_col):
            return f"{piece_name(piece)}不能这样走。"
        if not self._is_legal_on_grid(grid, from_row, from_col, to_row, to_col):
            return "走棋后己方将帅会被照将或将帅对面，此走法非法。"
        return None

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return self._validation_error(from_row, from_col, to_row, to_col) is None

    # ----- BaseGame hooks ----------------------------------------------------
    def _normalize_input(self, text):
        if not isinstance(text, str):
            return None
        parsed = parse_xiangqi_token(text)
        if parsed is None:
            return None
        return format_xiangqi_token(*parsed)

    def _apply_move(self, token):
        parsed = parse_xiangqi_token(token)
        if parsed is None:
            return False, self.INPUT_HINT
        from_row, from_col, to_row, to_col = parsed
        error = self._validation_error(from_row, from_col, to_row, to_col)
        if error is not None:
            return False, error
        grid = self.board.grid
        moved = grid[from_row][from_col]
        captured = grid[to_row][to_col]
        self.board.place_piece(to_row, to_col, moved)
        self.board.place_piece(from_row, from_col, None)
        self._undo_state = (from_row, from_col, to_row, to_col, moved, captured, self.turn)
        self._last_mover = self.turn
        self.turn = 1 - self.turn
        message = f"{self.players[self._last_mover].name} 走子 {piece_name(moved)} {token}"
        if captured is not None:
            message += f"，吃掉{piece_name(captured)}"
        if self._in_check(self.board.grid, self._turn_color()):
            message += "。将军！"
        return True, message

    def _check_result(self):
        captured = self._undo_state[5]
        if captured is not None and captured.upper() == "K":
            return self._last_mover, "将帅被吃"
        next_color = self._turn_color()
        grid = self.board.grid
        if not self._has_legal_moves(grid, next_color):
            if self._in_check(grid, next_color):
                return self._last_mover, "将死"
            return self._last_mover, "困毙（无子可动）"
        return None

    def _undo_board(self):
        from_row, from_col, to_row, to_col, moved, captured, turn = self._undo_state
        self.board.place_piece(from_row, from_col, moved)
        self.board.place_piece(to_row, to_col, captured)
        self.turn = turn
        self._undo_state = None

    def _render_board(self):
        board_text = self.board.render(self._board_style())
        legend = f"红方(大写): {self.player1.name}    黑方(小写): {self.player2.name}"
        return board_text + "\n" + legend

    def _side_label(self, index):
        return "红方" if index == 0 else "黑方"

    # ----- evaluation and minimax tips --------------------------------------
    @staticmethod
    def _evaluate(grid, root):
        score = 0
        for row in range(ROWS):
            for col in range(COLS):
                piece = grid[row][col]
                if piece is None:
                    continue
                color = color_of(piece)
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P" and has_crossed_river(row, color):
                    value += 60
                score += value if color == root else -value
        return score

    def _minimax(self, grid, color, depth, root):
        moves = self._legal_moves(grid, color)
        if not moves:
            return -WIN_SCORE if color == root else WIN_SCORE
        if depth == 0:
            return self._evaluate(grid, root)
        opponent = opponent_of(color)
        scores = [
            self._minimax(apply_copy(grid, *move), opponent, depth - 1, root)
            for move in moves
        ]
        return max(scores) if color == root else min(scores)

    def _tip(self):
        if self.finished:
            return "对局已经结束。"
        color = self._turn_color()
        grid = self.board.grid
        moves = self._legal_moves(grid, color)
        if not moves:
            return "当前没有可行走法。"
        best_move = None
        best_score = None
        for move in moves:
            child = apply_copy(grid, *move)
            score = self._minimax(child, opponent_of(color), 1, color)
            if best_score is None or score > best_score:
                best_move = move
                best_score = score
        token = format_xiangqi_token(*best_move)
        return f"提示（极小化极大，深度2）：建议走法 {token}，评估分 {best_score}"
