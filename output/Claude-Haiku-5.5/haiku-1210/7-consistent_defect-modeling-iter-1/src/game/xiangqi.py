"""Chinese chess (Xiangqi) on a 9x10 board with full movement rules and minimax tips."""

import re

from game.common import BaseGame

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COLUMN_LETTERS = "abcdefghi"
PIECE_NAMES = {
    "K": ("帅", "将"),
    "A": ("仕", "士"),
    "E": ("相", "象"),
    "H": ("马", "马"),
    "R": ("车", "车"),
    "C": ("炮", "炮"),
    "P": ("兵", "卒"),
}
PALACES = {RED: (7, 9, 3, 5), BLACK: (0, 2, 3, 5)}  # row_min, row_max, col_min, col_max
PIECE_VALUES = {"K": 10000, "R": 900, "C": 450, "H": 400, "A": 200, "E": 200, "P": 100}
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
BACK_RANK = ("R", "H", "E", "A", "K", "A", "E", "H", "R")


def side_of(piece):
    return RED if piece.isupper() else BLACK


def opponent_of(side):
    return BLACK if side == RED else RED


def display_name(piece):
    names = PIECE_NAMES[piece.upper()]
    return names[0] if piece.isupper() else names[1]


class XiangqiBoard:
    def __init__(self):
        self.rows = ROWS
        self.columns = COLS
        self.style = "standard"
        self.river_marker = "楚河 汉界"
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial_layout()

    def setup_initial_layout(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        for col, kind in enumerate(BACK_RANK):
            self.grid[0][col] = kind.lower()
            self.grid[9][col] = kind
        for col in (1, 7):
            self.grid[2][col] = "c"
            self.grid[7][col] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def place_piece(self, row, col, piece):
        """Places a piece; None clears the cell."""
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COLUMN_LETTERS), "   (黑方在上 / 红方在下)"]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                cells.append(display_name(piece) if piece else "+")
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("   ---------- 楚河 汉界 ----------")
        return "\n".join(lines)


class MinimaxEvaluator:
    """Material-based minimax used only to produce tips and recent-move evaluation trends."""

    MATE_SCORE = 100000

    def __init__(self, search_depth=2, tip_window_moves=10):
        self.search_depth = search_depth
        self.tip_window_moves = tip_window_moves

    def evaluate(self, grid, perspective=RED):
        total = 0
        for row in grid:
            for piece in row:
                if piece:
                    value = PIECE_VALUES[piece.upper()]
                    total += value if side_of(piece) == RED else -value
        return total if perspective == RED else -total

    def minimax(self, game, grid, side_to_move, depth, root_side):
        if depth <= 0:
            return self.evaluate(grid, root_side)
        moves = game.legal_moves(side_to_move, grid)
        if not moves:
            return -self.MATE_SCORE if side_to_move == root_side else self.MATE_SCORE
        next_side = opponent_of(side_to_move)
        if side_to_move == root_side:
            best = float("-inf")
            for move in moves:
                child = XiangqiGame.apply_on_copy(grid, move)
                best = max(best, self.minimax(game, child, next_side, depth - 1, root_side))
        else:
            best = float("inf")
            for move in moves:
                child = XiangqiGame.apply_on_copy(grid, move)
                best = min(best, self.minimax(game, child, next_side, depth - 1, root_side))
        return best

    def best_move(self, game, side):
        grid = game.board.grid
        moves = game.legal_moves(side, grid)
        if not moves:
            return None
        best_move = None
        best_score = float("-inf")
        for move in moves:
            child = XiangqiGame.apply_on_copy(grid, move)
            score = self.minimax(game, child, opponent_of(side), self.search_depth - 1, side)
            if score > best_score:
                best_score = score
                best_move = move
        return best_move, best_score

    def recent_trend(self, moves):
        """Red-perspective evaluations recorded after each of the last tip_window_moves moves."""
        window = moves[-self.tip_window_moves:] if self.tip_window_moves > 0 else []
        return [record.score for record in window]


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    SIDE_LABELS = ("红方", "黑方")
    MOVE_RE = re.compile(r"^([a-iA-I])\s*(\d)\s*[-\s]?\s*([a-iA-I])\s*(\d)$")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.evaluator = MinimaxEvaluator(search_depth=2, tip_window_moves=10)
        self.is_stalemate = False

    # ------------------------------------------------------------ properties
    @property
    def current_turn(self):
        return RED if self.current_index == 0 else BLACK

    @property
    def is_king_facing(self):
        return self._kings_face(self.board.grid)

    def render_board(self, style=None):
        if style is None:
            style = self.config_manager.board_style if self.config_manager else "standard"
        return self.board.render(style)

    # -------------------------------------------------------- geometry helpers
    @staticmethod
    def _inside(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    @staticmethod
    def apply_on_copy(grid, move):
        fr, fc, tr, tc = move
        child = [row[:] for row in grid]
        child[tr][tc] = child[fr][fc]
        child[fr][fc] = None
        return child

    @staticmethod
    def _count_between(grid, fr, fc, tr, tc):
        """Number of pieces strictly between two squares on the same row or column."""
        count = 0
        if fr == tr:
            step = 1 if tc > fc else -1
            for col in range(fc + step, tc, step):
                if grid[fr][col] is not None:
                    count += 1
        elif fc == tc:
            step = 1 if tr > fr else -1
            for row in range(fr + step, tr, step):
                if grid[row][fc] is not None:
                    count += 1
        return count

    # ------------------------------------------------------- movement rules
    def _pattern_ok(self, grid, fr, fc, tr, tc):
        """Checks the movement pattern, blocking rules and palace/river limits for one piece."""
        if not (self._inside(fr, fc) and self._inside(tr, tc)):
            return False
        if (fr, fc) == (tr, tc):
            return False
        piece = grid[fr][fc]
        if piece is None:
            return False
        side = side_of(piece)
        kind = piece.upper()
        target = grid[tr][tc]
        if target is not None and side_of(target) == side:
            return False
        d_row = tr - fr
        d_col = tc - fc
        abs_r = abs(d_row)
        abs_c = abs(d_col)

        if kind == "K":
            r_min, r_max, c_min, c_max = PALACES[side]
            in_palace = r_min <= tr <= r_max and c_min <= tc <= c_max
            return in_palace and abs_r + abs_c == 1
        if kind == "A":
            r_min, r_max, c_min, c_max = PALACES[side]
            in_palace = r_min <= tr <= r_max and c_min <= tc <= c_max
            return in_palace and abs_r == 1 and abs_c == 1
        if kind == "E":
            if abs_r != 2 or abs_c != 2:
                return False
            if side == RED and tr < 5:
                return False
            if side == BLACK and tr > 4:
                return False
            return grid[fr + d_row // 2][fc + d_col // 2] is None  # elephant's eye
        if kind == "H":
            if abs_r == 2 and abs_c == 1:
                leg = (fr + d_row // 2, fc)
            elif abs_r == 1 and abs_c == 2:
                leg = (fr, fc + d_col // 2)
            else:
                return False
            return grid[leg[0]][leg[1]] is None  # horse's leg
        if kind == "R":
            if d_row != 0 and d_col != 0:
                return False
            return self._count_between(grid, fr, fc, tr, tc) == 0
        if kind == "C":
            if d_row != 0 and d_col != 0:
                return False
            between = self._count_between(grid, fr, fc, tr, tc)
            if target is None:
                return between == 0
            return between == 1  # cannon must jump exactly one screen to capture
        if kind == "P":
            forward = -1 if side == RED else 1
            if d_row == forward and d_col == 0:
                return True
            crossed = (side == RED and fr <= 4) or (side == BLACK and fr >= 5)
            return crossed and d_row == 0 and abs_c == 1
        return False

    def _find_king(self, grid, side):
        target = "K" if side == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if grid[r][c] == target:
                    return r, c
        return None

    def _kings_face(self, grid):
        red_king = self._find_king(grid, RED)
        black_king = self._find_king(grid, BLACK)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self._count_between(grid, red_king[0], red_king[1], black_king[0], black_king[1]) == 0

    def _is_attacked(self, grid, row, col, by_side):
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and side_of(piece) == by_side:
                    if self._pattern_ok(grid, r, c, row, col):
                        return True
        return False

    def _in_check(self, grid, side):
        king = self._find_king(grid, side)
        if king is None:
            return False
        return self._is_attacked(grid, king[0], king[1], opponent_of(side))

    def _leaves_king_safe(self, grid, fr, fc, tr, tc):
        side = side_of(grid[fr][fc])
        child = self.apply_on_copy(grid, (fr, fc, tr, tc))
        return not self._in_check(child, side) and not self._kings_face(child)

    def legal_moves(self, side, grid=None):
        grid = self.board.grid if grid is None else grid
        moves = []
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or side_of(piece) != side:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._pattern_ok(grid, fr, fc, tr, tc) and \
                                self._leaves_king_safe(grid, fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (self._inside(from_row, from_col) and self._inside(to_row, to_col)):
            return False
        grid = self.board.grid
        if grid[from_row][from_col] is None:
            return False
        if not self._pattern_ok(grid, from_row, from_col, to_row, to_col):
            return False
        return self._leaves_king_safe(grid, from_row, from_col, to_row, to_col)

    # ------------------------------------------------------------- play
    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = self.MOVE_RE.match(text.strip())
        if not match:
            return None
        fc = COLUMN_LETTERS.index(match.group(1).lower())
        fr = int(match.group(2))
        tc = COLUMN_LETTERS.index(match.group(3).lower())
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def play_move(self, text):
        if self.is_finished:
            return False, "对局已结束"
        move = self._parse_move(text)
        if move is None:
            return False, "走法格式错误，请输入如 b2 b4 的起点与终点（列 a-i，行 0-9）"
        fr, fc, tr, tc = move
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            return False, "起点没有棋子"
        if side_of(piece) != self.current_turn:
            return False, f"这不是你的棋子（当前应由{self.current_side_label()}走棋）"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "该走法不合规：违反棋子走法/蹩腿塞象眼，或会导致己方被将军、老将照面"
        return True, self._apply_move(fr, fc, tr, tc)

    def apply_notation(self, notation):
        if self.is_finished:
            return False
        move = self._parse_move(notation)
        if move is None:
            return False
        fr, fc, _, _ = move
        piece = self.board.get_piece(fr, fc)
        if piece is None or side_of(piece) != self.current_turn:
            return False
        if not self._is_valid_move(*move):
            return False
        self._apply_move(*move)
        return True

    def _apply_move(self, fr, fc, tr, tc):
        grid = self.board.grid
        mover = grid[fr][fc]
        captured = grid[tr][tc]
        mover_player = self.players[self.current_index]
        side = side_of(mover)
        grid[tr][tc] = mover
        grid[fr][fc] = None

        from_text = f"{COLUMN_LETTERS[fc]}{fr}"
        to_text = f"{COLUMN_LETTERS[tc]}{tr}"
        notation = from_text + to_text
        score = self.evaluator.evaluate(grid, RED)
        self.record_move(notation, from_text, to_text, (fr, fc, tr, tc, mover, captured), score)

        color = "红" if side == RED else "黑"
        messages = [f"{mover_player.name}({color}) {display_name(mover)} {from_text}->{to_text}"]
        if captured is not None:
            messages.append(f"吃掉 {display_name(captured)}")
        if captured is not None and captured.upper() == "K":
            self.finish(mover_player, "king captured")
            messages.append(f"{mover_player.name} 获胜")
            return " ".join(messages)

        opponent = opponent_of(side)
        if self._in_check(grid, opponent):
            messages.append("将军！")
        if not self.legal_moves(opponent, grid):
            self.is_stalemate = True
            self.finish(mover_player, "stalemate")
            messages.append(f"对方无棋可走（困毙），{mover_player.name} 获胜")
        return " ".join(messages)

    def _restore(self, undo_info):
        fr, fc, tr, tc, mover, captured = undo_info
        grid = self.board.grid
        grid[fr][fc] = mover
        grid[tr][tc] = captured

    # ------------------------------------------------------------- tips
    def request_tip(self):
        if self.is_finished:
            return "对局已结束，无需提示"
        result = self.evaluator.best_move(self, self.current_turn)
        if result is None:
            return "当前无可行走法"
        move, score = result
        fr, fc, tr, tc = move
        text = (f"[提示] 建议走 {COLUMN_LETTERS[fc]}{fr} -> {COLUMN_LETTERS[tc]}{tr}"
                f"（{self.evaluator.search_depth}层极小化极大搜索，评分 {score}）")
        recent = self.evaluator.recent_trend(self.moves)
        if recent:
            text += f"\n最近{len(recent)}步局面评分(红方视角): " + ", ".join(str(s) for s in recent)
        return text
