"""Chinese chess (xiangqi) battle module with a full movement rule engine."""
import re

from game.base import BattleGame

ROWS = 10
COLS = 9
COL_LABELS = "abcdefghi"
RIVER_UPPER_ROW = 4  # Red crosses river when row <= 4; Black when row >= 5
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
PIECE_CHARS = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 0, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
MOVE_RE = re.compile(r"\s*([a-iA-I])(\d)\s*-?\s*([a-iA-I])(\d)\s*")
VALID_STYLES = ("compact", "standard", "expanded")


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank.
    Uppercase = Red, lowercase = Black. None = empty."""

    ROWS = ROWS
    COLS = COLS

    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        self.grid = [[None if ch == "." else ch for ch in line] for line in INITIAL_LAYOUT]

    @staticmethod
    def in_bounds(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of board: {row}, {col}")
        if piece is not None:
            if not isinstance(piece, str) or len(piece) != 1 or piece.upper() not in "KAEHRCP":
                raise ValueError(f"invalid xiangqi piece code: {piece!r}")
        self.grid[row][col] = piece

    def find_king(self, red):
        target = "K" if red else "k"
        for row in range(ROWS):
            for col in range(COLS):
                if self.grid[row][col] == target:
                    return row, col
        return None

    def render(self, style="standard"):
        if style not in VALID_STYLES:
            style = "standard"
        lines = []
        if style == "compact":
            lines.append("   " + "".join(COL_LABELS))
            for row in range(ROWS):
                cells = "".join("+" if p is None else p for p in self.grid[row])
                lines.append(f"{row:>2} {cells}")
                if row == 4:
                    lines.append("   ~~~~~~~~~ 楚河 汉界 ~~~~~~~~~")
            return "\n".join(lines)
        if style == "expanded":
            lines.append("   " + "".join(f"{label:<4}" for label in COL_LABELS))
            for row in range(ROWS):
                cells = "".join(
                    f"{PIECE_CHARS[p]:<4}" if p else "+   " for p in self.grid[row]
                )
                lines.append(f"{row:>2} {cells}")
                if row == 4:
                    lines.append("   ~~~~~~~~~~~~~~~ 楚  河        汉  界 ~~~~~~~~~~~~~~~")
                else:
                    lines.append("")
            return "\n".join(lines)
        lines.append("   " + "".join(f"{label} " for label in COL_LABELS))
        for row in range(ROWS):
            cells = "".join(PIECE_CHARS[p] if p else "+ " for p in self.grid[row])
            lines.append(f"{row:>2} {cells}")
            if row == 4:
                lines.append("   ~~~~~~~~ 楚 河 ~~~~~~~~ 汉 界 ~~~~~~~~")
        return "\n".join(lines)


class XiangqiGame(BattleGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"
    SUPPORTS_UNDO = False

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ---- hooks ---------------------------------------------------------
    def _reset_board(self):
        self.board = XiangqiBoard()

    @staticmethod
    def _parse_move(text):
        """Parse 'b7b5' or 'b7-b5' into (from_row, from_col, to_row, to_col)."""
        if not isinstance(text, str):
            return None
        match = MOVE_RE.fullmatch(text)
        if not match:
            return None
        from_col = COL_LABELS.index(match.group(1).lower())
        from_row = int(match.group(2))
        to_col = COL_LABELS.index(match.group(3).lower())
        to_row = int(match.group(4))
        return from_row, from_col, to_row, to_col

    @staticmethod
    def _notation(from_row, from_col, to_row, to_col):
        return f"{COL_LABELS[from_col]}{from_row}{COL_LABELS[to_col]}{to_row}"

    @staticmethod
    def _in_palace(row, col, red):
        if not 3 <= col <= 5:
            return False
        return 7 <= row <= 9 if red else 0 <= row <= 2

    def _pieces_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        count = 0
        if fr == tr:
            for col in range(min(fc, tc) + 1, max(fc, tc)):
                if grid[fr][col] is not None:
                    count += 1
        elif fc == tc:
            for row in range(min(fr, tr) + 1, max(fr, tr)):
                if grid[row][fc] is not None:
                    count += 1
        return count

    def _geometry_ok(self, fr, fc, tr, tc):
        """Movement pattern and blocking rules for the piece at (fr, fc).
        Ignores turn order and self-check; target must not hold an own piece."""
        if not (BOARD_BOUNDS_OK(fr, fc) and BOARD_BOUNDS_OK(tr, tc)):
            return False
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        target = grid[tr][tc]
        red = piece.isupper()
        if target is not None and target.isupper() == red:
            return False
        d_row, d_col = tr - fr, tc - fc
        abs_r, abs_c = abs(d_row), abs(d_col)
        if abs_r == 0 and abs_c == 0:
            return False
        kind = piece.upper()
        if kind == "K":
            return self._in_palace(tr, tc, red) and abs_r + abs_c == 1
        if kind == "A":
            return self._in_palace(tr, tc, red) and abs_r == 1 and abs_c == 1
        if kind == "E":
            if abs_r != 2 or abs_c != 2:
                return False
            if (red and tr < 5) or (not red and tr > 4):
                return False
            return grid[fr + d_row // 2][fc + d_col // 2] is None
        if kind == "H":
            if abs_r == 2 and abs_c == 1:
                leg = (fr + d_row // 2, fc)
            elif abs_r == 1 and abs_c == 2:
                leg = (fr, fc + d_col // 2)
            else:
                return False
            return grid[leg[0]][leg[1]] is None
        if kind == "R":
            if d_row != 0 and d_col != 0:
                return False
            return self._pieces_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if d_row != 0 and d_col != 0:
                return False
            between = self._pieces_between(fr, fc, tr, tc)
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if red else 1
            crossed = fr <= RIVER_UPPER_ROW if red else fr > RIVER_UPPER_ROW
            if d_col == 0 and d_row == forward:
                return True
            if crossed and d_row == 0 and abs_c == 1:
                return True
            return False
        return False

    def _kings_face(self):
        red_king = self.board.find_king(True)
        black_king = self.board.find_king(False)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        col = red_king[1]
        low, high = sorted((red_king[0], black_king[0]))
        for row in range(low + 1, high):
            if self.board.grid[row][col] is not None:
                return False
        return True

    def _side_in_check(self, red):
        king = self.board.find_king(red)
        if king is None:
            return False
        king_row, king_col = king
        for row in range(ROWS):
            for col in range(COLS):
                piece = self.board.grid[row][col]
                if piece is not None and piece.isupper() != red:
                    if self._geometry_ok(row, col, king_row, king_col):
                        return True
        return False

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not all(isinstance(v, int) for v in (from_row, from_col, to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        if not (BOARD_BOUNDS_OK(from_row, from_col) and BOARD_BOUNDS_OK(to_row, to_col)):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        if not self._geometry_ok(from_row, from_col, to_row, to_col):
            return False
        red = piece.isupper()
        captured = grid[to_row][to_col]
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        try:
            legal = not self._side_in_check(red) and not self._kings_face()
        finally:
            grid[from_row][from_col] = piece
            grid[to_row][to_col] = captured
        return legal

    def _candidate_moves(self, red):
        """Pseudo-legal moves (geometry only) for one side."""
        grid = self.board.grid
        moves = []
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or piece.isupper() != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._geometry_ok(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def has_legal_moves(self, red):
        for move in self._candidate_moves(red):
            if self._is_valid_move(*move):
                return True
        return False

    def _apply(self, from_row, from_col, to_row, to_col):
        piece = self.board.get_piece(from_row, from_col)
        self.board.place_piece(to_row, to_col, piece)
        self.board.place_piece(from_row, from_col, None)

    def _place_notation(self, notation):
        parsed = self._parse_move(notation)
        if parsed is None or not self._is_valid_move(*parsed):
            return False
        self._apply(*parsed)
        return True

    def _remove_notation(self, notation):
        # Undo is not supported for xiangqi; kept for interface completeness.
        return None

    def prompt(self):
        side = self.current_side()
        player = self.current_player()
        color = "红方" if side == 0 else "黑方"
        return f"[{player.name}({color})] 请输入走法(如 b7b5)，T提示 F认输 H帮助 Q暂停: "

    def print_help(self):
        print("走法格式: 起点列字母a-i+行号0-9 再接终点，例如 b7b5 或 b7-b5。")
        print("行号 0 为黑方底线，9 为红方底线。T 获取局势提示  F 认输  Q 暂停并保存")

    def handle_command(self, text):
        if text.strip().upper() == "T":
            tip = self.get_tip()
            print(tip if tip else "当前无法给出提示。")
            return
        super().handle_command(text)

    def handle_move_input(self, text):
        parsed = self._parse_move(text)
        if parsed is None:
            print("走法格式错误，请输入如 b7b5 或 b7-b5（列 a-i，行 0-9）。")
            return
        from_row, from_col, to_row, to_col = parsed
        side = self.current_side()
        red_to_move = side == 0
        piece = self.board.get_piece(from_row, from_col)
        if piece is None:
            print("起点没有棋子。")
            return
        if piece.isupper() != red_to_move:
            print("这不是当前行棋方的棋子。")
            return
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            print("该走法不合法（违反走子规则，或会导致己方将帅被攻击/将帅照面）。")
            return
        captured = self.board.get_piece(to_row, to_col)
        self._apply(from_row, from_col, to_row, to_col)
        self._record_move(self._notation(from_row, from_col, to_row, to_col))
        mover = self.player_for_side(side)
        opponent = self.player_for_side(1 - side)
        next_red = not red_to_move
        if captured is not None and captured.upper() == "K":
            self._finish(side, f"{mover.name} 吃掉对方将帅获胜")
            return
        if not self.has_legal_moves(next_red):
            self._finish(side, f"{opponent.name} 无子可动（困毙），{mover.name} 获胜")
            return
        self._after_move()
        if self._side_in_check(next_red):
            print("将军！")

    # ---- situation evaluation (minimax, tips only) ----------------------
    def _evaluate(self):
        """Material evaluation from Red's perspective."""
        if self.board.find_king(True) is None:
            return -100000
        if self.board.find_king(False) is None:
            return 100000
        score = 0
        grid = self.board.grid
        for row in range(ROWS):
            for col in range(COLS):
                piece = grid[row][col]
                if piece is None:
                    continue
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P":
                    if piece.isupper() and row <= RIVER_UPPER_ROW:
                        value += 50
                    if piece.islower() and row > RIVER_UPPER_ROW:
                        value += 50
                score += value if piece.isupper() else -value
        return score

    def _minimax(self, depth, red_to_move):
        if depth == 0:
            return self._evaluate()
        moves = self._candidate_moves(red_to_move)
        if not moves:
            return -100000 if red_to_move else 100000
        grid = self.board.grid
        best = None
        for fr, fc, tr, tc in moves:
            piece = grid[fr][fc]
            captured = grid[tr][tc]
            grid[tr][tc] = piece
            grid[fr][fc] = None
            score = self._minimax(depth - 1, not red_to_move)
            grid[fr][fc] = piece
            grid[tr][tc] = captured
            if best is None or (red_to_move and score > best) or (not red_to_move and score < best):
                best = score
        return best

    def get_tip(self):
        """Minimax (2-ply) suggestion for the side to move. Used only for tips."""
        if self.finished:
            return None
        red = self.current_side() == 0
        grid = self.board.grid
        best_score = None
        best_move = None
        for move in self._candidate_moves(red):
            if not self._is_valid_move(*move):
                continue
            fr, fc, tr, tc = move
            piece = grid[fr][fc]
            captured = grid[tr][tc]
            grid[tr][tc] = piece
            grid[fr][fc] = None
            score = self._minimax(1, not red)
            grid[fr][fc] = piece
            grid[tr][tc] = captured
            if best_score is None or (red and score > best_score) or (not red and score < best_score):
                best_score = score
                best_move = move
        if best_move is None:
            return "当前没有合法走法。"
        return (f"提示走法: {self._notation(*best_move)}  "
                f"(局面评估 {best_score:+d}，红方视角)")


def BOARD_BOUNDS_OK(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS
