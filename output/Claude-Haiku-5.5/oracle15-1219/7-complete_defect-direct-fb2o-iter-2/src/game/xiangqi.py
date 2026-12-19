"""Chinese Chess (Xiangqi) battle module with a full movement rule engine."""
import re

from game.base import BaseGame

ROWS = 10
COLS = 9
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 1000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
CELL_WIDTH = {"compact": 2, "standard": 3, "expanded": 4}
MATE_SCORE = 100000
_MOVE_RE = re.compile(r"^([a-iA-I])(\d)\s*-?\s*([a-iA-I])(\d)$")


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 is Black's back rank, row 9 is Red's.

    Uppercase piece codes are Red, lowercase are Black.
    """

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self._setup_initial()

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def place_piece(self, row, col, piece):
        """Place a piece code, or clear the cell when piece is None."""
        if piece is not None and piece not in PIECE_NAMES:
            raise ValueError(f"unknown piece code: {piece}")
        self.grid[row][col] = piece

    def _setup_initial(self):
        back = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for c, piece in enumerate(back):
            self.place_piece(0, c, piece.lower())
            self.place_piece(9, c, piece)
        self.place_piece(2, 1, "c")
        self.place_piece(2, 7, "c")
        self.place_piece(7, 1, "C")
        self.place_piece(7, 7, "C")
        for c in (0, 2, 4, 6, 8):
            self.place_piece(3, c, "p")
            self.place_piece(6, c, "P")


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ----- geometry helpers -----
    @staticmethod
    def _in_palace(red, row, col):
        rows = range(7, 10) if red else range(0, 3)
        return row in rows and 3 <= col <= 5

    def _path_count(self, fr, fc, tr, tc):
        """Number of pieces strictly between two squares on the same rank or file."""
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

    def _can_move(self, fr, fc, tr, tc):
        """Movement rule for the piece at (fr, fc), ignoring self-check."""
        grid = self.board.grid
        if not (self.board.in_bounds(fr, fc) and self.board.in_bounds(tr, tc)):
            return False
        piece = grid[fr][fc]
        if piece is None or (fr == tr and fc == tc):
            return False
        target = grid[tr][tc]
        red = piece.isupper()
        if target is not None and target.isupper() == red:
            return False
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()

        if kind == "K":
            return adr + adc == 1 and self._in_palace(red, tr, tc)
        if kind == "A":
            return adr == 1 and adc == 1 and self._in_palace(red, tr, tc)
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if (red and tr < 5) or ((not red) and tr > 4):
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
            if fr != tr and fc != tc:
                return False
            return self._path_count(fr, fc, tr, tc) == 0
        if kind == "C":
            if fr != tr and fc != tc:
                return False
            between = self._path_count(fr, fc, tr, tc)
            return between == 1 if target is not None else between == 0
        if kind == "P":
            forward = -1 if red else 1
            if dr == forward and dc == 0:
                return True
            crossed = (fr <= 4) if red else (fr >= 5)
            return crossed and dr == 0 and adc == 1
        return False

    # ----- king safety -----
    def _find_king(self, red):
        target = "K" if red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.board.grid[r][c] == target:
                    return r, c
        return None

    def _kings_face(self):
        red_king = self._find_king(True)
        black_king = self._find_king(False)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self._path_count(black_king[0], black_king[1], red_king[0], red_king[1]) == 0

    def _is_in_check(self, red):
        king = self._find_king(red)
        if king is None:
            return True
        if self._kings_face():
            return True
        kr, kc = king
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and piece.isupper() != red:
                    if self._can_move(r, c, kr, kc):
                        return True
        return False

    def _leaves_king_in_check(self, fr, fc, tr, tc):
        grid = self.board.grid
        moving = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = moving
        grid[fr][fc] = None
        try:
            return self._is_in_check(moving.isupper())
        finally:
            grid[fr][fc] = moving
            grid[tr][tc] = captured

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality check: movement rule plus not leaving own general in check."""
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return False
        if not self._can_move(from_row, from_col, to_row, to_col):
            return False
        return not self._leaves_king_in_check(from_row, from_col, to_row, to_col)

    # ----- move generation -----
    def _pieces_of(self, red):
        result = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is not None and piece.isupper() == red:
                    result.append((r, c))
        return result

    def _legal_moves(self, red):
        moves = []
        for fr, fc in self._pieces_of(red):
            for tr in range(ROWS):
                for tc in range(COLS):
                    if self._is_valid_move(fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
        return moves

    def _has_legal_move(self, red):
        for fr, fc in self._pieces_of(red):
            for tr in range(ROWS):
                for tc in range(COLS):
                    if self._is_valid_move(fr, fc, tr, tc):
                        return True
        return False

    def _apply_raw(self, move):
        fr, fc, tr, tc = move
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def _undo_raw(self, move, captured):
        fr, fc, tr, tc = move
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured

    # ----- evaluation and tips -----
    def _evaluate(self, root_red):
        score = 0
        for row in self.board.grid:
            for piece in row:
                if piece is None:
                    continue
                value = PIECE_VALUES[piece.upper()]
                score += value if piece.isupper() == root_red else -value
        return score

    def _minimax(self, depth, red_to_move, root_red):
        if depth == 0:
            return self._evaluate(root_red)
        moves = self._legal_moves(red_to_move)
        if not moves:
            # checkmate or stalemate: the side to move loses
            return -MATE_SCORE if red_to_move == root_red else MATE_SCORE
        maximize = red_to_move == root_red
        best = None
        for move in moves:
            captured = self._apply_raw(move)
            value = self._minimax(depth - 1, not red_to_move, root_red)
            self._undo_raw(move, captured)
            if best is None or (maximize and value > best) or (not maximize and value < best):
                best = value
        return best

    def get_tip(self, depth=2):
        """Minimax suggestion for the side to move. Returns (canonical_move or None, score)."""
        red = self.current == 0
        best_move = None
        best_score = None
        for move in self._legal_moves(red):
            captured = self._apply_raw(move)
            score = self._minimax(depth - 1, not red, red)
            self._undo_raw(move, captured)
            if best_score is None or score > best_score:
                best_move, best_score = move, score
        if best_move is None:
            return None, 0
        return self._format_move(best_move), best_score

    @staticmethod
    def _format_move(move):
        fr, fc, tr, tc = move
        return f"{chr(ord('a') + fc)}{fr}-{chr(ord('a') + tc)}{tr}"

    def _tip(self):
        if len(self.moves) < 10:
            return "提示功能仅在对局进行到第10手之后可用。"
        move, score = self.get_tip(depth=2)
        if move is None:
            return "当前无可行走法。"
        return f"建议走法: {move} (搜索评估值 {score})"

    # ----- BaseGame hooks -----
    def _execute(self, text):
        match = _MOVE_RE.match(text.strip()) if isinstance(text, str) else None
        if not match:
            return None, "走法格式错误，请输入如 b2-e2 的走法（列a-i，行0-9）。"
        fc = ord(match.group(1).lower()) - ord("a")
        fr = int(match.group(2))
        tc = ord(match.group(3).lower()) - ord("a")
        tr = int(match.group(4))
        red = self.current == 0
        piece = self.board.grid[fr][fc]
        if piece is None:
            return None, "起点没有棋子。"
        if piece.isupper() != red:
            return None, "这不是你的棋子。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return None, "该走法不符合规则（或会导致己方老将被将军）。"
        captured = self._apply_raw((fr, fc, tr, tc))
        self._last_action = (fr, fc, tr, tc, piece, captured)
        message = "将军！" if self._is_in_check(not red) else ""
        return self._format_move((fr, fc, tr, tc)), message

    def _undo_board(self):
        if self._last_action is None:
            return
        fr, fc, tr, tc, piece, captured = self._last_action
        self.board.grid[fr][fc] = piece
        self.board.grid[tr][tc] = captured

    def _check_victory(self):
        opponent_red = self.current == 0
        if self._find_king(opponent_red) is None:
            return True
        return not self._has_legal_move(opponent_red)

    def _help_text(self):
        return "输入走法如 b2-e2；u 撤销上一步；f 认输；t 提示(10手后)；q 暂停并保存；h 帮助"

    def render(self):
        cell_width = CELL_WIDTH.get(self._style(), 3)
        print()
        print(f"中国象棋  第{len(self.moves)}步")
        print(f"红方(大写): {self.player1.name}    黑方(小写): {self.player2.name}")
        print(("   " + "".join(chr(ord("a") + c).ljust(cell_width) for c in range(COLS))).rstrip())
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is None:
                    cells.append("+".ljust(cell_width))
                else:
                    cells.append(PIECE_NAMES[piece] + " " * (cell_width - 2))
            print(f"{r:>2} " + "".join(cells).rstrip())
            if r == 4:
                print("   ~~~~~~~~ 楚 河 ~~~~~~~~     ~~~~~~~~ 汉 界 ~~~~~~~~")
        red_to_move = self.current == 0
        if self._is_in_check(red_to_move):
            print("注意：当前行棋方被将军！")
