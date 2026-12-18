"""Chinese chess (xiangqi) on a 9x10 board with full piece movement rules,
kings-facing and check rules, stalemate losses, and a minimax endgame tip."""
import re

from game.base import BaseGame

FILES = "abcdefghi"
SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "   "}
EMPTY_POINT = "+"
INF = 10 ** 9
MATE = 100000
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
PIECE_LEGEND = "K帅/将 A仕/士 E相/象 H马 R车 C炮 P兵/卒（大写=红方，小写=黑方）"


def _in_palace(row, col, red):
    rows = (7, 8, 9) if red else (0, 1, 2)
    return row in rows and 3 <= col <= 5


class XiangqiBoard:
    ROWS = 10
    COLUMNS = 9

    def __init__(self):
        self.rows = self.ROWS
        self.columns = self.COLUMNS
        self.grid = [[None] * self.COLUMNS for _ in range(self.ROWS)]
        self.setup_initial_position()

    def setup_initial_position(self):
        back_rank = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for col, piece in enumerate(back_rank):
            self.grid[9][col] = piece
            self.grid[0][col] = piece.lower()
        self.grid[7][1] = "C"
        self.grid[7][7] = "C"
        self.grid[2][1] = "c"
        self.grid[2][7] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, SEPARATORS["standard"])
        lines = ["   " + sep.join(FILES)]
        for r in range(self.ROWS):
            cells = [EMPTY_POINT if p is None else p for p in self.grid[r]]
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("   ~~~~~~~~~ 楚 河 ~~~~~~~~~   汉 界 ~~~~~~~~~")
        lines.append("   （上方为黑方底线，下方为红方底线）")
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    ENDGAME_PIECE_LIMIT = 10
    SEARCH_DEPTH = 2

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.symbols = ("红", "黑")  # player1 is Red and moves first

    # ------------------------------------------------------------ rule engine
    @staticmethod
    def _count_between(grid, fr, fc, tr, tc):
        """Pieces strictly between two aligned squares, or -1 if not aligned."""
        if fr != tr and fc != tc:
            return -1
        step_r = (tr > fr) - (tr < fr)
        step_c = (tc > fc) - (tc < fc)
        r, c = fr + step_r, fc + step_c
        count = 0
        while (r, c) != (tr, tc):
            if grid[r][c] is not None:
                count += 1
            r += step_r
            c += step_c
        return count

    @staticmethod
    def _pseudo_legal(grid, fr, fc, tr, tc):
        """Movement rules of each piece, ignoring whether the own king is exposed."""
        if not (0 <= fr < 10 and 0 <= fc < 9 and 0 <= tr < 10 and 0 <= tc < 9):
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
        kind = piece.upper()
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)

        if kind == "K":
            return _in_palace(tr, tc, red) and adr + adc == 1
        if kind == "A":
            return _in_palace(tr, tc, red) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if red and tr < 5:
                return False
            if not red and tr > 4:
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
                return False
            if adr == 2:
                leg_r, leg_c = fr + dr // 2, fc
            else:
                leg_r, leg_c = fr, fc + dc // 2
            return grid[leg_r][leg_c] is None
        if kind in ("R", "C"):
            if fr != tr and fc != tc:
                return False
            between = XiangqiGame._count_between(grid, fr, fc, tr, tc)
            if kind == "R":
                return between == 0
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if red else 1
            crossed = fr <= 4 if red else fr >= 5
            if dr == forward and dc == 0:
                return True
            if dr == 0 and adc == 1 and crossed:
                return True
            return False
        return False

    @staticmethod
    def _find_king(grid, red):
        target = "K" if red else "k"
        for r in range(10):
            for c in range(9):
                if grid[r][c] == target:
                    return r, c
        return None

    @staticmethod
    def _kings_face(grid):
        red_king = XiangqiGame._find_king(grid, True)
        black_king = XiangqiGame._find_king(grid, False)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return XiangqiGame._count_between(grid, red_king[0], red_king[1],
                                          black_king[0], black_king[1]) == 0

    @staticmethod
    def _apply_copy(grid, fr, fc, tr, tc):
        new_grid = [row[:] for row in grid]
        new_grid[tr][tc] = new_grid[fr][fc]
        new_grid[fr][fc] = None
        return new_grid

    @staticmethod
    def _in_check(grid, red):
        king = XiangqiGame._find_king(grid, red)
        if king is None:
            return True
        kr, kc = king
        for r in range(10):
            for c in range(9):
                piece = grid[r][c]
                if piece is None or piece.isupper() == red:
                    continue
                if XiangqiGame._pseudo_legal(grid, r, c, kr, kc):
                    return True
        return False

    @staticmethod
    def _leaves_king_safe(grid, fr, fc, tr, tc):
        piece = grid[fr][fc]
        red = piece.isupper()
        new_grid = XiangqiGame._apply_copy(grid, fr, fc, tr, tc)
        if XiangqiGame._kings_face(new_grid):
            return False
        return not XiangqiGame._in_check(new_grid, red)

    def _generate_moves(self, grid, red):
        moves = []
        for fr in range(10):
            for fc in range(9):
                piece = grid[fr][fc]
                if piece is None or piece.isupper() != red:
                    continue
                for tr in range(10):
                    for tc in range(9):
                        if (self._pseudo_legal(grid, fr, fc, tr, tc)
                                and self._leaves_king_safe(grid, fr, fc, tr, tc)):
                            moves.append((fr, fc, tr, tc))
        return moves

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        if not self._pseudo_legal(grid, from_row, from_col, to_row, to_col):
            return False
        return self._leaves_king_safe(grid, from_row, from_col, to_row, to_col)

    @staticmethod
    def _token(fr, fc, tr, tc):
        return f"{FILES[fc]}{fr}{FILES[tc]}{tr}"

    # ------------------------------------------------------------ BaseGame hooks
    def _parse_input(self, text):
        if not isinstance(text, str):
            raise ValueError("走法格式无效。")
        match = re.fullmatch(r"\s*([a-iA-I])([0-9])\s*-?\s*([a-iA-I])([0-9])\s*", text)
        if not match:
            raise ValueError("走法格式无效，请输入如 b2b4 或 b2 b4 的走法。")
        fc = FILES.index(match.group(1).lower())
        fr = int(match.group(2))
        tc = FILES.index(match.group(3).lower())
        tr = int(match.group(4))
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            raise ValueError("起点没有棋子。")
        red_turn = self.current == 0
        if piece.isupper() != red_turn:
            raise ValueError("这不是你的棋子。")
        if not self._is_valid_move(fr, fc, tr, tc):
            raise ValueError("走法不符合象棋规则，或会导致己方将帅被攻击/王见面。")
        return {"token": self._token(fr, fc, tr, tc), "from": (fr, fc), "to": (tr, tc)}

    def _apply(self, data):
        fr, fc = data["from"]
        tr, tc = data["to"]
        piece = self.board.get_piece(fr, fc)
        captured = self.board.get_piece(tr, tc)
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        return (fr, fc, tr, tc, piece, captured)

    def _revert(self, undo_info):
        fr, fc, tr, tc, piece, captured = undo_info
        self.board.place_piece(fr, fc, piece)
        self.board.place_piece(tr, tc, captured)

    def _outcome(self, data):
        # self.current already points at the side to move (the opponent).
        opponent_red = self.current == 0
        grid = self.board.grid
        if self._find_king(grid, opponent_red) is None:
            return "win"
        if not self._generate_moves(grid, opponent_red):
            return "win"  # checkmate or stalemate: side to move loses
        return None

    def _warnings(self, data):
        if self._in_check(self.board.grid, self.current == 0):
            return ["将军！"]
        return []

    def _render_board(self):
        return self.board.render(self.config.board_display_style) + "\n   " + PIECE_LEGEND

    # ------------------------------------------------------------ minimax tip
    @staticmethod
    def _evaluate(grid):
        """Material plus soldier-crossing bonus, from Red's perspective."""
        red_king = black_king = False
        score = 0
        for r in range(10):
            for c in range(9):
                piece = grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                if kind == "K":
                    if piece == "K":
                        red_king = True
                    else:
                        black_king = True
                    continue
                value = PIECE_VALUES[kind]
                if kind == "P":
                    if piece == "P" and r <= 4:
                        value += 20
                    if piece == "p" and r >= 5:
                        value += 20
                score += value if piece.isupper() else -value
        if not red_king:
            return -MATE
        if not black_king:
            return MATE
        return score

    def _minimax(self, grid, red_to_move, depth, alpha, beta):
        if depth <= 0:
            return self._evaluate(grid)
        moves = self._generate_moves(grid, red_to_move)
        if not moves:
            return -MATE if red_to_move else MATE
        if red_to_move:
            best = -INF
            for fr, fc, tr, tc in moves:
                child = self._apply_copy(grid, fr, fc, tr, tc)
                value = self._minimax(child, False, depth - 1, alpha, beta)
                best = max(best, value)
                alpha = max(alpha, best)
                if alpha >= beta:
                    break
            return best
        best = INF
        for fr, fc, tr, tc in moves:
            child = self._apply_copy(grid, fr, fc, tr, tc)
            value = self._minimax(child, True, depth - 1, alpha, beta)
            best = min(best, value)
            beta = min(beta, best)
            if alpha >= beta:
                break
        return best

    def _tip(self):
        grid = self.board.grid
        piece_count = sum(1 for row in grid for p in row if p is not None)
        if piece_count > self.ENDGAME_PIECE_LIMIT:
            return f"提示仅在残局阶段提供（场上棋子不超过 {self.ENDGAME_PIECE_LIMIT} 枚）。"
        red = self.current == 0
        moves = self._generate_moves(grid, red)
        if not moves:
            return "当前无合法走法。"
        best_move = None
        best_score = -INF if red else INF
        for fr, fc, tr, tc in moves:
            child = self._apply_copy(grid, fr, fc, tr, tc)
            score = self._minimax(child, not red, self.SEARCH_DEPTH - 1, -INF, INF)
            if (red and score > best_score) or (not red and score < best_score):
                best_score = score
                best_move = (fr, fc, tr, tc)
        token = self._token(*best_move)
        return f"推荐走法：{token}（搜索深度 {self.SEARCH_DEPTH}，局面评分 {best_score}）"
