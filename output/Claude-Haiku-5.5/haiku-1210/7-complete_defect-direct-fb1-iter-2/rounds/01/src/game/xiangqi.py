"""Chinese Chess (Xiangqi) battle module with full movement rules and minimax tips."""
import re

from game.base import BaseGame

RED = "red"
BLACK = "black"
ROWS = 10
COLS = 9
COL_LETTERS = "ABCDEFGHI"
RED_PALACE_ROWS = (7, 8, 9)
BLACK_PALACE_ROWS = (0, 1, 2)
PALACE_COLS = (3, 4, 5)
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 50, "P": 10}
RED_GLYPHS = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_GLYPHS = {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"}
MOVE_PATTERN = re.compile(r"^([A-Ia-i])(\d)[\s\-]*([A-Ia-i])(\d)$")
TIP_MIN_MOVES = 40      # tips (minimax) are only offered in the late-game phase
TIP_DEPTH = 2           # plies searched: own move + opponent reply, then evaluation
NEG_INF = float("-inf")
POS_INF = float("inf")


def piece_color(piece):
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def render_board(grid, style="standard"):
    """Render the 10x9 board. Row 0 is Black's back rank, row 9 is Red's back rank."""
    if style == "compact":
        sep = ""
    elif style == "expanded":
        sep = "   "
    else:
        sep = " "
    lines = ["   " + sep.join(COL_LETTERS)]
    for r in range(ROWS):
        cells = []
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                cells.append("+")
            elif style == "expanded":
                if piece_color(piece) == RED:
                    cells.append(RED_GLYPHS[piece.upper()])
                else:
                    cells.append(BLACK_GLYPHS[piece.upper()])
            else:
                cells.append(piece)
        lines.append(f"{r:>2} " + sep.join(cells))
        if r == 4:
            lines.append("    楚 河" + "          " + "汉 界")
        if style == "expanded" and r < ROWS - 1:
            lines.append("")
    return "\n".join(lines)


class XiangqiBoard:
    """10x9 board. Uppercase = Red, lowercase = Black.
    K/k king, A/a advisor, E/e elephant, H/h horse, R/r chariot, C/c cannon, P/p soldier."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def setup_initial(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        back = "RHEAKAEHR"
        for col, code in enumerate(back):
            self.grid[9][col] = code
            self.grid[0][col] = code.lower()
        self.grid[7][1] = "C"
        self.grid[7][7] = "C"
        self.grid[2][1] = "c"
        self.grid[2][7] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"


class XiangqiGame(BaseGame):
    """Two-player Xiangqi. Player1 plays Red and moves first."""

    GAME_TYPE = "xiangqi"
    TITLE = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ------------------------------------------------------------------ helpers
    def color_of_player(self, player):
        return RED if player.player_id == self.player1.player_id else BLACK

    def side_name(self, player):
        return "红方" if self.color_of_player(player) == RED else "黑方"

    def help_text(self):
        return ("指令说明: 输入走法如 B2B4（列A-I，行0-9，行0为黑方底线，行9为红方底线）；"
                "undo 悔棋（仅最后一步）；forfeit 认输；tip 提示（第40手后可用）；"
                "quit 暂存并返回主菜单；help 帮助。")

    def render(self, output):
        output(render_board(self.board.grid, self._style()))

    def _in_palace(self, row, col, color):
        rows = RED_PALACE_ROWS if color == RED else BLACK_PALACE_ROWS
        return row in rows and col in PALACE_COLS

    def _on_own_side(self, row, color):
        return row >= 5 if color == RED else row <= 4

    def _crossed_river(self, row, color):
        return row <= 4 if color == RED else row >= 5

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        if fr == tr:
            lo, hi = sorted((fc, tc))
            return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
        if fc == tc:
            lo, hi = sorted((fr, tr))
            return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)
        return -1

    def _pattern_ok(self, piece, fr, fc, tr, tc):
        """Movement rule check for one piece, ignoring own-piece capture and check safety."""
        grid = self.board.grid
        kind = piece.upper()
        color = piece_color(piece)
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        target = grid[tr][tc]
        if kind == "K":
            return adr + adc == 1 and self._in_palace(tr, tc, color)
        if kind == "A":
            return adr == 1 and adc == 1 and self._in_palace(tr, tc, color)
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if not self._on_own_side(tr, color):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if adr == 2 and adc == 1:
                leg = (fr + dr // 2, fc)
            elif adr == 1 and adc == 2:
                leg = (fr, fc + dc // 2)
            else:
                return False
            return grid[leg[0]][leg[1]] is None
        if kind == "R":
            return (dr == 0 or dc == 0) and self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if not (dr == 0 or dc == 0):
                return False
            between = self._count_between(fr, fc, tr, tc)
            return between == 0 if target is None else between == 1
        if kind == "P":
            forward = -1 if color == RED else 1
            if dc == 0 and dr == forward:
                return True
            return self._crossed_river(fr, color) and dr == 0 and adc == 1
        return False

    def _find_king(self, color):
        target = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.board.grid[r][c] == target:
                    return (r, c)
        return None

    def _in_check(self, color):
        king = self._find_king(color)
        if king is None:
            # No general on the board: nothing to protect, so the side is not in check.
            return False
        kr, kc = king
        opp = opposite(color)
        enemy_king = self._find_king(opp)
        if enemy_king is not None and enemy_king[1] == kc and self._count_between(
                enemy_king[0], kc, kr, kc) == 0:
            return True
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and piece_color(piece) == opp:
                    if self._pattern_ok(piece, r, c, kr, kc):
                        return True
        return False

    def _leaves_king_exposed(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        color = piece_color(piece)
        grid[tr][tc] = piece
        grid[fr][fc] = None
        try:
            return self._in_check(color)
        finally:
            grid[fr][fc] = piece
            grid[tr][tc] = captured

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        for r, c in ((from_row, from_col), (to_row, to_col)):
            if not (0 <= r < ROWS and 0 <= c < COLS):
                return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        piece = self.board.grid[from_row][from_col]
        if piece is None:
            return False
        target = self.board.grid[to_row][to_col]
        if target is not None and piece_color(target) == piece_color(piece):
            return False
        if not self._pattern_ok(piece, from_row, from_col, to_row, to_col):
            return False
        return not self._leaves_king_exposed(from_row, from_col, to_row, to_col)

    def _generate_moves(self, color):
        """Pseudo-legal moves (movement rules only) for one colour."""
        grid = self.board.grid
        moves = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or piece_color(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if (tr, tc) == (r, c):
                            continue
                        target = grid[tr][tc]
                        if target is not None and piece_color(target) == color:
                            continue
                        if self._pattern_ok(piece, r, c, tr, tc):
                            moves.append((r, c, tr, tc))
        return moves

    def _legal_moves(self, color):
        return [m for m in self._generate_moves(color) if not self._leaves_king_exposed(*m)]

    def _has_legal_moves(self, color):
        for m in self._generate_moves(color):
            if not self._leaves_king_exposed(*m):
                return True
        return False

    # ------------------------------------------------------------------ evaluation & tips
    def _evaluate(self, root):
        score = 0
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None:
                    continue
                value = PIECE_VALUES[piece.upper()]
                score += value if piece_color(piece) == root else -value
        return score

    def _minimax(self, depth, side, root):
        if depth == 0:
            return self._evaluate(root)
        moves = self._generate_moves(side)
        if not moves:
            return -10000 if side == root else 10000
        grid = self.board.grid
        maximizing = side == root
        best = NEG_INF if maximizing else POS_INF
        for fr, fc, tr, tc in moves:
            piece = grid[fr][fc]
            captured = grid[tr][tc]
            grid[tr][tc] = piece
            grid[fr][fc] = None
            try:
                value = self._minimax(depth - 1, opposite(side), root)
            finally:
                grid[fr][fc] = piece
                grid[tr][tc] = captured
            best = max(best, value) if maximizing else min(best, value)
        return best

    def suggest_tip(self):
        """Use a small minimax search to suggest a move; only available in the late game."""
        if len(self.move_history) < TIP_MIN_MOVES:
            return f"提示功能仅在第{TIP_MIN_MOVES}手之后的残局阶段开放。"
        color = self.color_of_player(self.current_player)
        grid = self.board.grid
        best_move = None
        best_score = NEG_INF
        for fr, fc, tr, tc in self._legal_moves(color):
            piece = grid[fr][fc]
            captured = grid[tr][tc]
            grid[tr][tc] = piece
            grid[fr][fc] = None
            try:
                score = self._minimax(TIP_DEPTH - 1, opposite(color), color)
            finally:
                grid[fr][fc] = piece
                grid[tr][tc] = captured
            if score > best_score:
                best_score = score
                best_move = (fr, fc, tr, tc)
        if best_move is None:
            return "当前没有可用走法。"
        fr, fc, tr, tc = best_move
        text = f"{COL_LETTERS[fc]}{fr}{COL_LETTERS[tc]}{tr}"
        return f"提示（{TIP_DEPTH}层极小极大评估）：推荐走法 {text}，评估分 {best_score:+.0f}"

    def _extra_command(self, cmd):
        if cmd in ("tip", "提示"):
            return self.suggest_tip()
        return None

    # ------------------------------------------------------------------ hooks
    def _apply_move_text(self, text):
        match = MOVE_PATTERN.match(text.strip() if isinstance(text, str) else "")
        if not match:
            return False, "走法格式错误，请输入如 B2B4 的格式（列A-I，行0-9）。", None
        fc = COL_LETTERS.index(match.group(1).upper())
        fr = int(match.group(2))
        tc = COL_LETTERS.index(match.group(3).upper())
        tr = int(match.group(4))
        if not (0 <= fr < ROWS and 0 <= tr < ROWS):
            return False, "坐标超出棋盘范围。", None
        side = self.color_of_player(self.current_player)
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False, "起点没有棋子。", None
        if piece_color(piece) != side:
            return False, "这不是你的棋子。", None
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "非法走法。", None
        captured = grid[tr][tc]
        self._undo_snapshot = (fr, fc, tr, tc, piece, captured)
        grid[tr][tc] = piece
        grid[fr][fc] = None
        canon = f"{COL_LETTERS[fc]}{fr}{COL_LETTERS[tc]}{tr}"
        message = "走棋成功。"
        if self._in_check(opposite(side)):
            message = "将军！"
        return True, message, canon

    def _restore_snapshot(self):
        fr, fc, tr, tc, piece, captured = self._undo_snapshot
        self.board.grid[fr][fc] = piece
        self.board.grid[tr][tc] = captured

    def _check_outcome(self, mover):
        opp = opposite(self.color_of_player(mover))
        if self._find_king(opp) is None:
            return (mover, "将帅被吃")
        if not self._has_legal_moves(opp):
            return (mover, "对方无子可动，将死获胜")
        return None
