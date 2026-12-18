"""Chinese Chess (Xiangqi) battle module: rule engine, minimax tips and game loop."""

import re
import time
from typing import List, Optional, Tuple

from utils.console import prompt

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
MATE_SCORE = 100000
PIECE_VALUES = {"K": 0, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
CACHE_INTERVAL = 5
HINT_MIN_MOVES = 40  # tips are only offered in the final phase of a battle
HINT_DEPTH = 2
BACK_RANK = "RHEAKAEHR"
NOTATION_PATTERN = re.compile(r"^([a-iA-I])([0-9])\s*([a-iA-I])([0-9])$")
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}


# ----------------------------------------------------------------------
# rule helpers (operate on a 10x9 grid, row 0 = Black back rank)
# ----------------------------------------------------------------------
def piece_color(piece: Optional[str]) -> Optional[str]:
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opposite(color: str) -> str:
    return BLACK if color == RED else RED


def _inside(row: int, col: int) -> bool:
    return 0 <= row < ROWS and 0 <= col < COLS


def _in_palace(row: int, col: int, color: str) -> bool:
    if not 3 <= col <= 5:
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def _own_half(row: int, color: str) -> bool:
    return row >= 5 if color == RED else row <= 4


def _crossed_river(row: int, color: str) -> bool:
    return row <= 4 if color == RED else row >= 5


def _count_between(grid, fr: int, fc: int, tr: int, tc: int) -> int:
    """Count pieces strictly between two aligned squares."""
    count = 0
    if fr == tr:
        step = 1 if tc > fc else -1
        for col in range(fc + step, tc, step):
            if grid[fr][col] is not None:
                count += 1
    else:
        step = 1 if tr > fr else -1
        for row in range(fr + step, tr, step):
            if grid[row][fc] is not None:
                count += 1
    return count


def is_pattern_legal(grid, fr: int, fc: int, tr: int, tc: int) -> bool:
    """Movement-pattern check for one piece (ignores self-check)."""
    if not (_inside(fr, fc) and _inside(tr, tc)):
        return False
    if fr == tr and fc == tc:
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    color = piece_color(piece)
    target = grid[tr][tc]
    if target is not None and piece_color(target) == color:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()

    if kind == "K":
        return _in_palace(tr, tc, color) and adr + adc == 1
    if kind == "A":
        return _in_palace(tr, tc, color) and adr == 1 and adc == 1
    if kind == "E":
        if adr == 2 and adc == 2 and _own_half(tr, color):
            return grid[fr + dr // 2][fc + dc // 2] is None
        return False
    if kind == "H":
        if adr == 2 and adc == 1:
            leg_row, leg_col = fr + dr // 2, fc
        elif adr == 1 and adc == 2:
            leg_row, leg_col = fr, fc + dc // 2
        else:
            return False
        return grid[leg_row][leg_col] is None
    if kind == "R":
        if dr != 0 and dc != 0:
            return False
        return _count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if dr != 0 and dc != 0:
            return False
        between = _count_between(grid, fr, fc, tr, tc)
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if color == RED else 1
        if dr == forward and dc == 0:
            return True
        if dr == 0 and adc == 1 and _crossed_river(fr, color):
            return True
        return False
    return False


def copy_grid(grid) -> List[List[Optional[str]]]:
    return [row[:] for row in grid]


def apply_move(grid, fr: int, fc: int, tr: int, tc: int) -> Optional[str]:
    """Move a piece on the grid in place and return the captured piece (if any)."""
    captured = grid[tr][tc]
    grid[tr][tc] = grid[fr][fc]
    grid[fr][fc] = None
    return captured


def find_general(grid, color: str) -> Optional[Tuple[int, int]]:
    target = "K" if color == RED else "k"
    for row in range(ROWS):
        for col in range(COLS):
            if grid[row][col] == target:
                return row, col
    return None


def is_in_check(grid, color: str) -> bool:
    """True if the general of `color` is attacked (including the flying-general rule)."""
    position = find_general(grid, color)
    if position is None:
        return True
    gen_row, gen_col = position
    enemy = opposite(color)
    enemy_general = find_general(grid, enemy)
    if enemy_general is not None and enemy_general[1] == gen_col:
        if _count_between(grid, gen_row, gen_col, enemy_general[0], gen_col) == 0:
            return True
    for row in range(ROWS):
        for col in range(COLS):
            piece = grid[row][col]
            if piece is not None and piece_color(piece) == enemy:
                if is_pattern_legal(grid, row, col, gen_row, gen_col):
                    return True
    return False


def is_legal_move(grid, fr: int, fc: int, tr: int, tc: int) -> bool:
    """Movement rules plus the rule that one's own general may not be left in check."""
    if not is_pattern_legal(grid, fr, fc, tr, tc):
        return False
    color = piece_color(grid[fr][fc])
    test = copy_grid(grid)
    apply_move(test, fr, fc, tr, tc)
    return not is_in_check(test, color)


def legal_moves(grid, color: str) -> List[Tuple[int, int, int, int]]:
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece_color(piece) != color:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_legal_move(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def evaluate(grid) -> int:
    """Static evaluation: positive favours Red."""
    if find_general(grid, RED) is None:
        return -MATE_SCORE
    if find_general(grid, BLACK) is None:
        return MATE_SCORE
    score = 0
    for row in range(ROWS):
        for col in range(COLS):
            piece = grid[row][col]
            if piece is None:
                continue
            kind = piece.upper()
            if kind == "K":
                continue
            value = PIECE_VALUES[kind]
            if kind == "P" and _crossed_river(row, piece_color(piece)):
                value += 50
            score += value if piece.isupper() else -value
    return score


def _minimax(grid, depth: int, color: str, alpha: float, beta: float) -> float:
    if depth == 0:
        return evaluate(grid)
    moves = legal_moves(grid, color)
    if not moves:
        return -MATE_SCORE if color == RED else MATE_SCORE
    if color == RED:
        best = float("-inf")
        for move in moves:
            child = copy_grid(grid)
            apply_move(child, *move)
            best = max(best, _minimax(child, depth - 1, BLACK, alpha, beta))
            alpha = max(alpha, best)
            if alpha >= beta:
                break
        return best
    best = float("inf")
    for move in moves:
        child = copy_grid(grid)
        apply_move(child, *move)
        best = min(best, _minimax(child, depth - 1, RED, alpha, beta))
        beta = min(beta, best)
        if alpha >= beta:
            break
    return best


def choose_best_move(grid, color: str, depth: int = HINT_DEPTH):
    """Return ((fr, fc, tr, tc), score) for the best move found by minimax."""
    best_move = None
    best_score = None
    for move in legal_moves(grid, color):
        child = copy_grid(grid)
        apply_move(child, *move)
        score = _minimax(child, depth - 1, opposite(color), float("-inf"), float("inf"))
        if best_score is None or (color == RED and score > best_score) or (
            color == BLACK and score < best_score
        ):
            best_move, best_score = move, score
    return best_move, best_score


def to_notation(fr: int, fc: int, tr: int, tc: int) -> str:
    """Notation: file letter a-i then row digit 0-9 (row 0 = Black back rank)."""
    return f"{chr(97 + fc)}{fr}{chr(97 + tc)}{tr}"


def parse_notation(text: str) -> Optional[Tuple[int, int, int, int]]:
    if not isinstance(text, str):
        return None
    match = NOTATION_PATTERN.match(text.strip())
    if match is None:
        return None
    fc = ord(match.group(1).lower()) - 97
    fr = int(match.group(2))
    tc = ord(match.group(3).lower()) - 97
    tr = int(match.group(4))
    return fr, fc, tr, tc


# ----------------------------------------------------------------------
# board
# ----------------------------------------------------------------------
class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black back rank, row 9 = Red back rank."""

    def __init__(self, setup_initial: bool = True) -> None:
        self.grid: List[List[Optional[str]]] = [[None] * COLS for _ in range(ROWS)]
        if setup_initial:
            self.setup_initial_position()

    def setup_initial_position(self) -> None:
        for col, piece in enumerate(BACK_RANK):
            self.grid[9][col] = piece
            self.grid[0][col] = piece.lower()
        for col in (1, 7):
            self.grid[7][col] = "C"
            self.grid[2][col] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    def place_piece(self, row: int, col: int, piece: Optional[str]) -> None:
        """Place a piece; None clears the cell."""
        self.grid[row][col] = piece

    def get_piece(self, row: int, col: int) -> Optional[str]:
        return self.grid[row][col]

    def render(self, style: str = "standard") -> str:
        width = {"compact": 2, "standard": 3, "expanded": 4}.get(style, 3)
        header = "".join(chr(97 + col).ljust(width) for col in range(COLS))
        lines = ["   " + header.rstrip()]
        for row in range(ROWS):
            cells = "".join(
                (PIECE_NAMES[self.grid[row][col]] if self.grid[row][col] else "+").ljust(width)
                for col in range(COLS)
            )
            lines.append(f"{row:>2} " + cells.rstrip())
            if row == 4:
                lines.append("   楚 河" + " " * (width * 5) + "汉 界")
            elif style == "expanded" and row < ROWS - 1:
                lines.append("")
        return "\n".join(lines)


# ----------------------------------------------------------------------
# game
# ----------------------------------------------------------------------
class XiangqiGame:
    """Interactive two-player Chinese Chess match. player1 plays Red."""

    def __init__(self, player1, player2, db_manager, config_manager) -> None:
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.current_color = RED
        self.last_mover: Optional[str] = None
        self.history: List[Tuple[int, int, int, int, Optional[str], Optional[str]]] = []
        self.move_texts: List[str] = []
        self.game_id: Optional[int] = None
        self.start_time: Optional[int] = None
        self.finished = False
        self.winner_player = None
        self.can_undo = False
        self.operation_log: List[str] = []

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def current_player(self):
        return self.player1 if self.current_color == RED else self.player2

    def _player_of_color(self, color: str):
        return self.player1 if color == RED else self.player2

    @staticmethod
    def _side_name(color: str) -> str:
        return "红方" if color == RED else "黑方"

    def _is_valid_move(self, from_row: int, from_col: int, to_row: int, to_col: int) -> bool:
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    def _log(self, text: str) -> None:
        self.operation_log.append(text)
        if self.game_id is not None:
            self.db_manager.log_operation(self.game_id, text)

    # ------------------------------------------------------------------
    # move handling
    # ------------------------------------------------------------------
    def make_move(self, from_row: int, from_col: int, to_row: int, to_col: int) -> bool:
        if self.finished or not (_inside(from_row, from_col) and _inside(to_row, to_col)):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None or piece_color(piece) != self.current_color:
            return False
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        captured = apply_move(grid, from_row, from_col, to_row, to_col)
        self.history.append((from_row, from_col, to_row, to_col, piece, captured))
        self.move_texts.append(to_notation(from_row, from_col, to_row, to_col))
        self.last_mover = self.current_color
        self.current_color = opposite(self.current_color)
        self.can_undo = True
        return True

    def apply_notation(self, text: str) -> bool:
        parsed = parse_notation(text)
        if parsed is None:
            return False
        return self.make_move(*parsed)

    def undo(self) -> bool:
        """Undo only the last move."""
        if self.finished or not self.can_undo or not self.history:
            return False
        fr, fc, tr, tc, piece, captured = self.history.pop()
        self.move_texts.pop()
        self.board.grid[fr][fc] = piece
        self.board.grid[tr][tc] = captured
        self.current_color = piece_color(piece)
        self.can_undo = False
        self._log(f"悔棋：撤销 {to_notation(fr, fc, tr, tc)}")
        return True

    def get_hint(self) -> Optional[Tuple[str, float]]:
        """Minimax tip, offered only in the final phase of the battle (from move 40)."""
        if len(self.move_texts) < HINT_MIN_MOVES:
            return None
        move, score = choose_best_move(self.board.grid, self.current_color, HINT_DEPTH)
        if move is None:
            return None
        return to_notation(*move), score

    def _flush_cache(self) -> None:
        if self.game_id is not None and not self.finished:
            self.db_manager.cache_moves(self.game_id, self.move_texts)

    def _finish(self, winner_color: Optional[str]) -> None:
        self.finished = True
        winner = self._player_of_color(winner_color) if winner_color else None
        self.winner_player = winner
        if self.game_id is not None:
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner else None,
                int(time.time()),
                len(self.move_texts),
                self.move_texts,
            )
        self._log("对局结束")
        print(self.board.render(self.config_manager.board_style))
        if winner is None:
            print("对局结束：和棋。")
        else:
            print(f"对局结束！胜者：{winner.name}（{self._side_name(winner_color)}）")

    # ------------------------------------------------------------------
    # session control
    # ------------------------------------------------------------------
    def start(self, resume_game_id: Optional[int] = None, resume_moves: Optional[List[str]] = None) -> None:
        if resume_game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db_manager.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time
            )
            self._log("新对局开始")
        else:
            self.game_id = resume_game_id
            record = self.db_manager.get_game_record(resume_game_id)
            self.start_time = record.start_time if record else int(time.time())
            for text in resume_moves or []:
                if not self.apply_notation(text):
                    raise ValueError(f"无法恢复的走法记录: {text}")
            self.can_undo = False
            self._log("对局恢复")
        try:
            self._game_loop()
        finally:
            self._flush_cache()

    def _game_loop(self) -> None:
        style = self.config_manager.board_style
        print("\n=== 中国象棋对局 ===")
        print(f"红方: {self.player1.name}    黑方: {self.player2.name}")
        print("走法格式: 起点列+行 终点列+行，如 b9b7（列 a-i，行 0-9，0 为黑方底线）")
        print("命令：u=悔棋  h=提示(终局阶段)  f=认输  s=保存并退出")
        while not self.finished:
            print(self.board.render(style))
            grid = self.board.grid
            color = self.current_color
            if not legal_moves(grid, color):
                if is_in_check(grid, color):
                    print(f"{self._side_name(color)}被将死。")
                else:
                    print(f"{self._side_name(color)}无子可动。")
                self._log(f"{self._side_name(color)}无合法走法")
                self._finish(opposite(color))
                return
            if is_in_check(grid, color):
                print("当前被将军！")
            player = self.current_player()
            text = prompt(f"[{self._side_name(color)} {player.name}] 请输入走法或命令: ")
            command = text.lower()
            if command == "u":
                print("悔棋成功。" if self.undo() else "无法悔棋（仅可撤销上一手）。")
                continue
            if command == "h":
                hint = self.get_hint()
                if hint is None:
                    print(f"提示功能仅在对局第 {HINT_MIN_MOVES} 手之后的终局阶段可用。")
                else:
                    print(f"提示走法: {hint[0]}（minimax 评估值: {hint[1]}）")
                continue
            if command == "f":
                self._log(f"{player.name} 认输")
                self._finish(opposite(color))
                return
            if command == "s":
                self._flush_cache()
                print("对局已保存，可通过“继续对局”恢复。")
                return
            parsed = parse_notation(text)
            if parsed is None:
                print("走法格式错误，请输入如 b9b7 的格式（列 a-i，行 0-9）。")
                continue
            if not self.make_move(*parsed):
                print("走法不合法：请检查棋子归属、走子规则或是否会导致己方被将军。")
                continue
            self._log(f"{player.name} 走子 {to_notation(*parsed)}")
            captured = self.history[-1][5]
            if captured in ("K", "k"):
                self._finish(self.last_mover)
                return
            if len(self.move_texts) % CACHE_INTERVAL == 0:
                self._flush_cache()
