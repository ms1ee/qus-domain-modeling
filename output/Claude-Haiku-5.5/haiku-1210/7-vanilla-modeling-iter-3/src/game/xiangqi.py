"""Chinese chess (xiangqi) board, rule engine and battle module."""

import re

from game.base import BaseGame

ROWS = 10
COLS = 9
RED = "R"
BLACK = "B"
COL_LABELS = "ABCDEFGHI"
RIVER_LOWER_ROW = 4  # last row of Black's half
TIP_MIN_MOVES = 50   # tips (minimax) are offered only in the late phase of a game
PIECE_DISPLAY = {
    "K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵",
    "k": "將", "a": "士", "e": "象", "h": "馬", "r": "車", "c": "砲", "p": "卒",
}
PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 50, "P": 10}
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
MATE_SCORE = 100000
INF = 10 ** 9
MOVE_PATTERN = re.compile(r"\s*([A-Ia-i])([0-9])\s*[-\s]?\s*([A-Ia-i])([0-9])\s*")


def _inside(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def _color_of(piece):
    return RED if piece.isupper() else BLACK


class XiangqiBoard:
    def __init__(self):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial_position()

    def setup_initial_position(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        back_rank = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for col, piece in enumerate(back_rank):
            self.grid[9][col] = piece
            self.grid[0][col] = piece.lower()
        for col in (1, 7):
            self.grid[7][col] = "C"
            self.grid[2][col] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render_lines(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COL_LABELS)]
        for r in range(ROWS):
            cells = [PIECE_DISPLAY[p] if p else "·" for p in self.grid[r]]
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == RIVER_LOWER_ROW:
                lines.append("   " + "    楚  河" + "          漢  界")
        return lines


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.colors = {player1.player_id: RED, player2.player_id: BLACK}

    # ----------------------------------------------------- queries
    @property
    def current_color(self):
        return self.colors[self.current_player.player_id]

    @staticmethod
    def side_name(color):
        return "红方" if color == RED else "黑方"

    def _enemy(self, color):
        return BLACK if color == RED else RED

    def _in_palace(self, color, row, col):
        if not (3 <= col <= 5):
            return False
        if color == RED:
            return 7 <= row <= 9
        return 0 <= row <= 2

    def _own_side(self, color, row):
        if color == RED:
            return row >= 5
        return row <= RIVER_LOWER_ROW

    def _crossed_river(self, color, row):
        if color == RED:
            return row <= RIVER_LOWER_ROW
        return row >= 5

    def _pieces_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        if fr == tr:
            lo, hi = sorted((fc, tc))
            return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
        if fc == tc:
            lo, hi = sorted((fr, tr))
            return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)
        return None

    def _find_king(self, color):
        letter = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.board.grid[r][c] == letter:
                    return (r, c)
        return None

    def _kings_face(self):
        rk = self._find_king(RED)
        bk = self._find_king(BLACK)
        if rk is None or bk is None or rk[1] != bk[1]:
            return False
        col = rk[1]
        lo, hi = sorted((rk[0], bk[0]))
        return all(self.board.grid[r][col] is None for r in range(lo + 1, hi))

    def _pseudo_legal(self, fr, fc, tr, tc):
        """Movement rule of the piece at (fr, fc), ignoring self-check and own-piece capture."""
        if not (_inside(fr, fc) and _inside(tr, tc)) or (fr, fc) == (tr, tc):
            return False
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        color = _color_of(piece)
        kind = piece.upper()
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)

        if kind == "K":
            return self._in_palace(color, tr, tc) and adr + adc == 1
        if kind == "A":
            return self._in_palace(color, tr, tc) and adr == 1 and adc == 1
        if kind == "E":
            if (adr, adc) != (2, 2) or not self._own_side(color, tr):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if (adr, adc) not in ((2, 1), (1, 2)):
                return False
            if adr == 2:
                leg_r, leg_c = fr + dr // 2, fc
            else:
                leg_r, leg_c = fr, fc + dc // 2
            return grid[leg_r][leg_c] is None
        if kind == "R":
            between = self._pieces_between(fr, fc, tr, tc)
            return between == 0
        if kind == "C":
            between = self._pieces_between(fr, fc, tr, tc)
            if between is None:
                return False
            target = grid[tr][tc]
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if color == RED else 1
            if dr == forward and dc == 0:
                return True
            if dr == 0 and adc == 1 and self._crossed_river(color, fr):
                return True
            return False
        return False

    def _is_in_check(self, color):
        king = self._find_king(color)
        if king is None:
            return False
        kr, kc = king
        enemy = self._enemy(color)
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and _color_of(piece) == enemy:
                    if self._pseudo_legal(r, c, kr, kc):
                        return True
        return False

    def _apply_raw(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        return captured

    def _undo_raw(self, fr, fc, tr, tc, captured):
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (_inside(from_row, from_col) and _inside(to_row, to_col)):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        target = grid[to_row][to_col]
        color = _color_of(piece)
        if target is not None and _color_of(target) == color:
            return False
        if not self._pseudo_legal(from_row, from_col, to_row, to_col):
            return False
        captured = self._apply_raw(from_row, from_col, to_row, to_col)
        try:
            legal = not self._is_in_check(color) and not self._kings_face()
        finally:
            self._undo_raw(from_row, from_col, to_row, to_col, captured)
        return legal

    def _legal_moves(self, color):
        moves = []
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or _color_of(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    # ------------------------------------------------ evaluation
    def _evaluate(self, color):
        """Material evaluation from the perspective of `color`."""
        score = 0
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P" and self._crossed_river(_color_of(piece), r):
                    value += 10
                score += value if _color_of(piece) == color else -value
        return score

    def _negamax(self, depth, color, alpha, beta):
        if depth == 0:
            return self._evaluate(color)
        moves = self._legal_moves(color)
        if not moves:
            return -MATE_SCORE
        best = -INF
        for fr, fc, tr, tc in moves:
            captured = self._apply_raw(fr, fc, tr, tc)
            try:
                score = -self._negamax(depth - 1, self._enemy(color), -beta, -alpha)
            finally:
                self._undo_raw(fr, fc, tr, tc, captured)
            if score > best:
                best = score
            if best > alpha:
                alpha = best
            if alpha >= beta:
                break
        return best

    def get_best_move(self, depth=2):
        """Minimax (negamax with alpha-beta) search for the side to move. Returns ((move), score)."""
        color = self.current_color
        moves = self._legal_moves(color)
        if not moves:
            return None
        best_move, best_score = None, -INF
        for fr, fc, tr, tc in moves:
            captured = self._apply_raw(fr, fc, tr, tc)
            try:
                score = -self._negamax(depth - 1, self._enemy(color), -INF, INF)
            finally:
                self._undo_raw(fr, fc, tr, tc, captured)
            if score > best_score:
                best_move, best_score = (fr, fc, tr, tc), score
        return best_move, best_score

    # ------------------------------------------------- execution
    def _parse_move(self, text):
        m = MOVE_PATTERN.fullmatch(text or "")
        if not m:
            return None
        fr = int(m.group(2))
        fc = ord(m.group(1).upper()) - 65
        tr = int(m.group(4))
        tc = ord(m.group(3).upper()) - 65
        if not (_inside(fr, fc) and _inside(tr, tc)):
            return None
        return fr, fc, tr, tc

    def handle_move(self, text):
        parsed = self._parse_move(text)
        if parsed is None:
            print("走法格式错误，请输入如 B7-B5 的起点与终点（列 A-I，行 0-9）。")
            return False
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            print("起点没有棋子。")
            return False
        if _color_of(piece) != self.current_color:
            print("这不是你的棋子。")
            return False
        if not self._is_valid_move(fr, fc, tr, tc):
            print("该走法不符合规则（或会导致己方被将军 / 帅将照面）。")
            return False
        return self._execute_move(fr, fc, tr, tc)

    def _execute_notation(self, token):
        parsed = self._parse_move(token)
        if parsed is None:
            return False
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(fr, fc)
        if piece is None or _color_of(piece) != self.current_color:
            return False
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        return self._execute_move(fr, fc, tr, tc, announce=False)

    def _execute_move(self, fr, fc, tr, tc, announce=True):
        mover = self.current_player
        color = self.current_color
        piece = self.board.get_piece(fr, fc)
        captured = self._apply_raw(fr, fc, tr, tc)
        notation = f"{COL_LABELS[fc]}{fr}-{COL_LABELS[tc]}{tr}"
        self.record_move({
            "notation": notation,
            "from": (fr, fc),
            "to": (tr, tc),
            "piece": piece,
            "captured": captured,
            "color": color,
            "player_id": mover.player_id,
            "undone": False,
        })
        if announce:
            extra = f" 吃 {PIECE_DISPLAY[captured]}" if captured else ""
            print(f"{mover.name}({self.side_name(color)}) 走 {notation}{extra}")
        if captured is not None and captured.upper() == "K":
            if announce:
                print(f"{mover.name} 擒帅/将，获胜！")
            self.finish(mover, "win")
            return True
        self.current_player = self.opponent_of(mover)
        enemy = self._enemy(color)
        if not self._legal_moves(enemy):
            if announce:
                print("对方无棋可走（困毙），己方获胜！")
            self.finish(mover, "stalemate")
            return True
        if announce and self._is_in_check(enemy):
            print("将军！")
        return True

    def undo(self):
        print("象棋暂不支持悔棋，请谨慎落子。")

    def show_tip(self):
        if self.total_moves() < TIP_MIN_MOVES:
            print(f"走子提示仅在对局后期（已走满 {TIP_MIN_MOVES} 手）开放，当前 {self.total_moves()} 手。")
            return
        result = self.get_best_move(depth=2)
        if result is None:
            print("当前无可行走法。")
            return
        (fr, fc, tr, tc), score = result
        print(f"提示：建议走 {COL_LABELS[fc]}{fr}-{COL_LABELS[tc]}{tr}"
              f"（局面评估 {score:+d}，仅供参考）")

    # ---------------------------------------------------- display
    def render(self):
        print()
        for line in self.board.render_lines(self.board_style()):
            print(line)
        color = self.current_color
        status = (f"第 {self.total_moves() + 1} 手 | 轮到: {self.current_player.name}"
                  f"({self.side_name(color)})")
        if self._is_in_check(color):
            status += " [被将军]"
        print(status)

    def prompt_text(self):
        return (f"{self.current_player.name}({self.side_name(self.current_color)}) "
                f"走子(如 B7-B5) > ")

    def help_text(self):
        return ("命令说明:\n"
                "  走子: 起点-终点，如 B7-B5 (列 A-I, 行 0-9，0 为黑方底线，9 为红方底线)\n"
                "  tip   走子提示（对局后期开放）\n"
                "  forfeit 认输\n"
                "  exit  保存并返回主菜单")
