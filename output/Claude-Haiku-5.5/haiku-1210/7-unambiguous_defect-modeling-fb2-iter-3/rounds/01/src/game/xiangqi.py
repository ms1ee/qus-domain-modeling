"""Chinese Chess (Xiangqi) battle: 9x10 board, 16-piece rule engine, special rules and minimax tips."""

import re

from game.battle import BattleBase


RED = "red"
BLACK = "black"
PIECE_VALUES = {"K": 0, "A": 2, "E": 2, "H": 4, "C": 4.5, "R": 9, "P": 1}
DISPLAY_SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
MOVE_PATTERN = re.compile(r"^\s*([a-iA-I])\s*(\d)\s*[-\s,]?\s*([a-iA-I])\s*(\d)\s*$")
TOKEN_PATTERN = re.compile(r"^(\d)(\d)(\d)(\d)$")
TIP_MIN_MOVES = 10
MATE_SCORE = 1000


def piece_color(piece):
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


class XiangqiBoard:
    ROWS = 10
    COLUMNS = 9

    def __init__(self):
        self.rows = self.ROWS
        self.columns = self.COLUMNS
        self.grid = [[None] * self.COLUMNS for _ in range(self.ROWS)]
        self.setup_initial()

    def in_bounds(self, row, col):
        return 0 <= row < self.ROWS and 0 <= col < self.COLUMNS

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def setup_initial(self):
        self.grid = [[None] * self.COLUMNS for _ in range(self.ROWS)]
        back_rank = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for col, piece in enumerate(back_rank):
            self.grid[9][col] = piece           # Red back rank
            self.grid[0][col] = piece.lower()   # Black back rank
        self.grid[7][1] = self.grid[7][7] = "C"
        self.grid[2][1] = self.grid[2][7] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    def render(self, style="standard"):
        sep = DISPLAY_SEPARATORS.get(style, " ")
        letters = [chr(ord("a") + c) for c in range(self.COLUMNS)]
        lines = ["   " + sep.join(letters)]
        for r in range(self.ROWS):
            cells = [self.grid[r][c] or "·" for c in range(self.COLUMNS)]
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("   ~~~~~~~ 楚 河 ~~~~~~~   汉 界 ~~~~~~~")
        return "\n".join(lines)


class XiangqiGame(BattleBase):
    GAME_TYPE = "xiangqi"
    HELP_TEXT = (
        "命令：走法如 b2 b4 或 b2-b4（列a-i，行0-9，0为黑方底线）| "
        "t 提示 | u 悔棋(仅最后一步) | f 认输 | h 帮助 | q 保存并返回菜单"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.check_state = False

    @property
    def current_turn(self):
        return RED if len(self.history) % 2 == 0 else BLACK

    def _mover_color(self):
        return self.current_turn

    def render(self):
        return self.board.render(self.config.get_display_style())

    # ------------------------------------------------------- geometry helpers
    @property
    def grid(self):
        return self.board.grid

    @staticmethod
    def _in_palace(row, col, color):
        if not 3 <= col <= 5:
            return False
        return 7 <= row <= 9 if color == RED else 0 <= row <= 2

    @staticmethod
    def _on_own_side(row, color):
        return row >= 5 if color == RED else row <= 4

    def _count_between(self, fr, fc, tr, tc):
        """Count pieces strictly between two aligned squares; None if not aligned."""
        if fr == tr:
            step = 1 if tc > fc else -1
            cells = [(fr, c) for c in range(fc + step, tc, step)]
        elif fc == tc:
            step = 1 if tr > fr else -1
            cells = [(r, fc) for r in range(fr + step, tr, step)]
        else:
            return None
        return sum(1 for r, c in cells if self.grid[r][c] is not None)

    # ----------------------------------------------------------- rule engine
    def _is_pseudo_legal(self, fr, fc, tr, tc):
        if not all(self.board.in_bounds(r, c) for r, c in ((fr, fc), (tr, tc))):
            return False
        if fr == tr and fc == tc:
            return False
        piece = self.grid[fr][fc]
        if piece is None:
            return False
        color = piece_color(piece)
        target = self.grid[tr][tc]
        if target is not None and piece_color(target) == color:
            return False

        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()

        if kind == "K":
            return adr + adc == 1 and self._in_palace(tr, tc, color)
        if kind == "A":
            return adr == 1 and adc == 1 and self._in_palace(tr, tc, color)
        if kind == "E":
            return (
                adr == 2 and adc == 2
                and self._on_own_side(tr, color)
                and self.grid[fr + dr // 2][fc + dc // 2] is None
            )
        if kind == "H":
            if adr == 2 and adc == 1:
                leg_r, leg_c = fr + dr // 2, fc
            elif adr == 1 and adc == 2:
                leg_r, leg_c = fr, fc + dc // 2
            else:
                return False
            return self.grid[leg_r][leg_c] is None
        if kind == "R":
            return (fr == tr or fc == tc) and self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if fr != tr and fc != tc:
                return False
            between = self._count_between(fr, fc, tr, tc)
            return between == 0 if target is None else between == 1
        if kind == "P":
            forward = -1 if color == RED else 1
            crossed = fr <= 4 if color == RED else fr >= 5
            if dr == forward and dc == 0:
                return True
            return dr == 0 and adc == 1 and crossed
        return False

    def _find_king(self, color):
        symbol = "K" if color == RED else "k"
        for r in range(self.board.ROWS):
            for c in range(self.board.COLUMNS):
                if self.grid[r][c] == symbol:
                    return r, c
        return None

    def _kings_face(self):
        red = self._find_king(RED)
        black = self._find_king(BLACK)
        if red is None or black is None or red[1] != black[1]:
            return False
        return self._count_between(red[0], red[1], black[0], black[1]) == 0

    def _is_attacked(self, row, col, by_color):
        for r in range(self.board.ROWS):
            for c in range(self.board.COLUMNS):
                piece = self.grid[r][c]
                if piece is not None and piece_color(piece) == by_color:
                    if self._is_pseudo_legal(r, c, row, col):
                        return True
        return False

    def _in_check(self, color):
        king = self._find_king(color)
        if king is None:
            return False
        if self._kings_face():
            return True
        return self._is_attacked(king[0], king[1], opposite(color))

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not self._is_pseudo_legal(from_row, from_col, to_row, to_col):
            return False
        piece = self.grid[from_row][from_col]
        color = piece_color(piece)
        captured = self._apply(from_row, from_col, to_row, to_col)
        legal = not self._in_check(color)
        self._revert_raw(from_row, from_col, to_row, to_col, captured)
        return legal

    def _iter_legal_moves(self, color):
        for fr in range(self.board.ROWS):
            for fc in range(self.board.COLUMNS):
                piece = self.grid[fr][fc]
                if piece is None or piece_color(piece) != color:
                    continue
                for tr in range(self.board.ROWS):
                    for tc in range(self.board.COLUMNS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            yield (fr, fc, tr, tc)

    def _legal_moves(self, color):
        return list(self._iter_legal_moves(color))

    def _has_legal_moves(self, color):
        return any(True for _ in self._iter_legal_moves(color))

    # ------------------------------------------------------ board mutation
    def _apply(self, fr, fc, tr, tc):
        captured = self.grid[tr][tc]
        self.grid[tr][tc] = self.grid[fr][fc]
        self.grid[fr][fc] = None
        return captured

    def _revert_raw(self, fr, fc, tr, tc, captured):
        self.grid[fr][fc] = self.grid[tr][tc]
        self.grid[tr][tc] = captured

    # ------------------------------------------------------------ input
    def _parse_move_text(self, text):
        match = MOVE_PATTERN.match(text or "")
        if not match:
            return None
        fc = ord(match.group(1).lower()) - ord("a")
        fr = int(match.group(2))
        tc = ord(match.group(3).lower()) - ord("a")
        tr = int(match.group(4))
        return fr, fc, tr, tc

    @staticmethod
    def _coord_text(row, col):
        return f"{chr(ord('a') + col)}{row}"

    def handle_input(self, text, output_func):
        if text.strip().lower() in ("t", "tip"):
            output_func(self.get_tip())
            return
        coords = self._parse_move_text(text)
        if coords is None:
            output_func("走法格式错误，请输入如 b2 b4 或 b2-b4（列a-i，行0-9）。")
            return
        fr, fc, tr, tc = coords
        color = self._mover_color()
        piece = self.grid[fr][fc]
        if piece is None:
            output_func("起点没有棋子。")
            return
        if piece_color(piece) != color:
            output_func("这不是你的棋子。")
            return
        if not self._is_valid_move(fr, fc, tr, tc):
            output_func("该走法不符合规则，或会导致己方被将军/王帅照面。")
            return

        mover = self.current_player()
        captured = self._apply(fr, fc, tr, tc)
        self._record(f"{fr}{fc}{tr}{tc}", captured)

        opponent = opposite(color)
        if not self._has_legal_moves(opponent):
            self._finish(mover)
            output_func("对方无子可动（将死或困毙），本方获胜。")
            return
        self.check_state = self._in_check(opponent)
        if self.check_state:
            output_func("将军！")

    def _replay_token(self, token):
        match = TOKEN_PATTERN.match(token)
        if not match:
            return False
        fr, fc, tr, tc = (int(g) for g in match.groups())
        color = self._mover_color()
        piece = self.grid[fr][fc] if self.board.in_bounds(fr, fc) else None
        if piece is None or piece_color(piece) != color:
            return False
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        captured = self._apply(fr, fc, tr, tc)
        self.history.append((token, captured))
        self.check_state = self._in_check(opposite(self._mover_color()))
        return True

    def _revert_token(self, token, undo_info):
        match = TOKEN_PATTERN.match(token)
        fr, fc, tr, tc = (int(g) for g in match.groups())
        self._revert_raw(fr, fc, tr, tc, undo_info)
        self.check_state = self._in_check(self._mover_color())

    # ------------------------------------------------------- evaluation/tips
    def evaluate(self):
        """Material evaluation from Red's perspective (positive favours Red)."""
        score = 0.0
        for r in range(self.board.ROWS):
            for c in range(self.board.COLUMNS):
                piece = self.grid[r][c]
                if piece is None:
                    continue
                value = PIECE_VALUES.get(piece.upper(), 0)
                score += value if piece_color(piece) == RED else -value
        return score

    def _minimax(self, depth, color):
        if depth == 0:
            return self.evaluate()
        moves = self._legal_moves(color)
        if not moves:
            return -MATE_SCORE if color == RED else MATE_SCORE
        best = float("-inf") if color == RED else float("inf")
        for fr, fc, tr, tc in moves:
            captured = self._apply(fr, fc, tr, tc)
            score = self._minimax(depth - 1, opposite(color))
            self._revert_raw(fr, fc, tr, tc, captured)
            if color == RED:
                best = max(best, score)
            else:
                best = min(best, score)
        return best

    def get_tip(self):
        """Minimax (depth 2) suggestion; only offered once the game reaches the tip window."""
        if len(self.history) < TIP_MIN_MOVES:
            return f"提示功能仅在对局进行到第{TIP_MIN_MOVES}手及以后提供。"
        color = self._mover_color()
        moves = self._legal_moves(color)
        if not moves:
            return "当前无合法走法。"
        best_move, best_score = None, None
        for fr, fc, tr, tc in moves:
            captured = self._apply(fr, fc, tr, tc)
            score = self._minimax(1, opposite(color))
            self._revert_raw(fr, fc, tr, tc, captured)
            better = (
                best_score is None
                or (color == RED and score > best_score)
                or (color == BLACK and score < best_score)
            )
            if better:
                best_move, best_score = (fr, fc, tr, tc), score
        fr, fc, tr, tc = best_move
        return (
            f"Minimax 提示：建议 {self._coord_text(fr, fc)} {self._coord_text(tr, tc)}"
            f"（局面评估 {best_score:+.1f}，红方视角）"
        )
