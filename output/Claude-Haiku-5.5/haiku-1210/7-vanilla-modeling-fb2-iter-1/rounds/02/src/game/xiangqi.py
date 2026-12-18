"""Chinese chess (xiangqi) battle module on a 9x10 board with a rule engine."""

import re

from game.base import BattleBase

ROWS, COLS = 10, 9
FILE_LETTERS = "abcdefghi"
RED_PALACE_ROWS = (7, 8, 9)
BLACK_PALACE_ROWS = (0, 1, 2)
PALACE_COLS = (3, 4, 5)
MATE_SCORE = 100000
TIP_HISTORY_LIMIT = 10
TIP_SEARCH_DEPTH = 2
PIECE_VALUES = {"A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
CROSSED_SOLDIER_VALUE = 20
PIECE_NAMES_RED = {"K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵"}
PIECE_NAMES_BLACK = {"K": "將", "A": "士", "E": "象", "H": "馬", "R": "車", "C": "砲", "P": "卒"}
_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
_MOVE_RE = re.compile(r"^([a-i])(\d)([a-i])(\d)$")
_RESULT_CHECKMATE = "checkmate"
_RESULT_STALEMATE = "stalemate"


def is_red(piece):
    return piece is not None and piece.isupper()


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


class Evaluation:
    """Result of a minimax tip search."""

    def __init__(self, score, suggested_move, search_depth):
        self.score = score
        self.suggested_move = suggested_move
        self.search_depth = search_depth

    def __repr__(self):
        return (
            f"Evaluation(score={self.score}, suggested_move={self.suggested_move!r}, "
            f"search_depth={self.search_depth})"
        )


class XiangqiBoard:
    """grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank.

    Pieces: uppercase = Red, lowercase = Black. K king, A advisor, E elephant,
    H horse, R chariot, C cannon, P soldier. None means empty.
    """

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def place_piece(self, row, col, piece):
        if not in_bounds(row, col):
            raise ValueError(f"position out of range: ({row}, {col})")
        self.grid[row][col] = piece if piece else None

    def get_piece(self, row, col):
        return self.grid[row][col]

    def setup_initial(self):
        back_rank = "RHEAKAEHR"
        for col, code in enumerate(back_rank):
            self.grid[0][col] = code.lower()
            self.grid[9][col] = code
        for col in (1, 7):
            self.grid[2][col] = "c"
            self.grid[7][col] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def pieces(self, red):
        result = []
        for row in range(ROWS):
            for col in range(COLS):
                piece = self.grid[row][col]
                if piece is not None and piece.isupper() == red:
                    result.append((row, col, piece))
        return result

    def find_king(self, red):
        code = "K" if red else "k"
        for row in range(ROWS):
            for col in range(COLS):
                if self.grid[row][col] == code:
                    return row, col
        return None

    def snapshot(self):
        return [row[:] for row in self.grid]

    def restore(self, snapshot):
        self.grid = [row[:] for row in snapshot]


class XiangqiGame(BattleBase):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    SIDE_LABELS = ("红方", "黑方")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.board.setup_initial()
        self.evaluations = []
        self.check_count = 0
        self.stalemate_detected = False

    # ------------------------------------------------------------------
    # geometry helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _in_palace(row, col, red):
        if col not in PALACE_COLS:
            return False
        rows = RED_PALACE_ROWS if red else BLACK_PALACE_ROWS
        return row in rows

    def _count_between(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        count = 0
        if from_row == to_row:
            step = 1 if to_col > from_col else -1
            for col in range(from_col + step, to_col, step):
                if grid[from_row][col] is not None:
                    count += 1
        else:
            step = 1 if to_row > from_row else -1
            for row in range(from_row + step, to_row, step):
                if grid[row][from_col] is not None:
                    count += 1
        return count

    # ------------------------------------------------------------------
    # movement rule engine
    # ------------------------------------------------------------------
    def _can_move_by_rule(self, from_row, from_col, to_row, to_col):
        """Piece movement rules only (no self-check test)."""
        if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
            return False
        if from_row == to_row and from_col == to_col:
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        target = grid[to_row][to_col]
        if target is not None and is_red(target) == is_red(piece):
            return False

        red = piece.isupper()
        kind = piece.upper()
        d_row = to_row - from_row
        d_col = to_col - from_col
        abs_row, abs_col = abs(d_row), abs(d_col)

        if kind == "K":
            return self._in_palace(to_row, to_col, red) and abs_row + abs_col == 1
        if kind == "A":
            return self._in_palace(to_row, to_col, red) and abs_row == 1 and abs_col == 1
        if kind == "E":
            if abs_row != 2 or abs_col != 2:
                return False
            if (red and to_row < 5) or ((not red) and to_row > 4):
                return False
            return grid[from_row + d_row // 2][from_col + d_col // 2] is None
        if kind == "H":
            if abs_row == 2 and abs_col == 1:
                leg = (from_row + d_row // 2, from_col)
            elif abs_row == 1 and abs_col == 2:
                leg = (from_row, from_col + d_col // 2)
            else:
                return False
            return grid[leg[0]][leg[1]] is None
        if kind == "R":
            if d_row != 0 and d_col != 0:
                return False
            return self._count_between(from_row, from_col, to_row, to_col) == 0
        if kind == "C":
            if d_row != 0 and d_col != 0:
                return False
            between = self._count_between(from_row, from_col, to_row, to_col)
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if red else 1
            if d_row == forward and d_col == 0:
                return True
            crossed = from_row <= 4 if red else from_row >= 5
            return crossed and d_row == 0 and abs_col == 1
        return False

    def _kings_face(self):
        red_king = self.board.find_king(True)
        black_king = self.board.find_king(False)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        low, high = sorted((red_king[0], black_king[0]))
        for row in range(low + 1, high):
            if self.board.grid[row][red_king[1]] is not None:
                return False
        return True

    def _in_check(self, red):
        king = self.board.find_king(red)
        if king is None:
            return False
        for row, col, _ in self.board.pieces(not red):
            if self._can_move_by_rule(row, col, king[0], king[1]):
                return True
        return False

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality: piece rules plus no self-check and no facing kings."""
        if not self._can_move_by_rule(from_row, from_col, to_row, to_col):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        captured = grid[to_row][to_col]
        red = piece.isupper()
        grid[from_row][from_col] = None
        grid[to_row][to_col] = piece
        try:
            legal = not self._in_check(red) and not self._kings_face()
        finally:
            grid[to_row][to_col] = captured
            grid[from_row][from_col] = piece
        return legal

    def legal_moves(self, red):
        moves = []
        for row, col, _ in self.board.pieces(red):
            for to_row in range(ROWS):
                for to_col in range(COLS):
                    if self._can_move_by_rule(row, col, to_row, to_col) and self._is_valid_move(
                        row, col, to_row, to_col
                    ):
                        moves.append((row, col, to_row, to_col))
        return moves

    # ------------------------------------------------------------------
    # notation
    # ------------------------------------------------------------------
    @staticmethod
    def _format_move(from_row, from_col, to_row, to_col):
        return f"{FILE_LETTERS[from_col]}{from_row}{FILE_LETTERS[to_col]}{to_row}"

    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        cleaned = re.sub(r"[\s\-]", "", text).lower()
        match = _MOVE_RE.match(cleaned)
        if not match:
            return None
        from_col = FILE_LETTERS.index(match.group(1))
        from_row = int(match.group(2))
        to_col = FILE_LETTERS.index(match.group(3))
        to_row = int(match.group(4))
        return from_row, from_col, to_row, to_col

    # ------------------------------------------------------------------
    # minimax (tips only)
    # ------------------------------------------------------------------
    def _piece_worth(self, piece, row, red):
        kind = piece.upper()
        value = PIECE_VALUES.get(kind, 0)
        if kind == "P" and ((red and row <= 4) or ((not red) and row >= 5)):
            value = CROSSED_SOLDIER_VALUE
        return value

    def material_score(self):
        """Static evaluation from Red's perspective."""
        score = 0
        for row, _, piece in self.board.pieces(True):
            score += self._piece_worth(piece, row, True)
        for row, _, piece in self.board.pieces(False):
            score -= self._piece_worth(piece, row, False)
        return score

    def _make(self, move):
        from_row, from_col, to_row, to_col = move
        grid = self.board.grid
        piece = grid[from_row][from_col]
        captured = grid[to_row][to_col]
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        return piece, captured

    def _unmake(self, move, state):
        from_row, from_col, to_row, to_col = move
        piece, captured = state
        grid = self.board.grid
        grid[from_row][from_col] = piece
        grid[to_row][to_col] = captured

    def _search(self, depth, red_to_move):
        if depth == 0:
            return self.material_score()
        moves = self.legal_moves(red_to_move)
        if not moves:
            return -MATE_SCORE if red_to_move else MATE_SCORE
        if red_to_move:
            best = None
            for move in moves:
                state = self._make(move)
                score = self._search(depth - 1, False)
                self._unmake(move, state)
                if best is None or score > best:
                    best = score
            return best
        best = None
        for move in moves:
            state = self._make(move)
            score = self._search(depth - 1, True)
            self._unmake(move, state)
            if best is None or score < best:
                best = score
        return best

    def suggest_move(self, depth=TIP_SEARCH_DEPTH):
        """Minimax tip for the side to move. Keeps the last TIP_HISTORY_LIMIT evaluations."""
        red = self.side_to_move() == 0
        moves = self.legal_moves(red)
        if not moves:
            return None
        best_move = None
        best_score = None
        for move in moves:
            state = self._make(move)
            score = self._search(depth - 1, not red)
            self._unmake(move, state)
            better = best_score is None or (red and score > best_score) or ((not red) and score < best_score)
            if better:
                best_score = score
                best_move = move
        evaluation = Evaluation(best_score, self._format_move(*best_move), depth)
        self.evaluations.append(evaluation)
        if len(self.evaluations) > TIP_HISTORY_LIMIT:
            del self.evaluations[0]
        return evaluation

    # ------------------------------------------------------------------
    # BattleBase hooks
    # ------------------------------------------------------------------
    def _cell_text(self, piece, style):
        if piece is None:
            return "+"
        if style == "compact":
            return piece
        if piece.isupper():
            return PIECE_NAMES_RED[piece]
        return PIECE_NAMES_BLACK[piece.upper()]

    def render_board(self, style="standard"):
        sep = _SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(FILE_LETTERS)]
        for row in range(ROWS):
            cells = [self._cell_text(self.board.get_piece(row, col), style) for col in range(COLS)]
            lines.append(f"{row:>2} " + sep.join(cells))
            if row == 4:
                lines.append("   ~~~~~ 楚河 ~~~~~ 汉界 ~~~~~")
        return "\n".join(lines)

    def _apply_move(self, text):
        parsed = self._parse_move(text)
        if parsed is None:
            return None, "走法格式错误，请使用如 h2e2 的格式（列 a-i，行 0-9，从起点到终点）。"
        from_row, from_col, to_row, to_col = parsed
        piece = self.board.get_piece(from_row, from_col)
        red_to_move = self.side_to_move() == 0
        if piece is None:
            return None, "起点没有棋子。"
        if piece.isupper() != red_to_move:
            return None, "这不是您的棋子。"
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return None, "不符合规则的走法。"
        self.board.grid[to_row][to_col] = piece
        self.board.grid[from_row][from_col] = None
        token = self._format_move(from_row, from_col, to_row, to_col)
        info = ""
        if self._in_check(not red_to_move):
            self.check_count += 1
            info = "将军！"
        return token, info

    def _evaluate_end(self):
        red_to_move = self.side_to_move() == 0
        if self.legal_moves(red_to_move):
            return None
        winner = 1 if red_to_move else 0
        if self._in_check(red_to_move):
            return winner, _RESULT_CHECKMATE
        # Stalemate (no legal move without being in check) counts as a loss for the stalemated side.
        self.stalemate_detected = True
        return winner, _RESULT_STALEMATE

    def _snapshot(self):
        return (self.board.snapshot(), self.check_count, self.stalemate_detected)

    def _restore(self, snapshot):
        board_snapshot, check_count, stalemate = snapshot
        self.board.restore(board_snapshot)
        self.check_count = check_count
        self.stalemate_detected = stalemate

    def handle_command(self, lowered, output_func):
        if lowered in ("tip", "提示"):
            if self.finished:
                output_func("对局已结束，无需提示。")
                return True
            evaluation = self.suggest_move()
            if evaluation is None:
                output_func("当前没有可行走法。")
                return True
            self._log("tip", f"suggested={evaluation.suggested_move}, score={evaluation.score}")
            output_func(
                f"提示：建议走法 {evaluation.suggested_move}"
                f"（评分 {evaluation.score}，搜索深度 {evaluation.search_depth}）"
            )
            return True
        return False

    def help_text(self):
        return (
            "走法格式: 起点列行+终点列行，如 h2e2（列 a-i，行 0-9，行 0 为黑方底线）。\n"
            "输入 tip/提示 获取建议走法（minimax 评估）。\n"
            + super().help_text()
        )
