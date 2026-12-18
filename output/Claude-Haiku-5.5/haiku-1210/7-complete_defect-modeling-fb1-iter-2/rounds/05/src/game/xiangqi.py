"""Chinese Chess (Xiangqi) battle module with a complete move rule engine."""

import re

from game.battle_base import BattleBase

ROWS = 10
COLS = 9
COL_LETTERS = "ABCDEFGHI"
RED = "red"
BLACK = "black"
MATE_SCORE = 100000
INF = float("inf")
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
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
MOVE_PATTERN = re.compile(r"\s*([A-Ia-i])(\d)\s*[-\s]?\s*([A-Ia-i])(\d)\s*")
SPACING = {"compact": 0, "standard": 1, "expanded": 2}


class XiangqiBoard:
    def __init__(self, layout=INITIAL_LAYOUT):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup(layout)

    def setup(self, layout=INITIAL_LAYOUT):
        for r, line in enumerate(layout):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]


class XiangqiGame(BattleBase):
    game_type = "xiangqi"
    SIDES = (RED, BLACK)

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.current_side = RED

    # ----- basic helpers -----
    @staticmethod
    def side_of(piece):
        return RED if piece.isupper() else BLACK

    def side_label(self, side):
        return "红方" if side == RED else "黑方"

    @staticmethod
    def _in_board(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    @staticmethod
    def _in_palace(side, row, col):
        if not (3 <= col <= 5):
            return False
        return 7 <= row <= 9 if side == RED else 0 <= row <= 2

    @staticmethod
    def _crossed_river(side, row):
        return row <= 4 if side == RED else row >= 5

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        count = 0
        if fr == tr:
            step = 1 if tc > fc else -1
            for c in range(fc + step, tc, step):
                if grid[fr][c] is not None:
                    count += 1
        elif fc == tc:
            step = 1 if tr > fr else -1
            for r in range(fr + step, tr, step):
                if grid[r][fc] is not None:
                    count += 1
        return count

    def _format_move(self, fr, fc, tr, tc):
        return "%s%d-%s%d" % (COL_LETTERS[fc], fr, COL_LETTERS[tc], tr)

    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.fullmatch(text)
        if not match:
            return None
        fc = COL_LETTERS.index(match.group(1).upper())
        fr = int(match.group(2))
        tc = COL_LETTERS.index(match.group(3).upper())
        tr = int(match.group(4))
        if not (self._in_board(fr, fc) and self._in_board(tr, tc)):
            return None
        return fr, fc, tr, tc

    # ----- movement rules -----
    def _is_pseudo_legal(self, fr, fc, tr, tc):
        """Movement rules for each piece type, without checking for self-check."""
        if not (self._in_board(fr, fc) and self._in_board(tr, tc)) or (fr, fc) == (tr, tc):
            return False
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        side = self.side_of(piece)
        target = grid[tr][tc]
        if target is not None and self.side_of(target) == side:
            return False
        dr = tr - fr
        dc = tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()

        if kind == "K":
            return self._in_palace(side, tr, tc) and adr + adc == 1
        if kind == "A":
            return self._in_palace(side, tr, tc) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if (side == RED and tr < 5) or (side == BLACK and tr > 4):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if adr == 2 and adc == 1:
                leg_r, leg_c = fr + dr // 2, fc
            elif adr == 1 and adc == 2:
                leg_r, leg_c = fr, fc + dc // 2
            else:
                return False
            return grid[leg_r][leg_c] is None
        if kind == "R":
            if fr != tr and fc != tc:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if fr != tr and fc != tc:
                return False
            between = self._count_between(fr, fc, tr, tc)
            return between == (0 if target is None else 1)
        if kind == "P":
            forward = -1 if side == RED else 1
            if dr == forward and dc == 0:
                return True
            if dr == 0 and adc == 1 and self._crossed_river(side, fr):
                return True
            return False
        return False

    # ----- check detection and legality -----
    def _find_king(self, side):
        target = "K" if side == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.board.grid[r][c] == target:
                    return r, c
        return None

    def _kings_face(self):
        red_king = self._find_king(RED)
        black_king = self._find_king(BLACK)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        col = red_king[1]
        lo, hi = sorted((red_king[0], black_king[0]))
        for r in range(lo + 1, hi):
            if self.board.grid[r][col] is not None:
                return False
        return True

    def _is_attacked(self, row, col, by_side):
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and self.side_of(piece) == by_side:
                    if self._is_pseudo_legal(r, c, row, col):
                        return True
        return False

    def in_check(self, side):
        king = self._find_king(side)
        if king is None:
            # Without a king there is no king to attack; only the movement rules apply.
            return False
        if self._is_attacked(king[0], king[1], self.other_side(side)):
            return True
        return self._kings_face()

    def _is_valid_move(self, fr, fc, tr, tc):
        if not self._is_pseudo_legal(fr, fc, tr, tc):
            return False
        grid = self.board.grid
        moving = grid[fr][fc]
        side = self.side_of(moving)
        captured = grid[tr][tc]
        grid[tr][tc] = moving
        grid[fr][fc] = None
        try:
            legal = not self.in_check(side)
        finally:
            grid[fr][fc] = moving
            grid[tr][tc] = captured
        return legal

    def generate_moves(self, side):
        moves = []
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or self.side_of(piece) != side:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    # ----- apply / unapply -----
    def _apply(self, fr, fc, tr, tc):
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def _unapply(self, move, captured):
        fr, fc, tr, tc = move
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured

    # ----- evaluation and minimax (tips only) -----
    def evaluate(self):
        """Material and river-crossing evaluation from Red's perspective."""
        score = 0
        red_king = black_king = False
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                side = self.side_of(piece)
                if kind == "K":
                    if side == RED:
                        red_king = True
                    else:
                        black_king = True
                    continue
                value = PIECE_VALUES[kind]
                if kind == "P" and self._crossed_river(side, r):
                    value += 10
                score += value if side == RED else -value
        if not red_king:
            return -MATE_SCORE
        if not black_king:
            return MATE_SCORE
        return score

    def _minimax(self, depth, side, alpha, beta):
        if depth == 0:
            return self.evaluate()
        moves = self.generate_moves(side)
        if not moves:
            return -MATE_SCORE if side == RED else MATE_SCORE
        if side == RED:
            best = -INF
            for move in moves:
                captured = self._apply(*move)
                score = self._minimax(depth - 1, BLACK, alpha, beta)
                self._unapply(move, captured)
                best = max(best, score)
                alpha = max(alpha, best)
                if alpha >= beta:
                    break
            return best
        best = INF
        for move in moves:
            captured = self._apply(*move)
            score = self._minimax(depth - 1, RED, alpha, beta)
            self._unapply(move, captured)
            best = min(best, score)
            beta = min(beta, best)
            if alpha >= beta:
                break
        return best

    def suggest_move(self, depth=2):
        """Return (best_move, score) for the side to move, found with minimax + alpha-beta."""
        side = self.current_side
        best_move = None
        best_score = None
        for move in self.generate_moves(side):
            captured = self._apply(*move)
            score = self._minimax(depth - 1, self.other_side(side), -INF, INF)
            self._unapply(move, captured)
            if best_score is None or (side == RED and score > best_score) or \
                    (side == BLACK and score < best_score):
                best_move, best_score = move, score
        return best_move, best_score

    # ----- rendering -----
    def render(self):
        style = self.config.get_display_style()
        spacing = " " * SPACING.get(style, 1)
        lines = ["   " + "".join(letter + " " + spacing for letter in COL_LETTERS)]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.board.grid[r][c]
                glyph = PIECE_NAMES[piece] if piece else "+ "
                cells.append(glyph + spacing)
            lines.append("%2d " % r + "".join(cells).rstrip())
            if r == 4:
                lines.append("      楚 河" + " " * 12 + "汉 界")
        return "\n".join(lines)

    def help_text(self):
        return (
            "象棋指令：\n"
            "  输入起止坐标走子，列为 A-I，行为 0-9（0 为黑方底线，9 为红方底线），\n"
            "  格式如 B2-B4 或 B2 B4\n"
            "  tip / 提示     使用极小化极大算法给出走法提示\n"
            + super().help_text()
        )

    def handle_command(self, text):
        if text.strip().lower() in ("tip", "提示"):
            self._show_tip()
            return
        super().handle_command(text)

    def _show_tip(self):
        move, score = self.suggest_move()
        if move is None:
            print("当前无合法走法。")
            return
        print("提示：建议走 %s（局面评估 %+d，正值对红方有利）"
              % (self._format_move(*move), int(score)))

    # ----- move handling -----
    def handle_move(self, text):
        parsed = self._parse_move(text)
        if parsed is None:
            print("走法格式错误：请输入如 B2-B4 或 B2 B4 的起止坐标（列 A-I，行 0-9）。")
            return
        fr, fc, tr, tc = parsed
        piece = self.board.grid[fr][fc]
        if piece is None:
            print("起点没有棋子。")
            return
        mover = self.current_side
        if self.side_of(piece) != mover:
            print("该棋子不属于当前行棋方。")
            return
        if not self._is_valid_move(fr, fc, tr, tc):
            print("该走法不符合规则，或会导致己方将帅被攻击。")
            return

        captured = self._apply(fr, fc, tr, tc)
        coordinate = self._format_move(fr, fc, tr, tc)
        record = self.record_move(coordinate, mover)
        record["undo_info"] = (fr, fc, tr, tc, captured)
        self.undo_available = True
        self.log_operation("move", coordinate)
        self.current_side = self.other_side(mover)

        if captured is not None and captured.upper() == "K":
            self.finish(self.player_of_side(mover), "擒获对方将帅")
            return
        if self.in_check(self.current_side):
            print("将军！")
        if not self.generate_moves(self.current_side):
            self.finish(self.player_of_side(mover), "对方无子可动，将死")

    def _replay(self, coordinate, side):
        parsed = self._parse_move(coordinate)
        if parsed is None:
            return False
        fr, fc, tr, tc = parsed
        piece = self.board.grid[fr][fc]
        if piece is None or self.side_of(piece) != side or not self._is_valid_move(fr, fc, tr, tc):
            return False
        self._apply(fr, fc, tr, tc)
        self.current_side = self.other_side(side)
        return True

    def _revert_board(self, record):
        fr, fc, tr, tc, captured = record["undo_info"]
        self._unapply((fr, fc, tr, tc), captured)
        self.current_side = record["side"]
