"""Chinese Chess (Xiangqi) battle module on a 10x9 board with full 16-piece movement rules."""

import re

from game.base import BaseGame

ROWS = 10
COLS = 9
RED = "R"
BLACK = "B"
RIVER_ROW_RED_SIDE = 4  # rows 0..4 are Black's half, rows 5..9 are Red's half
INF = 10 ** 9

PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 420, "R": 950, "C": 460, "P": 100}


def initial_layout():
    """Standard starting position. Row 0 = Black back rank, row 9 = Red back rank."""
    grid = [[None] * COLS for _ in range(ROWS)]
    back_rank = "RHEAKAEHR"
    for col, code in enumerate(back_rank):
        grid[9][col] = code
        grid[0][col] = code.lower()
    grid[7][1] = grid[7][7] = "C"
    grid[2][1] = grid[2][7] = "c"
    for col in (0, 2, 4, 6, 8):
        grid[6][col] = "P"
        grid[3][col] = "p"
    return grid


class XiangqiBoard:
    def __init__(self):
        self.grid = initial_layout()

    def place_piece(self, row, col, piece):
        """Place a piece code at (row, col); None clears the cell."""
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def find_king(self, side):
        king = "K" if side == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == king:
                    return r, c
        return None


def _display_width(text):
    return sum(2 if ord(ch) > 0x2E80 else 1 for ch in text)


def _pad(text, width):
    return text + " " * max(0, width - _display_width(text))


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    FIRST_SIDE = RED
    SECOND_SIDE = BLACK
    SIDE_LABELS = {RED: "红", BLACK: "黑"}
    EXAMPLE_MOVE = "b7>e7"
    CELL_WIDTHS = {"compact": 2, "standard": 3, "expanded": 4}

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ----- helpers -----
    @staticmethod
    def _side_of(piece):
        return RED if piece.isupper() else BLACK

    @staticmethod
    def _opposite(side):
        return BLACK if side == RED else RED

    @staticmethod
    def _inside(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    @staticmethod
    def _in_palace(row, col, side):
        if not (3 <= col <= 5):
            return False
        return 7 <= row <= 9 if side == RED else 0 <= row <= 2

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

    def _parse_move(self, text):
        token = re.sub(r"[\s>\-]", "", text.lower())
        if len(token) != 4:
            return None
        if token[0] not in "abcdefghi" or token[2] not in "abcdefghi":
            return None
        if not (token[1].isdigit() and token[3].isdigit()):
            return None
        fc, fr = ord(token[0]) - ord("a"), int(token[1])
        tc, tr = ord(token[2]) - ord("a"), int(token[3])
        if not (self._inside(fr, fc) and self._inside(tr, tc)):
            return None
        return fr, fc, tr, tc

    @staticmethod
    def _make_token(fr, fc, tr, tc):
        return f"{chr(ord('a') + fc)}{fr}>{chr(ord('a') + tc)}{tr}"

    # ----- movement rule engine (16 piece types per side) -----
    def _pattern_ok(self, fr, fc, tr, tc):
        """Movement geometry only (does not test whether own king is left in check)."""
        if not (self._inside(fr, fc) and self._inside(tr, tc)):
            return False
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        target = grid[tr][tc]
        side = self._side_of(piece)
        if target is not None and self._side_of(target) == side:
            return False
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        if adr == 0 and adc == 0:
            return False
        kind = piece.upper()
        if kind == "K":
            return self._in_palace(tr, tc, side) and adr + adc == 1
        if kind == "A":
            return self._in_palace(tr, tc, side) and adr == 1 and adc == 1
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
            if dr != 0 and dc != 0:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(fr, fc, tr, tc)
            return between == 0 if target is None else between == 1
        if kind == "P":
            forward = -1 if side == RED else 1
            if dr == forward and dc == 0:
                return True
            crossed = fr <= RIVER_ROW_RED_SIDE if side == RED else fr >= 5
            return crossed and dr == 0 and adc == 1
        return False

    def _is_in_check(self, side):
        king = self.board.find_king(side)
        if king is None:
            return False
        kr, kc = king
        enemy = self._opposite(side)
        enemy_king = self.board.find_king(enemy)
        if enemy_king and enemy_king[1] == kc and self._count_between(enemy_king[0], kc, kr, kc) == 0:
            return True  # flying general
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece and self._side_of(piece) == enemy and self._pattern_ok(r, c, kr, kc):
                    return True
        return False

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality: movement rule plus not leaving own general in check."""
        if not self._pattern_ok(from_row, from_col, to_row, to_col):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        captured = grid[to_row][to_col]
        side = self._side_of(piece)
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        try:
            in_check = self._is_in_check(side)
        finally:
            grid[from_row][from_col] = piece
            grid[to_row][to_col] = captured
        return not in_check

    def _pseudo_moves(self, side):
        moves = []
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or self._side_of(piece) != side:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._pattern_ok(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def _legal_moves(self, side):
        return [mv for mv in self._pseudo_moves(side) if self._is_valid_move(*mv)]

    def _apply_sim(self, move):
        fr, fc, tr, tc = move
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        return piece, captured

    def _undo_sim(self, move, info):
        fr, fc, tr, tc = move
        piece, captured = info
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured

    # ----- evaluation and minimax (tips only) -----
    def evaluate(self):
        """Material plus a small river-crossing bonus, from Red's perspective."""
        score = 0
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                side = self._side_of(piece)
                if kind == "P" and ((side == RED and r <= RIVER_ROW_RED_SIDE) or
                                    (side == BLACK and r >= 5)):
                    value += 40
                score += value if side == RED else -value
        return score

    def _minimax(self, depth, side, alpha, beta):
        if depth == 0:
            return self.evaluate()
        moves = self._pseudo_moves(side)
        if not moves:
            return -INF if side == RED else INF
        maximizing = side == RED
        best = -INF if maximizing else INF
        enemy = self._opposite(side)
        for move in moves:
            info = self._apply_sim(move)
            value = self._minimax(depth - 1, enemy, alpha, beta)
            self._undo_sim(move, info)
            if maximizing:
                best = max(best, value)
                alpha = max(alpha, best)
            else:
                best = min(best, value)
                beta = min(beta, best)
            if beta <= alpha:
                break
        return best

    def get_tip(self):
        side = self.side_to_move()
        enemy = self._opposite(side)
        best_move, best_score = None, None
        for move in self._legal_moves(side):
            info = self._apply_sim(move)
            score = self._minimax(1, enemy, -INF, INF)
            self._undo_sim(move, info)
            better = best_score is None or (score > best_score if side == RED else score < best_score)
            if better:
                best_move, best_score = move, score
        if best_move is None:
            return "当前没有合法走法。"
        return (f"建议走法: {self._make_token(*best_move)}"
                f"（搜索深度2，红方视角评分 {best_score}）")

    # ----- move handling -----
    def _try_move(self, text):
        parsed = self._parse_move(text)
        if parsed is None:
            return False, "走法格式错误，请输入起点与终点，如 b7>e7（列 a-i，行 0-9）。"
        fr, fc, tr, tc = parsed
        side = self.side_to_move()
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            return False, "起点没有棋子。"
        if self._side_of(piece) != side:
            return False, "这不是你的棋子。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "该走法不符合规则，或会导致己方将帅被将军。"
        captured = self.board.get_piece(tr, tc)
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        self.history.append({
            "fr": fr, "fc": fc, "tr": tr, "tc": tc,
            "piece": piece, "captured": captured, "side": side,
            "token": self._make_token(fr, fc, tr, tc),
        })
        return True, ""

    def _revert_last(self, move):
        self.board.place_piece(move["tr"], move["tc"], move["captured"])
        self.board.place_piece(move["fr"], move["fc"], move["piece"])

    def _check_end(self):
        move = self.history[-1]
        mover_side = move["side"]
        mover = self.player_for_side(mover_side)
        if move["captured"] in ("K", "k"):
            self._declare_result(mover, "finished")
            print(f"将帅被吃，{mover.name} 获胜！")
            return
        enemy = self._opposite(mover_side)
        if not self._legal_moves(enemy):
            self._declare_result(mover, "finished")
            print(f"对方无棋可走（将死或困毙），{mover.name} 获胜！")
            return
        if self._is_in_check(enemy):
            print("将军！")

    def render(self):
        style = self.config.get_display_style()
        width = self.CELL_WIDTHS.get(style, 3)
        print(f"中国象棋  红方 {self.player1.name}  vs  黑方 {self.player2.name}  显示风格:{style}")
        print("    " + "".join(_pad(chr(ord('a') + c), width) for c in range(COLS)).rstrip())
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.board.get_piece(r, c)
                if piece is None:
                    text = "+"
                elif style == "compact":
                    text = piece
                else:
                    text = PIECE_NAMES[piece]
                cells.append(_pad(text, width))
            print(f"{r:>2}  " + "".join(cells).rstrip())
            if r == RIVER_ROW_RED_SIDE:
                print("      楚 河" + " " * (width * 3) + "汉 界")
        if self.history:
            last = self.history[-1]
            print(f"上一步: {last['token']} ({self.player_for_side(last['side']).name})")
