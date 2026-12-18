"""Chinese chess (xiangqi) battle module with rule engine and minimax tips."""
import re

from game.base import BoardGame, DRAW

ROWS = 10
COLS = 9
MATE_SCORE = 100000
TIP_PIECE_LIMIT = 10

NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
VALUES = {"K": 1000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}

INITIAL_ROWS = {
    0: "rheakaehr",
    2: " c     c ",
    3: "p p p p p",
    6: "P P P P P",
    7: " C     C ",
    9: "RHEAKAEHR",
}


class XiangqiBoard:
    ROWS = ROWS
    COLS = COLS

    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        for row, text in INITIAL_ROWS.items():
            for col, char in enumerate(text):
                if char != " ":
                    self.grid[row][col] = char

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece if piece else None

    def get_piece(self, row, col):
        return self.grid[row][col]

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def find_king(self, red):
        code = "K" if red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == code:
                    return (r, c)
        return None


class XiangqiGame(BoardGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    SIDE_NAMES = ("红方", "黑方")
    HELP_TEXT = (
        "走法格式: 起点列字母+行号+终点列字母+行号, 如 B2B4 (列A-I, 行0-9, 行0为黑方底线)。\n"
        "命令: tip/提示 (残局提示) | undo/悔棋 | forfeit/认输 | save/退出 | log/日志 | help/帮助"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard(setup=True)

    # ----- coordinate handling -----
    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = re.fullmatch(r"\s*([A-Ia-i])\s*(\d)\s*-?\s*([A-Ia-i])\s*(\d)\s*", text)
        if not match:
            return None
        fc = ord(match.group(1).upper()) - ord("A")
        fr = int(match.group(2))
        tc = ord(match.group(3).upper()) - ord("A")
        tr = int(match.group(4))
        return (fr, fc, tr, tc)

    @staticmethod
    def _format_move(parsed):
        fr, fc, tr, tc = parsed
        return f"{chr(ord('A') + fc)}{fr}{chr(ord('A') + tc)}{tr}"

    # ----- rule helpers -----
    @staticmethod
    def _same_side(a, b):
        return a is not None and b is not None and a.isupper() == b.isupper()

    @staticmethod
    def _in_palace(red, row, col):
        row_range = (7, 9) if red else (0, 2)
        return row_range[0] <= row <= row_range[1] and 3 <= col <= 5

    @staticmethod
    def _crossed_river(red, row):
        return row <= 4 if red else row >= 5

    def _count_between(self, fr, fc, tr, tc):
        count = 0
        if fr == tr:
            step = 1 if tc > fc else -1
            for c in range(fc + step, tc, step):
                if self.board.get_piece(fr, c) is not None:
                    count += 1
        elif fc == tc:
            step = 1 if tr > fr else -1
            for r in range(fr + step, tr, step):
                if self.board.get_piece(r, fc) is not None:
                    count += 1
        return count

    def _pattern_ok(self, fr, fc, tr, tc):
        """Checks the movement rule of the piece at (fr, fc) only (no self-check)."""
        if not (self.board.in_bounds(fr, fc) and self.board.in_bounds(tr, tc)):
            return False
        if (fr, fc) == (tr, tc):
            return False
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            return False
        target = self.board.get_piece(tr, tc)
        if self._same_side(piece, target):
            return False
        red = piece.isupper()
        kind = piece.upper()
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)

        if kind == "K":
            return self._in_palace(red, tr, tc) and adr + adc == 1
        if kind == "A":
            return self._in_palace(red, tr, tc) and adr == 1 and adc == 1
        if kind == "E":
            if not (adr == 2 and adc == 2):
                return False
            if self._crossed_river(red, tr):
                return False
            return self.board.get_piece(fr + dr // 2, fc + dc // 2) is None
        if kind == "H":
            if (adr, adc) == (2, 1):
                leg = (fr + dr // 2, fc)
            elif (adr, adc) == (1, 2):
                leg = (fr, fc + dc // 2)
            else:
                return False
            return self.board.get_piece(leg[0], leg[1]) is None
        if kind == "R":
            if (dr == 0) == (dc == 0):
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if (dr == 0) == (dc == 0):
                return False
            between = self._count_between(fr, fc, tr, tc)
            return between == 0 if target is None else between == 1
        if kind == "P":
            forward = -1 if red else 1
            if dr == forward and dc == 0:
                return True
            if dr == 0 and adc == 1:
                return self._crossed_river(red, fr)
            return False
        return False

    def _kings_face(self):
        red_king = self.board.find_king(True)
        black_king = self.board.find_king(False)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self._count_between(red_king[0], red_king[1], black_king[0], black_king[1]) == 0

    def _is_in_check(self, red):
        king = self.board.find_king(red)
        if king is None:
            return True
        if self._kings_face():
            return True
        kr, kc = king
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.get_piece(r, c)
                if piece is not None and piece.isupper() != red:
                    if self._pattern_ok(r, c, kr, kc):
                        return True
        return False

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not self._pattern_ok(from_row, from_col, to_row, to_col):
            return False
        piece = self.board.get_piece(from_row, from_col)
        target = self.board.get_piece(to_row, to_col)
        if target is not None and target.upper() == "K":
            return True
        grid = self.board.grid
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        try:
            legal = not self._is_in_check(piece.isupper())
        finally:
            grid[from_row][from_col] = piece
            grid[to_row][to_col] = target
        return legal

    def _all_legal_moves(self, red):
        moves = []
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = self.board.get_piece(fr, fc)
                if piece is None or piece.isupper() != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def _has_legal_move(self, red):
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = self.board.get_piece(fr, fc)
                if piece is None or piece.isupper() != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            return True
        return False

    # ----- BoardGame hooks -----
    def _move_error(self, parsed):
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            return "起点没有棋子。"
        red_turn = self.turn_index == 0
        if piece.isupper() != red_turn:
            return "这不是你的棋子。"
        if self._same_side(piece, self.board.get_piece(tr, tc)):
            return "不能吃掉己方棋子。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return "该走法不符合象棋规则，或会导致己方将帅被攻击。"
        return None

    def _apply_move(self, parsed):
        fr, fc, tr, tc = parsed
        captured = self.board.get_piece(tr, tc)
        self.board.place_piece(tr, tc, self.board.get_piece(fr, fc))
        self.board.place_piece(fr, fc, None)
        return captured

    def _revert_move(self, parsed, token):
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(tr, tc)
        self.board.place_piece(fr, fc, piece)
        self.board.place_piece(tr, tc, token)

    def _outcome_after_move(self, parsed):
        mover = 1 - self.turn_index
        next_red = self.turn_index == 0
        if self.board.find_king(next_red) is None:
            return mover
        if not self._has_legal_move(next_red):
            return mover
        return None

    def _warnings_after_move(self, parsed):
        _, _, tr, tc = parsed
        piece = self.board.get_piece(tr, tc)
        if piece is None:
            return []
        opponent_red = not piece.isupper()
        if self._is_in_check(opponent_red):
            return ["【将军】"]
        return []

    # ----- tips (minimax, endgame only) -----
    def _material(self, root_red):
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.get_piece(r, c)
                if piece is None:
                    continue
                value = VALUES[piece.upper()]
                score += value if piece.isupper() == root_red else -value
        return score

    def _minimax(self, depth, red_to_move, root_red):
        if self.board.find_king(root_red) is None:
            return -MATE_SCORE
        if self.board.find_king(not root_red) is None:
            return MATE_SCORE
        if depth == 0:
            return self._material(root_red)
        moves = self._all_legal_moves(red_to_move)
        if not moves:
            return -MATE_SCORE if red_to_move == root_red else MATE_SCORE
        maximizing = red_to_move == root_red
        best = float("-inf") if maximizing else float("inf")
        for mv in moves:
            token = self._apply_move(mv)
            value = self._minimax(depth - 1, not red_to_move, root_red)
            self._revert_move(mv, token)
            best = max(best, value) if maximizing else min(best, value)
        return best

    def suggest_move(self):
        """Returns ((fr, fc, tr, tc), score) or None when tips are unavailable."""
        remaining = sum(
            1
            for r in range(ROWS)
            for c in range(COLS)
            if self.board.get_piece(r, c) is not None
            and self.board.get_piece(r, c).upper() != "K"
        )
        if remaining > TIP_PIECE_LIMIT:
            return None
        red = self.turn_index == 0
        best_move = None
        best_score = None
        for mv in self._all_legal_moves(red):
            token = self._apply_move(mv)
            score = self._minimax(1, not red, red)
            self._revert_move(mv, token)
            if best_score is None or score > best_score:
                best_move, best_score = mv, score
        if best_move is None:
            return None
        return best_move, best_score

    def handle_extra_command(self, command):
        if command not in ("tip", "提示"):
            return False
        result = self.suggest_move()
        if result is None:
            print("提示功能仅在残局阶段可用（双方非将帅棋子不超过 10 枚）。")
        else:
            move, score = result
            print(f"建议走法: {self._format_move(move)} (评估分数: {score})")
        return True

    # ----- rendering -----
    def render(self):
        style = self.board_style
        gap = {"compact": "", "standard": " ", "expanded": "  "}.get(style, " ")
        lines = ["  " + "".join(chr(ord("A") + c) + " " + gap for c in range(COLS))]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.board.get_piece(r, c)
                cells.append(NAMES[piece] if piece else "+ ")
                cells.append(gap)
            lines.append(f"{r} " + "".join(cells).rstrip())
            if r == 4:
                lines.append("      楚 河            汉 界")
        return "\n".join(lines)
