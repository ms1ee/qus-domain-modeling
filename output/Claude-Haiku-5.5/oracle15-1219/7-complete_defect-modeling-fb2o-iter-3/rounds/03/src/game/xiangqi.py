"""Chinese Chess (Xiangqi) battle module."""

import re

from game.base import BaseGame

ROWS = 10
COLUMNS = 9
COLUMN_LETTERS = "abcdefghi"
RED_SIDE = 1
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 1000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MATE_SCORE = 100000
TIP_MOVE_THRESHOLD = 40
CELL_SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "   "}
MOVE_PATTERN = re.compile(r"\s*([a-iA-I])\s*(\d)\s*[-,]?\s*([a-iA-I])\s*(\d)\s*")


class XiangqiBoard:
    """9x10 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank.

    Uppercase codes are Red, lowercase are Black:
    K king, A advisor, E elephant, H horse, R chariot, C cannon, P soldier.
    """

    def __init__(self):
        self.rows = ROWS
        self.columns = COLUMNS
        self.grid = [[None for _ in range(COLUMNS)] for _ in range(ROWS)]
        self.setup_initial_position()

    def setup_initial_position(self):
        back_rank = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for col, piece in enumerate(back_rank):
            self.grid[9][col] = piece
            self.grid[0][col] = piece.lower()
        for col in (1, 7):
            self.grid[7][col] = "C"
            self.grid[2][col] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    def in_bounds(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.columns

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """piece None clears the cell."""
        self.grid[row][col] = piece

    def find_king(self, red):
        target = "K" if red else "k"
        for row in range(self.rows):
            for col in range(self.columns):
                if self.grid[row][col] == target:
                    return row, col
        return None

    def render(self, style="standard"):
        separator = CELL_SEPARATORS.get(style, CELL_SEPARATORS["standard"])
        lines = ["   " + separator.join(COLUMN_LETTERS)]
        for row in range(self.rows):
            if style == "compact":
                cells = [piece if piece else "." for piece in self.grid[row]]
            else:
                cells = [PIECE_NAMES.get(piece, "·") if piece else "·" for piece in self.grid[row]]
            lines.append(f"{row:>2} " + separator.join(cells))
            if row == 4:
                lines.append("   " + "楚  河".center(len(separator) * 4 + 9) + "汉  界")
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    """Xiangqi battle. Player 1 plays Red (moves first), player 2 plays Black."""

    GAME_TYPE = "xiangqi"
    SIDE_LABELS = {1: "红方", 2: "黑方"}
    TIP_MOVE_THRESHOLD = TIP_MOVE_THRESHOLD

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ------------------------------------------------------------------
    # Parsing and geometry
    # ------------------------------------------------------------------
    def _parse_move(self, text):
        """Parse 'b2-e2' (column a-i, row 0-9) into (from_row, from_col, to_row, to_col)."""
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.fullmatch(text)
        if match is None:
            return None
        from_col = ord(match.group(1).lower()) - ord("a")
        from_row = int(match.group(2))
        to_col = ord(match.group(3).lower()) - ord("a")
        to_row = int(match.group(4))
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return None
        return from_row, from_col, to_row, to_col

    @staticmethod
    def _token(from_row, from_col, to_row, to_col):
        return f"{COLUMN_LETTERS[from_col]}{from_row}-{COLUMN_LETTERS[to_col]}{to_row}"

    @staticmethod
    def _in_palace(row, col, red):
        if not 3 <= col <= 5:
            return False
        return 7 <= row <= 9 if red else 0 <= row <= 2

    def _count_between(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        if from_row == to_row:
            low, high = sorted((from_col, to_col))
            return sum(1 for col in range(low + 1, high) if grid[from_row][col] is not None)
        low, high = sorted((from_row, to_row))
        return sum(1 for row in range(low + 1, high) if grid[row][from_col] is not None)

    def _is_pseudo_legal(self, from_row, from_col, to_row, to_col):
        """Movement rule engine for the 14 piece types (no self-check test)."""
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        kind = piece.upper()
        red = piece.isupper()
        d_row = to_row - from_row
        d_col = to_col - from_col
        abs_row = abs(d_row)
        abs_col = abs(d_col)
        target = grid[to_row][to_col]

        if kind == "K":
            return self._in_palace(to_row, to_col, red) and abs_row + abs_col == 1
        if kind == "A":
            return self._in_palace(to_row, to_col, red) and abs_row == 1 and abs_col == 1
        if kind == "E":
            if (red and to_row < 5) or (not red and to_row > 4):
                return False
            if abs_row != 2 or abs_col != 2:
                return False
            eye_row = from_row + d_row // 2
            eye_col = from_col + d_col // 2
            return grid[eye_row][eye_col] is None
        if kind == "H":
            if not ((abs_row == 2 and abs_col == 1) or (abs_row == 1 and abs_col == 2)):
                return False
            if abs_row == 2:
                leg_row, leg_col = from_row + d_row // 2, from_col
            else:
                leg_row, leg_col = from_row, from_col + d_col // 2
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
            if d_row == forward and d_col == 0:
                return True
            crossed = from_row <= 4 if red else from_row >= 5
            return crossed and d_row == 0 and abs_col == 1
        return False

    # ------------------------------------------------------------------
    # Check detection and legality
    # ------------------------------------------------------------------
    def _kings_face(self):
        red_king = self.board.find_king(True)
        black_king = self.board.find_king(False)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        low, high = sorted((red_king[0], black_king[0]))
        return all(self.board.grid[row][red_king[1]] is None for row in range(low + 1, high))

    def _in_check(self, red):
        king = self.board.find_king(red)
        if king is None or self._kings_face():
            return True
        king_row, king_col = king
        grid = self.board.grid
        for row in range(ROWS):
            for col in range(COLUMNS):
                piece = grid[row][col]
                if piece is not None and piece.isupper() != red:
                    if self._is_pseudo_legal(row, col, king_row, king_col):
                        return True
        return False

    def _raw_move(self, from_row, from_col, to_row, to_col):
        piece = self.board.get_piece(from_row, from_col)
        captured = self.board.get_piece(to_row, to_col)
        self.board.place_piece(to_row, to_col, piece)
        self.board.place_piece(from_row, from_col, None)
        return captured

    def _raw_undo(self, from_row, from_col, to_row, to_col, captured):
        piece = self.board.get_piece(to_row, to_col)
        self.board.place_piece(from_row, from_col, piece)
        self.board.place_piece(to_row, to_col, captured)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        piece = self.board.get_piece(from_row, from_col)
        if piece is None:
            return False
        target = self.board.get_piece(to_row, to_col)
        red = piece.isupper()
        if target is not None and target.isupper() == red:
            return False
        if not self._is_pseudo_legal(from_row, from_col, to_row, to_col):
            return False
        captured = self._raw_move(from_row, from_col, to_row, to_col)
        try:
            legal = not self._in_check(red)
        finally:
            self._raw_undo(from_row, from_col, to_row, to_col, captured)
        return legal

    def _legal_moves(self, side):
        red = side == RED_SIDE
        moves = []
        for from_row in range(ROWS):
            for from_col in range(COLUMNS):
                piece = self.board.get_piece(from_row, from_col)
                if piece is None or piece.isupper() != red:
                    continue
                for to_row in range(ROWS):
                    for to_col in range(COLUMNS):
                        if self._is_valid_move(from_row, from_col, to_row, to_col):
                            moves.append((from_row, from_col, to_row, to_col))
        return moves

    # ------------------------------------------------------------------
    # Moves
    # ------------------------------------------------------------------
    def apply_move_text(self, text):
        if self.finished:
            return False, "对局已结束"
        parsed = self._parse_move(text)
        if parsed is None:
            return False, "走法格式错误，示例：b2-e2（列 a-i，行 0-9）"
        from_row, from_col, to_row, to_col = parsed
        piece = self.board.get_piece(from_row, from_col)
        if piece is None:
            return False, "起点没有棋子"
        side = self.current_side
        if piece.isupper() != (side == RED_SIDE):
            return False, "这不是你的棋子"
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False, "该走法不符合规则，或会导致己方将帅被攻击"

        captured = self._raw_move(from_row, from_col, to_row, to_col)
        entry = {
            "token": self._token(from_row, from_col, to_row, to_col),
            "side": side,
            "from": (from_row, from_col),
            "to": (to_row, to_col),
            "piece": piece,
            "captured": captured,
        }
        self._commit_move(entry)

        opponent = 3 - side
        if not self._legal_moves(opponent):
            self._finish(side)
            return True, f"将死：{self.player_of(opponent).name} 无棋可走，{self.player_of(side).name} 获胜"

        self._switch_side()
        if self._in_check(opponent == RED_SIDE):
            return True, "将军！"
        return True, ""

    def _revert_board(self, entry):
        from_row, from_col = entry["from"]
        to_row, to_col = entry["to"]
        self.board.place_piece(from_row, from_col, entry["piece"])
        self.board.place_piece(to_row, to_col, entry["captured"])

    # ------------------------------------------------------------------
    # Minimax tips (only used for the late-game phase)
    # ------------------------------------------------------------------
    def _evaluate(self, root_side):
        """Material evaluation from root_side's perspective."""
        score = 0
        for row in range(ROWS):
            for col in range(COLUMNS):
                piece = self.board.get_piece(row, col)
                if piece is None:
                    continue
                value = PIECE_VALUES[piece.upper()]
                if piece.isupper() == (root_side == RED_SIDE):
                    score += value
                else:
                    score -= value
        return score

    def _min_node(self, side, root_side):
        """Opponent (minimising) node of a depth-2 search."""
        moves = self._legal_moves(side)
        if not moves:
            return MATE_SCORE
        best = None
        for move in moves:
            captured = self._raw_move(*move)
            score = self._evaluate(root_side)
            self._raw_undo(*move, captured)
            if best is None or score < best:
                best = score
        return best

    def suggest_tip(self):
        """Depth-2 minimax suggestion. Tips are only provided in the late phase of a battle."""
        if self.finished:
            return "对局已结束"
        if len(self.history) < self.TIP_MOVE_THRESHOLD:
            return f"提示功能仅在对局后期（已走满 {self.TIP_MOVE_THRESHOLD} 步后）开放"
        side = self.current_side
        best_move = None
        best_score = None
        for move in self._legal_moves(side):
            captured = self._raw_move(*move)
            score = self._min_node(3 - side, side)
            self._raw_undo(*move, captured)
            if best_score is None or score > best_score:
                best_score = score
                best_move = move
        if best_move is None:
            return "当前没有可行走法"
        return f"建议走法：{self._token(*best_move)}（评估分数 {best_score}）"
