"""Chinese Chess (Xiangqi) battle module on a 9x10 board."""

import re

from game.battle_base import BattleBase, QUIT_WORDS, FORFEIT_WORDS, HELP_WORDS, TIP_WORDS

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
TIP_MIN_MOVES = 10
MATE_SCORE = 1000

PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 0, "A": 2, "E": 2, "H": 4, "R": 9, "C": 4.5, "P": 1}
COORD_PATTERN = re.compile(r"^([a-iA-I])([0-9])([a-iA-I])([0-9])$")
HELP_TEXT = ("走法格式：起点列行+终点列行，列 a-i，行 0-9（红方在下，行 0 为黑方底线），如 h2e2；"
             "tip/提示 获取走法建议（走满10步后可用）；forfeit/认输；quit/暂停 保存并退出。")


def color_of(piece):
    return RED if piece.isupper() else BLACK


def opponent(color):
    return BLACK if color == RED else RED


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, color):
    if not (3 <= col <= 5):
        return False
    return 7 <= row <= 9 if color == RED else 0 <= row <= 2


def on_own_side(row, color):
    """Elephants and soldiers are constrained by the river (rows 4 and 5 boundary)."""
    return row >= 5 if color == RED else row <= 4


class XiangqiBoard:
    """10x9 grid. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial_position()

    def setup_initial_position(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        back = "RHEAKAEHR"
        for col, piece in enumerate(back):
            self.place_piece(0, col, piece.lower())
            self.place_piece(9, col, piece)
        for col in (1, 7):
            self.place_piece(2, col, "c")
            self.place_piece(7, col, "C")
        for col in (0, 2, 4, 6, 8):
            self.place_piece(3, col, "p")
            self.place_piece(6, col, "P")

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece if piece else None

    def get(self, row, col):
        return self.grid[row][col]

    def find_king(self, color):
        target = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return r, c
        return None

    def count_between(self, fr, fc, tr, tc):
        """Pieces strictly between two aligned points; -1 if not on one line."""
        if fr == tr:
            lo, hi = sorted((fc, tc))
            return sum(1 for c in range(lo + 1, hi) if self.grid[fr][c] is not None)
        if fc == tc:
            lo, hi = sorted((fr, tr))
            return sum(1 for r in range(lo + 1, hi) if self.grid[r][fc] is not None)
        return -1

    def render(self, spacing=2):
        sep = " " * spacing
        lines = ["   " + sep.join("abcdefghi")]
        for row in range(ROWS):
            if row == 5:
                lines.append("  " + "~" * 8 + " 楚 河 " + "    汉 界 " + "~" * 8)
            cells = [PIECE_NAMES[p] if p else "+" for p in self.grid[row]]
            lines.append(f"{9 - row:>2} " + sep.join(cells))
        return "\n".join(lines)


class XiangqiGame(BattleBase):
    """A Xiangqi match. Player1 plays Red and moves first."""

    game_type = "xiangqi"
    GAME_NAME = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.current_turn = RED
        self._move_history = []  # (fr, fc, tr, tc, piece, captured)

    # ------------------------------------------------------------------ #
    # Coordinates
    # ------------------------------------------------------------------ #
    def current_player(self):
        return self.player1 if self.current_turn == RED else self.player2

    @staticmethod
    def _format_move(fr, fc, tr, tc):
        return f"{chr(97 + fc)}{9 - fr}{chr(97 + tc)}{9 - tr}"

    @staticmethod
    def _parse_move(text):
        if not isinstance(text, str):
            return None
        m = COORD_PATTERN.fullmatch(text.strip())
        if not m:
            return None
        fc = ord(m.group(1).lower()) - 97
        fr = 9 - int(m.group(2))
        tc = ord(m.group(3).lower()) - 97
        tr = 9 - int(m.group(4))
        return fr, fc, tr, tc

    # ------------------------------------------------------------------ #
    # Movement rules
    # ------------------------------------------------------------------ #
    def _can_reach(self, fr, fc, tr, tc):
        """Pure piece movement rule (blocking, capturing, palace, river); ignores check."""
        grid = self.board.grid
        if not in_bounds(fr, fc) or not in_bounds(tr, tc):
            return False
        if fr == tr and fc == tc:
            return False
        piece = grid[fr][fc]
        if piece is None:
            return False
        color = color_of(piece)
        target = grid[tr][tc]
        if target is not None and color_of(target) == color:
            return False
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()

        if kind == "K":
            if target is not None and target.upper() == "K":
                # Flying-general capture: kings facing on an open file
                return fc == tc and self.board.count_between(fr, fc, tr, tc) == 0
            return in_palace(tr, tc, color) and adr + adc == 1
        if kind == "A":
            return adr == 1 and adc == 1 and in_palace(tr, tc, color)
        if kind == "E":
            if adr != 2 or adc != 2 or not on_own_side(tr, color):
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
            return (dr == 0 or dc == 0) and self.board.count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self.board.count_between(fr, fc, tr, tc)
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if color == RED else 1
            if dr == forward and dc == 0:
                return True
            if dr == 0 and adc == 1:
                return (color == RED and fr <= 4) or (color == BLACK and fr >= 5)
            return False
        return False

    def _kings_face(self):
        red_king = self.board.find_king(RED)
        black_king = self.board.find_king(BLACK)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self.board.count_between(red_king[0], red_king[1],
                                        black_king[0], black_king[1]) == 0

    def _is_in_check(self, color):
        king = self.board.find_king(color)
        if king is None:
            # No general on the board: there is nothing to attack.
            return False
        kr, kc = king
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is not None and color_of(piece) == opponent(color):
                    if self._can_reach(r, c, kr, kc):
                        return True
        return False

    def _make_move(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        return piece, captured

    def _unmake_move(self, fr, fc, tr, tc, piece, captured):
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured

    def _is_legal(self, fr, fc, tr, tc):
        """Full legality for the piece on (fr, fc): movement rule plus no self-check / face-off."""
        if not self._can_reach(fr, fc, tr, tc):
            return False
        color = color_of(self.board.grid[fr][fc])
        piece, captured = self._make_move(fr, fc, tr, tc)
        try:
            legal = not self._kings_face() and not self._is_in_check(color)
        finally:
            self._unmake_move(fr, fc, tr, tc, piece, captured)
        return legal

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Rule-based legality of moving the piece on the start square (no turn check)."""
        if self.finished:
            return False
        if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
            return False
        if self.board.grid[from_row][from_col] is None:
            return False
        return self._is_legal(from_row, from_col, to_row, to_col)

    def generate_legal_moves(self, color):
        moves = []
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or color_of(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._can_reach(fr, fc, tr, tc) and self._is_legal(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    # ------------------------------------------------------------------ #
    # Move application
    # ------------------------------------------------------------------ #
    def _apply_token(self, token):
        move = self._parse_move(token)
        if move is None:
            return "invalid"
        fr, fc, tr, tc = move
        if self.finished:
            return "invalid"
        piece = self.board.grid[fr][fc]
        if piece is None or color_of(piece) != self.current_turn:
            return "invalid"
        if not self._is_valid_move(fr, fc, tr, tc):
            return "invalid"
        piece, captured = self._make_move(fr, fc, tr, tc)
        self._move_history.append((fr, fc, tr, tc, piece, captured))
        self.current_turn = opponent(self.current_turn)
        # Stalemate rule: a side with no legal move loses.
        if not self.generate_legal_moves(self.current_turn):
            return "win"
        return "continue"

    # ------------------------------------------------------------------ #
    # Evaluation and minimax (tips only)
    # ------------------------------------------------------------------ #
    def evaluate(self, color):
        score = 0.0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P" and ((color_of(piece) == RED and r <= 4) or
                                    (color_of(piece) == BLACK and r >= 5)):
                    value += 0.5
                if kind in ("H", "C") and 2 <= c <= 6:
                    value += 0.1
                score += value if color_of(piece) == color else -value
        return score

    def _search(self, depth, root_color, side):
        if depth == 0:
            return self.evaluate(root_color)
        moves = self.generate_legal_moves(side)
        if not moves:
            return -MATE_SCORE if side == root_color else MATE_SCORE
        maximizing = side == root_color
        best = float("-inf") if maximizing else float("inf")
        for fr, fc, tr, tc in moves:
            piece, captured = self._make_move(fr, fc, tr, tc)
            try:
                score = self._search(depth - 1, root_color, opponent(side))
            finally:
                self._unmake_move(fr, fc, tr, tc, piece, captured)
            best = max(best, score) if maximizing else min(best, score)
        return best

    def get_tip(self, depth=2):
        """Minimax suggestion for the side to move. Only offered once 10 moves have been played."""
        if len(self._move_history) < TIP_MIN_MOVES or self.finished:
            return None
        color = self.current_turn
        moves = self.generate_legal_moves(color)
        if not moves:
            return None
        best_move, best_score = None, float("-inf")
        for fr, fc, tr, tc in moves:
            piece, captured = self._make_move(fr, fc, tr, tc)
            try:
                score = self._search(depth - 1, color, opponent(color))
            finally:
                self._unmake_move(fr, fc, tr, tc, piece, captured)
            if score > best_score:
                best_move, best_score = (fr, fc, tr, tc), score
        return self._format_move(*best_move), best_score

    # ------------------------------------------------------------------ #
    # Interaction
    # ------------------------------------------------------------------ #
    def render_board(self):
        side = "红方" if self.current_turn == RED else "黑方"
        header = f"当前回合: {self.current_player().name}（{side}）"
        return header + "\n" + self.board.render(self.board_spacing())

    def prompt(self):
        return f"{self.current_player().name} 请走子（如 h2e2）或输入 tip/forfeit/quit/help: "

    def handle_input(self, text):
        lower = text.lower()
        if lower in QUIT_WORDS:
            self.log_operation("pause", "保存并退出")
            return "quit"
        if lower in FORFEIT_WORDS:
            self.forfeit(self.current_player())
            return None
        if lower in HELP_WORDS:
            print(HELP_TEXT)
            return None
        if lower in TIP_WORDS:
            tip = self.get_tip()
            if tip is None:
                print(f"提示功能需在走满 {TIP_MIN_MOVES} 步后使用。")
            else:
                print(f"建议走法: {tip[0]}（评估分值 {tip[1]:.1f}）")
            return None
        move = self._parse_move(text)
        if move is None:
            print("走法格式错误：请输入如 h2e2（起点列行+终点列行；列 a-i，行 0-9）。")
            return None
        fr, fc, tr, tc = move
        piece = self.board.grid[fr][fc]
        if piece is None or color_of(piece) != self.current_turn:
            print("起点没有属于你的棋子。")
            return None
        if not self._is_valid_move(fr, fc, tr, tc):
            print("该走法不符合规则（或会导致己方被将军、双方王面对面）。")
            return None
        status = self.play_token(self._format_move(fr, fc, tr, tc))
        if status == "invalid":
            print("走子失败。")
            return None
        if status == "win":
            print("对方无子可动，本方获胜！")
            return None
        if self._is_in_check(self.current_turn):
            print("将军！")
        return None
