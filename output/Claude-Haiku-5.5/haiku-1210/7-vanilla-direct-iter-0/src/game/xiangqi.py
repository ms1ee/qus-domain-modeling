"""Chinese chess (xiangqi) battle module with rule engine and minimax tips."""
import re

from game.base import BaseBattle

ROWS = 10
COLS = 9
COL_LETTERS = "abcdefghi"
MOVE_PATTERN = re.compile(r"^([a-i])([0-9])([a-i])([0-9])$")
CELL_WIDTH = {"compact": 1, "standard": 2, "expanded": 3}
TIP_MIN_MOVES = 10
MATE_SCORE = 100000

RED_SYMBOLS = {"K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵"}
BLACK_SYMBOLS = {"k": "將", "a": "士", "e": "象", "h": "馬", "r": "車", "c": "砲", "p": "卒"}
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}

INITIAL_LAYOUT = [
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
]


class XiangqiBoard:
    """10x9 board. grid[row][col] holds a piece code or None.

    Row 0 is Black's back rank, row 9 is Red's back rank.
    Uppercase = Red, lowercase = Black.
    """

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.reset()

    def reset(self):
        self.grid = [[None if ch == "." else ch for ch in line] for line in INITIAL_LAYOUT]

    @staticmethod
    def in_bounds(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of board: ({row}, {col})")
        self.grid[row][col] = piece or None


class XiangqiGame(BaseBattle):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ------------------------------------------------------------ hooks
    def reset_board(self):
        self.board.reset()

    def intro_text(self):
        return (
            "=== 中国象棋对局 ===\n"
            "红方(大写)先手，黑方(小写)后手。输入起点与终点，例如 b9c7 或 b9 c7。\n"
            "列为 a-i，行为 0-9（行 0 为黑方底线，行 9 为红方底线）。\n"
            "指令: undo 悔棋(仅上一步) | forfeit 认输 | tip 提示 | log 日志 | quit 保存退出 | help 帮助"
        )

    def side_label(self, side):
        return "红方" if side == 1 else "黑方"

    def parse_input(self, text):
        coords = self._parse_move(text)
        if coords is None:
            return None
        return self._token_from_coords(*coords)

    def apply_token(self, token):
        coords = self._parse_move(token)
        if coords is None:
            return False, "走法格式错误，应形如 b9c7。", None
        fr, fc, tr, tc = coords
        piece = self.board.get(fr, fc)
        if piece is None:
            return False, "起点没有棋子。", None
        red_turn = self.current_side() == 1
        if piece.isupper() != red_turn:
            return False, "这不是当前行棋方的棋子。", None
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "该走法不符合象棋规则（或会导致己方被将军/王见面）。", None

        captured = self.board.get(tr, tc)
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        token_text = self._token_from_coords(fr, fc, tr, tc)
        label = self.side_label(self.current_side())
        message = f"{label} 走 {token_text}"

        if captured is not None and captured.upper() == "K":
            return True, message + "，吃掉对方将帅，获胜！", "win"
        opponent_red = not red_turn
        if not self._has_legal_moves(opponent_red):
            return True, message + "\n对方无合法走法（被将死/困毙），本方获胜！", "win"
        opponent_king = self._find_king(opponent_red)
        if opponent_king and self._is_attacked(opponent_king[0], opponent_king[1], red_turn):
            message += "\n将军！"
        return True, message, None

    # -------------------------------------------------------- coordinates
    @staticmethod
    def _parse_move(text):
        if not isinstance(text, str):
            return None
        normalized = text.strip().lower().replace(" ", "").replace("-", "")
        match = MOVE_PATTERN.match(normalized)
        if not match:
            return None
        fc = COL_LETTERS.index(match.group(1))
        fr = int(match.group(2))
        tc = COL_LETTERS.index(match.group(3))
        tr = int(match.group(4))
        return fr, fc, tr, tc

    @staticmethod
    def _token_from_coords(fr, fc, tr, tc):
        return f"{COL_LETTERS[fc]}{fr}{COL_LETTERS[tc]}{tr}"

    # ------------------------------------------------------ rule helpers
    @staticmethod
    def _in_palace(row, col, red):
        if not 3 <= col <= 5:
            return False
        if red:
            return 7 <= row <= 9
        return 0 <= row <= 2

    @staticmethod
    def _own_half(row, red):
        return row >= 5 if red else row <= 4

    @staticmethod
    def _crossed_river(row, red):
        return row <= 4 if red else row >= 5

    def _count_between(self, fr, fc, tr, tc):
        count = 0
        if fr == tr:
            low, high = sorted((fc, tc))
            for col in range(low + 1, high):
                if self.board.get(fr, col) is not None:
                    count += 1
        elif fc == tc:
            low, high = sorted((fr, tr))
            for row in range(low + 1, high):
                if self.board.get(row, fc) is not None:
                    count += 1
        return count

    def _geometry_ok(self, fr, fc, tr, tc):
        """Movement rule for the piece at (fr, fc) reaching (tr, tc), ignoring own-check."""
        if not (self.board.in_bounds(fr, fc) and self.board.in_bounds(tr, tc)):
            return False
        if fr == tr and fc == tc:
            return False
        piece = self.board.get(fr, fc)
        if piece is None:
            return False
        red = piece.isupper()
        kind = piece.upper()
        dr = tr - fr
        dc = tc - fc
        adr = abs(dr)
        adc = abs(dc)

        if kind == "K":
            return self._in_palace(tr, tc, red) and adr + adc == 1
        if kind == "A":
            return self._in_palace(tr, tc, red) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2 or not self._own_half(tr, red):
                return False
            return self.board.get(fr + dr // 2, fc + dc // 2) is None
        if kind == "H":
            if adr == 2 and adc == 1:
                leg = (fr + dr // 2, fc)
            elif adr == 1 and adc == 2:
                leg = (fr, fc + dc // 2)
            else:
                return False
            return self.board.get(leg[0], leg[1]) is None
        if kind == "R":
            if fr != tr and fc != tc:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if fr != tr and fc != tc:
                return False
            between = self._count_between(fr, fc, tr, tc)
            target = self.board.get(tr, tc)
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if red else 1
            if dr == forward and dc == 0:
                return True
            if dr == 0 and adc == 1 and self._crossed_river(fr, red):
                return True
            return False
        return False

    def _find_king(self, red):
        target = "K" if red else "k"
        for row in range(ROWS):
            for col in range(COLS):
                if self.board.get(row, col) == target:
                    return row, col
        return None

    def _kings_face(self):
        red_king = self._find_king(True)
        black_king = self._find_king(False)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        return self._count_between(red_king[0], red_king[1], black_king[0], black_king[1]) == 0

    def _is_attacked(self, row, col, by_red):
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.get(r, c)
                if piece is not None and piece.isupper() == by_red and self._geometry_ok(r, c, row, col):
                    return True
        return False

    def _safe_after_move(self, fr, fc, tr, tc):
        """Simulate the move and check that the mover's king is safe and kings do not face."""
        piece = self.board.get(fr, fc)
        captured = self.board.get(tr, tc)
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        try:
            red = piece.isupper()
            king = self._find_king(red)
            if king is None:
                return False
            if self._kings_face():
                return False
            return not self._is_attacked(king[0], king[1], not red)
        finally:
            self.board.place_piece(fr, fc, piece)
            self.board.place_piece(tr, tc, captured)

    def _is_valid_move(self, fr, fc, tr, tc):
        if not (self.board.in_bounds(fr, fc) and self.board.in_bounds(tr, tc)):
            return False
        piece = self.board.get(fr, fc)
        if piece is None:
            return False
        target = self.board.get(tr, tc)
        if target is not None and target.isupper() == piece.isupper():
            return False
        if not self._geometry_ok(fr, fc, tr, tc):
            return False
        return self._safe_after_move(fr, fc, tr, tc)

    def _pseudo_moves(self, red):
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = self.board.get(fr, fc)
                if piece is None or piece.isupper() != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        target = self.board.get(tr, tc)
                        if target is not None and target.isupper() == red:
                            continue
                        if self._geometry_ok(fr, fc, tr, tc):
                            yield fr, fc, tr, tc

    def _iter_legal_moves(self, red):
        for move in self._pseudo_moves(red):
            if self._safe_after_move(*move):
                yield move

    def legal_moves(self, red):
        return list(self._iter_legal_moves(red))

    def _has_legal_moves(self, red):
        return next(self._iter_legal_moves(red), None) is not None

    # ------------------------------------------------------- minimax tips
    def _evaluate(self, root_red):
        score = 0
        for row in range(ROWS):
            for col in range(COLS):
                piece = self.board.get(row, col)
                if piece is None:
                    continue
                value = PIECE_VALUES[piece.upper()]
                score += value if piece.isupper() == root_red else -value
        return score

    def _minimax(self, depth, red_to_move, root_red):
        if depth == 0:
            return self._evaluate(root_red)
        maximizing = red_to_move == root_red
        moves = list(self._pseudo_moves(red_to_move))
        if not moves:
            return -MATE_SCORE if maximizing else MATE_SCORE
        best = float("-inf") if maximizing else float("inf")
        for fr, fc, tr, tc in moves:
            piece = self.board.get(fr, fc)
            captured = self.board.get(tr, tc)
            if captured is not None and captured.upper() == "K":
                score = MATE_SCORE if maximizing else -MATE_SCORE
            else:
                self.board.place_piece(tr, tc, piece)
                self.board.place_piece(fr, fc, None)
                try:
                    score = self._minimax(depth - 1, not red_to_move, root_red)
                finally:
                    self.board.place_piece(fr, fc, piece)
                    self.board.place_piece(tr, tc, captured)
            best = max(best, score) if maximizing else min(best, score)
        return best

    def tip(self):
        if len(self.moves) < TIP_MIN_MOVES:
            return f"提示功能在第 {TIP_MIN_MOVES} 手之后开放（当前第 {len(self.moves)} 手）。"
        red = self.current_side() == 1
        moves = self.legal_moves(red)
        if not moves:
            return "当前无合法走法。"
        best_move = None
        best_score = float("-inf")
        for fr, fc, tr, tc in moves:
            piece = self.board.get(fr, fc)
            captured = self.board.get(tr, tc)
            if captured is not None and captured.upper() == "K":
                score = MATE_SCORE
            else:
                self.board.place_piece(tr, tc, piece)
                self.board.place_piece(fr, fc, None)
                try:
                    score = self._minimax(1, not red, red)
                finally:
                    self.board.place_piece(fr, fc, piece)
                    self.board.place_piece(tr, tc, captured)
            if score > best_score:
                best_score = score
                best_move = (fr, fc, tr, tc)
        token = self._token_from_coords(*best_move)
        return f"推荐走法: {token}（极小化极大算法，搜索深度2，评估分 {best_score:+.0f}）"

    # ---------------------------------------------------------------- render
    @staticmethod
    def _cell_symbol(piece):
        if piece is None:
            return "+"
        if piece.isupper():
            return RED_SYMBOLS.get(piece, "?")
        return BLACK_SYMBOLS.get(piece, "?")

    def render(self):
        style = self.config.get_board_style()
        width = CELL_WIDTH.get(style, 2)
        lines = ["    " + "".join(ch.center(width) for ch in COL_LETTERS)]
        for row in range(ROWS):
            cells = "".join(
                self._cell_symbol(self.board.get(row, col)).center(width)
                for col in range(COLS)
            )
            lines.append(f"{row:>3} {cells}")
            if row == 4:
                lines.append("    " + "楚 河".center(width * 4) + "汉 界".center(width * 5))
        return "\n".join(lines)
