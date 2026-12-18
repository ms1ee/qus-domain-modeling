"""Chinese chess (xiangqi) battle module on a 9x10 board with minimax tips."""

import re

from game.base import BaseGame

ROWS = 10
COLS = 9
NO_CAPTURE_DRAW_LIMIT = 120
TIP_PIECE_LIMIT = 12
TIP_DEPTH = 2
MATE_SCORE = 10000
INF = float("inf")

PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒"}
VALID_CODES = set("KAEHRCPkaehrcp")
SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "    "}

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


class XiangqiBoard:
    """10 rows x 9 columns. grid[0] is Black's back rank, grid[9] is Red's."""

    def __init__(self):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def setup_initial(self):
        for r, line in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def place_piece(self, row, col, piece):
        if piece is not None and piece not in VALID_CODES:
            raise ValueError(f"unknown piece code: {piece!r}")
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    @staticmethod
    def _symbol(piece, style):
        if piece is None:
            return "." if style == "compact" else "·"
        if style == "compact":
            return piece
        return RED_NAMES.get(piece) or BLACK_NAMES[piece]

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, SEPARATORS["standard"])
        width = len(sep) * (COLS - 1) + COLS
        lines = ["   " + sep.join("abcdefghi")]
        for r in range(ROWS):
            cells = [self._symbol(self.grid[r][c], style) for c in range(COLS)]
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("   " + "楚 河".center(width // 2) + "汉 界".center(width - width // 2))
            if style == "expanded" and r < ROWS - 1:
                lines.append("")
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    SIDE_NAMES = ("红方", "黑方")
    HELP_TEXT = ("走法格式如 e9e8（列 a-i，行 0-9，行 0 为黑方底线，行 9 为红方底线）。"
                 " 指令: undo/悔棋  forfeit/认输  tip/提示  save/退出  help/帮助")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.board.setup_initial()
        self.no_capture_count = 0
        self.last_evaluation = None

    # ----- side helpers --------------------------------------------------
    @staticmethod
    def side_of_index(index):
        return "R" if index == 0 else "B"

    @staticmethod
    def _side_of_piece(piece):
        return "R" if piece.isupper() else "B"

    @staticmethod
    def _in_board(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    @staticmethod
    def _in_palace(row, col, side):
        if not (3 <= col <= 5):
            return False
        return 7 <= row <= 9 if side == "R" else 0 <= row <= 2

    @staticmethod
    def _own_half(row, side):
        return row >= 5 if side == "R" else row <= 4

    @staticmethod
    def _count_between(grid, fr, fc, tr, tc):
        """Count pieces strictly between two aligned squares."""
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

    # ----- movement rules ------------------------------------------------
    def _pseudo_legal(self, grid, fr, fc, tr, tc):
        """Movement rule check for one piece, ignoring self-check and flying general."""
        if not (self._in_board(fr, fc) and self._in_board(tr, tc)):
            return False
        if fr == tr and fc == tc:
            return False
        piece = grid[fr][fc]
        if piece is None:
            return False
        side = self._side_of_piece(piece)
        target = grid[tr][tc]
        if target is not None and self._side_of_piece(target) == side:
            return False
        dr = tr - fr
        dc = tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()
        if kind == "K":
            return self._in_palace(tr, tc, side) and adr + adc == 1
        if kind == "A":
            return self._in_palace(tr, tc, side) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2 or not self._own_half(tr, side):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if (adr, adc) not in ((2, 1), (1, 2)):
                return False
            if adr == 2:
                leg = (fr + dr // 2, fc)
            else:
                leg = (fr, fc + dc // 2)
            return grid[leg[0]][leg[1]] is None
        if kind in ("R", "C"):
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(grid, fr, fc, tr, tc)
            if kind == "R":
                return between == 0
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if side == "R" else 1
            if dr == forward and dc == 0:
                return True
            crossed = fr <= 4 if side == "R" else fr >= 5
            return crossed and dr == 0 and adc == 1
        return False

    def _find_general(self, grid, side):
        target = "K" if side == "R" else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if grid[r][c] == target:
                    return r, c
        return None

    def _generals_face(self, grid):
        red = self._find_general(grid, "R")
        black = self._find_general(grid, "B")
        if red is None or black is None or red[1] != black[1]:
            return False
        return self._count_between(grid, red[0], red[1], black[0], black[1]) == 0

    def _is_attacked(self, grid, row, col, by_side):
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and self._side_of_piece(piece) == by_side:
                    if self._pseudo_legal(grid, r, c, row, col):
                        return True
        return False

    def _in_check(self, grid, side):
        general = self._find_general(grid, side)
        if general is None:
            return True
        enemy = "B" if side == "R" else "R"
        return self._is_attacked(grid, general[0], general[1], enemy)

    @staticmethod
    def _apply(grid, move):
        fr, fc, tr, tc = move
        new_grid = [row[:] for row in grid]
        new_grid[tr][tc] = new_grid[fr][fc]
        new_grid[fr][fc] = None
        return new_grid

    def _move_legal_on(self, grid, side, fr, fc, tr, tc):
        piece = grid[fr][fc] if self._in_board(fr, fc) else None
        if piece is None or self._side_of_piece(piece) != side:
            return False
        if not self._pseudo_legal(grid, fr, fc, tr, tc):
            return False
        new_grid = self._apply(grid, (fr, fc, tr, tc))
        return not self._in_check(new_grid, side) and not self._generals_face(new_grid)

    def _legal_moves(self, grid, side):
        moves = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or self._side_of_piece(piece) != side:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._move_legal_on(grid, side, r, c, tr, tc):
                            moves.append((r, c, tr, tc))
        return moves

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Rules check for the piece on the start square (owner's side), including
        self-check and flying-general rules. Turn order is checked by is_legal()."""
        if self.finished:
            return False
        if not (self._in_board(from_row, from_col) and self._in_board(to_row, to_col)):
            return False
        piece = self.board.get_piece(from_row, from_col)
        if piece is None:
            return False
        side = self._side_of_piece(piece)
        return self._move_legal_on(self.board.grid, side, from_row, from_col, to_row, to_col)

    # ----- hooks ---------------------------------------------------------
    def parse_move(self, text):
        match = re.fullmatch(r"\s*([a-iA-I])\s*([0-9])\s*[-\s]?\s*([a-iA-I])\s*([0-9])\s*", text or "")
        if not match:
            raise ValueError("走法格式错误，请输入如 e9e8 的走法（列 a-i，行 0-9）。")
        fc = ord(match.group(1).lower()) - ord("a")
        fr = int(match.group(2))
        tc = ord(match.group(3).lower()) - ord("a")
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def is_legal(self, move):
        fr, fc, tr, tc = move
        piece = self.board.get_piece(fr, fc) if self._in_board(fr, fc) else None
        if piece is None:
            return False
        if self._side_of_piece(piece) != self.side_of_index(self.current_index):
            return False
        return self._is_valid_move(fr, fc, tr, tc)

    def illegal_reason(self, move):
        fr, fc, tr, tc = move
        if self.finished:
            return "对局已结束。"
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            return "起点没有棋子。"
        if self._side_of_piece(piece) != self.side_of_index(self.current_index):
            return "这不是你的棋子，现在轮到对方走棋。"
        if not self._pseudo_legal(self.board.grid, fr, fc, tr, tc):
            return "该棋子不能这样走。"
        return "此走法会导致己方将帅被将军或将帅照面。"

    def describe_move(self, move):
        fr, fc, tr, tc = move
        return f"{chr(ord('a') + fc)}{fr}{chr(ord('a') + tc)}{tr}"

    def _do_move(self, move):
        fr, fc, tr, tc = move
        piece = self.board.get_piece(fr, fc)
        captured = self.board.get_piece(tr, tc)
        previous = self.no_capture_count
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        self.no_capture_count = 0 if captured else previous + 1
        return {"piece": piece, "captured": captured, "previous_count": previous}

    def _undo_move(self, move, undo_info):
        fr, fc, tr, tc = move
        self.board.place_piece(fr, fc, undo_info["piece"])
        self.board.place_piece(tr, tc, undo_info["captured"])
        self.no_capture_count = undo_info["previous_count"]

    def check_outcome(self, move, mover_index):
        opponent_side = self.side_of_index(1 - mover_index)
        if not self._legal_moves(self.board.grid, opponent_side):
            self.finish(mover_index, "对方无子可动（将死或困毙）")
        elif self.no_capture_count >= NO_CAPTURE_DRAW_LIMIT:
            self.finish(None, f"连续 {NO_CAPTURE_DRAW_LIMIT} 回合无吃子")

    def post_move_hint(self, move):
        side = self.side_of_index(self.current_index)
        if self._in_check(self.board.grid, side):
            return "【将军】"
        return ""

    # ----- minimax evaluation (tips only) ---------------------------------
    def _evaluate(self, grid):
        """Material score from Red's perspective, with a small bonus for crossed soldiers."""
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P":
                    crossed = (piece.isupper() and r <= 4) or (not piece.isupper() and r >= 5)
                    if crossed:
                        value += 15
                score += value if piece.isupper() else -value
        return score

    def _minimax(self, grid, side, depth, alpha, beta):
        moves = self._legal_moves(grid, side)
        if not moves:
            return -MATE_SCORE if side == "R" else MATE_SCORE
        if depth == 0:
            return self._evaluate(grid)
        next_side = "B" if side == "R" else "R"
        if side == "R":
            best = -INF
            for move in moves:
                best = max(best, self._minimax(self._apply(grid, move), next_side, depth - 1, alpha, beta))
                alpha = max(alpha, best)
                if beta <= alpha:
                    break
            return best
        best = INF
        for move in moves:
            best = min(best, self._minimax(self._apply(grid, move), next_side, depth - 1, alpha, beta))
            beta = min(beta, best)
            if beta <= alpha:
                break
        return best

    def _best_move(self, grid, side, depth):
        moves = self._legal_moves(grid, side)
        if not moves:
            return None, None
        next_side = "B" if side == "R" else "R"
        best_move = None
        best_score = -INF if side == "R" else INF
        for move in moves:
            score = self._minimax(self._apply(grid, move), next_side, depth - 1, -INF, INF)
            if (side == "R" and score > best_score) or (side == "B" and score < best_score):
                best_score = score
                best_move = move
        return best_score, best_move

    def get_tip(self):
        """Tips are offered only in the endgame phase (<= TIP_PIECE_LIMIT pieces left)."""
        pieces = sum(1 for row in self.board.grid for piece in row if piece is not None)
        if pieces > TIP_PIECE_LIMIT:
            return f"提示功能仅在残局阶段开放（场上棋子不超过 {TIP_PIECE_LIMIT} 枚）。"
        side = self.side_of_index(self.current_index)
        score, move = self._best_move(self.board.grid, side, TIP_DEPTH)
        if move is None:
            return "当前没有合法走法。"
        suggested = self.describe_move(move)
        self.last_evaluation = {"score": score, "suggested_move": suggested}
        return f"推荐走法: {suggested}   局面评分(红方视角): {score:+.0f}"

    # ----- rendering -----------------------------------------------------
    def render(self):
        style = self.display_style()
        last = self.history[-1]["coord"] if self.history else "无"
        return "\n".join([
            f"中国象棋  红方(先手): {self.player1.name}   黑方(后手): {self.player2.name}",
            self.board.render(style),
            f"上一手: {last}   已进行 {len(self.history)} 手",
        ])
