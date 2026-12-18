"""Chinese Chess (Xiangqi) battle module on a 9x10 board."""

import re

from game.base import BaseGame

ROWS = 10
COLS = 9
INF = 10 ** 7
MATE_SCORE = 10 ** 6
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 50, "P": 10}
SOLDIER_CROSSED_BONUS = 15
RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒"}
PIECE_CODES = set("KAEHRCP") | set("kaehrcp")
INITIAL_LAYOUT = {
    0: "rheakaehr",
    2: " c     c ",
    3: "p p p p p",
    6: "P P P P P",
    7: " C     C ",
    9: "RHEAKAEHR",
}
TOKEN_RE = re.compile(r"([a-i])([0-9])([a-i])([0-9])")
INPUT_SEP_RE = re.compile(r"[\s\-~>,到至]+")


def in_board(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def own_half(row, red):
    """True if the row lies on the given side's half of the board."""
    return row >= 5 if red else row <= 4


def in_palace(row, col, red):
    if not (3 <= col <= 5):
        return False
    return (7 <= row <= 9) if red else (0 <= row <= 2)


def count_between(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two squares on the same rank or file."""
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


def piece_can_move(grid, fr, fc, tr, tc):
    """Movement-pattern check for all pieces, including blocking and capture rules."""
    if not (in_board(fr, fc) and in_board(tr, tc)):
        return False
    piece = grid[fr][fc]
    if piece is None or (fr, fc) == (tr, tc):
        return False
    target = grid[tr][tc]
    red = piece.isupper()
    if target is not None and target.isupper() == red:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()
    if kind == "K":
        return in_palace(tr, tc, red) and adr + adc == 1
    if kind == "A":
        return in_palace(tr, tc, red) and adr == 1 and adc == 1
    if kind == "E":
        return ((adr, adc) == (2, 2) and own_half(tr, red)
                and grid[fr + dr // 2][fc + dc // 2] is None)
    if kind == "H":
        if (adr, adc) == (2, 1):
            return grid[fr + dr // 2][fc] is None
        if (adr, adc) == (1, 2):
            return grid[fr][fc + dc // 2] is None
        return False
    if kind in ("R", "C"):
        if dr != 0 and dc != 0:
            return False
        between = count_between(grid, fr, fc, tr, tc)
        if kind == "R":
            return between == 0
        return between == (0 if target is None else 1)
    if kind == "P":
        forward = -1 if red else 1
        if dr == forward and dc == 0:
            return True
        return dr == 0 and adc == 1 and not own_half(fr, red)
    return False


def find_king(grid, red):
    target = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def kings_face(grid):
    red_king = find_king(grid, True)
    black_king = find_king(grid, False)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    return count_between(grid, black_king[0], black_king[1], red_king[0], red_king[1]) == 0


def is_square_attacked(grid, row, col, by_red):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece.isupper() == by_red and piece_can_move(grid, r, c, row, col):
                return True
    return False


def _cell_text(piece, style):
    if piece is None:
        return "+"
    if style == "compact":
        return piece
    return RED_NAMES.get(piece) or BLACK_NAMES.get(piece, piece)


class XiangqiBoard:
    def __init__(self):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        for row, layout in INITIAL_LAYOUT.items():
            for col, ch in enumerate(layout):
                if ch != " ":
                    self.grid[row][col] = ch

    def place_piece(self, row, col, piece):
        if not in_board(row, col):
            raise ValueError("position outside the board")
        if piece is not None and piece not in PIECE_CODES:
            raise ValueError(f"unknown xiangqi piece: {piece!r}")
        self.grid[row][col] = piece

    def find_king(self, red):
        return find_king(self.grid, red)

    def in_check(self, red):
        king = find_king(self.grid, red)
        if king is None:
            return False
        return is_square_attacked(self.grid, king[0], king[1], not red)

    def make_move(self, fr, fc, tr, tc):
        moved = self.grid[fr][fc]
        captured = self.grid[tr][tc]
        self.grid[tr][tc] = moved
        self.grid[fr][fc] = None
        return moved, captured

    def unmake_move(self, fr, fc, tr, tc, moved, captured):
        self.grid[fr][fc] = moved
        self.grid[tr][tc] = captured

    def is_legal_move(self, fr, fc, tr, tc):
        """Full legality: movement pattern, no self-check, kings may not face each other."""
        if not (in_board(fr, fc) and in_board(tr, tc)):
            return False
        if not piece_can_move(self.grid, fr, fc, tr, tc):
            return False
        red = self.grid[fr][fc].isupper()
        moved, captured = self.make_move(fr, fc, tr, tc)
        try:
            legal = not self.in_check(red) and not kings_face(self.grid)
        finally:
            self.unmake_move(fr, fc, tr, tc, moved, captured)
        return legal

    def generate_legal_moves(self, red):
        moves = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None or piece.isupper() != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self.is_legal_move(r, c, tr, tc):
                            moves.append((r, c, tr, tc))
        return moves

    def evaluate(self):
        """Static material evaluation from Red's point of view."""
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P" and not own_half(r, piece.isupper()):
                    value += SOLDIER_CROSSED_BONUS
                score += value if piece.isupper() else -value
        return score

    def minimax(self, depth, red, alpha, beta):
        """Alpha-beta minimax; a side with no legal moves loses."""
        if depth == 0:
            return self.evaluate()
        moves = self.generate_legal_moves(red)
        if not moves:
            return -MATE_SCORE if red else MATE_SCORE
        if red:
            value = -INF
            for move in moves:
                moved, captured = self.make_move(*move)
                value = max(value, self.minimax(depth - 1, False, alpha, beta))
                self.unmake_move(*move, moved, captured)
                alpha = max(alpha, value)
                if alpha >= beta:
                    break
            return value
        value = INF
        for move in moves:
            moved, captured = self.make_move(*move)
            value = min(value, self.minimax(depth - 1, True, alpha, beta))
            self.unmake_move(*move, moved, captured)
            beta = min(beta, value)
            if alpha >= beta:
                break
        return value

    def render(self, style="standard"):
        sep = "  " if style == "expanded" else " "
        lines = ["   " + sep.join("abcdefghi")]
        for r in range(ROWS):
            cells = sep.join(_cell_text(self.grid[r][c], style) for c in range(COLS))
            lines.append(f"{r:>2} {cells}")
            if r == 4:
                lines.append("   ~~~~~~ 楚河 汉界 ~~~~~~")
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    TITLE = "中国象棋"
    MOVE_HINT = "走法(如 b9b7)"
    TIP_DEPTH = 2

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ----- state -------------------------------------------------------------
    def reset_board(self):
        self.board = XiangqiBoard()

    def red_to_move(self):
        return len(self.moves) % 2 == 0

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """A move is valid if the source holds a piece of the side to move and the move is legal."""
        if not in_board(from_row, from_col):
            return False
        piece = self.board.grid[from_row][from_col]
        if piece is None or piece.isupper() != self.red_to_move():
            return False
        return self.board.is_legal_move(from_row, from_col, to_row, to_col)

    @staticmethod
    def _parse_move(text):
        cleaned = INPUT_SEP_RE.sub("", text.lower())
        match = TOKEN_RE.fullmatch(cleaned)
        if not match:
            return None
        from_col = ord(match.group(1)) - ord("a")
        to_col = ord(match.group(3)) - ord("a")
        return int(match.group(2)), from_col, int(match.group(4)), to_col

    @staticmethod
    def _format_move(fr, fc, tr, tc):
        return f"{chr(ord('a') + fc)}{fr}{chr(ord('a') + tc)}{tr}"

    def _apply_token(self, token):
        coords = self._parse_move(token)
        if coords is None:
            return False
        fr, fc, tr, tc = coords
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        self.board.make_move(fr, fc, tr, tc)
        return True

    # ----- tips (minimax) ----------------------------------------------------
    def get_tip(self, depth=TIP_DEPTH):
        """Suggest the best move for the side to move using minimax."""
        red = self.red_to_move()
        best_move, best_score = None, None
        for move in self.board.generate_legal_moves(red):
            moved, captured = self.board.make_move(*move)
            score = self.board.minimax(depth - 1, not red, -INF, INF)
            self.board.unmake_move(*move, moved, captured)
            if (best_score is None or (red and score > best_score)
                    or (not red and score < best_score)):
                best_move, best_score = move, score
        if best_move is None:
            return None
        return self._format_move(*best_move), best_score

    def _print_tip(self):
        result = self.get_tip()
        if result is None:
            print("当前没有可行走法。")
            return
        token, score = result
        print(f"建议走法: {token}（评估值 {score}，正值对红方有利）")

    # ----- display -----------------------------------------------------------
    def _show(self):
        print(f"\n== {self.TITLE}  第 {len(self.moves)} 手 ==")
        print(self.board.render(self.display_style()))
        if self.moves:
            print(f"上一手: {self.moves[-1]}")

    def _show_help(self):
        super()._show_help()
        print("  提示 / tip      基于极小化极大搜索给出建议走法")
        print("  坐标说明: 列 a-i 从左到右，行 0-9 从上到下（红方在下，第9行为红方底线）")

    # ----- main loop ---------------------------------------------------------
    def run(self):
        if self.game_id is None:
            self.start_new()
        self._show()
        while not self.finished:
            mover = self.current_player()
            red = self.red_to_move()
            side_name = "红方" if red else "黑方"
            raw = self._read(f"[{mover.name}({side_name})] 请输入{self.MOVE_HINT} > ")
            if raw is None:
                self._suspend()
                return
            text = raw.strip()
            if not text:
                continue
            command = self._match_command(text)
            if command == "exit":
                self._suspend()
                return
            if command == "abandon":
                self._abandon()
                return
            if command == "help":
                self._show_help()
                continue
            if command == "undo":
                self.undo_last_move()
                self._show()
                continue
            if command == "forfeit":
                self._finish_game(self.opponent_of(mover), "认输")
                break
            if command == "tip":
                self._print_tip()
                continue
            coords = self._parse_move(text)
            if coords is None:
                print("走法格式错误，请输入类似 b9b7 或 b9 b7 的走法（列 a-i，行 0-9）。")
                continue
            fr, fc, tr, tc = coords
            piece = self.board.grid[fr][fc]
            if piece is None:
                print("起点没有棋子。")
                continue
            if piece.isupper() != red:
                print("这不是你的棋子。")
                continue
            if not self._is_valid_move(fr, fc, tr, tc):
                print("非法走法，请重新输入。")
                continue
            token = self._format_move(fr, fc, tr, tc)
            self._apply_token(token)
            self._record_move(token)
            self._show()
            next_red = not red
            if not self.board.generate_legal_moves(next_red):
                self._finish_game(mover, "对方无子可动，判负")
                break
            if self.board.in_check(next_red):
                print("将军！")
