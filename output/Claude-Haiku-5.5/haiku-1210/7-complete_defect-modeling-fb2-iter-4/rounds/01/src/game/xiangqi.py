"""Chinese chess (xiangqi) battle module with a full piece movement rule engine."""

import re

from game.base import BaseGame
from game.render import render_grid

XIANGQI_ROWS = 10
XIANGQI_COLS = 9
FILE_LETTERS = "abcdefghi"
RIVER_UPPER_ROW = 4
RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"k": "将", "a": "士", "e": "象", "h": "马", "r": "車", "c": "砲", "p": "卒"}
PIECE_VALUES = {"K": 10000, "R": 900, "C": 450, "H": 400, "A": 200, "E": 200, "P": 100}
SOLDIER_CROSSING_BONUS = 20
MATE_SCORE = 100000
_MOVE_PATTERN = re.compile(r"^([a-iA-I])(\d)\s*-?\s*([a-iA-I])(\d)$")


def parse_xiangqi_move(text):
    """Parse a move such as 'b2-e2' into (from_row, from_col, to_row, to_col)."""
    if not isinstance(text, str):
        return None
    match = _MOVE_PATTERN.match(text.strip())
    if not match:
        return None
    fc = FILE_LETTERS.index(match.group(1).lower())
    fr = int(match.group(2))
    tc = FILE_LETTERS.index(match.group(3).lower())
    tr = int(match.group(4))
    return fr, fc, tr, tc


def format_xiangqi_move(fr, fc, tr, tc):
    return f"{FILE_LETTERS[fc]}{fr}-{FILE_LETTERS[tc]}{tr}"


def _in_bounds(row, col):
    return 0 <= row < XIANGQI_ROWS and 0 <= col < XIANGQI_COLS


def _in_palace(row, col, red):
    rows = (7, 8, 9) if red else (0, 1, 2)
    return row in rows and 3 <= col <= 5


def _count_between(grid, fr, fc, tr, tc):
    """Count pieces strictly between two aligned points (same row or same column)."""
    count = 0
    if fr == tr:
        low, high = sorted((fc, tc))
        for c in range(low + 1, high):
            if grid[fr][c] is not None:
                count += 1
    elif fc == tc:
        low, high = sorted((fr, tr))
        for r in range(low + 1, high):
            if grid[r][fc] is not None:
                count += 1
    return count


def _can_move(grid, fr, fc, tr, tc):
    """Pseudo-legal movement rule for the piece at (fr, fc) (ignores self-check)."""
    if not (_in_bounds(fr, fc) and _in_bounds(tr, tc)):
        return False
    if fr == tr and fc == tc:
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    red = piece.isupper()
    if target is not None and target.isupper() == red:
        return False
    dr = tr - fr
    dc = tc - fc
    adr = abs(dr)
    adc = abs(dc)
    kind = piece.upper()

    if kind == "K":
        return _in_palace(tr, tc, red) and adr + adc == 1
    if kind == "A":
        return _in_palace(tr, tc, red) and adr == 1 and adc == 1
    if kind == "E":
        if (adr, adc) != (2, 2):
            return False
        if (red and tr < 5) or ((not red) and tr > RIVER_UPPER_ROW):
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
        return _count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if dr != 0 and dc != 0:
            return False
        between = _count_between(grid, fr, fc, tr, tc)
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if red else 1
        if dr == forward and dc == 0:
            return True
        crossed = fr <= RIVER_UPPER_ROW if red else fr > RIVER_UPPER_ROW
        return crossed and dr == 0 and adc == 1
    return False


def _find_king(grid, red):
    target = "K" if red else "k"
    for r in range(XIANGQI_ROWS):
        for c in range(XIANGQI_COLS):
            if grid[r][c] == target:
                return r, c
    return None


def _kings_face(grid):
    red_king = _find_king(grid, True)
    black_king = _find_king(grid, False)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    return _count_between(grid, red_king[0], red_king[1], black_king[0], black_king[1]) == 0


def _is_attacked(grid, row, col, by_red):
    for r in range(XIANGQI_ROWS):
        for c in range(XIANGQI_COLS):
            piece = grid[r][c]
            if piece is not None and piece.isupper() == by_red and _can_move(grid, r, c, row, col):
                return True
    return False


def _in_check(grid, red):
    king = _find_king(grid, red)
    if king is None:
        return True
    if _kings_face(grid):
        return True
    return _is_attacked(grid, king[0], king[1], not red)


def _pseudo_moves(grid, red):
    moves = []
    for fr in range(XIANGQI_ROWS):
        for fc in range(XIANGQI_COLS):
            piece = grid[fr][fc]
            if piece is None or piece.isupper() != red:
                continue
            for tr in range(XIANGQI_ROWS):
                for tc in range(XIANGQI_COLS):
                    if _can_move(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def _apply(grid, fr, fc, tr, tc):
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def _evaluate(grid):
    """Material plus soldier-advancement evaluation from Red's point of view."""
    score = 0
    for r in range(XIANGQI_ROWS):
        for c in range(XIANGQI_COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            value = PIECE_VALUES[piece.upper()]
            if piece == "P" and r <= RIVER_UPPER_ROW:
                value += SOLDIER_CROSSING_BONUS
            elif piece == "p" and r > RIVER_UPPER_ROW:
                value += SOLDIER_CROSSING_BONUS
            score += value if piece.isupper() else -value
    return score


def _minimax(grid, red_turn, depth):
    if depth == 0:
        return _evaluate(grid)
    moves = _pseudo_moves(grid, red_turn)
    if not moves:
        return -MATE_SCORE if red_turn else MATE_SCORE
    if red_turn:
        return max(_minimax(_apply(grid, *m), False, depth - 1) for m in moves)
    return min(_minimax(_apply(grid, *m), True, depth - 1) for m in moves)


class XiangqiBoard:
    """9x10 board. grid[row][col]: row 0 = Black's back rank, row 9 = Red's back rank."""

    def __init__(self, setup=True):
        self.rows = XIANGQI_ROWS
        self.columns = XIANGQI_COLS
        self.grid = [[None] * XIANGQI_COLS for _ in range(XIANGQI_ROWS)]
        if setup:
            self.setup_initial_position()

    def setup_initial_position(self):
        back_rank = ["r", "h", "e", "a", "k", "a", "e", "h", "r"]
        for c, piece in enumerate(back_rank):
            self.grid[0][c] = piece
            self.grid[9][c] = piece.upper()
        for c in (1, 7):
            self.grid[2][c] = "c"
            self.grid[7][c] = "C"
        for c in (0, 2, 4, 6, 8):
            self.grid[3][c] = "p"
            self.grid[6][c] = "P"

    def place_piece(self, row, col, piece):
        """Place a piece code, or clear the cell when piece is None."""
        self.grid[row][col] = piece

    def piece_at(self, row, col):
        return self.grid[row][col]

    def can_move(self, fr, fc, tr, tc):
        return _can_move(self.grid, fr, fc, tr, tc)

    def is_legal_move(self, fr, fc, tr, tc):
        if not self.can_move(fr, fc, tr, tc):
            return False
        red = self.grid[fr][fc].isupper()
        return not _in_check(_apply(self.grid, fr, fc, tr, tc), red)

    def in_check(self, red):
        return _in_check(self.grid, red)

    def legal_moves(self, red):
        return [m for m in _pseudo_moves(self.grid, red)
                if not _in_check(_apply(self.grid, *m), red)]

    def has_legal_moves(self, red):
        for move in _pseudo_moves(self.grid, red):
            if not _in_check(_apply(self.grid, *move), red):
                return True
        return False


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    HELP_TEXT = ("操作说明: 输入走法如 b2-e2（列 a-i，行 0-9）落子 | u 撤销上一手 | "
                 "f 认输 | t 提示 | s 保存并返回菜单 | h 帮助")

    def __init__(self, player1, player2, db_manager, config_manager=None, game_id=None):
        super().__init__(player1, player2, db_manager, config_manager, game_id)
        self.board = XiangqiBoard()
        self._stack = []

    @property
    def turn_is_red(self):
        """Player1 plays Red and moves first."""
        return self.turn_player is self.player1

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        if not (_in_bounds(from_row, from_col) and _in_bounds(to_row, to_col)):
            return False
        piece = self.board.piece_at(from_row, from_col)
        if piece is None:
            return False
        if piece.isupper() != self.turn_is_red:
            return False
        return self.board.is_legal_move(from_row, from_col, to_row, to_col)

    def _apply(self, fr, fc, tr, tc):
        piece = self.board.piece_at(fr, fc)
        captured = self.board.piece_at(tr, tc)
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        self._stack.append((fr, fc, tr, tc, piece, captured))
        self._record_move(format_xiangqi_move(fr, fc, tr, tc))
        mover = self.turn_player
        self._switch_turn()
        opponent_red = self.turn_is_red
        if not self.board.has_legal_moves(opponent_red):
            if self.board.in_check(opponent_red):
                self._finish(mover, "checkmate")
            else:
                self._finish(mover, "stalemate")
            return
        if self.board.in_check(opponent_red):
            self.output_func("将军！")

    def _handle_move_input(self, text):
        parsed = parse_xiangqi_move(text)
        if parsed is None:
            self.output_func("走法格式无效，请输入如 b2-e2 的走法（列 a-i，行 0-9）。")
            return
        fr, fc, tr, tc = parsed
        piece = self.board.piece_at(fr, fc)
        if piece is None:
            self.output_func("起点没有棋子。")
            return
        if piece.isupper() != self.turn_is_red:
            self.output_func("这不是你的棋子。")
            return
        if not self._is_valid_move(fr, fc, tr, tc):
            self.output_func("走法不合法，请检查棋子走法或是否会使己方被将军。")
            return
        self._apply(fr, fc, tr, tc)

    def _undo_last(self):
        if not self._stack:
            return False
        fr, fc, tr, tc, piece, captured = self._stack.pop()
        self.board.place_piece(fr, fc, piece)
        self.board.place_piece(tr, tc, captured)
        self._switch_turn()
        return True

    def _replay_move(self, notation):
        parsed = parse_xiangqi_move(notation)
        if parsed is None or not self._is_valid_move(*parsed):
            return False
        self._apply(*parsed)
        return True

    def suggest_move(self):
        """Minimax (depth 2) suggestion for the side to move. Returns (move, score) or None."""
        if self.finished:
            return None
        red = self.turn_is_red
        best_move = None
        best_score = None
        for move in self.board.legal_moves(red):
            score = _minimax(_apply(self.board.grid, *move), not red, 1)
            if best_move is None or (red and score > best_score) or (not red and score < best_score):
                best_move, best_score = move, score
        if best_move is None:
            return None
        return best_move, best_score

    def tip(self):
        """Tips are advisory only and are not used to play the opponent."""
        suggestion = self.suggest_move()
        if suggestion is None:
            self.output_func("当前没有可用走法。")
            return
        move, score = suggestion
        self.output_func(f"提示（极小化极大搜索，仅供参考）：建议走 "
                         f"{format_xiangqi_move(*move)}，局面评分 {score:+d}")

    def render(self):
        style = self.display_style()
        grid = self.board.grid
        cells = []
        for r in range(XIANGQI_ROWS):
            row = []
            for c in range(XIANGQI_COLS):
                piece = grid[r][c]
                if piece is None:
                    row.append("+")
                elif style == "compact":
                    row.append(piece)
                else:
                    row.append(RED_NAMES[piece] if piece.isupper() else BLACK_NAMES[piece])
            cells.append(row)
        river = {RIVER_UPPER_ROW: "      ~~~~~~~~ 楚 河 ~~~~~~~ 汉 界 ~~~~~~~~"}
        header = (f"象棋 | 已下 {len(self.notations)} 手 | "
                  f"红方 {self.player1.name} vs 黑方 {self.player2.name} | "
                  f"轮到: {self.turn_player.name}({'红' if self.turn_is_red else '黑'})")
        body = render_grid(cells, list(FILE_LETTERS), [str(i) for i in range(XIANGQI_ROWS)],
                           style, extra_lines=river)
        return header + "\n" + body
