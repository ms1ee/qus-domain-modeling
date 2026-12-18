"""Chinese Chess (Xiangqi) battle module: 9x10 board, rule engine and minimax evaluator."""
from __future__ import annotations

import re

from game.base import BattleBase

ROWS = 10
COLS = 9
_GAPS = {"compact": "", "standard": " ", "expanded": "  "}
_NOTATION_RE = re.compile(r"^([a-i])\s*(\d)\s*-?\s*([a-i])\s*(\d)$")
_INITIAL_LAYOUT = [
    "rheakaehr",   # row 0: Black back rank
    ".........",
    ".c.....c.",
    "p.p.p.p.p",
    ".........",   # river
    ".........",   # river
    "P.P.P.P.P",
    ".C.....C.",
    ".........",
    "RHEAKAEHR",   # row 9: Red back rank
]
_OFFSETS = {
    "K": ((1, 0), (-1, 0), (0, 1), (0, -1)),
    "A": ((1, 1), (1, -1), (-1, 1), (-1, -1)),
    "E": ((2, 2), (2, -2), (-2, 2), (-2, -2)),
    "H": ((2, 1), (2, -1), (-2, 1), (-2, -1), (1, 2), (1, -2), (-1, 2), (-1, -2)),
    "P": ((1, 0), (-1, 0), (0, 1), (0, -1)),
}
_PIECE_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}


def _symbol(piece):
    return piece if piece else "+"


def is_red(piece):
    return piece is not None and piece.isupper()


class XiangqiBoard:
    """10x9 grid. row 0 = Black's back rank, row 9 = Red's back rank.

    Piece codes: uppercase = Red, lowercase = Black.
    K king, A advisor, E elephant, H horse, R chariot, C cannon, P soldier.
    """

    def __init__(self):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def setup_initial(self):
        for r, line in enumerate(_INITIAL_LAYOUT):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def place_piece(self, row, col, piece):
        """Place a piece at (row, col). piece None clears the cell."""
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_inside(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def find(self, target):
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return (r, c)
        return None

    def has_king(self, red):
        target = "K" if red else "k"
        return any(target in row for row in self.grid)

    def render(self, style="standard"):
        gap = _GAPS.get(style, " ")
        lines = ["   " + gap.join(chr(ord("a") + c) for c in range(COLS))]
        for r in range(ROWS):
            cells = gap.join(_symbol(self.grid[r][c]) for c in range(COLS))
            lines.append(f"{9 - r:>2} {cells}")
            if r == 4:
                lines.append("   ~~~~~~~~ 楚 河 ~~~~ 汉 界 ~~~~~~~~")
        return "\n".join(lines)


class SituationEvaluator:
    """Material-based minimax evaluator. Used only to produce advisory tips."""

    PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
    CHECKMATE_SCORE = 100000.0

    def __init__(self, search_depth=2):
        self.search_depth = search_depth
        self.last_score = 0.0

    def evaluate(self, grid):
        """Score from Red's perspective (positive favours Red)."""
        score = 0.0
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                value = self.PIECE_VALUES.get(kind, 0)
                if kind == "P" and ((is_red(piece) and r <= 4) or (not is_red(piece) and r >= 5)):
                    value += 10
                score += value if is_red(piece) else -value
        return score

    def best_move(self, game, red_to_move):
        """Return ((from_row, from_col, to_row, to_col), score) for the side to move."""
        moves = game.legal_moves(red_to_move)
        if not moves:
            score = -self.CHECKMATE_SCORE if red_to_move else self.CHECKMATE_SCORE
            self.last_score = score
            return None, score
        best_move = None
        best_score = None
        for move in moves:
            captured = game._raw_move(move)
            try:
                score = self._minimax(game, self.search_depth - 1, not red_to_move)
            finally:
                game._raw_undo(move, captured)
            if (best_score is None or (red_to_move and score > best_score)
                    or (not red_to_move and score < best_score)):
                best_move, best_score = move, score
        self.last_score = best_score
        return best_move, best_score

    def _minimax(self, game, depth, red_to_move):
        board = game.board
        if not board.has_king(True):
            return -self.CHECKMATE_SCORE
        if not board.has_king(False):
            return self.CHECKMATE_SCORE
        if depth <= 0:
            return self.evaluate(board.grid)
        moves = game.legal_moves(red_to_move)
        if not moves:
            return -self.CHECKMATE_SCORE if red_to_move else self.CHECKMATE_SCORE
        best = None
        for move in moves:
            captured = game._raw_move(move)
            try:
                score = self._minimax(game, depth - 1, not red_to_move)
            finally:
                game._raw_undo(move, captured)
            if best is None or (red_to_move and score > best) or (not red_to_move and score < best):
                best = score
        return best


class XiangqiGame(BattleBase):
    """A Xiangqi battle. Player1 plays Red and moves first."""

    GAME_TYPE = "xiangqi"
    TITLE = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.board.setup_initial()
        self.evaluator = SituationEvaluator(search_depth=2)

    # ----- notation --------------------------------------------------------
    @staticmethod
    def _notation(fr, fc, tr, tc):
        return f"{chr(ord('a') + fc)}{9 - fr}{chr(ord('a') + tc)}{9 - tr}"

    @staticmethod
    def _parse_notation(text):
        """Parse 'h2e2' (optionally 'h2-e2') into (from_row, from_col, to_row, to_col)."""
        if not isinstance(text, str):
            return None
        match = _NOTATION_RE.match(text.strip().lower())
        if not match:
            return None
        fc = ord(match.group(1)) - ord("a")
        fr = 9 - int(match.group(2))
        tc = ord(match.group(3)) - ord("a")
        tr = 9 - int(match.group(4))
        if not (0 <= fr < ROWS and 0 <= tr < ROWS and 0 <= fc < COLS and 0 <= tc < COLS):
            return None
        return (fr, fc, tr, tc)

    # ----- geometry helpers ------------------------------------------------
    @staticmethod
    def _in_palace(row, col, red):
        if not (3 <= col <= 5):
            return False
        return 7 <= row <= 9 if red else 0 <= row <= 2

    def _pieces_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        if fr == tr:
            lo, hi = sorted((fc, tc))
            return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
        if fc == tc:
            lo, hi = sorted((fr, tr))
            return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)
        return -1

    def _kings_face(self):
        red_king = self.board.find("K")
        black_king = self.board.find("k")
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self._pieces_between(red_king[0], red_king[1], black_king[0], black_king[1]) == 0

    def _piece_pattern_ok(self, piece, fr, fc, tr, tc):
        grid = self.board.grid
        red = is_red(piece)
        kind = piece.upper()
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        if kind == "K":
            return self._in_palace(tr, tc, red) and adr + adc == 1
        if kind == "A":
            return self._in_palace(tr, tc, red) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if (red and tr < 5) or (not red and tr > 4):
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
            if fr != tr and fc != tc:
                return False
            return self._pieces_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if fr != tr and fc != tc:
                return False
            between = self._pieces_between(fr, fc, tr, tc)
            if grid[tr][tc] is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if red else 1
            crossed = (fr <= 4) if red else (fr >= 5)
            if dr == forward and dc == 0:
                return True
            if crossed and dr == 0 and adc == 1:
                return True
            return False
        return False

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Legal under the moving piece's movement pattern, blocking rules,
        no capture of own piece, and the rule that kings may not face each other."""
        values = (from_row, from_col, to_row, to_col)
        if not all(isinstance(v, int) for v in values):
            return False
        if not (self.board.is_inside(from_row, from_col) and self.board.is_inside(to_row, to_col)):
            return False
        if from_row == to_row and from_col == to_col:
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        target = grid[to_row][to_col]
        if target is not None and is_red(target) == is_red(piece):
            return False
        if not self._piece_pattern_ok(piece, from_row, from_col, to_row, to_col):
            return False
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        try:
            legal = not self._kings_face()
        finally:
            grid[from_row][from_col] = piece
            grid[to_row][to_col] = target
        return legal

    def _candidate_targets(self, row, col, piece):
        kind = piece.upper()
        targets = []
        if kind in ("R", "C"):
            for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                r, c = row + dr, col + dc
                while 0 <= r < ROWS and 0 <= c < COLS:
                    targets.append((r, c))
                    r += dr
                    c += dc
            return targets
        for dr, dc in _OFFSETS.get(kind, ()):
            r, c = row + dr, col + dc
            if 0 <= r < ROWS and 0 <= c < COLS:
                targets.append((r, c))
        return targets

    def legal_moves(self, red):
        """All moves for one side, as (from_row, from_col, to_row, to_col)."""
        moves = []
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or is_red(piece) != red:
                    continue
                for tr, tc in self._candidate_targets(r, c, piece):
                    if self._is_valid_move(r, c, tr, tc):
                        moves.append((r, c, tr, tc))
        return moves

    def _raw_move(self, move):
        fr, fc, tr, tc = move
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        return captured

    def _raw_undo(self, move, captured):
        fr, fc, tr, tc = move
        grid = self.board.grid
        piece = grid[tr][tc]
        grid[fr][fc] = piece
        grid[tr][tc] = captured

    # ----- moves -----------------------------------------------------------
    def execute_move(self, text):
        if self.finished:
            return False, "对局已结束，无法继续走子。"
        move = self._parse_notation(text)
        if move is None:
            return False, "走法格式错误，请输入起点与终点，例如 h2e2（列 a-i，行 0-9）。"
        fr, fc, tr, tc = move
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False, "起点没有棋子。"
        index = self.current_player_index()
        red_turn = index == 0
        if is_red(piece) != red_turn:
            return False, "这不是你的棋子。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "该走法不符合棋子的走法规则。"
        captured = self._raw_move((fr, fc, tr, tc))
        notation = self._notation(fr, fc, tr, tc)
        self.record_move(notation, index, {
            "from": (fr, fc), "to": (tr, tc), "piece": piece, "captured": captured,
        })
        player = self.players[index]
        message = f"{player.name} 走 {notation}（{_PIECE_NAMES.get(piece.upper(), piece)}）"
        if captured is not None:
            message += f"，吃掉{_PIECE_NAMES.get(captured.upper(), captured)}"
        if captured is not None and captured.upper() == "K":
            self.finish(index, "checkmate")
            return True, message + "，对局结束！"
        if not self.legal_moves(not red_turn):
            self.finish(index, "stalemate")
            return True, message + "，对方无子可动（困毙），对局结束！"
        return True, message

    def _undo_board(self, record):
        data = record.undo_data
        fr, fc = data["from"]
        tr, tc = data["to"]
        grid = self.board.grid
        grid[fr][fc] = data["piece"]
        grid[tr][tc] = data.get("captured")

    # ----- presentation ----------------------------------------------------
    def render(self):
        return self.board.render(self.display_style())

    def help_text(self):
        return ("象棋指令: 走法(如 h2e2，列a-i 行0-9) | u 悔棋 | f 认输 | h 提示 | "
                "s 切换显示样式 | q 保存并返回主菜单\n"
                "红方大写: K帅 A仕 E相 H马 R车 C炮 P兵；黑方小写: k将 a士 e象 h马 r车 c炮 p卒")

    def tip_text(self):
        red_turn = self.current_player_index() == 0
        move, score = self.evaluator.best_move(self, red_turn)
        if move is None:
            return "当前没有合法走法。"
        fr, fc, tr, tc = move
        notation = self._notation(fr, fc, tr, tc)
        return f"建议走法: {notation}（局面评估 {score:+.0f}，正值对红方有利）"
