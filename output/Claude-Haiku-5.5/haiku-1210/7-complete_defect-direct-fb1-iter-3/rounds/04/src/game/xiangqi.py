"""Chinese Chess (Xiangqi) battle module on a 9x10 board."""
import math
import re

from game.base import BaseGame
from game.render import render_grid

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COLUMN_LETTERS = "ABCDEFGHI"
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MOVE_PATTERN = re.compile(r"^([A-Za-z])\s*(\d{1,2})\s*-?\s*([A-Za-z])\s*(\d{1,2})$")
TIP_MIN_MOVES = 50          # tips are only offered in the endgame phase
MINIMAX_DEPTH = 2
MATE_SCORE = 100000


def piece_color(piece):
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, color):
    if not 3 <= col <= 5:
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def on_own_side(row, color):
    """True when a square is on the side of the river belonging to `color`."""
    return row >= 5 if color == RED else row <= 4


def crossed_river(row, color):
    return not on_own_side(row, color)


def format_position(row, col):
    return f"{COLUMN_LETTERS[col]}{row + 1}"


class XiangqiBoard:
    """10 rows x 9 columns. grid[0] is Black's back rank, grid[9] is Red's.

    Uppercase codes are Red, lowercase are Black:
    K king, A advisor, E elephant, H horse, R chariot, C cannon, P soldier.
    """

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        layout = "RHEAKAEHR"
        for col, code in enumerate(layout):
            self.grid[0][col] = code.lower()
            self.grid[9][col] = code
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def place_piece(self, row, col, piece):
        if piece is not None and piece not in PIECE_NAMES:
            raise ValueError(f"invalid piece code: {piece!r}")
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col] if in_bounds(row, col) else None


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    TITLE = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.turn = RED
        self.history = []  # (from_row, from_col, to_row, to_col, piece, captured)

    # ---- players -----------------------------------------------------------
    def player_for_color(self, color):
        return self.player1 if color == RED else self.player2

    def current_player(self):
        return self.player_for_color(self.turn)

    # ---- raw movement rules (no check legality) ---------------------------
    def _count_between(self, fr, fc, tr, tc):
        count = 0
        grid = self.board.grid
        if fr == tr:
            for col in range(min(fc, tc) + 1, max(fc, tc)):
                if grid[fr][col] is not None:
                    count += 1
        elif fc == tc:
            for row in range(min(fr, tr) + 1, max(fr, tr)):
                if grid[row][fc] is not None:
                    count += 1
        return count

    def _raw_move_ok(self, fr, fc, tr, tc):
        if not in_bounds(fr, fc) or not in_bounds(tr, tc):
            return False
        if (fr, fc) == (tr, tc):
            return False
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        color = piece_color(piece)
        target = grid[tr][tc]
        if target is not None and piece_color(target) == color:
            return False
        dr = tr - fr
        dc = tc - fc
        ad = abs(dr)
        ac = abs(dc)
        kind = piece.upper()

        if kind == "K":
            return ad + ac == 1 and in_palace(tr, tc, color)
        if kind == "A":
            return ad == 1 and ac == 1 and in_palace(tr, tc, color)
        if kind == "E":
            if ad != 2 or ac != 2 or not on_own_side(tr, color):
                return False
            eye_row, eye_col = (fr + tr) // 2, (fc + tc) // 2
            return grid[eye_row][eye_col] is None
        if kind == "H":
            if (ad, ac) not in ((2, 1), (1, 2)):
                return False
            if ad == 2:
                leg = (fr + dr // 2, fc)
            else:
                leg = (fr, fc + dc // 2)
            return grid[leg[0]][leg[1]] is None
        if kind == "R":
            if dr != 0 and dc != 0:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(fr, fc, tr, tc)
            return between == 0 if target is None else between == 1
        if kind == "P":
            forward = -1 if color == RED else 1
            if dr == forward and dc == 0:
                return True
            if dr == 0 and ac == 1:
                return crossed_river(fr, color)
            return False
        return False

    # ---- check detection ---------------------------------------------------
    def _find_king(self, color):
        target = "K" if color == RED else "k"
        for row in range(ROWS):
            for col in range(COLS):
                if self.board.grid[row][col] == target:
                    return row, col
        return None

    def _kings_face(self):
        red_king = self._find_king(RED)
        black_king = self._find_king(BLACK)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        return self._count_between(red_king[0], red_king[1],
                                   black_king[0], black_king[1]) == 0

    def _is_attacked(self, row, col, by_color):
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and piece_color(piece) == by_color:
                    if self._raw_move_ok(r, c, row, col):
                        return True
        return False

    def _in_check(self, color):
        king = self._find_king(color)
        if king is None:
            # A side without a general cannot be in check by definition.
            return False
        if self._is_attacked(king[0], king[1], opposite(color)):
            return True
        return self._kings_face()

    # ---- move generation ---------------------------------------------------
    def _apply_raw(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        return (fr, fc, tr, tc, piece, captured)

    def _revert(self, info):
        fr, fc, tr, tc, piece, captured = info
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured

    def _is_legal(self, fr, fc, tr, tc, color):
        if not self._raw_move_ok(fr, fc, tr, tc):
            return False
        piece = self.board.grid[fr][fc]
        if piece is None or piece_color(piece) != color:
            return False
        info = self._apply_raw(fr, fc, tr, tc)
        try:
            legal = not self._in_check(color)
        finally:
            self._revert(info)
        return legal

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Validate a move for the side to move: rules plus no self-check."""
        if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
            return False
        piece = self.board.grid[from_row][from_col]
        if piece is None or piece_color(piece) != self.turn:
            return False
        return self._is_legal(from_row, from_col, to_row, to_col, self.turn)

    def _legal_moves(self, color):
        moves = []
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or piece_color(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_legal(r, c, tr, tc, color):
                            moves.append((r, c, tr, tc))
        return moves

    # ---- evaluation and minimax (tips only) --------------------------------
    def _evaluate(self):
        score = 0
        for row in self.board.grid:
            for piece in row:
                if piece is None:
                    continue
                value = PIECE_VALUES[piece.upper()]
                score += value if piece_color(piece) == RED else -value
        return score

    def _minimax(self, depth, color):
        if depth == 0:
            return self._evaluate()
        moves = self._legal_moves(color)
        if not moves:
            return -MATE_SCORE if color == RED else MATE_SCORE
        best = -math.inf if color == RED else math.inf
        for fr, fc, tr, tc in moves:
            info = self._apply_raw(fr, fc, tr, tc)
            score = self._minimax(depth - 1, opposite(color))
            self._revert(info)
            best = max(best, score) if color == RED else min(best, score)
        return best

    def _best_move(self, depth):
        color = self.turn
        best_move = None
        best_score = -math.inf if color == RED else math.inf
        for fr, fc, tr, tc in self._legal_moves(color):
            info = self._apply_raw(fr, fc, tr, tc)
            score = self._minimax(depth - 1, opposite(color))
            self._revert(info)
            if (color == RED and score > best_score) or (color == BLACK and score < best_score):
                best_score = score
                best_move = (fr, fc, tr, tc)
        return best_move

    def tip(self):
        if self.finished:
            return "对局已结束。"
        if len(self.history) < TIP_MIN_MOVES:
            return f"残局提示仅在第{TIP_MIN_MOVES}手之后开放。"
        best = self._best_move(MINIMAX_DEPTH)
        if best is None:
            return "暂无可用提示。"
        fr, fc, tr, tc = best
        return f"建议走法: {format_position(fr, fc)}{format_position(tr, tc)}"

    # ---- moves -------------------------------------------------------------
    @staticmethod
    def _parse_move(text):
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.match(text.strip())
        if not match:
            return None
        letter_from = match.group(1).upper()
        letter_to = match.group(3).upper()
        if letter_from not in COLUMN_LETTERS or letter_to not in COLUMN_LETTERS:
            return None
        fr = int(match.group(2)) - 1
        tr = int(match.group(4)) - 1
        fc = COLUMN_LETTERS.index(letter_from)
        tc = COLUMN_LETTERS.index(letter_to)
        if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
            return None
        return fr, fc, tr, tc

    def _apply_move_text(self, text, record):
        if self.finished:
            return False, "对局已结束"
        parsed = self._parse_move(text)
        if parsed is None:
            return False, "走法格式错误，请输入如 B3B5 或 B3 B5（列 A-I，行 1-10）"
        fr, fc, tr, tc = parsed
        piece = self.board.grid[fr][fc]
        if piece is None:
            return False, "起点没有棋子"
        if piece_color(piece) != self.turn:
            return False, "该棋子不属于当前行棋方"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "走法不符合规则，或会导致己方被将军"

        player = self.current_player()
        notation = format_position(fr, fc) + format_position(tr, tc)
        info = self._apply_raw(fr, fc, tr, tc)
        self.history.append(info)
        self._last_move_undoable = True
        self._log(f"{player.name} 走 {notation}")
        if record:
            self.recorder.record_move(notation, player.player_id)

        captured = info[5]
        if captured is not None and captured.upper() == "K":
            self._finish(player, "win")
            return True, f"{player.name} 走 {notation}，吃掉将帅，获胜！"

        self.turn = opposite(self.turn)
        message = f"{player.name} 走 {notation}"
        if self._in_check(self.turn):
            message += "  将军！"
        if not self._legal_moves(self.turn):
            self._finish(player, "win")
            return True, message + f"  对方无子可动，{player.name} 获胜！"
        return True, message

    def _undo_board_state(self):
        if not self.history:
            return False
        info = self.history.pop()
        self._revert(info)
        self.turn = piece_color(info[4])
        return True

    # ---- presentation ------------------------------------------------------
    def render(self):
        cells = [[PIECE_NAMES[p] if p else "·" for p in row] for row in self.board.grid]
        return render_grid(
            cells,
            list(COLUMN_LETTERS),
            [str(i + 1) for i in range(ROWS)],
            self._style(),
            extra_after={4: "楚 河          汉 界"},
        )

    def _help_text(self):
        return ("输入走法如 B3B5 或 B3 B5；命令: undo悔棋 / forfeit认输 / "
                "tip提示 / quit保存退出")
