"""Chinese chess (xiangqi) battle module with rule engine and minimax hints."""
import re

from game.base import BaseGame

RED = "red"
BLACK = "black"
ROWS = 10
COLS = 9
RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"}
PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MATE_SCORE = 100000
HINT_MIN_MOVES = 40
MOVE_PATTERN = re.compile(r"^([a-i])(\d)([a-i])(\d)$")


def side_of(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opposite(side):
    return BLACK if side == RED else RED


class XiangqiBoard:
    """10 rows x 9 columns; row 0 is Black's back rank, row 9 is Red's."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def setup_initial(self):
        back_rank = "RHEAKAEHR"
        for col, piece in enumerate(back_rank):
            self.grid[0][col] = piece.lower()
            self.grid[9][col] = piece
        for col in (1, 7):
            self.grid[2][col] = "c"
            self.grid[7][col] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece if piece else None

    def get_piece(self, row, col):
        return self.grid[row][col]

    @staticmethod
    def in_bounds(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def find_king(self, side):
        target = "K" if side == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return r, c
        return None


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.board.setup_initial()
        self.turn = RED
        self.history = []  # stack of (token, moved_piece, captured_piece)

    def current_player(self):
        return self.player1 if self.turn == RED else self.player2

    def _help_text(self):
        return (
            "命令：起点列行+终点列行，如 b7b0（列 a-i，行 0-9，行 0 为黑方底线）| "
            "undo/悔棋 | hint/提示 | forfeit/认输 | log/日志 | exit/退出 | help/帮助"
        )

    # ---- geometry and rules
    @staticmethod
    def _in_palace(side, row, col):
        if not 3 <= col <= 5:
            return False
        if side == RED:
            return 7 <= row <= 9
        return 0 <= row <= 2

    @staticmethod
    def _crossed_river(side, row):
        if side == RED:
            return row <= 4
        return row >= 5

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        count = 0
        if fr == tr:
            for c in range(min(fc, tc) + 1, max(fc, tc)):
                if grid[fr][c] is not None:
                    count += 1
        elif fc == tc:
            for r in range(min(fr, tr) + 1, max(fr, tr)):
                if grid[r][fc] is not None:
                    count += 1
        return count

    def _can_reach(self, fr, fc, tr, tc):
        """Movement rule check for the piece at (fr, fc) to (tr, tc).

        Ignores whose turn it is and ignores self-check; those are handled elsewhere.
        """
        if not (self.board.in_bounds(fr, fc) and self.board.in_bounds(tr, tc)):
            return False
        if (fr, fc) == (tr, tc):
            return False
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        side = side_of(piece)
        target = grid[tr][tc]
        if target is not None and side_of(target) == side:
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
            if side == RED and tr < 5:
                return False
            if side == BLACK and tr > 4:
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if (adr, adc) == (2, 1):
                leg = (fr + dr // 2, fc)
            elif (adr, adc) == (1, 2):
                leg = (fr, fc + dc // 2)
            else:
                return False
            return grid[leg[0]][leg[1]] is None
        if kind == "R":
            if dr != 0 and dc != 0:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(fr, fc, tr, tc)
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if side == RED else 1
            if dr == forward and dc == 0:
                return True
            if dr == 0 and adc == 1 and self._crossed_river(side, fr):
                return True
            return False
        return False

    def _kings_face(self):
        red_king = self.board.find_king(RED)
        black_king = self.board.find_king(BLACK)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self._count_between(red_king[0], red_king[1], black_king[0], black_king[1]) == 0

    def _is_attacked(self, attacker_side, row, col):
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and side_of(piece) == attacker_side:
                    if self._can_reach(r, c, row, col):
                        return True
        return False

    def _in_check(self, side):
        king = self.board.find_king(side)
        if king is None:
            return False
        if self._kings_face():
            return True
        return self._is_attacked(opposite(side), king[0], king[1])

    def _raw_apply(self, token):
        fr, fc, tr, tc = token
        grid = self.board.grid
        moved = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = moved
        grid[fr][fc] = None
        return moved, captured

    def _raw_undo(self, token, moved, captured):
        fr, fc, tr, tc = token
        grid = self.board.grid
        grid[fr][fc] = moved
        grid[tr][tc] = captured

    def _safe_after_move(self, fr, fc, tr, tc):
        moved, captured = self._raw_apply((fr, fc, tr, tc))
        try:
            return not self._in_check(side_of(moved))
        finally:
            self._raw_undo((fr, fc, tr, tc), moved, captured)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (
            self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)
        ):
            return False
        piece = self.board.get_piece(from_row, from_col)
        if piece is None or side_of(piece) != self.turn:
            return False
        if not self._can_reach(from_row, from_col, to_row, to_col):
            return False
        return self._safe_after_move(from_row, from_col, to_row, to_col)

    def legal_moves(self, side):
        moves = []
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or side_of(piece) != side:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._can_reach(fr, fc, tr, tc) and self._safe_after_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    # ---- evaluation and minimax (tips only)
    def evaluate(self):
        """Material score from Red's perspective, with a small river-crossing bonus."""
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P" and self._crossed_river(side_of(piece), r):
                    value += 10
                score += value if side_of(piece) == RED else -value
        return score

    def _minimax(self, depth, side):
        if depth <= 0:
            return self.evaluate()
        moves = self.legal_moves(side)
        if not moves:
            return -MATE_SCORE if side == RED else MATE_SCORE
        values = []
        for move in moves:
            moved, captured = self._raw_apply(move)
            values.append(self._minimax(depth - 1, opposite(side)))
            self._raw_undo(move, moved, captured)
        return max(values) if side == RED else min(values)

    def best_move(self, depth=2):
        """Return ((fr, fc, tr, tc), score) for the side to move, or None."""
        side = self.turn
        moves = self.legal_moves(side)
        if not moves:
            return None
        best = None
        best_score = None
        for move in moves:
            moved, captured = self._raw_apply(move)
            score = self._minimax(depth - 1, opposite(side))
            self._raw_undo(move, moved, captured)
            if best_score is None or (side == RED and score > best_score) or (
                side == BLACK and score < best_score
            ):
                best, best_score = move, score
        return best, best_score

    def _show_hint(self):
        if len(self.moves) < HINT_MIN_MOVES:
            print("提示功能在第 %d 手之后（残局阶段）开放。" % HINT_MIN_MOVES)
            return
        result = self.best_move(depth=2)
        if result is None:
            print("当前没有可行走法。")
            return
        token, score = result
        print("建议走法：%s（局面评估 %+d，红方视角）" % (self._token_text(token), score))

    def _extra_command(self, cmd):
        if cmd in ("hint", "提示"):
            self._show_hint()
            return True
        return False

    # ---- notation
    @staticmethod
    def _token_text(token):
        fr, fc, tr, tc = token
        return "%s%d%s%d" % (chr(97 + fc), fr, chr(97 + tc), tr)

    # ---- hooks
    def _parse(self, text):
        normalized = text.replace(" ", "").lower()
        match = MOVE_PATTERN.match(normalized)
        if not match:
            return None, "格式应为 起点列行终点列行，如 b7b0（列 a-i，行 0-9）"
        fc = ord(match.group(1)) - 97
        fr = int(match.group(2))
        tc = ord(match.group(3)) - 97
        tr = int(match.group(4))
        return (fr, fc, tr, tc), ""

    def _validate(self, token):
        fr, fc, tr, tc = token
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            return False, "起点没有棋子"
        if side_of(piece) != self.turn:
            return False, "该棋子不属于当前走棋方"
        if not self._can_reach(fr, fc, tr, tc):
            return False, "不符合该棋子的走法规则，或被棋子阻挡"
        if not self._safe_after_move(fr, fc, tr, tc):
            return False, "该走法会使己方将帅被将军或导致将帅照面"
        return True, ""

    def _apply(self, token):
        mover = self.turn
        moved, captured = self._raw_apply(token)
        self.history.append((token, moved, captured))
        self.turn = opposite(mover)
        return self._token_text(token)

    def _undo(self):
        if not self.history:
            return False
        token, moved, captured = self.history.pop()
        self._raw_undo(token, moved, captured)
        self.turn = side_of(moved)
        return True

    def _after_move(self, mover, token):
        next_side = self.turn
        if not self.legal_moves(next_side):
            if self._in_check(next_side):
                reason = "将死"
            else:
                reason = "困毙（无合法走法）"
            self._finish(mover, reason)
            return
        if self._in_check(next_side):
            print("将军！")

    # ---- rendering
    def _symbol(self, row, col, compact=False):
        piece = self.board.get_piece(row, col)
        if piece is None:
            return "." if compact else "＋"
        if compact:
            return piece
        names = RED_NAMES if piece.isupper() else BLACK_NAMES
        return names[piece.upper()]

    def render_board(self, style="standard"):
        if style == "compact":
            return "\n".join(
                " ".join(self._symbol(r, c, compact=True) for c in range(COLS))
                for r in range(ROWS)
            )
        header = "   " + "".join(" %s" % chr(97 + c) for c in range(COLS))
        lines = [header]
        for r in range(ROWS):
            if r == 5:
                lines.append("    楚  河          汉  界")
            row_text = "".join(self._symbol(r, c) for c in range(COLS))
            line = "%2d %s" % (r, row_text)
            if style == "expanded":
                line += "  %d" % r
            lines.append(line)
        if style == "expanded":
            lines.append(header)
        return "\n".join(lines)

    def _render(self):
        player = self.current_player()
        side_name = "红方" if self.turn == RED else "黑方"
        print("第 %d 手 | 轮到：%s（%s）" % (len(self.moves) + 1, player.name, side_name))
        print(self.render_board(self.config.get_board_style()))
