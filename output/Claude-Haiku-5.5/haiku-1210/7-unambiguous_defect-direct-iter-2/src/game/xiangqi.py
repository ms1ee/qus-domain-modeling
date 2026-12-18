"""Chinese chess (Xiangqi) battle module: rules engine, minimax tips and battle loop."""
from __future__ import annotations

import re
from typing import List, Optional, Tuple

from game.base import BaseBattle

ROWS = 10
COLS = 9
MOVE_LIMIT = 200
TIP_WINDOW = 10
TIP_COMMANDS = ("tip", "提示")
INF = float("inf")
MATE_SCORE = 1000000
KING_VALUE = 10000
PIECE_VALUES = {"K": KING_VALUE, "A": 200, "E": 200, "H": 420, "R": 900, "C": 460, "P": 100}
SOLDIER_RIVER_BONUS = 60
CHINESE_NAMES = {
    "K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵",
    "k": "將", "a": "士", "e": "象", "h": "馬", "r": "車", "c": "砲", "p": "卒",
}
_MOVE_RE = re.compile(r"^([a-i])([0-9])([a-i])([0-9])$")
Move = Tuple[int, int, int, int]


# ---------------------------------------------------------------- notation
def parse_move_text(text: str) -> Optional[Move]:
    """Parses 'b7e7', 'b7 e7' or 'b7-e7' into (from_row, from_col, to_row, to_col)."""
    if not isinstance(text, str):
        return None
    cleaned = re.sub(r"[\s\-,>]", "", text.lower())
    match = _MOVE_RE.match(cleaned)
    if not match:
        return None
    fc = ord(match.group(1)) - ord("a")
    fr = int(match.group(2))
    tc = ord(match.group(3)) - ord("a")
    tr = int(match.group(4))
    return (fr, fc, tr, tc)


def move_to_text(fr: int, fc: int, tr: int, tc: int) -> str:
    return f"{chr(ord('a') + fc)}{fr}{chr(ord('a') + tc)}{tr}"


# ------------------------------------------------------------ rule helpers
def in_bounds(row: int, col: int) -> bool:
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row: int, col: int, red: bool) -> bool:
    if not (3 <= col <= 5):
        return False
    return 7 <= row <= 9 if red else 0 <= row <= 2


def count_between(grid, fr: int, fc: int, tr: int, tc: int) -> int:
    """Counts pieces strictly between two squares on the same row or column."""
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


def pseudo_legal(grid, fr: int, fc: int, tr: int, tc: int) -> bool:
    """Movement-shape, blocking and capture rules (no check-safety test)."""
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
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
    dr = tr - fr
    dc = tc - fc
    adr, adc = abs(dr), abs(dc)
    if kind == "K":
        return adr + adc == 1 and in_palace(tr, tc, red)
    if kind == "A":
        return adr == 1 and adc == 1 and in_palace(tr, tc, red)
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
        crossed = fr <= 4 if red else fr >= 5
        return crossed and dr == 0 and adc == 1
    return False


def find_king(grid, red: bool) -> Optional[Tuple[int, int]]:
    king = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == king:
                return (r, c)
    return None


def kings_face(grid) -> bool:
    """True when the two generals stand on one file with no piece between them."""
    red_king = find_king(grid, True)
    black_king = find_king(grid, False)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    low, high = sorted((red_king[0], black_king[0]))
    for r in range(low + 1, high):
        if grid[r][col] is not None:
            return False
    return True


def is_attacked(grid, row: int, col: int, by_red: bool) -> bool:
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece.isupper() == by_red and pseudo_legal(grid, r, c, row, col):
                return True
    return False


def in_check(grid, red: bool) -> bool:
    king = find_king(grid, red)
    if king is None:
        return True
    if kings_face(grid):
        return True
    return is_attacked(grid, king[0], king[1], not red)


def apply_copy(grid, move: Move):
    fr, fc, tr, tc = move
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def is_legal_move(grid, fr: int, fc: int, tr: int, tc: int) -> bool:
    if not pseudo_legal(grid, fr, fc, tr, tc):
        return False
    red = grid[fr][fc].isupper()
    return not in_check(apply_copy(grid, (fr, fc, tr, tc)), red)


def pseudo_moves(grid, red: bool) -> List[Move]:
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece.isupper() != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if pseudo_legal(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def legal_moves(grid, red: bool) -> List[Move]:
    return [m for m in pseudo_moves(grid, red) if is_legal_move(grid, *m)]


# ------------------------------------------------------------- evaluation
def evaluate(grid) -> float:
    """Material evaluation from Red's point of view (positive favours Red)."""
    score = 0.0
    red_king = black_king = False
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P":
                if (piece.isupper() and r <= 4) or ((not piece.isupper()) and r >= 5):
                    value += SOLDIER_RIVER_BONUS
            if kind == "K":
                if piece.isupper():
                    red_king = True
                else:
                    black_king = True
            score += value if piece.isupper() else -value
    if not red_king:
        score -= MATE_SCORE
    if not black_king:
        score += MATE_SCORE
    return score


def minimax(grid, red_to_move: bool, depth: int, alpha: float = -INF,
            beta: float = INF) -> float:
    """Alpha-beta minimax over legal moves; returns a Red-perspective score."""
    if depth == 0:
        return evaluate(grid)
    moves = legal_moves(grid, red_to_move)
    if not moves:
        return -MATE_SCORE if red_to_move else MATE_SCORE
    if red_to_move:
        value = -INF
        for move in moves:
            value = max(value, minimax(apply_copy(grid, move), False, depth - 1, alpha, beta))
            alpha = max(alpha, value)
            if alpha >= beta:
                break
        return value
    value = INF
    for move in moves:
        value = min(value, minimax(apply_copy(grid, move), True, depth - 1, alpha, beta))
        beta = min(beta, value)
        if alpha >= beta:
            break
    return value


def best_move(grid, red: bool, depth: int = 2) -> Tuple[Optional[Move], Optional[float]]:
    best = None
    best_value = None
    for move in legal_moves(grid, red):
        value = minimax(apply_copy(grid, move), not red, depth - 1)
        if best_value is None or (red and value > best_value) or ((not red) and value < best_value):
            best, best_value = move, value
    return best, best_value


# ------------------------------------------------------------------- board
class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 is Black's back rank, row 9 is Red's."""

    def __init__(self) -> None:
        self.grid: List[List[Optional[str]]] = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self) -> None:
        back = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for col, piece in enumerate(back):
            self.grid[9][col] = piece
            self.grid[0][col] = piece.lower()
        self.grid[7][1] = self.grid[7][7] = "C"
        self.grid[2][1] = self.grid[2][7] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    def place_piece(self, row: int, col: int, piece: Optional[str]) -> None:
        self.grid[row][col] = piece

    def render(self, style: str = "standard") -> str:
        compact = style == "compact"
        sep = "" if compact else ("  " if style == "expanded" else " ")
        lines = ["中国象棋 (9x10)  红方在下 / 黑方在上",
                 "   " + sep.join("abcdefghi")]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None:
                    cells.append("+")
                else:
                    cells.append(piece if compact else CHINESE_NAMES[piece])
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("   楚 河" + " " * 9 + "漢 界")
        return "\n".join(lines)


# ------------------------------------------------------------------- game
class XiangqiGame(BaseBattle):
    """Two-player Xiangqi. Player 1 plays Red and moves first."""

    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager) -> None:
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    def is_red_turn(self) -> bool:
        return self.current_index == 0

    def _is_valid_move(self, from_row: int, from_col: int, to_row: int, to_col: int) -> bool:
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    def _apply_move(self, fr: int, fc: int, tr: int, tc: int) -> None:
        piece = self.board.grid[fr][fc]
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)

    def apply_move_token(self, token: str) -> bool:
        parsed = parse_move_text(token)
        if parsed is None:
            return False
        fr, fc, tr, tc = parsed
        piece = self.board.grid[fr][fc]
        if piece is None or piece.isupper() != self.is_red_turn():
            return False
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        self._apply_move(fr, fc, tr, tc)
        self.moves.append(move_to_text(fr, fc, tr, tc))
        self.switch_turn()
        return True

    def try_move(self, text: str) -> Tuple[bool, str]:
        parsed = parse_move_text(text)
        if parsed is None:
            return False, "走法格式错误，请输入如 b7e7 或 b7 e7 (列 a-i，行 0-9)。"
        fr, fc, tr, tc = parsed
        piece = self.board.grid[fr][fc]
        if piece is None:
            return False, "起点没有棋子。"
        if piece.isupper() != self.is_red_turn():
            return False, "这不是你的棋子（当前轮到另一方）。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "走法不合规（棋子走法/阻挡不满足，或会导致己方将帅被攻击、王见王）。"
        mover = self.current_player
        token = move_to_text(fr, fc, tr, tc)
        self.apply_move_token(token)
        self.record_move(token)
        self.log_operation(f"{mover.name} 走子 {token}")
        messages = [f"{mover.name} 走子 {token}"]
        grid = self.board.grid
        opp_red = self.is_red_turn()
        if in_check(grid, opp_red):
            messages.append("将军！")
        if not legal_moves(grid, opp_red):
            reason = "被将死" if in_check(grid, opp_red) else "无子可动（困毙）"
            self.finish(mover)
            return True, f"对方{reason}，{mover.name} 获胜！"
        if len(self.moves) >= MOVE_LIMIT:
            self.finish(None)
            return True, "已达到步数上限，和棋。"
        tip = self.get_tip()
        if tip:
            messages.append(tip)
        return True, " ".join(messages)

    def get_tip(self) -> Optional[str]:
        """Minimax suggestion; only available during the last TIP_WINDOW moves."""
        if len(self.moves) < MOVE_LIMIT - TIP_WINDOW:
            return None
        red = self.is_red_turn()
        move, value = best_move(self.board.grid, red, depth=2)
        if move is None:
            return "提示: 当前无可用走法。"
        fr, fc, tr, tc = move
        piece = self.board.grid[fr][fc]
        return (f"提示: 建议 {CHINESE_NAMES[piece]} {move_to_text(fr, fc, tr, tc)}"
                f"（局面评分, 红方视角: {value:.0f}）")

    def handle_extra(self, command: str, output_func) -> bool:
        if command in TIP_COMMANDS:
            output_func(self.get_tip() or f"提示仅在对局最后{TIP_WINDOW}步内开放。")
            return True
        return False

    def render(self) -> str:
        return self.board.render(self.display_style())

    def status_line(self) -> str:
        side = "红方" if self.is_red_turn() else "黑方"
        return (f"第 {len(self.moves) + 1} 手 | 红方: {self.player1.name} 黑方: {self.player2.name} "
                f"| 轮到: {self.current_player.name}({side}) "
                f"| 指令: 走法如 b7e7 / tip提示 / forfeit认输 / save保存")
