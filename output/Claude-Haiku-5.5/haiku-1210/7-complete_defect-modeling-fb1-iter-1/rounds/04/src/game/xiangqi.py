"""Chinese chess (xiangqi) board, 16-piece movement rules and minimax tactical tips."""
import re
from dataclasses import dataclass

from game.base import BaseGame

ROWS = 10
COLUMNS = 9
TIP_MIN_MOVES = 10
SEARCH_DEPTH = 2
MATE_SCORE = 100000
SPACING = {"compact": " ", "standard": "  ", "expanded": "   "}

RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵"}
BLACK_NAMES = {"k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒"}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}


@dataclass
class TacticalTip:
    suggestion: str
    evaluation_score: float
    search_depth: int


def _coordinate_text(row, col):
    return "%s%d" % (chr(ord("a") + col), row)


class XiangqiBoard:
    """10x9 board. grid[row][col]: row 0 = Black's back rank, row 9 = Red's back rank.

    Piece codes: uppercase = Red, lowercase = Black; K king, A advisor, E elephant,
    H horse, R chariot, C cannon, P soldier. None = empty.
    """

    def __init__(self, setup=True):
        self.rows = ROWS
        self.columns = COLUMNS
        self.grid = [[None] * COLUMNS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        back_rank = "rheakaehr"
        for col, piece in enumerate(back_rank):
            self.grid[0][col] = piece
            self.grid[9][col] = piece.upper()
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    @staticmethod
    def symbol(piece):
        if piece is None:
            return "+"
        if piece.isupper():
            return RED_NAMES.get(piece, piece)
        return BLACK_NAMES.get(piece, piece)

    def render(self, style="standard"):
        sep = SPACING.get(style, SPACING["standard"])
        lines = ["   " + sep.join("abcdefghi")]
        for row in range(ROWS):
            cells = [self.symbol(self.grid[row][col]) for col in range(COLUMNS)]
            lines.append("%2d " % row + sep.join(cells))
            if row == 4:
                lines.append("   楚河" + "~" * 12 + "汉界")
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ----- helpers -----
    @staticmethod
    def _color(piece):
        return "red" if piece.isupper() else "black"

    def _side_color(self, index=None):
        if index is None:
            index = self.current_index
        return "red" if index == 0 else "black"

    def side_label(self, index):
        return "红方" if index == 0 else "黑方"

    @staticmethod
    def _in_bounds(row, col):
        return 0 <= row < ROWS and 0 <= col < COLUMNS

    @staticmethod
    def _in_palace(row, col, color):
        if not (3 <= col <= 5):
            return False
        if color == "red":
            return 7 <= row <= 9
        return 0 <= row <= 2

    @staticmethod
    def _on_own_side(row, color):
        if color == "red":
            return row >= 5
        return row <= 4

    @staticmethod
    def _crossed_river(row, color):
        if color == "red":
            return row <= 4
        return row >= 5

    def _count_between(self, from_row, from_col, to_row, to_col):
        """Number of pieces strictly between two squares on the same rank or file."""
        grid = self.board.grid
        if from_row == to_row:
            low, high = sorted((from_col, to_col))
            return sum(1 for col in range(low + 1, high) if grid[from_row][col] is not None)
        if from_col == to_col:
            low, high = sorted((from_row, to_row))
            return sum(1 for row in range(low + 1, high) if grid[row][from_col] is not None)
        return -1

    def find_king(self, color):
        target = "K" if color == "red" else "k"
        for row in range(ROWS):
            for col in range(COLUMNS):
                if self.board.grid[row][col] == target:
                    return row, col
        return None

    # ----- movement rules -----
    def _is_pseudo_legal(self, from_row, from_col, to_row, to_col):
        """Movement rule check for one of the 16 pieces, ignoring self-check."""
        grid = self.board.grid
        if not (self._in_bounds(from_row, from_col) and self._in_bounds(to_row, to_col)):
            return False
        piece = grid[from_row][from_col]
        if piece is None or (from_row, from_col) == (to_row, to_col):
            return False
        target = grid[to_row][to_col]
        color = self._color(piece)
        if target is not None and self._color(target) == color:
            return False
        kind = piece.upper()
        d_row = to_row - from_row
        d_col = to_col - from_col
        abs_r, abs_c = abs(d_row), abs(d_col)

        if kind == "K":
            return self._in_palace(to_row, to_col, color) and abs_r + abs_c == 1
        if kind == "A":
            return self._in_palace(to_row, to_col, color) and abs_r == 1 and abs_c == 1
        if kind == "E":
            if abs_r != 2 or abs_c != 2:
                return False
            if not self._on_own_side(to_row, color):
                return False
            return grid[from_row + d_row // 2][from_col + d_col // 2] is None
        if kind == "H":
            if not ((abs_r == 2 and abs_c == 1) or (abs_r == 1 and abs_c == 2)):
                return False
            if abs_r == 2:
                leg_row, leg_col = from_row + d_row // 2, from_col
            else:
                leg_row, leg_col = from_row, from_col + d_col // 2
            return grid[leg_row][leg_col] is None
        if kind == "R":
            return (d_row == 0 or d_col == 0) and \
                self._count_between(from_row, from_col, to_row, to_col) == 0
        if kind == "C":
            if d_row != 0 and d_col != 0:
                return False
            between = self._count_between(from_row, from_col, to_row, to_col)
            return between == 0 if target is None else between == 1
        if kind == "P":
            forward = -1 if color == "red" else 1
            if d_row == forward and d_col == 0:
                return True
            return self._crossed_river(from_row, color) and d_row == 0 and abs_c == 1
        return False

    def is_in_check(self, color):
        king = self.find_king(color)
        if king is None:
            return False
        king_row, king_col = king
        enemy = "black" if color == "red" else "red"
        enemy_king = self.find_king(enemy)
        if enemy_king is not None and enemy_king[1] == king_col:
            if self._count_between(enemy_king[0], enemy_king[1], king_row, king_col) == 0:
                return True
        for row in range(ROWS):
            for col in range(COLUMNS):
                piece = self.board.grid[row][col]
                if piece is not None and self._color(piece) == enemy:
                    if self._is_pseudo_legal(row, col, king_row, king_col):
                        return True
        return False

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not self._is_pseudo_legal(from_row, from_col, to_row, to_col):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        captured = grid[to_row][to_col]
        color = self._color(piece)
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        try:
            return not self.is_in_check(color)
        finally:
            grid[from_row][from_col] = piece
            grid[to_row][to_col] = captured

    def _legal_moves(self, color):
        moves = []
        grid = self.board.grid
        for row in range(ROWS):
            for col in range(COLUMNS):
                piece = grid[row][col]
                if piece is None or self._color(piece) != color:
                    continue
                for to_row in range(ROWS):
                    for to_col in range(COLUMNS):
                        if self._is_valid_move(row, col, to_row, to_col):
                            moves.append((row, col, to_row, to_col))
        return moves

    # ----- battle flow -----
    def _apply(self, text):
        match = None
        if isinstance(text, str):
            match = re.fullmatch(r"\s*([a-iA-I])(\d)\s*([a-iA-I])(\d)\s*", text)
        if not match:
            return False, "走法格式错误，请输入如 b7b0 的走法（列a-i，行0-9）", None
        from_col = ord(match.group(1).lower()) - ord("a")
        from_row = int(match.group(2))
        to_col = ord(match.group(3).lower()) - ord("a")
        to_row = int(match.group(4))
        token = _coordinate_text(from_row, from_col) + _coordinate_text(to_row, to_col)[0:1] \
            + _coordinate_text(to_row, to_col)[1:]
        token = "%s%d%s%d" % (match.group(1).lower(), from_row, match.group(3).lower(), to_row)

        grid = self.board.grid
        piece = grid[from_row][from_col]
        mover_color = self._side_color()
        if piece is None:
            return False, "起点没有棋子", None
        if self._color(piece) != mover_color:
            return False, "只能移动己方棋子", None
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False, "该走法不符合规则，或会导致己方被将军", None

        captured = grid[to_row][to_col]
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        self._push(token, {"fr": from_row, "fc": from_col, "tr": to_row, "tc": to_col,
                           "piece": piece, "captured": captured})
        enemy = "black" if mover_color == "red" else "red"
        message = "%s %s" % (RED_NAMES.get(piece.upper()) if mover_color == "red"
                             else BLACK_NAMES.get(piece), token)
        if captured is not None and captured.upper() == "K":
            self.winner = self.current_player()
            message = "吃掉将帅，%s 获胜！" % self.winner.name
        elif not self._legal_moves(enemy):
            self.winner = self.current_player()
            message = "对方无棋可走，%s 获胜！" % self.winner.name
        else:
            self._switch_turn()
            if self.is_in_check(enemy):
                message += "  将军！"
        return True, message, token

    def _revert(self, undo_info):
        grid = self.board.grid
        grid[undo_info["fr"]][undo_info["fc"]] = undo_info["piece"]
        grid[undo_info["tr"]][undo_info["tc"]] = undo_info["captured"]

    def render(self):
        return self.board.render(self.board_style)

    # ----- minimax tactical tips -----
    def _make_raw(self, move):
        from_row, from_col, to_row, to_col = move
        grid = self.board.grid
        captured = grid[to_row][to_col]
        grid[to_row][to_col] = grid[from_row][from_col]
        grid[from_row][from_col] = None
        return captured

    def _unmake_raw(self, move, captured):
        from_row, from_col, to_row, to_col = move
        grid = self.board.grid
        grid[from_row][from_col] = grid[to_row][to_col]
        grid[to_row][to_col] = captured

    def _evaluate(self):
        """Material and river-crossing evaluation; positive favours Red."""
        score = 0
        grid = self.board.grid
        for row in range(ROWS):
            for col in range(COLUMNS):
                piece = grid[row][col]
                if piece is None:
                    continue
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P" and self._crossed_river(row, self._color(piece)):
                    value += 10
                score += value if piece.isupper() else -value
        return score

    def _minimax(self, depth, red_to_move, alpha, beta):
        color = "red" if red_to_move else "black"
        moves = self._legal_moves(color)
        if not moves:
            return -MATE_SCORE if red_to_move else MATE_SCORE
        if depth <= 0:
            return self._evaluate()
        if red_to_move:
            best = float("-inf")
            for move in moves:
                captured = self._make_raw(move)
                score = self._minimax(depth - 1, False, alpha, beta)
                self._unmake_raw(move, captured)
                best = max(best, score)
                alpha = max(alpha, best)
                if alpha >= beta:
                    break
            return best
        best = float("inf")
        for move in moves:
            captured = self._make_raw(move)
            score = self._minimax(depth - 1, True, alpha, beta)
            self._unmake_raw(move, captured)
            best = min(best, score)
            beta = min(beta, best)
            if alpha >= beta:
                break
        return best

    def get_tactical_tip(self, depth=SEARCH_DEPTH):
        """Minimax suggestion for the side to move. Only offered from move 10 onwards.

        Returns a TacticalTip, or None when tips are not available.
        """
        if self.finished or len(self.history) < TIP_MIN_MOVES:
            return None
        mover = self._side_color()
        red_to_move = mover == "red"
        best_move = None
        best_score = None
        for move in self._legal_moves(mover):
            captured = self._make_raw(move)
            score = self._minimax(depth - 1, not red_to_move, float("-inf"), float("inf"))
            self._unmake_raw(move, captured)
            better = best_score is None or (red_to_move and score > best_score) or \
                (not red_to_move and score < best_score)
            if better:
                best_score = score
                best_move = move
        if best_move is None:
            return None
        from_row, from_col, to_row, to_col = best_move
        token = _coordinate_text(from_row, from_col) + _coordinate_text(to_row, to_col)
        score_for_mover = best_score if red_to_move else -best_score
        suggestion = "建议走法 %s，评估分数 %+.0f" % (token, score_for_mover)
        return TacticalTip(suggestion, float(score_for_mover), depth)
